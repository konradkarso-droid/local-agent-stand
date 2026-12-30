package com.uroboros.will.forge

/**
 * Прямой вызов планировщика. Полный перебор малых целых служит проверкой
 * арифметики и блокировки приёмки. Это отдельный счёт от бесед на JVM.
 */
private class Tally(private val name: String, private val goal: String) {
    private var pairs = 0
    private var lost = 0
    private var admitted = 0

    fun pair(prefix: String, expected: Int) {
        pairs++
        for (extra in 0..1) {
            val sample = prefix + (expected + extra)
            val plan = ApplicationPlan.design(goal, sample)
            val accepted = plan.example == sample
            check(accepted == (plan.modules.acceptance.example == sample))
            check(plan.graph.items.none { it.closed || it.evidence != null })
            if (extra == 0 && !accepted) lost++
            if (extra == 1 && accepted) admitted++
            if (!accepted) check(ChecklistGraph.readyMachine(plan.graph).isEmpty())
        }
    }

    fun report() = println("$name · пар $pairs · верных потеряно $lost · неверных принято $admitted")
}

fun main() {
    val stock = Tally("Склад", "Создай приложение для учёта материалов, приход и списание, запрет ухода в минус")
    val price = Tally("Покупка", "Создай приложение для расчёта стоимости по цене и количеству")
    val trip = Tally("Путь", "Создай приложение для расчёта расстояния по скорости и времени")
    for (before in 0..9) for (received in 0..9) for (requested in 0..20) {
        val available = before + received
        val after = if (requested <= available) available - requested else available
        stock.pair("Было $before, пришло $received, попытка списать $requested, осталось ", after)
    }
    for (rate in 0..29) for (n in 0..29) {
        // Проверяющий ядра делит, здесь эталон получаем повторным сложением.
        var total = 0
        repeat(n) { total += rate }
        price.pair("Цена $rate, количество $n, итог ", total)
        trip.pair("Скорость $rate, время $n, расстояние ", total)
    }
    for (counter in listOf(stock, price, trip)) counter.report()
}
