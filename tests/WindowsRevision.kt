package com.uroboros.will.tasks

import java.io.IOException
import java.nio.file.Files
import java.nio.file.Path
import org.json.JSONObject

/** Отдельный модуль сборки. Готовим целые программы во временной папке.
 * Ответы Песочницы здесь заданы. Файлы, проверки версий и журнал настоящие. */
internal fun checkRevisionChange(root: Path) {
    val directory = Files.createDirectory(root.resolve("Смена версии")).toRealPath()
    val receipts = directory.resolve("journal")
    val book = OrderJournal(receipts)

    fun create(twoRows: Boolean): Original {
        val plan = sampleCalculator(twoRows = twoRows)
        val ticket = book.begin(plan.kind, plan.id)
        val steps = OrderSteps(plan, ticket)
        steps.start(plan)
        val value = steps.verify(plan, if (twoRows) "CALC1 39 19 84" else "CALC1 39 19 25 84")
        steps.complete(value)
        return Original.read(Delivery.save(value, directory, ChainProcess(continuation = ticket)))
    }

    val original = create(true)
    val (history, example) = saveOriginalRow(original)
    val other = create(false)
    // Формула даже не менялась. Это другой заказ с другим набором примеров.
    check(original.state.formula.id == other.state.formula.id && original.revision != other.revision)
    fun repair(): Pair<OrderJournal.Ticket, VerifiedCalculation> {
        // Строка пришла из окна расчёта. Одной строки недостаточно для допуска.
        val chat = CalculatorDialogue()
        chat.repair(original)
        check("раньше было 19" in checkNotNull(chat.receive(example)).text)
        check(chat.receive("Подтверждаю")!!.permit == null)
        check("контрольный" in chat.receive("Условие изменилось")!!.text)
        check(chat.receive("7 4 0 3 = 21")!!.permit == null)
        check("Ремонт копии" in chat.receive("")!!.text)
        val plan = checkNotNull(chat.receive("Подтверждаю"))
        val before = checkNotNull(plan.before)
        val permit = checkNotNull(plan.permit)
        val ticket = book.begin(permit.kind, permit.id)
        val steps = OrderSteps(permit, ticket)
        steps.start(before)
        check(steps.verify(before, "CALC1 19"))
        steps.start(permit)
        val copy = steps.verify(permit, "CALC1 39 22 21")
        steps.complete(copy)
        return ticket to copy
    }

    fun events(ticket: OrderJournal.Ticket) =
        Files.readAllLines(receipts.resolve("${ticket.id}.jsonl")).map { JSONObject(it).getString("event") }

    val (ticket, copy) = repair()
    val (cancelled, pending) = repair()
    val hold = directory.resolve("Прежняя версия")
    val first = directory.resolve("Calculator-" + ticket.id.take(8))
    val writer = ChainProcess(continuation = ticket)
    val comparison = ticket.requireDelivery(copy, original)
    check(comparison.rival === original.state.formula && "оригинала" in comparison.report)
    check(comparison.trial.expected != comparison.rivalAnswer && comparison.rivalAnswer ==
        original.state.formula.plan.run(comparison.trial.inputs))
    Files.move(original.folder, hold)
    Files.move(other.folder, original.folder)
    try {
        check(Original.read(original.folder).revision == other.revision)
        // После первой сверки и до переноса. При отказе действие не должно начаться.
        var attempted = false
        val changed = runCatching { writer.publish(first) { attempted = true } }
        check(changed.exceptionOrNull() is OriginalMismatch && !attempted && !writer.saving)
        val repeated = runCatching { Delivery.save(copy, directory, writer, original) }
        check(repeated.exceptionOrNull() is OriginalMismatch && Files.notExists(first))
        check(events(ticket).takeLast(2) == listOf("SAVING", "HELD"))
        check("Выдачи не было" in OrderJournal(receipts).describe(ticket.id))

        val discard = ChainProcess(continuation = cancelled)
        val denied = runCatching { Delivery.save(pending, directory, discard, original) }
        check(denied.exceptionOrNull() is OriginalMismatch && discard.cancel())
    } finally {
        Files.move(original.folder, other.folder)
        Files.move(hold, original.folder)
    }
    original.unchanged()
    other.unchanged()
    check(events(cancelled).takeLast(2) == listOf("HELD", "CANCEL"))
    check(runCatching { cancelled.requireDelivery(pending, original) }.isFailure)
    val ready = directory.resolve("После восстановления")
    Files.createDirectory(ready)
    check(ticket.requireDelivery(copy, original) === comparison)
    val result = Delivery.save(copy, ready, ChainProcess(continuation = ticket), original)
    check(runCatching { ticket.experimentReport() }.isFailure)
    val saved = Original.read(result)
    checkHistory(original.folder, result, history)
    check(saved.state.parent == original.revision && saved.state.formula.value(listOf(6, 2, 8, 1)) == 22)
    check(events(ticket) == listOf("BEGIN", "RUN", "REPRODUCED", "RUN", "VERIFIED",
        "SAVING", "HELD", "SAVING", "PUBLISHED"))
    val message = OrderJournal(receipts).describe(ticket.id)
    check(result.toString() in message && first.toString() !in message && Files.notExists(first))
    check(runCatching { ticket.requireDelivery(copy, original) }.isFailure)

    // Теряем подтверждение уже после записи. Даже при целой исходной версии
    // новый исполнитель с той же квитанцией не получает права на повтор.
    val (unknown, last) = repair()
    val publisher = ChainProcess(continuation = unknown)
    val marker = directory.resolve("Перенос начался")
    unknown.requireDelivery(last, original)
    val failed = runCatching {
        publisher.publish(marker) {
            Files.createDirectory(marker)
            throw IOException("Нет подтверждения")
        }
    }
    check(failed.exceptionOrNull() is IOException && publisher.saving && Files.isDirectory(marker))
    check(runCatching { Delivery.save(last, directory, ChainProcess(continuation = unknown), original) }.isFailure)
    check(events(unknown).last() == "SAVING")
    check("Исход неизвестен" in OrderJournal(receipts).describe(unknown.id))
    original.unchanged()
    other.unchanged()
    println("F33 · другая целая версия остановила выдачу, восстановление без третьей пробы, отмена и обрыв проверены")
}
