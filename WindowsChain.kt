package com.uroboros.will.tasks

import com.uroboros.memory.*
import com.uroboros.will.forge.IntChain
import com.uroboros.will.forge.ForkRequest
import java.nio.file.Files
import java.nio.file.Path
import java.security.MessageDigest
import java.util.HexFormat
import java.util.UUID
import java.util.concurrent.TimeUnit

/** Only the parsed value object crosses the process boundary. */
internal sealed interface WindowOrder<out T : Any> {
    val component: String
    fun wire(): String
    fun checked(reply: String): T
}

internal class ChainOrder(val chain: IntChain, val input: Int) : WindowOrder<Int> {
    override val component = "WindowsIntChain"
    override fun wire(): String {
        val steps = chain.steps.joinToString(",") {
            val end = if (it.op == IntChain.Op.CLAMP) ",${it.high}" else ""
            "[\"${it.op.name}\",${it.n}$end]"
        }
        return "[\"INT1\",$input,[$steps]]"
    }

    override fun checked(reply: String): Int {
        val expected = chain.apply(input)
        require(reply == "INT1 $expected")
        return expected
    }
}

private val PROCESS = ActionType.EXTERNAL_PROCESS

internal class ConfirmedOrder<out T : Any> private constructor(
    val order: WindowOrder<T>, private val grant: TaskAuthorization, val id: String,
    val before: ConfirmedOrder<Boolean>?
) {
    val kind get() = when (order) {
        is ChainOrder -> OrderJournal.Kind.CHAIN
        is StockOrder -> OrderJournal.Kind.STOCK
        is FalconOrder -> OrderJournal.Kind.FALCON
        is Reproduce -> OrderJournal.Kind.REPAIR
        is CalculatorOrder -> if (order.parent != null) OrderJournal.Kind.REPAIR else OrderJournal.Kind.CREATE
    }

    companion object {
        fun <T : Any> fromDialog(order: WindowOrder<T>, before: ConfirmedOrder<Boolean>? = null): ConfirmedOrder<T> {
            val restore = before?.order as? Reproduce
            if (before != null) require(restore != null && order is CalculatorOrder)
            if (order is CalculatorOrder) {
                require(order.parent == restore?.original?.revision)
                if (restore != null) require(restore.failure in order.examples)
            }
            val id = before?.id ?: UUID.randomUUID().toString()
            val session = id + "/" + order.wire()
            val grant = TaskAuthorization.grantedByHuman(PROCESS, order.component, session, "local-window",
                lifetimeMs = TimeUnit.MINUTES.toMillis(5))
            return ConfirmedOrder(order, grant, id, before)
        }
    }

    private var used = false

    @Synchronized fun consume(): String {
        check(!used)
        used = true
        val payload = order.wire()
        val session = grant.taskSessionId
        check(session.endsWith("/$payload"))
        val request = ActionRequest(PROCESS, order.component, provenance = ActionProvenance.CODE,
            crossesDeviceBoundary = true, isReversible = false, taskSessionId = session)
        check(grant.covers(PROCESS, order.component, session, System.currentTimeMillis()))
        check(ActionGate.evaluate(request, authorization = grant).result == GateResult.ALLOW)
        return payload
    }
}

internal class ChainDialog(private val clock: () -> Long = System::nanoTime) {
    data class Reply(val text: String, val confirmed: ConfirmedOrder<Int>? = null)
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
            return Reply("Проверяю защиту и один расчёт…", ConfirmedOrder.fromDialog(order))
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
        ForkRequest.review(text)?.let { review ->
            draft = review.proposal
            return Reply(review.message + if (draft != null) " С какого целого числа начать?" else "")
        }
        draft = IntChain.segment(text) ?: return null
        return Reply("С какого целого числа начать?")
    }
}

internal class ImageMismatch(cause: Exception) : Exception(cause)
internal class JournalFailure(cause: Exception) : Exception(cause)

