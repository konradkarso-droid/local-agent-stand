package com.uroboros.will.forge

import com.uroboros.will.forge.Cold161.Trial
import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Signals164.Pairing

internal object Route173 {
    sealed class Ask
    class Output(val x: Int, private val answers: Map<Int, String>) : Ask() {
        fun resolve(y: Int?) = answers[y]
    }
    class Structure(val pair: Pairing, val question: Question168) : Ask()
    class Count(var predictions: Int = 0)
    val probes = (IntSearch.questions(emptyList()).toList() + listOf(-9999, 9999)).distinct()

    // Отсутствие числового вопроса не доказывает равносильность.
    fun ask(t: Trial, structural: Boolean, reserved: Set<Int> = emptySet(),
            budget: Int = 40, count: Count = Count()): Ask? {
        val options = t.options
        val d = t.draft
        if (options.size != 2 || options[0].code == options[1].code || d.open.isEmpty() ||
            d.source.goal.isBlank() || d.source.revision.isBlank() ||
            d.open.distinctBy { it.input }.size != d.open.size ||
            options.any { !C.fits(it.code, d.open) }) return null
        val proofs = options.map { it.affine() ?: return null }
        if (structural && proofs[0] == proofs[1]) {
            val pair = Signals164.describe(t) ?: return null
            return Structure(pair, Question168(pair))
        }
        val run = options.map { IntExamples.operation(it.code) ?: return null }
        val results = mutableMapOf<Pair<Int, Int>, Int>()
        val x = ForgeQuestions.separate(options.indices.toList(), probes,
            reserved + d.open.map { it.input }, budget) { i, input ->
            count.predictions++
            run[i](input)?.also { results[i to input] = it }
        } ?: return null
        return Output(x, options.indices.associate { results.getValue(it to x) to options[it].code })
    }

    fun shifted(t: Trial): Trial {
        val p = t.options.last()
        val other = p.copy(bound = p.bound + 1,
            code = p.code.substringBeforeLast('(') + "(" + (p.bound + 1) + ")")
        return t.copy(options = listOf(t.options.first(), other))
    }
}

private fun compare(name: String, trials: List<Trial>, same: Boolean) {
    for (structural in listOf(false, true)) {
        val count = Route173.Count()
        var steps = 0
        var numbers = 0
        var resolved = 0
        for (t in trials) {
            val q = Route173.ask(t, structural, count = count)
            if (q == null) {
                check(!structural && same)
                continue
            }
            if (q is Route173.Output) numbers++ else steps++
            for (p in t.options) {
                val answer = when (q) {
                    is Route173.Output -> {
                        check(!same && q.resolve(null) == null && q.resolve(Int.MIN_VALUE) == null)
                        val x = q.x
                        val y = checkNotNull(p.steps).fold(x) { n, step -> step.apply(n) }.coerceAtMost(p.bound)
                        q.resolve(y)
                    }
                    is Route173.Structure -> {
                        check(same && q.question.resolve(q.pair, null) == null)
                        val button = simulate168(q.pair, q.question, p.code)
                        q.question.resolve(q.pair, button)
                    }
                }
                check(answer == p.code)
                resolved++
            }
        }
        println("$name route=$structural predictions=" + count.predictions +
            " numbers=$numbers steps=$steps exact=$resolved/" + trials.size * 2)
    }
}

fun main() {
    val cases = Panel171.Style.values().flatMap { Panel171.panel(it).drop(24) }.map { it.trial }
    val shifted = cases.map(Route173::shifted)
    compare("same", cases, true)
    compare("cap", shifted, false)
    for (t in shifted) {
        check(Route173.ask(t, true, budget = 1) == null)
        check(Route173.ask(t, true, Route173.probes.toSet()) == null)
    }
    for (t in cases) {
        val p = t.options.first()
        for (bad in listOf(p.copy(steps = null), p.copy(code = p.code + " + 0"), p.copy(bound = p.bound + 1)))
            check(Route173.ask(t.copy(options = listOf(bad, t.options.last())), true) == null)
    }
    val previous = (Panel156.panel() + fresh158()).mapNotNull { task ->
        Cold161.trial(task.draft, task::answer).takeIf { Signals164.describe(it) != null }
    }
    check(previous.size == 207)
    compare("R164", previous, true)
    println("reserved, budget, missing or inconsistent proof checked")
}
