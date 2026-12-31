package com.uroboros.will.tasks

import com.uroboros.memory.*
import com.uroboros.stock.StockJournal
import com.uroboros.will.forge.StockExample
import java.nio.file.Files
import java.nio.file.Path
import java.util.UUID

internal sealed interface VerifiedProduct
internal class VerifiedStock(val unit: String, val moves: Int, val controls: Int) : VerifiedProduct

/** Отдельный эталон в Песочнице видит только движения. Ни текст, ни
 * файл, ни ожидаемые остатки через границу процесса не передаются. */
internal class StockOrder(private val sample: StockExample) : WindowOrder<VerifiedStock> {
    override val component = "WindowsStock"
    private val unit = sample.unit ?: "ед."
    private val end = sample.steps.last().balance
    private val steps: List<StockExample.Step>

    init {
        require(unit in setOf("шт", "кг", "ед."))
        require(sample.initial in 0L..Int.MAX_VALUE.toLong() && sample.steps.size in 1..9)
        require(sample.steps.all { it.amount in 1L..Int.MAX_VALUE.toLong() &&
            it.balance in 0L..Int.MAX_VALUE.toLong() })
        require(end < Int.MAX_VALUE)
        val one = end.coerceAtLeast(1)
        steps = sample.steps + buildList {
            if (end == 0L) add(StockExample.Step(true, 1, false, 1))
            add(StockExample.Step(false, one + 1, true, one))
            add(StockExample.Step(false, one, false, 0))
            add(StockExample.Step(false, 1, true, 0))
            add(StockExample.Step(true, 7, false, 7))
            add(StockExample.Step(false, 8, true, 7))
            add(StockExample.Step(false, 7, false, 0))
        }
    }

    val prompt = "Могу собрать для Windows локальный журнал одного товара на Kotlin. " +
        "Единица — $unit, только целые количества. Рабочий журнал начнётся пустым. " +
        "Проверю пример и отказ при нехватке в Песочнице, запись и повторное открытие во временной копии. " +
        "Без сети и модели. Запишу квитанцию проверки. Для запуска один раз напиши «Подтверждаю» " +
        "в течение пяти минут. Для отказа — «Отмена». Папку для выдачи выберешь отдельно."

    private fun StockExample.Step.delta() = if (incoming) amount.toInt() else -amount.toInt()
    override fun wire() = """["STOCK1",${sample.initial},[${steps.joinToString(",") { it.delta().toString() }}]]"""

    override fun checked(reply: String): VerifiedStock {
        if (reply != steps.joinToString(" ", "STOCK1 ") { if (it.refused) "-1" else it.balance.toString() })
            throw ControlMismatch()
        val write = ActionRequest(ActionType.FILE_WRITE, component, provenance = ActionProvenance.CODE,
            crossesDeviceBoundary = false, isReversible = true, taskSessionId = UUID.randomUUID().toString())
        check(ActionGate.evaluate(write).result == GateResult.ALLOW)
        val copy = Files.createTempDirectory("alexander-stock-")
        try {
            exercise(copy)
        } finally {
            Files.list(copy).use { paths -> paths.forEach { Files.delete(it) } }
            Files.delete(copy)
        }
        return VerifiedStock(unit, sample.steps.size, steps.size - sample.steps.size)
    }

    private fun exercise(dir: Path) {
        StockJournal(dir, unit).initialize()
        val expected = mutableListOf<Int>()
        if (sample.initial > 0) {
            val ledger = StockJournal.open(dir)
            check(ledger.apply(ledger.read(), sample.initial.toInt()).result == StockJournal.Result.SAVED)
            expected += sample.initial.toInt()
        }
        for (step in steps) {
            val book = StockJournal.open(dir)
            val before = book.read()
            val change = step.delta()
            val saved = book.apply(before, change)
            if (step.refused) {
                check(saved.result == StockJournal.Result.REFUSED && saved.state.revision == before.revision)
            } else {
                check(saved.result == StockJournal.Result.SAVED)
                expected += change
            }
            val reopened = StockJournal.open(dir).read()
            check(reopened.revision == saved.state.revision && reopened.balance.toLong() == step.balance)
            check(reopened.rows.map { it.change } == expected)
        }
    }
}
