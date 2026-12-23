package com.uroboros.will.tasks

import com.uroboros.llm.AdapterFile
import com.uroboros.memory.*
import org.json.JSONObject
import java.nio.file.StandardCopyOption.*
import java.nio.file.StandardOpenOption.*
import java.nio.ByteBuffer
import java.nio.ByteOrder
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.Path
import java.nio.file.attribute.BasicFileAttributes
import java.security.MessageDigest
import java.util.HexFormat

/** The same local weights for dialogue and judging. This check grants no inference permission. */
internal data class LocalWeights(val path: Path, val bytes: Long, val sha256: String, val architecture: String) {
    companion object {
        fun inspect(file: Path, active: () -> Unit): LocalWeights {
            val path = file.toAbsolutePath().normalize()
            require(path.fileName.toString().endsWith(".gguf", ignoreCase = true))
            require(path.root?.toString()?.startsWith("\\\\") == false)
            fun attributes(): BasicFileAttributes {
                require(path.toRealPath() == path)
                return Files.readAttributes(path, BasicFileAttributes::class.java, NOFOLLOW_LINKS)
                    .also { require(it.isRegularFile && !it.isSymbolicLink) }
            }
            active()
            val before = attributes()
            val digest = MessageDigest.getInstance("SHA-256")
            val arch = Files.newInputStream(path, NOFOLLOW_LINKS).use { input ->
                val head = input.readNBytes(AdapterFile.HEADER_BYTES)
                val header = ByteBuffer.wrap(head).order(ByteOrder.LITTLE_ENDIAN)
                require(head.size >= 24 && header.int == 0x46554747 && header.int in 2..3)
                val tensors = header.long
                val fields = header.long
                // A lower bound on the space required even for empty metadata keys and tensor names.
                require(tensors in 1..before.size()/24 && fields in 1..(before.size() - tensors * 24 - 24)/13)
                if (AdapterFile.kindOf(head) == AdapterFile.Kind.ADAPTER) throw AdapterSelected()
                val architecture = requireNotNull(AdapterFile.architectureOf(head))
                require(architecture.matches(Regex("[a-z0-9][a-z0-9_-]{0,63}")))
                digest.update(head)
                var total = head.size.toLong()
                val block = ByteArray(1024 * 1024)
                while (true) {
                    active()
                    val count = input.read(block)
                    if (count < 0) break
                    total += count
                    require(count > 0 && total <= before.size())
                    digest.update(block, 0, count)
                }
                check(total == before.size())
                architecture
            }
            val after = attributes()
            check(before.size() == after.size() && before.lastModifiedTime() == after.lastModifiedTime() &&
                before.fileKey() == after.fileKey())
            active()
            return LocalWeights(path, after.size(), HexFormat.of().formatHex(digest.digest()), arch)
        }
    }

    class AdapterSelected : Exception()
}

/** One profile entry. No weights, tokens, links, prompt text or generated responses are stored here. */
internal class ModelProfile(private val folder: Path) {
    private val record = folder.resolve("model.json")

    companion object {
        fun local(): ModelProfile {
            val home = Path.of(checkNotNull(System.getenv("LOCALAPPDATA")))
            require(home.isAbsolute && home.root?.toString()?.startsWith("\\\\") == false)
            return ModelProfile(home.resolve("Alexander"))
        }
    }

    private fun root() {
        require(Files.isDirectory(folder, NOFOLLOW_LINKS) && folder.toRealPath() == folder)
    }

    fun select(file: Path, worker: ChainProcess): LocalWeights {
        val weights = LocalWeights.inspect(file, worker::ensureActive)
        val data = JSONObject().put("path", weights.path.toString()).put("bytes", weights.bytes)
            .put("sha256", weights.sha256).put("architecture", weights.architecture).toString().toByteArray()
        require(data.size in 1..16384)
        val request = ActionRequest(ActionType.FILE_WRITE, "WindowsModelProfile",
            provenance = ActionProvenance.USER, crossesDeviceBoundary = false, isReversible = true)
        check(ActionGate.evaluate(request).result == GateResult.ALLOW)
        worker.ensureActive()
        require(folder.parent.toRealPath() == folder.parent)
        if (Files.notExists(folder, NOFOLLOW_LINKS)) Files.createDirectory(folder)
        root()
        if (Files.exists(record, NOFOLLOW_LINKS)) require(Files.isRegularFile(record, NOFOLLOW_LINKS))
        val temp = Files.createTempFile(folder, ".model-", ".tmp")
        try {
            Files.write(temp, data, WRITE, TRUNCATE_EXISTING, NOFOLLOW_LINKS)
            worker.publish(record) {
                root()
                Files.move(temp, record, ATOMIC_MOVE, REPLACE_EXISTING)
            }
        } finally {
            Files.deleteIfExists(temp)
        }
        return weights
    }

