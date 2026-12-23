package com.uroboros.will.tasks

import com.uroboros.memory.*
import com.uroboros.will.forge.IntChain
import java.nio.file.Files
import java.nio.file.Path
import java.security.MessageDigest
import java.util.HexFormat
import java.util.UUID
import java.util.concurrent.TimeUnit

/** Only the parsed value object crosses the process boundary. */
internal class ChainOrder(val chain: IntChain, val input: Int) {
    fun wire(): String {
        val steps = chain.steps.joinToString(",") {
            val end = if (it.op == IntChain.Op.CLAMP) ",${it.high}" else ""
            "[\"${it.op.name}\",${it.n}$end]"
        }
        return "[\"INT1\",$input,[$steps]]"
    }

    fun checked(reply: String): Int {
        val expected = chain.apply(input)
        require(reply == "INT1 $expected")
        return expected
    }
}

private const val COMPONENT = "WindowsIntChain"
private val PROCESS = ActionType.EXTERNAL_PROCESS

internal class ConfirmedChain(val order: ChainOrder, private val grant: TaskAuthorization) {
    private var used = false

    @Synchronized fun consume(): String {
        check(!used)
        used = true
        val payload = order.wire()
        val session = grant.taskSessionId
        check(session.endsWith("/$payload"))
        val request = ActionRequest(PROCESS, COMPONENT, provenance = ActionProvenance.CODE,
            crossesDeviceBoundary = true, isReversible = false, taskSessionId = session)
        check(grant.covers(PROCESS, COMPONENT, session, System.currentTimeMillis()))
        check(ActionGate.evaluate(request, authorization = grant).result == GateResult.ALLOW)
        return payload
    }
}

internal class ChainDialog(private val clock: () -> Long = System::nanoTime) {
    data class Reply(val text: String, val confirmed: ConfirmedChain? = null)
    private var draft: IntChain? = null
    private var pending: ChainOrder? = null
    private var created = 0L
    val active get() = draft != null || pending != null

    fun clear() {
        draft = null
        pending = null
    }

    fun receive(text: String): Reply? {
        if (active && text.lowercase().trimEnd('.', '!') in setOf("нет", "отмени", "отмена", "стоп", "не надо")) {
            clear()
            return Reply("Расчёт отменён.")
        }
        pending?.let { order ->
            clear()
            if (text.lowercase() != "подтверждаю" ||
                clock() - created >= TimeUnit.MINUTES.toNanos(5)) {
                return Reply("План снят. Расчёт не запускал.")
            }
            val session = UUID.randomUUID().toString() + "/" + order.wire()
            val grant = TaskAuthorization.grantedByHuman(PROCESS, COMPONENT, session, "local-window",
                lifetimeMs = TimeUnit.MINUTES.toMillis(5))
            return Reply("Проверяю защиту и один расчёт…", ConfirmedChain(order, grant))
        }
        draft?.let { chain ->
            val number = text.toIntOrNull() ?: return Reply("Введи одно целое число от −2147483648 до 2147483647 или «Отмена».")
            clear()
            pending = ChainOrder(chain, number)
            created = clock()
            return Reply("План для числа $number\n${chain.description}.\n" +
                "Один короткий расчёт без модели и повтора. Показания температуры недоступны. " +
                "Песочница проверит ограничения перед расчётом, а я сверю результат отдельно.\n" +
                "Продолжить? Напиши «Подтверждаю» или «Отмена».")
        }
        if (text.length !in 1..1600 || text.any { it.isISOControl() }) return null
        draft = IntChain.segment(text) ?: return null
        return Reply("С какого целого числа начать?")
    }
}

internal class ImageMismatch(cause: Exception) : Exception(cause)

/** No shell or commands from the dialogue. The shipped JAR pins the private runtime and worker. */
internal class ChainProcess {
    @Volatile private var running: Process? = null
    @Volatile private var cancelled = false

    @Synchronized fun cancel() {
        cancelled = true
        running?.destroyForcibly()
    }

    private fun verifiedImage(): Path {
        require(System.getProperty("os.name").startsWith("Windows"))
        val jar = Path.of(javaClass.protectionDomain.codeSource.location.toURI()).toRealPath()
        val root = jar.parent.resolve("sandbox")
        val expected = checkNotNull(javaClass.getResourceAsStream("/sandbox.sha256")).bufferedReader().useLines {
            it.associate { line -> line.substring(66) to line.take(64) }
        }
        require(expected.isNotEmpty())
        val actual = mutableSetOf<String>()
        Files.walk(root).use { paths ->
            paths.forEach { path ->
                require(!Files.isSymbolicLink(path) && path.toRealPath() == path)
                if (!Files.isDirectory(path)) {
                    val relative = root.relativize(path).toString().replace('\\', '/')
                    require(relative in expected && Files.isRegularFile(path) && Files.size(path) < 32L * 1024 * 1024)
                    val digest = MessageDigest.getInstance("SHA-256").digest(Files.readAllBytes(path))
                    require(HexFormat.of().formatHex(digest) == expected[relative])
                    actual.add(relative)
                }
            }
        }
        require(actual == expected.keys)
        return root
    }

    fun execute(confirmed: ConfirmedChain): Int {
        val root = try {
            verifiedImage()
        } catch (e: Exception) {
            throw ImageMismatch(e)
        }
        val payload: String
        val proc = synchronized(this) {
            check(!cancelled)
            payload = confirmed.consume()
            ProcessBuilder(root.resolve("runtime/python.exe").toString(), "-I", "-B", "-S",
                root.resolve("portable/broker.py").toString(), "--run")
                .directory(root.toFile()).redirectError(ProcessBuilder.Redirect.DISCARD)
                .start().also { running = it }
        }
        try {
            proc.outputStream.use { it.write(payload.toByteArray(Charsets.US_ASCII)) }
            check(proc.waitFor(35, TimeUnit.SECONDS) && proc.exitValue() == 0 && !cancelled)
            val bytes = proc.inputStream.use { it.readNBytes(65) }
            require(bytes.size in 1..64)
            return confirmed.order.checked(bytes.toString(Charsets.US_ASCII).removeSuffix("\n").removeSuffix("\r"))
        } finally {
            if (proc.isAlive) proc.destroyForcibly()
            running = null
        }
    }
}
