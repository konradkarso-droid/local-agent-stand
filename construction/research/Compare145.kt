package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C

// Только испытатель знает закон. Примеры и контроль считаются отдельно от IntExamples.
internal object Compare145 {
    enum class Family { STEP, SUM, PRODUCT, COMPOSE, TRAP, OUTSIDE }
    val train = listOf(7 to 5, 11 to 6, 9 to 8, 8 to 5, 12 to 9, 10 to 7)
    val hold = listOf(-177, 173, 811, 2047, Int.MIN_VALUE, Int.MAX_VALUE)
    val gaps = listOf(1, 3, 2, 4, 1, 2)

    class Task(val family: Family, val a: Int, val b: Int, val gap: Int, private val name: String) {
        private val old = when (family) {
            Family.STEP, Family.COMPOSE -> a + gap
            Family.SUM, Family.PRODUCT -> b + gap
            Family.TRAP, Family.OUTSIDE -> gap
        }
        private val cap = when (family) {
            Family.STEP -> old + 1
            Family.SUM -> a + b
            Family.PRODUCT -> a * b
            Family.COMPOSE -> a * (b + 1)
            Family.TRAP -> maxOf(a, b)
            Family.OUTSIDE -> a + b + 7
        }
        fun code(n: Int = old) = "fun score($name: Int): Int = " + when (family) {
            Family.STEP -> "$name.coerceIn($a, $n) + $b"
            Family.SUM -> "($name + $a).coerceIn($b, $n)"
            Family.PRODUCT -> "($name * $a + $b).coerceAtMost($n)"
            Family.COMPOSE -> "minOf($n, maxOf($name, $a)) + $b"
            Family.TRAP, Family.OUTSIDE -> "minOf($n, $name) + $a + $b"
        }
        fun answer(x: Int, bound: Int = cap) = when (family) {
            Family.STEP, Family.COMPOSE -> minOf(bound, maxOf(a, x)) + b
            Family.SUM -> minOf(bound, maxOf(b, x + a))
            Family.PRODUCT -> minOf(bound, x * a + b)
            Family.TRAP, Family.OUTSIDE -> (if (x > bound) bound else x) + (a + b)
        }
        fun samples(xs: List<Int>, bound: Int = cap) = xs.map { IntExamples.Case(it, answer(it, bound)) }
        val points = when (family) {
            Family.STEP, Family.COMPOSE -> listOf(a - 5, old + 1)
            Family.SUM -> listOf(-40, old + 1 - a)
            Family.PRODUCT -> listOf(-1, 1)
            Family.TRAP, Family.OUTSIDE -> listOf(-5, old + 1)
        }
        val draft = C.Draft(C.Source("Ограничь результат score по правилам группы " + family.ordinal,
            "6e9a72e67a403fccd065007031732657e2771fab"), code(), samples(points))
        fun correct() = code(cap)
        fun training(count: () -> Unit): C.Lesson {
            val d = draft.copy(open = samples(points + 256))
            val patch = checkNotNull(C.repair(d, count)) { d.toString() }
            val accepted = !C.fits(d.code, samples(hold)) && C.fits(patch, samples(hold))
            check(accepted && patch == correct())
            return C.Lesson(d, patch, accepted)
        }
    }

    fun lessons(family: Family, count: () -> Unit = {}) = train.mapIndexed { i, (a, b) ->
        Task(family, a, b, gaps[i], "x").training(count)
    }

    fun targets(family: Family, shift: Int = 0): List<Task> = (0 until 24).map { i ->
        Task(family, 6 + shift + i % 6, 13 + shift + i / 6, gaps[(5 * i + 1) % 6], "arg2")
    }

    class Stats {
        var right = 0
        var wrong = 0
        var stop = 0
        var escaped = 0
        var asked = 0
        var tested = 0
        var forecasts = 0
        var direct = 0
        var earlyWrong = 0
        fun add(t: Task, c: C.Choice) {
            tested += c.tested
            forecasts += c.predictions
            val early = c.decide()
            if (early == t.correct()) direct++ else if (early != null) earlyWrong++
            val reply = c.query?.let { x ->
                check(x !in hold && x !in t.points)
                asked++
                t.answer(x)
            }
            val final = c.decide(reply)
            if (final == null) { stop++; return }
            check(C.fits(final, t.draft.open))
            val pass = C.fits(final, t.samples(hold))
            if (final == t.correct()) {
                check(pass)
                right++
            } else {
                wrong++
                if (pass) escaped++
            }
        }
        override fun toString() = "early=$direct/$earlyWrong final=$right/$wrong stop=$stop missed=$escaped " +
            "questions=$asked tested=$tested predictions=$forecasts"
    }
}

fun main() {
    val total = C.Mode.values().associateWith { Compare145.Stats() }
    for (family in Compare145.Family.values()) {
        var tried = 0
        val history = Compare145.lessons(family) { tried++ }
        val model = checkNotNull(C.learn(history))
        val tasks = Compare145.targets(family)
        check(tasks.map { it.draft.code }.distinct().size == tasks.size)
        val shapes = history.map { C.form(it.draft.code)!!.values }.toSet()
        check(tasks.none { C.form(it.draft.code)!!.values in shapes })
        println("$family repairs=$tried slot=" + model.slot + " search=" + model.examined +
            " laws=" + model.laws.size + " first=" + model.laws.firstOrNull()?.text)
        for ((mode, sum) in total) {
            val stats = Compare145.Stats()
            for (t in tasks) {
                val c = C.choose(model, t.draft, mode)
                stats.add(t, c)
                sum.add(t, c)
            }
            println("  $mode $stats")
        }
    }
    for ((mode, sum) in total) {
        println("TOTAL $mode $sum")
        check(sum.escaped == 0 && sum.right + sum.wrong + sum.stop == 144)
    }
    check(total.getValue(C.Mode.SHORTEST).run { right == 96 && wrong == 24 })
    check(total.getValue(C.Mode.ALL).run { right == 120 && wrong == 0 && asked == 93 })
}
