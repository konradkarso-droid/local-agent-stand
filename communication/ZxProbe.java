import ru.pokrova.zxsms.ZxCodec;

import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.List;
import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.spec.GCMParameterSpec;

/** Optional offline measurements. Expects the external ZX-SMS codec on the classpath. */
public final class ZxProbe {
    private static void require(boolean ok) {
        if (!ok) throw new IllegalStateException("Frame check failed");
    }

    // Separate capacity experiment: compressed bitstream -> authenticated envelope -> SMS.
    // These are NOT ZX frames. Only synthetic local inputs enter the decoder.
    private static int sealedSize(ZxCodec codec, ZxCodec.Encoded encoded, String text) throws Exception {
        byte[] raw;
        if (encoded == null) {
            raw = text.getBytes(StandardCharsets.UTF_8);
        } else {
            raw = new byte[2 + (encoded.bits + 7) / 8];
            ByteBuffer.wrap(raw).putShort((short) encoded.bits);
            for (int i = 0; i < encoded.bits; i++)
                if (encoded.stream[i]) raw[2 + i / 8] |= (byte) (128 >> (i % 8));
        }

        var keys = KeyGenerator.getInstance("AES");
        keys.init(256);
        var key = keys.generateKey();
        var random = new SecureRandom();
        var base64 = Base64.getUrlEncoder().withoutPadding();
        byte[] nonce = new byte[12], group = new byte[6];
        random.nextBytes(nonce);
        random.nextBytes(group);
        String header = (encoded == null ? "A1U" : "A1M") + base64.encodeToString(group);
        var cipher = Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.ENCRYPT_MODE, key, new GCMParameterSpec(128, nonce));
        cipher.updateAAD(header.getBytes(StandardCharsets.US_ASCII));
        byte[] sealed = cipher.doFinal(raw);
        String payload = base64.encodeToString(ByteBuffer.allocate(nonce.length + sealed.length)
            .put(nonce).put(sealed).array());
        int count = (payload.length() + 146) / 147;
        String alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ012345";
        require(count <= alphabet.length());
        var frames = new ArrayList<String>();
        for (int i = 0; i < count; i++) {
            String frame = header + alphabet.charAt(i) + alphabet.charAt(count - 1)
                + payload.substring(i * 147, Math.min(payload.length(), (i + 1) * 147));
            require(ZxCodec.plainSmsCount(frame) == 1);
            frames.add(frame);
        }
        Collections.reverse(frames);
        String[] parts = new String[count];
        for (String frame : frames) {
            require(frame.startsWith(header) && alphabet.indexOf(frame.charAt(12)) + 1 == count);
            parts[alphabet.indexOf(frame.charAt(11))] = frame.substring(13);
        }
        byte[] received = Base64.getUrlDecoder().decode(String.join("", parts));
        cipher.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, received, 0, 12));
        cipher.updateAAD(header.getBytes(StandardCharsets.US_ASCII));
        byte[] decoded = cipher.doFinal(received, 12, received.length - 12);
        if (header.startsWith("A1U")) {
            require(text.equals(new String(decoded, StandardCharsets.UTF_8)));
            return count;
        }
        int n = Short.toUnsignedInt(ByteBuffer.wrap(decoded).getShort());
        boolean[] bits = new boolean[n];
        for (int i = 0; i < n; i++) bits[i] = (decoded[2 + i / 8] & (128 >> (i % 8))) != 0;
        require(text.equals(codec.decodeStream(bits, n).text));
        return count;
    }

    private static void measure(ZxCodec codec, String label, String text) throws Exception {
        var encoded = codec.encodeBest(text, ZxCodec.CAPS);
        var frames = new ArrayList<>(encoded.frames);
        for (String frame : frames) require(frame.length() == 160 && ZxCodec.plainSmsCount(frame) == 1);
        Collections.reverse(frames);
        require(text.equals(codec.decode(frames)));
        int compressed = sealedSize(codec, encoded, text);
        int direct = sealedSize(codec, null, text);
        System.out.printf("%s chars=%d ordinary=%d zx=%d bits=%d sealed=%d direct=%d choice=%s%n", label,
            text.codePointCount(0, text.length()), ZxCodec.plainSmsCount(text), frames.size(), encoded.bits,
            compressed, direct, compressed < direct ? "ZX" : "UTF-8");
        if (frames.size() < 2) return;

        int total = frames.size();
        String missing = frames.remove(total / 2);
        frames.add(frames.get(0)); // duplicate must not substitute for the missing frame
        try {
            codec.decode(frames);
            throw new IllegalStateException("Partial text was accepted");
        } catch (IllegalArgumentException incomplete) {
            // Expected until every part is present.
        }
        boolean[] wanted = new boolean[total];
        Arrays.fill(wanted, true);
        for (String frame : frames) wanted[ZxCodec.parseFrame(frame).index] = false;
        var request = codec.encodeNack(encoded.mid, total, wanted);
        var reply = codec.decodeFrames(request.frames);
        require(reply.svc == ZxCodec.SVC_NACK && reply.mid == encoded.mid && reply.total == total);
        int resent = 0;
        for (String frame : encoded.frames) {
            if (reply.missing[ZxCodec.parseFrame(frame).index]) {
                frames.add(frame);
                require(frame.equals(missing));
                resent++;
            }
        }
        require(request.frames.size() == 1 && resent == 1 && text.equals(codec.decode(frames)));
        System.out.printf("  recovery: %d originals + 1 request + 1 repeated part%n", total);
    }

    public static void main(String[] args) throws Exception {
        Path dir = Path.of(args[0]);
        var codec = new ZxCodec(Files.readString(dir.resolve("corpus.txt")),
            Files.readString(dir.resolve("formulas.txt")), Files.readString(dir.resolve("corpus_en.txt")),
            Files.readString(dir.resolve("dict_ru.txt")));
        String question = "Александр, как идёт сборка приложения для учёта расходов? "
            + "Скажи, какие части готовы и где требуется моя помощь.";
        String answer = "Готовы ввод расходов, хранение на устройстве и диаграмма по категориям. "
            + "Проверка работы без интернета пройдена. Осталось уточнить, как учитывать возвраты. "
            + "Вычитать их из суммы расходов или показывать отдельной строкой?";
        String spec = String.join("\n", List.of(question, answer,
            "Сделай отдельный экран, на котором я смогу выбрать месяц, открыть список покупок и исправить ошибку в сумме.",
            "При удалении показывай отмену. Расходы должны сохраняться после перезагрузки телефона. Проверь ввод нуля и отрицательных чисел.",
            "Если одновременно открыты два месяца, исправления в одном из них не должны влиять на другой. Добавь подсказку для пустого списка.",
            "Хочу видеть итог за неделю и за месяц. Для диаграммы возьми те же данные. Проверь, что её итог совпадает с таблицей.",
            "В настройках оставь выбор светлой и тёмной темы. Русский язык включи сразу. Нужен также английский перевод.",
            "Пока ничего не устанавливай. Пришли короткий отчёт с результатами проверок и списком вопросов, которые я должен решить."));
        measure(codec, "question", question);
        measure(codec, "reply", answer);
        measure(codec, "sample360", spec.substring(0, 360));
        measure(codec, "spec", spec);
        byte[] binary = new byte[270];
        new java.util.Random(42).nextBytes(binary); // reproducible incompressible control
        measure(codec, "base64_360", Base64.getEncoder().encodeToString(binary));
        measure(codec, "expression", "price * quantity + distance - (quantity >= 3 && distance <= 10 ? 4 : 0)");
        measure(codec, "structured", "{\"id\":\"e1d51a00-13fc-4656-82cf-3717743d6211\",\"state\":\"done\",\"checks\":16}");
        measure(codec, "emoji", "Сборка готова ✅ Проверка пройдена. Всё работает 🙂");
    }
}
