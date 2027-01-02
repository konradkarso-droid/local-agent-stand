package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Forms155 as F
import com.uroboros.will.forge.IntChain.Op
import com.uroboros.will.forge.IntChain.Step

// Метки и желаемая программа есть только у испытателя.
internal object Panel156 {
    val source = C.Source("Исправь функцию score по примерам.", "6e9a72e67a403fccd065007031732657e2771fab")
    enum class Kind { NUMBER, SIGN, ORDER, DELETE, INSERT, GROUP, MIX }
    val audit = listOf(-9999, -91, -1, 0, 1, 93, 9999, Int.MIN_VALUE, Int.MAX_VALUE)
    class Task(val kind: Kind, val a: Int, val b: Int, val c: Int, private val name: String) {
        private fun chain(vararg steps: Step) = steps.fold(name) { expr, step -> step.render(expr) }
        private val plus = Step(Op.ADD, a)
        private val times = Step(Op.MULTIPLY, b)
        private val minus = Step(Op.SUBTRACT, b)
        private fun code(body: String, cap: Int) = "fun score($name: Int): Int = $body.coerceAtMost($cap)"
        val before = code(chain(plus, times), c)
        val correct = when (kind) {
            Kind.NUMBER -> code(chain(plus, times), a + c + 7)
            Kind.SIGN -> code(chain(Step(Op.SUBTRACT, a), times), c)
            Kind.ORDER -> code(chain(times, plus), c)
            Kind.DELETE -> code(chain(plus), c)
            Kind.INSERT -> code(chain(plus, times, minus), c)
            Kind.GROUP -> code("($name + ($a * $b))", c)
            Kind.MIX -> code(chain(plus, minus), a + c + 7)
        }
        fun answer(x: Int): Int {
            val value = when (kind) {
                Kind.NUMBER -> (x + a) * b
                Kind.SIGN -> (x - a) * b
                Kind.ORDER -> x * b + a
                Kind.DELETE -> x + a
                Kind.INSERT -> (x + a) * b - b
                Kind.GROUP -> x + a * b
                Kind.MIX -> x + a - b
            }
            return minOf(value, if (kind == Kind.NUMBER || kind == Kind.MIX) a + c + 7 else c)
        }
        fun cases(xs: List<Int>) = xs.map { IntExamples.Case(it, answer(it)) }
        private val points = when (kind) {
            Kind.NUMBER -> listOf(-a, 997)
            Kind.SIGN, Kind.ORDER, Kind.DELETE -> listOf(997, 0)
            Kind.INSERT, Kind.GROUP -> listOf(997, -a)
            Kind.MIX -> listOf(c - a + b, -a)
        }
        val draft = C.Draft(source, before, cases(points))
        fun exact(code: String): Boolean =
            IntExamples.pattern(code, 0) == IntExamples.pattern(correct, 0) && C.fits(code, cases(audit))
    }

    fun school() = Kind.values().flatMap { kind ->
        (0 until 6).map { i ->
            val a = 6 + i
            val b = 3 + (3 * i + kind.ordinal) % 7
            Task(kind, a, b, 2 * a + listOf(1, 4, 2, 5, 3, 1)[i], "x")
        }
    }.shuffled(kotlin.random.Random(155))

    fun history(): List<C.Lesson> = school().map { t ->
        check(t.exact(t.correct) && !C.fits(t.before, t.cases(audit)))
        C.Lesson(t.draft, t.correct, true)
    }

    fun panel() = Kind.values().flatMap { kind ->
        (0 until 48).map { i ->
            val a = 12 + i % 8
            Task(kind, a, 3 + i / 8, 2 * a + 1 + (7 * i) % 9, "arg2")
        }
    }

    val fixed = listOf(0, -1, 1, -8, 8, -16, 16, -32, 32, -64, 64, -128, 128, -256, 256)
    fun pool(d: C.Draft, local: Boolean): List<Int> {
        if (!local) return fixed
        val numbers = checkNotNull(C.form(d.code)).values
        return (numbers.flatMap { n -> listOf(-n, -n - 1, -n + 1, n, n + 1, n - 1) } + fixed).distinct()
    }

    class Stats {
        var right = 0
        var omitted = 0
        var noQuery = 0
        var noControl = 0
        var rejected = 0
        var wrong = 0
        var asked = 0
        var tested = 0
        var forecasts = 0
        var counter = 0
        var caught = 0
        fun run(bank: F.Bank, t: Task, mode: F.Mode, local: Boolean) {
            val d = t.draft
            val pool = pool(d, local)
            val pick = checkNotNull(F.choose(bank, d, mode, pool))
            tested += pick.tested
            forecasts += pick.predictions
            if (pick.variants.isEmpty()) { omitted++; return }
            if (pick.variants.size > 1 && pick.query == null) { noQuery++; return }
            val control = Witness151.select(d, pick, pool) { forecasts++ }
            if (control == null) { noControl++; return }
            check(control != pick.query && d.open.none { it.input == control })
            val checkCase = t.cases(listOf(control))
            val reply = pick.query?.let { q ->
                asked++
                for (other in pick.variants.filterNot(t::exact)) {
                    val y = checkNotNull(IntExamples.operation(other)?.invoke(q))
                    val candidate = checkNotNull(pick.decide(y))
                    counter++
                    if (!C.fits(candidate, checkCase)) caught++
                }
                t.answer(q)
            }
            val code = pick.decide(reply)
            if (code == null || !C.fits(code, checkCase)) rejected++
            else if (t.exact(code)) right++ else wrong++
        }
        override fun toString() = "right=$right absent=$omitted noQuery=$noQuery noControl=$noControl " +
            "rejected=$rejected wrong=$wrong questions=$asked tested=$tested predictions=$forecasts caught=$caught/$counter"
    }

    fun measure(bank: F.Bank, tasks: List<Task>) {
        for (t in tasks) check(F.choose(bank, t.draft.copy(code = t.correct), F.Mode.BOTH, fixed) == null)
        for (mode in F.Mode.values()) for (local in listOf(false, true)) {
            val total = Stats()
            val byKind = Kind.values().associateWith { Stats() }
            for (t in tasks) {
                total.run(bank, t, mode, local)
                byKind.getValue(t.kind).run(bank, t, mode, local)
            }
            println("$mode local=$local $total")
            if (mode == F.Mode.BOTH && local) byKind.forEach { (k, stats) -> println("  $k $stats") }
            check(total.caught == total.counter && total.wrong == 0)
        }
    }
}

fun main() {
    val history = Panel156.history()
    val bank = checkNotNull(F.learn(history))
    println("templates=" + bank.templates.size + " tested=" + bank.examined +
        " fields=" + bank.templates.map { it.fields.map { rules -> rules.first().text } })
    Panel156.measure(bank, Panel156.panel())
}
