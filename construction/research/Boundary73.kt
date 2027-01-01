package com.uroboros.will.forge

import kotlin.random.Random

/** Прямой перебор на Long. Приводим к Int перед ограничением результата. */
private data class Rule73(val m: Int, val b: Int, val bounded: Boolean) {
    fun at(x: Int): Int {
        val n = (m.toLong() * x + b).toInt()
        return if (!bounded) n else minOf(100, maxOf(0, n))
    }
}

private val catalogue73 = buildList {
    for (m in -3..5) if (m != 0) for (b in -5..5) {
        add(Rule73(m, b, false))
        add(Rule73(m, b, true))
    }
}

private fun series73(label: String, data: Sequence<List<IntExamples.Case>>) {
    var solved = 0
    var exact = 0
    var asked = 0
    var empty = 0
    var cut = 0
    var spent = 0
    var checks = 0
    var cases = 0
    for (rows in data) {
        val live = catalogue73.filter { r -> rows.all { r.at(it.input) == it.expected } }
        if (live.size == 1) exact++
        val result = IntSearch.find(rows)
        val trial = result.meeting.trial
        check(result.spent <= 43 && trial.candidates <= live.size)
        val chain = result.chain
        val question = result.meeting.question
        if (result.decision != ForgeCore.Decision.BUDGET) check(live.size == trial.candidates)
        when (result.decision) {
            ForgeCore.Decision.UNIQUE -> {
                check(chain != null && question == null)
                val target = live.single()
                val held = listOf(Int.MIN_VALUE, -71, -9, 0, 7, 42, 127, 1073741824, Int.MAX_VALUE)
                    .filter { x -> rows.none { it.input == x } }.map { IntExamples.Case(it, target.at(it)) }
                check(IntExamples.check(chain.code, held)?.matched == held.size)
                checks += held.size
                solved++
            }
            ForgeCore.Decision.AMBIGUOUS -> {
                check(live.size >= 2 && chain == null)
                if (question != null) {
                    check(rows.none { it.input == question } && live.map { it.at(question) }.distinct().size > 1)
                    asked++
                }
            }
            ForgeCore.Decision.EXHAUSTED -> { check(live.isEmpty() && chain == null); empty++ }
            ForgeCore.Decision.BUDGET -> { check(chain == null && question == null); cut++ }
        }
        spent += result.spent
        cases++
    }
    println("$label cases=$cases unique=$exact solved=$solved asked=$asked empty=$empty cut=$cut spent=$spent checks=$checks")
}

fun main() {
    val limits = listOf(Int.MIN_VALUE, Int.MIN_VALUE + 1, Int.MIN_VALUE + 5, -1073741824,
        -101, -34, -20, -1, 0, 1, 19, 20, 33, 50, 95, 100, 101, 1073741823, Int.MAX_VALUE - 4, Int.MAX_VALUE)
    series73("pairs", sequence {
        for (x in limits) for (y in limits) if (x != y) {
            for (p in listOf(0, 100)) for (q in listOf(0, 100)) {
                yield(listOf(IntExamples.Case(x, p), IntExamples.Case(y, q)))
            }
        }
    })
    series73("fresh", sequence {
        val random = Random(7301)
        repeat(4096) { n ->
            val inputs = linkedSetOf<Int>()
            while (inputs.size < 3 + n % 10) {
                val m = random.nextInt(1, 6)
                inputs += when (random.nextInt(3)) {
                    0 -> (Int.MAX_VALUE / m) + random.nextInt(-6, 7)
                    1 -> (Int.MIN_VALUE / m) + random.nextInt(-6, 7)
                    else -> random.nextInt(-120, 121)
                }
            }
            yield(inputs.map { IntExamples.Case(it, if (random.nextBoolean()) 100 else 0) })
        }
    })
    series73("ordinary", catalogue73.asSequence().map { r ->
        listOf(-100, 0, 1, 3, 10, -10, 100, Int.MAX_VALUE, Int.MIN_VALUE).map { IntExamples.Case(it, r.at(it)) }
    })
}
