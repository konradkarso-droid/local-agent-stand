package com.uroboros.will.tasks

/** Сверка R56–59 по настоящим классам окна. Разбираем все продолжения
 * диалога разом, включая явное подтверждение отвергнутой строки. */
internal class Replay56(
    val n: Int,
    private val lastQuestion: ((List<Int>, List<Formula>) -> List<Int>)? = null
) {
    private val all = Formula.all(n, expanded = true)
    private var right = 0
    private var wrong = 0
    private var pending = 0
    private var questions = 0
    private var missed = 0
    private var within = 0
    private var extra = 0

    private fun confirmed(previous: List<Formula>, group: List<Formula>, used: List<List<Int>>) {
        if (group.size == 1) {
            if (used.size <= 3) within++
            return
        }
        val x = Formula.afterConfirmation(previous, group, n)
        check(x !in used)
        extra += group.size
        for (part in group.groupBy { it.plan.run(x) }.values) {
            if (part.size == 1) {
                if (used.size < 3) within++
            } else {
                val last = Formula.question(part, n, expanded = true)
                check(last != x && last !in used)
                check(part.map { it.plan.run(last) }.distinct().size == part.size)
                extra += part.size
            }
        }
    }

    private fun follow(live: List<Formula>, used: List<List<Int>>, expanded: Boolean) {
        val simple = live.filterNot { it.repeated }
        val wide = expanded || (used.size == 1 && simple.isEmpty())
        val rules = if (wide) live else simple
        val rivals = if (wide) emptyList() else live.filter { it.repeated }
        if (rules.size > 1 && used.size < 3) {
            val current = if (wide) Formula.question(rules, n, expanded = true)
                else Formula.clarify(rules, n, rivals)
            val x = if (used.size == 2 && rivals.isNotEmpty() && lastQuestion != null)
                lastQuestion.invoke(current, live) else current
            check(x !in used)
            questions += live.size
            for (part in live.groupBy { it.plan.run(x) }.values) {
                if (!wide && part.all { it.repeated }) confirmed(live, part, used + listOf(x))
                follow(part, used + listOf(x), wide)
            }
            return
        }
        val chosen = rules.singleOrNull()
        if (chosen == null) {
            pending += live.size
        } else {
            right++
            wrong += live.size - 1
            if (rivals.isNotEmpty()) {
                val x = chosen.contrast(rivals)
                check(x !in used)
                missed += rivals.count { it.plan.run(x) == chosen.plan.run(x) }
            }
        }
    }

    fun run(label: String, starts: List<List<Int>>) {
        for (start in starts) {
            for (live in all.groupBy { it.plan.run(start) }.values) follow(live, listOf(start), false)
        }
        check(right + wrong + pending == starts.size * all.size)
        println(listOf(n, label, right, wrong, pending, questions, missed, within, extra).joinToString(" "))
    }
}

fun main() {
    generateSequence(::readLine).forEach { line ->
        val fields = line.split(' ')
        Replay56(fields[0].toInt()).run(fields[1], fields.drop(2).map { it.split(',').map(String::toInt) })
    }
}
