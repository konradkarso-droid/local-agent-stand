package com.uroboros.will.tasks

import org.json.JSONArray
import java.util.concurrent.TimeUnit

/** The approval is for this exact GGUF and one fixed input. No chat or control examples cross over. */
internal class FalconOrder(val model: LocalWeights) : WindowOrder<Int> {
    override val component = "WindowsFalconProbe"
    private val request = JSONArray().put("FALCON1").put(model.path.toString())
        .put(model.bytes).put(model.sha256).toString()

    init {
        require(model.architecture == "falcon-h1")
        require(model.bytes in 24..(10L shl 30) && model.sha256.matches(Regex("[a-f0-9]{64}")))
        require(model.path.isAbsolute && model.path == model.path.normalize() &&
            !model.path.root.toString().startsWith("\\\\") &&
            model.path.fileName.toString().endsWith(".gguf", ignoreCase = true))
        require(request.toByteArray().size <= 3800)
    }

    override fun wire() = request
    override fun checked(reply: String): Int {
        require(reply.matches(Regex("FALCON1 RTX3060 [1-8]")))
        return reply.last().digitToInt()
    }

    fun confirm(now: Long = System.nanoTime()) = FalconTrial(ConfirmedOrder.fromDialog(this), now)
}

internal class FalconTrial(val permit: ConfirmedOrder<Int>, start: Long) {
    private val deadline = start + TimeUnit.MINUTES.toNanos(2)

    fun run(worker: ChainProcess): Int {
        check(worker.ticket?.kind == OrderJournal.Kind.FALCON)
        if (deadline - System.nanoTime() <= 0) throw FalconStop("BLOCKED TIME")
        return worker.execute(permit, deadline)
    }
}

internal class FalconStop(code: String) : Exception() {
    val reason = OrderJournal.StopCause.falcon(code)
    val explanation = reason?.advice ?: "Не смог подтвердить изоляцию или результат пробы."
}

internal fun checkFalconOrder() {
    val model = LocalWeights(java.nio.file.Path.of("Мои модели", "Александр.gguf").toAbsolutePath(),
        1L shl 32, "a".repeat(64), "falcon-h1")
    val order = FalconOrder(model)
    check(runCatching { FalconOrder(model.copy(architecture = "llama")) }.isFailure)
    check(runCatching { FalconOrder(model.copy(sha256 = "")) }.isFailure)
    val grant = ConfirmedOrder.fromDialog(order)
    val wire = JSONArray(grant.consume())
    check(wire.length() == 4 && wire.getString(1) == model.path.toString() &&
        wire.getLong(2) == model.bytes && wire.getString(3) == model.sha256)
    check(runCatching { grant.consume() }.isFailure)
    check(order.checked("FALCON1 RTX3060 8") == 8)
    for (bad in listOf("RTX3060 8", "FALCON1 P2000 1", "FALCON1 CPU 1", "FALCON1 RTX3060 0",
        "FALCON1 RTX3060 9", "FALCON1 RTX3060 1\nmore")) {
        check(runCatching { order.checked(bad) }.isFailure)
    }
    check("секрет" !in FalconStop("секрет").explanation)
    check(runCatching { order.confirm().run(ChainProcess()) }.isFailure)
    val dir = java.nio.file.Files.createTempDirectory("falcon-ticket-").toRealPath()
    try {
        val book = OrderJournal(dir)
        val worker = ChainProcess()
        val expired = order.confirm(System.nanoTime() - TimeUnit.MINUTES.toNanos(2))
        check(runCatching {
            worker.recorded(book, expired.permit) { expired.run(worker) }
        }.isFailure)
        val text = book.describe(checkNotNull(worker.ticket).id)
        check("Проба остановлена" in text && "Допущено проб — 0" in text)
        check(model.sha256 !in text && model.path.toString() !in text)
        check(FalconStop("BLOCKED TIME").explanation in text)

        // Ответы исполнителя заданы для проверки протокола. Движок не запускаем.
        val approved = order.confirm().permit
        val ticket = book.begin(approved.kind, approved.id)
        val steps = OrderSteps(approved, ticket)
        steps.start(approved)
        check(runCatching { ticket.append("DONE", tokens = 9) }.isFailure)
        check(runCatching { ticket.append("STOP", tokens = 4) }.isFailure)
        steps.complete(steps.verify(approved, "FALCON1 RTX3060 6"))
        val reopened = OrderJournal(dir)
        val report = reopened.describe(approved.id)
        check("RTX 3060" in report && "токенов — 6" in report && "Вызовов модели — 1" in report)
        val path = dir.resolve("${approved.id}.jsonl")
        val raw = java.nio.file.Files.readString(path)
        check(model.sha256 !in raw && model.path.toString() !in raw && "Once upon" !in raw)
        java.nio.file.Files.writeString(path, raw.replace("\"tokens\":6", "\"tokens\":0"))
        check("неизвестен" in reopened.describe(approved.id))

        for (code in listOf("CARD", "DRIVER", "HEAT", "TIME", "FILE", "ENGINE", "GPU",
                "LOAD", "DECODE", "PLACEMENT", "ISOLATION", "лишний текст")) {
            val stop = FalconStop("BLOCKED $code")
            val entry = book.begin(OrderJournal.Kind.FALCON)
            entry.append("RUN")
            entry.append("STOP", cause = OrderJournal.StopCause.from(stop))
            val recovered = reopened.describe(entry.id)
            check("не подтверждено" in recovered && "Получено токенов" !in recovered)
            if (code == "лишний текст") {
                check(stop.reason == null && code !in recovered)
                check(code !in java.nio.file.Files.readString(dir.resolve("${entry.id}.jsonl")))
            } else check(stop.reason != null && stop.explanation in recovered)
        }
        val calculation = book.begin(OrderJournal.Kind.CHAIN)
        calculation.append("RUN")
        check(runCatching { calculation.append("STOP", cause = FalconStop("BLOCKED GPU").reason) }.isFailure)
        check(runCatching { calculation.append("DONE", tokens = 1) }.isFailure)
        calculation.append("CANCEL")
    } finally {
        java.nio.file.Files.list(dir).use { files -> files.forEach { java.nio.file.Files.delete(it) } }
        java.nio.file.Files.delete(dir)
    }
}
