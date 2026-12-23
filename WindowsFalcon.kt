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

internal class FalconTrial(private val permit: ConfirmedOrder<Int>, start: Long) {
    private val deadline = start + TimeUnit.MINUTES.toNanos(2)

    fun run(worker: ChainProcess): Int {
        check(worker.ticket?.kind == OrderJournal.Kind.FALCON)
        check(deadline - System.nanoTime() > 0)
        return worker.execute(permit, deadline)
    }
}

internal class FalconStop(code: String) : Exception() {
    val explanation = when (code) {
        "BLOCKED CARD" -> "Не нашёл ровно одну GeForce RTX 3060. Проверь, видит ли Windows обе карты."
        "BLOCKED DRIVER" -> "Не получилось проверить RTX через драйвер NVIDIA."
        "BLOCKED HEAT" -> "Драйвер сообщил о тепловом ограничении. Дай карте остыть."
        "BLOCKED TIME" -> "Истекли две минуты, отведённые на пробу."
        "BLOCKED FILE" -> "Файл недоступен или контрольная сумма изменилась. Проверь GGUF и сборку."
        "BLOCKED ENGINE" -> "Не загрузил библиотеки llama.cpp. Проверь сборку и среду Visual C++ x64."
        "BLOCKED GPU" -> "В Песочнице не удалось открыть RTX 3060 через CUDA."
        "BLOCKED LOAD" -> "Движок не смог загрузить Falcon-H1. Проверь файл и свободную видеопамять."
        "BLOCKED DECODE" -> "Модель не завершила короткую генерацию."
        "BLOCKED PLACEMENT" -> "Не подтвердил выполнение основных операций модели на RTX 3060."
        else -> "Не смог подтвердить изоляцию или результат пробы."
    }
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
            worker.recorded(book, OrderJournal.Kind.FALCON) { expired.run(worker) }
        }.isFailure)
        val text = book.describe(checkNotNull(worker.ticket).id)
        check("Проба остановлена" in text && "Допущено проб — 0" in text)
        check(model.sha256 !in text && model.path.toString() !in text)
    } finally {
        java.nio.file.Files.list(dir).use { files -> files.forEach { java.nio.file.Files.delete(it) } }
        java.nio.file.Files.delete(dir)
    }
}