    /** Read only the saved selection. The broker rehashes the locked handle before generation. */
    fun saved(): LocalWeights? {
        if (Files.notExists(record, NOFOLLOW_LINKS)) return null
        root()
        require(Files.isRegularFile(record, NOFOLLOW_LINKS))
        val data = Files.newInputStream(record, NOFOLLOW_LINKS).use { it.readNBytes(16385) }
        require(data.size in 1..16384)
        val fields = JSONObject(data.decodeToString(throwOnInvalidSequence = true))
        val file = Path.of(fields.getString("path"))
        require(file.isAbsolute && file.normalize() == file)
        return LocalWeights(file, fields.getLong("bytes"), fields.getString("sha256"), fields.getString("architecture"))
    }

    fun verify(worker: ChainProcess): LocalWeights? {
        val expected = saved() ?: return null
        return LocalWeights.inspect(expected.path, worker::ensureActive).also { check(it == expected) }
    }
}

internal fun LocalWeights.report(): String {
    val name = if (architecture == "falcon-h1") "Falcon-H1" else architecture
    return "Файл для диалога и суда — ${path.fileName}. Архитектура по заголовку — $name. " +
        "Размер — $bytes байт.\nSHA-256 — $sha256\n" +
        "Движок не запускал. Для разовой проверки генерации выбери «Проба на RTX»."
}

internal fun checkModelProfile() {
    val dir = Files.createTempDirectory("alexander-model-").toRealPath()
    try {
        val profile = ModelProfile(dir.resolve("profile"))
        val file = dir.resolve("Файл с пробелами.gguf")
        fun fixture(kind: String, arch: String = "falcon-h1"): ByteArray {
            val b = ByteBuffer.allocate(1024).order(ByteOrder.LITTLE_ENDIAN)
            b.put("GGUF".toByteArray()).putInt(3).putLong(1).putLong(2)
            fun string(text: String) { b.putLong(text.length.toLong()).put(text.toByteArray()) }
            fun field(key: String, value: String) { string(key); b.putInt(8); string(value) }
            field("general.type", kind)
            field("general.architecture", arch)
            return b.array()
        }
        check(profile.verify(ChainProcess()) == null)
        Files.write(file, fixture("model"))
        val chosen = profile.select(file, ChainProcess())
        check(chosen.path == file && chosen.architecture == "falcon-h1" && chosen.sha256.length == 64)
        check(ModelProfile(dir.resolve("profile")).verify(ChainProcess()) == chosen)
        check("Движок не запускал" in chosen.report())
        val changed = fixture("model")
        changed[900] = 4
        Files.write(file, changed)
        check(runCatching { profile.verify(ChainProcess()) }.isFailure)
        val cancelled = ChainProcess().also { it.cancel() }
        check(runCatching { profile.select(file, cancelled) }.isFailure)
        Files.write(file, fixture("adapter"))
        check(runCatching { profile.select(file, ChainProcess()) }.exceptionOrNull() is LocalWeights.AdapterSelected)
        for (bad in listOf("<html>".toByteArray(), fixture("model").copyOf(27), fixture("model", "bad\narch"))) {
            Files.write(file, bad)
            check(runCatching { profile.select(file, ChainProcess()) }.isFailure)
        }
        Files.write(file, fixture("model"))
        check(profile.saved() == chosen && profile.verify(ChainProcess()) == chosen)
        check(profile.select(file, ChainProcess()) == chosen)
        check(Files.list(dir.resolve("profile")).use { it.count() } == 1L)
    } finally {
        Files.walk(dir).use { files -> files.sorted(Comparator.reverseOrder()).forEach { Files.delete(it) } }
    }
}
