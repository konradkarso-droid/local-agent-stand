package com.uroboros.will.tasks

import java.nio.file.Files
import java.nio.file.Path

/** Отдельный модуль сборки. Ответы CALC1 заданы, подбор вопроса и сверка файла настоящие. */
internal fun checkExperiments(root: Path) {
    var count = 0
    for (n in 3..4) {
        val rules = Formula.all(n)
        val labels = listOf("а", "б", "в", "г").take(n)
        val rows = listOf(listOf(-3, 5, 11, 2), listOf(6, 2, -5, 9), listOf(31, 12, 23, 17)).map { it.take(n) }
        for (rule in rules) {
            val open = rows.map { Example(it, rule.plan.run(it)) }
            val first = FormulaExperiment.run(rule, labels, open, null) { it in rows }
            check(first.rival.id != rule.id && first.trial.inputs !in rows)
            check(first.trial.expected == rule.value(first.trial.inputs) && first.rivalAnswer != first.trial.expected)
            check(first.rival.value(first.trial.inputs) == first.rivalAnswer)
            check(open.count(first.rival::agrees) == rules.filter { it !== rule }.maxOf { open.count(it::agrees) })

            // Занимаем лучший вход контролем. Меняется только вопрос, не соперник.
            val order = CalculatorOrder(labels, rule, open, listOf(first.trial))
            val next = order.experiment(null)
            check(first.rival === next.rival && next.trial.inputs != first.trial.inputs && next.trial.inputs !in rows)
            check(next.trial.expected != next.rivalAnswer && next.trial.inputs.all { it in -100..100 })
            count++
        }
    }
    check(count == 292)
    // Все обычные вопросы уже заняты. Даже тогда нельзя брать контроль повторно.
    val (a, b) = Formula.all(3)
    val occupied = Formula.tiedQuestions(listOf(a, b), 3)
    check(occupied.size <= 16)
    val first = occupied.first()
    val fallback = FormulaExperiment.run(a, listOf("а", "б", "в"), listOf(Example(first, a.value(first))), b) {
        it in occupied
    }
    check(fallback.trial.inputs !in occupied && fallback.trial.expected != fallback.rivalAnswer)

    val book = OrderJournal(root.resolve("experiment-orders"))
    val order = sampleCalculator(twoRows = true)
    val ticket = book.begin(order.kind, order.id)
    val steps = OrderSteps(order, ticket)
    check(steps.start(order) == """["CALC1","ab*c+d-",[[12,3,5,2],[6,2,8,1],[17,5,3,4]]]""")
    val value = steps.verify(order, "CALC1 39 19 84")
    check(runCatching { ticket.experimentReport() }.isFailure)
    steps.complete(value)
    val study = ticket.requireDelivery(value)
    check(study.trial.inputs.joinToString(" ") in ticket.experimentReport() && "сам" in study.report.lowercase())
    val anchor = value.examples.single { study.rival.agrees(it) }
    check(anchor.inputs.zip(study.trial.inputs).sumOf { (x, y) -> kotlin.math.abs(x - y) } == 1)
    check("Допущено проб — 1" in book.describe(order.id))
    val descriptor = root.toRealPath().resolve("experiment-calculation.txt")
    val data = Delivery.files(value, order.id)
    check(study.trial.line() !in data.getValue("examples.txt") && study.report !in data.getValue("receipt.json"))
    Files.writeString(descriptor, data.getValue("calculation.txt"))
    study.checkPrepared(descriptor, value)
    // Верное описание не оправдывает чужое свидетельство с другим ответом.
    val other = FormulaExperiment.run(study.rival, value.labels,
        listOf(Example(study.trial.inputs, study.rivalAnswer)), value.formula) { false }
    check(runCatching { other.checkPrepared(descriptor, value) }.exceptionOrNull() is ExperimentMismatch)
    Files.writeString(descriptor, (listOf(study.rival.plan.descriptor) + value.labels).joinToString("\n") + "\n")
    check(runCatching { study.checkPrepared(descriptor, value) }.exceptionOrNull() is ExperimentMismatch)
    ticket.cancelIfPending()
    check(runCatching { ticket.experimentReport() }.isFailure)

    val wrong = sampleCalculator(target = 85)
    val denied = book.begin(wrong.kind, wrong.id)
    val blocked = OrderSteps(wrong, denied)
    blocked.start(wrong)
    check(runCatching { blocked.verify(wrong, "CALC1 39 19 25 84") }.exceptionOrNull() is ControlMismatch)
    check(runCatching { blocked.complete(value) }.isFailure && runCatching { denied.experimentReport() }.isFailure)
    println("Самостоятельный опыт · проверено формул — $count, новый вход при занятом контроле, подмена и отказ проверены")
}
