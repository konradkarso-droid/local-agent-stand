package com.uroboros.will.forge

import com.uroboros.will.forge.Cold161.Program
import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.IntChain.Op
import com.uroboros.will.forge.IntChain.Step
import com.uroboros.will.forge.Signals164.Pairing
import com.uroboros.will.forge.Signals164.View

// Отдельный испытатель. Он даёт два готовых варианта, а не просит поиск написать их.
internal object Panel171 {
    enum class Style { EQUAL, DOUBLE, OFFSET }
    const val tag = "lab"

    data class Task(val trial: Cold161.Trial, val pair: Pairing, val first: String,
                    val expectedShift: Int, val expectedCap: Int) {
        fun result(x: Int) = minOf(x + expectedShift, expectedCap)
        fun answer(invert: Boolean): String =
            if (!invert) first else trial.options.single { it.code != first }.code
    }

    fun program(name: String, a: Int, b: Int, cap: Int, op: Op = Op.ADD): Program {
        val steps = listOf(Step(op, a), Step(op, b))
        val expr = steps.fold(name) { body, step -> step.render(body) }
        return Program("fun score($name: Int): Int = $expr.coerceAtMost($cap)", steps, cap)
    }

    fun make(name: String, a: Int, b: Int, shift: Int, cap: Int, op: Op, reverse: Boolean): Task {
        val before = program(name, 1, 2, cap, op)
        val one = program(name, a, b, cap, op)
        val two = program(name, a + shift, b - shift, cap, op)
        require(one != two && op in setOf(Op.ADD, Op.SUBTRACT))
        val candidates = if (reverse) listOf(two, one) else listOf(one, two)
        val total = if (op == Op.ADD) a + b else -a - b
        val open = listOf(-7, 0, 9).map { x ->
            IntExamples.Case(x, minOf(x + total, cap))
        }
        check(candidates.all { C.fits(it.code, open) } && !C.fits(before.code, open))
        val trial = Cold161.Trial(2, 0, C.Draft(Panel156.source, before.code, open), candidates)
        val pair = checkNotNull(Signals164.describe(trial))
        check(C.form(one.code)!!.key == C.form(two.code)!!.key)
        check(listOf(View.OUTPUT, View.MOTION, View.LENGTH, View.NOVEL).none(pair::separates))
        return Task(trial, pair, one.code, total, cap)
    }

    fun panel(style: Style): List<Task> {
        val random = kotlin.random.Random(1710 + style.ordinal)
        return List(120) { i ->
            val a = 25 + i + 7 * (i / 24)
            val b = when (style) {
                Style.EQUAL -> a
                Style.DOUBLE -> 2 * a
                Style.OFFSET -> 2 * a + 7
            }
            val name = when { i < 12 -> "x"; i < 24 -> "y"; i < 72 -> "fresh"; else -> "last" }
            val shift = random.nextInt(1, 8) * (if (random.nextBoolean()) 1 else -1)
            make(name, a, b, shift, 810 + (37 * i + style.ordinal) % 161,
                if (i < 72) Op.ADD else Op.SUBTRACT, random.nextBoolean())
        }.also { rows -> check(rows.distinctBy { it.pair.origin }.size == rows.size) }
    }
}

fun main() {
    val origins = mutableSetOf<String>()
    for (style in Panel171.Style.values()) {
        val tasks = Panel171.panel(style)
        check(tasks.all { origins.add(it.pair.origin) })
        for (start in listOf(24, 72)) {
            val test = tasks.drop(start).take(48)
            val scores = List(3) { Panel165.Score() }
            for (inverse in listOf(false, true)) {
                val book = Links165(Panel156.source, Panel171.tag)
                for (t in tasks.take(24))
                    check(book.observe(t.pair, Panel171.tag, t.answer(inverse), true))
                for (t in test) {
                    val wanted = t.answer(inverse)
                    scores[0].add(book.nearest(t.pair, Panel171.tag), wanted)
                    scores[1].add(book.suggest(t.pair, Panel171.tag, Panel165.all), wanted)
                    scores[2].add(t.pair.options.first().program.code, wanted)
                }
            }
            val shape = test.count { !it.pair.separates(View.SHAPE) }
            val same = test.count { !it.pair.separates(View.TRACE) }
            println("$style start=$start sameShape=$shape sameTrace=$same/48 near,links,position=$scores")
        }
    }
}
