package com.uroboros.will.tasks

import com.uroboros.calculator.calculate

/** Только испытание. Источник подсказывает форму расчёта, но не даёт
 * ответа за новый заказ. Контроль не участвует в выборе вопроса. */
private data class Hint(val revision: String, val rule: String)
private enum class Mode { OFF, EARLY, GUARD }

private class Trial(
    private val revision: String, private val n: Int, private val limit: Int,
    hint: Hint?, private val mode: Mode
) {
    private var boards = CalculatorBoards.start(n, listOf(Example(List(n) { 0 }, 0)))
    private var hint = hint?.takeIf { it.revision == revision && mode != Mode.OFF &&
        boards.rules.any { rule -> rule.id == it.rule } }
    private var pending: List<Int>? = null
    private var stopped = false
    var spent = 0
        private set
    var warned = false
        private set
    var refuted = false
        private set
    val result get() = if (stopped) null else boards.rules.singleOrNull()

    fun stop() { stopped = true; pending = null }

    fun next(): List<Int>? {
        if (stopped || spent >= limit || boards.rules.size < 2) return null
        pending?.let { return it }
        val rules = boards.rules
        val tied = Formula.tiedQuestions(rules, n)
        val usual = tied.first()
        val prior = hint?.takeIf { spent == 0 }
        val target = rules.singleOrNull { it.id == prior?.rule }
        fun isolated(x: List<Int>): Set<String> = rules.groupBy { it.value(x) }.values
            .mapNotNull { it.singleOrNull()?.id }.toSet()
        val suggested = target?.let { rule -> tied.firstOrNull { rule.id in isolated(it) } } ?: usual
        // На последнем ходу видно, какие формулы перестанут различаться.
        // Это предупреждение о риске, ещё не доказательство потери.
        warned = mode == Mode.GUARD && spent + 1 == limit && suggested != usual &&
            (isolated(usual) - isolated(suggested)).isNotEmpty()
        return (if (warned) usual else suggested).also { pending = it }
    }

    fun answer(value: Int) {
        check(!stopped)
        val x = checkNotNull(pending)
        pending = null
        spent++
        boards = boards.answer(Example(x, value))
        val prior = hint
        if (prior != null &&
            boards.rules.none { it.id == prior.rule }) {
            hint = null
            refuted = true
        }
    }
}

private fun verify(n: Int, previous: String) {
    val rules = Formula.all(n)
    val version = "copy-$n"
    val hint = Hint(version, previous)
    val usual = Formula.question(rules, n)
    val held = listOf(-7, 11, 13, -17).take(n)
    // Отложенный ответ задан независимой формулой по входам.
    val controls = rules.associate { it.id to it.value(held) }
    fun trial(limit: Int, mode: Mode = Mode.EARLY, memory: Hint? = hint) =
        Trial(version, n, limit, memory, mode)

    check(trial(0).next() == null)
    check(trial(1, memory = null).next() == usual)
    check(trial(1, memory = hint.copy(revision = "changed")).next() == usual)
    check(trial(1, memory = hint.copy(rule = "?")).next() == usual)
    val cancelled = trial(2)
    val early = checkNotNull(cancelled.next())
    check(early != usual && early == cancelled.next() && cancelled.spent == 0)
    cancelled.stop()
    check(cancelled.next() == null && cancelled.result == null && !cancelled.refuted)
    check(runCatching { cancelled.answer(0) }.isFailure)

    for (limit in 1..2) {
        var gains = 0
        var losses = 0
        var alerts = 0
        var prevented = 0
        var sacrificed = 0
        var continued = 0
        val totals = IntArray(3)
        val probes = IntArray(3)
        for (truth in rules) {
            fun run(mode: Mode): Boolean {
                val t = trial(limit, mode)
                while (true) {
                    val x = t.next() ?: break
                    if (t.warned) alerts++
                    t.answer(calculate(truth.id, x))
                    if (t.spent == 1 && mode == Mode.EARLY) {
                        check(t.refuted == (truth.id != previous))
                        if (limit == 2 && t.result == null) {
                            val remaining = rules.filter { it.value(x) == calculate(truth.id, x) }
                            check(t.next() == Formula.question(remaining, n))
                            continued++
                        }
                    }
                }
                check(t.spent in 1..limit)
                probes[mode.ordinal] += t.spent
                val result = t.result ?: return false
                val expected = controls.getValue(truth.id)
                check(result.id == truth.id && result.agrees(Example(held, expected)))
                check(calculate(result.id, held) == expected)
                totals[mode.ordinal]++
                return true
            }
            val base = run(Mode.OFF)
            val suggested = run(Mode.EARLY)
            val guarded = run(Mode.GUARD)
            if (suggested && !base) gains++
            if (base && !suggested) losses++
            if (base && !suggested && guarded) prevented++
            if (!base && suggested && !guarded) sacrificed++
        }
        if (limit == 1) {
            check(gains == (if (n == 3) 6 else 16) && losses == gains)
            check(prevented == losses && sacrificed == gains && alerts == rules.size)
        } else {
            check(continued > 0 && alerts == 0 && totals.all { it == rules.size })
        }
        check(probes.distinct().size == 1 && totals.distinct().size == 1)
        println("Входов $n, лимит $limit, задач ${rules.size}, решено ${totals.toList()}, " +
            "проб ${probes.toList()}, выигрыш $gains, потери $losses, предупреждений $alerts, " +
            "сохранено $prevented, упущено $sacrificed, продолжено $continued")
    }
}

fun main() {
    verify(3, "ab+c-")
    verify(4, "ab*c*d+")
}