/** No shell or commands from the dialogue. The shipped JAR pins the private runtime and worker. */
internal class ChainProcess(
    private val cycle: WindowCycle = WindowCycle(),
    continuation: OrderJournal.Ticket? = null,
    private val onStage: (Stage) -> Unit = {}
) {
    @Volatile var ticket: OrderJournal.Ticket? = continuation
        private set
    @Volatile var journalWarning = false
        private set
    @Volatile var saving = false
        private set

    private var steps: OrderSteps? = null

    fun <T> recorded(book: OrderJournal, approved: ConfirmedOrder<*>, action: () -> T): T {
        check(approved.order !is Reproduce)
        val sequence = synchronized(this) {
            check(ticket == null)
            ensureActive()
            val entry = try { book.begin(approved.kind, approved.id) } catch (e: Exception) { throw JournalFailure(e) }
            ticket = entry
            OrderSteps(approved, entry).also { steps = it }
        }
        try {
            ensureActive()
            val result = action()
            synchronized(this) {
                ensureActive()
                sequence.complete(result)
            }
            return result
        } catch (e: Exception) {
            if (cancelled) finish("CANCEL") else finish("STOP", OrderJournal.StopCause.from(e))
            throw e
        } finally {
            steps = null
        }
    }

    private fun finish(event: String, cause: OrderJournal.StopCause? = null) {
        try {
            if (event == "CANCEL") ticket?.cancelIfPending() else ticket?.append(event, cause = cause)
        } catch (_: Exception) {
            journalWarning = true
        }
    }

    @Volatile private var running: Process? = null
    @Volatile private var cancelled = false

    private var published = false

    fun ensureActive() {
        check(!cancelled)
        cycle.checkActive()
    }

    @Synchronized fun publish(target: Path, write: () -> Unit) {
        ensureActive()
        check(!published)
        ticket?.append("SAVING", target)
        saving = true
        ensureActive()
        try {
            ticket?.checkSource()
        } catch (e: OriginalMismatch) {
            // HELD записан до вызова write. Любая ошибка самого переноса
            // остаётся неизвестным исходом и не даёт права на вторую выдачу.
            saving = false
            throw e
        }
        write()
        published = true
        // The folder already exists. A journal error must never suggest another delivery.
        finish("PUBLISHED")
    }

    @Synchronized fun cancel(): Boolean {
        if (published) return false
        cancelled = true
        running?.destroyForcibly()
        finish("CANCEL")
        return true
    }

    internal fun verifiedImage(checkpoint: () -> Unit): Path {
        require(System.getProperty("os.name").startsWith("Windows"))
        val jar = Path.of(javaClass.protectionDomain.codeSource.location.toURI()).toRealPath()
        val root = jar.parent.resolve("sandbox")
        val expected = checkNotNull(javaClass.getResourceAsStream("/sandbox.sha256")).bufferedReader().useLines {
            it.associate { line -> line.substring(66) to line.take(64) }
        }
        require(expected.isNotEmpty())
        val actual = mutableSetOf<String>()
        val engine = root.resolve("engine")
        Files.walk(root).use { paths ->
            paths.forEach { path ->
                checkpoint()
                require(!Files.isSymbolicLink(path) && path.toRealPath() == path)
                if (path.parent == engine) {
                    // The pinned portable/engine.sha256 is checked here. The broker hashes
                    // each allowed DLL while staging the private worker, only for a trial.
                    require(Files.isRegularFile(path))
                } else if (!Files.isDirectory(path)) {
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

    fun <T : Any> execute(confirmed: ConfirmedOrder<T>, deadline: Long? = null): T {
        val sequence = checkNotNull(steps)
        sequence.expect(confirmed)
        if (confirmed.order is CalculatorOrder) onStage(Stage.GATE)
        return cycle.once({ runWorker(confirmed, deadline, sequence) }) { reply ->
            ensureActive()
            if (confirmed.order is CalculatorOrder) onStage(Stage.CHECK)
            sequence.verify(confirmed, reply)
        }
    }

    private fun runWorker(confirmed: ConfirmedOrder<*>, deadline: Long?, sequence: OrderSteps): String {
        val probe = confirmed.order is FalconOrder
        if (probe) require(deadline != null && ticket?.kind == OrderJournal.Kind.FALCON)
        fun remaining(): Long {
            if (probe) return checkNotNull(deadline) - System.nanoTime()
            val perProcess = TimeUnit.SECONDS.toNanos(35)
            return if (deadline == null) perProcess else minOf(perProcess, deadline - System.nanoTime())
        }
        fun checkTime() {
            if (remaining() > 0) return
            if (probe) throw FalconStop("BLOCKED TIME")
            throw SeriesTimeout()
        }
        val root = try {
            verifiedImage { ensureActive(); checkTime() }
        } catch (e: Exception) {
            checkTime()
            throw ImageMismatch(e)
        }
        val payload: String
        val proc = synchronized(this) {
            ensureActive()
            checkTime()
            payload = sequence.start(confirmed)
            if (confirmed.order is CalculatorOrder) onStage(Stage.RUN)
            ensureActive()
            checkTime()
            ProcessBuilder(root.resolve("runtime/python.exe").toString(), "-I", "-B", "-S",
                root.resolve("portable/broker.py").toString(), if (probe) "--falcon" else "--run")
                .directory(root.toFile()).redirectError(ProcessBuilder.Redirect.DISCARD)
                .start().also { running = it }
        }
        try {
            proc.outputStream.use { it.write(payload.toByteArray(Charsets.UTF_8)) }
            val limit = System.nanoTime() + remaining()
            while (true) {
                ensureActive()
                val left = limit - System.nanoTime()
                if (left <= 0) checkTime()
                check(left > 0)
                if (proc.waitFor(minOf(left, TimeUnit.MILLISECONDS.toNanos(200)), TimeUnit.NANOSECONDS)) break
            }
            check(!cancelled)
            checkTime()
            val bytes = proc.inputStream.use { it.readNBytes(257) }
            require(bytes.size in 1..256)
            val reply = bytes.toString(Charsets.US_ASCII).removeSuffix("\n").removeSuffix("\r")
            if (probe && proc.exitValue() == 2) throw FalconStop(reply)
            check(proc.exitValue() == 0)
            return reply
        } finally {
            if (proc.isAlive) proc.destroyForcibly()
            running = null
        }
    }
}
