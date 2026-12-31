package com.uroboros.will.tasks

import com.uroboros.calculator.Joined

/** Контроль R55 по классам окна. Один обход на все возможные продолжения
 * открытого диалога. Без создания заказа и без доступа к контрольным ответам. */
private class Replay55(val n: Int, val label: String) {
    private val all = Formula.all(n, expanded = true)
    private val pair = Joined.questions(n)
    private val calls = IntArray(2)
    private val first = IntArray(2)
    private val second = IntArray(2)
    private val found = IntArray(2)
    private val wrong = IntArray(2)
    private val wide = IntArray(2)
    private val open = IntArray(2)
    private val weak = IntArray(2)

    // Обычное окно расширяет поиск только при отсутствии простых
    // кандидатов на первой строке. Ранее включённый режим сохраняется.
    private fun follow(live: List<Formula>, used: List<List<Int>>, expanded: Boolean) {
        val simple = live.filterNot { it.repeated }
        val expand = expanded || (used.size == 1 && simple.isEmpty())
        val search = if (expand) live else simple
        if (search.size > 1 && used.size < 3) {
            val x = Formula.question(search, n, expand)
            check(x !in used)
            for (g in live.groupBy { it.value(x) }.values) follow(g, used + listOf(x), expand)
            return
        }
        val winner = search.singleOrNull()
        val rivals = live.filter { it.repeated }
        // Тот же критерий, что у предложения контрольного входа в 9b39833.
        val challenge = if (winner != null && !winner.repeated && rivals.isNotEmpty())
            pair.maxBy { x -> rivals.count { it.value(x) != winner.value(x) } } else null
        for (f in live) {
            val i = if (f.repeated) 1 else 0
            calls[i] += used.size - 1
            when (winner) {
                null -> open[i]++
                f -> found[i]++
                else -> {
                    wrong[i]++
                    check(challenge != null && challenge !in used)
                    check(pair.any { f.plan.run(it) != winner.plan.run(it) })
                    if (f.plan.run(challenge) != winner.plan.run(challenge)) first[i]++ else second[i]++
                    val ones = List(n) { 1 }
                    if (ones !in used && f.plan.run(ones) == winner.plan.run(ones)) weak[i]++
                }
            }
        }
    }

    fun run(starts: List<List<Int>>) {
        for (start in starts) {
            for (live in all.groupBy { it.value(start) }.values) {
                follow(live, listOf(start), false)
                // По явному запросу разрешаем повтор уже на первом шаге.
                val x = if (live.size > 1) Formula.question(live, n, true) else null
                for (rest in if (x == null) listOf(live) else live.groupBy { it.value(x) }.values) {
                    if (rest.size > 1) {
                        val next = Formula.question(rest, n, true)
                        check(next != x && next != start)
                        check(rest.map { it.value(next) }.distinct().size == rest.size)
                    }
                    for (f in rest) wide[if (f.repeated) 1 else 0]++
                }
            }
        }
        for (i in 0..1) println(listOf(n, label, i, found[i], wrong[i], open[i], weak[i], calls[i],
            first[i], second[i], wide[i]).joinToString(" "))
    }
}

fun main() {
    generateSequence(::readLine).forEach { line ->
        val fields = line.split(' ')
        Replay55(fields[0].toInt(), fields[1]).run(fields.drop(2).map { it.split(',').map(String::toInt) })
    }
}
