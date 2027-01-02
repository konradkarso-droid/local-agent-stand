package com.uroboros.will.forge

import com.uroboros.will.forge.Cold161.Program
import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Panel156 as P

// Независимых ответов здесь нет. Это разные представления одной пары.
internal object Signals164 {
    enum class View { OUTPUT, TRACE, MOTION, SHAPE, LENGTH, NOVEL }
    data class Variant(val program: Program, val keys: Map<View, String>, val path: CodePrototype.Pattern)
    data class Pairing(val source: C.Source, val origin: String, val options: List<Variant>) {
        fun reverse() = copy(options = options.reversed())
        fun separates(view: View) = options.first().keys[view] != options.last().keys[view]
    }

    private val probes = listOf(-7, 0, 9)
    private fun canonical(code: String) = checkNotNull(IntExamples.pattern(code, 0)).replace('\u0000', ' ')
    private fun variant(before: String, program: Program): Variant {
        val steps = checkNotNull(program.steps)
        val run = checkNotNull(IntExamples.operation(program.code))
        val outputs = mutableListOf<Int>()
        val trace = mutableListOf<Float>()
        val motion = mutableListOf<Int>()
        for (x in probes) {
            var value = x
            // Недостающие шаги удерживают предыдущее значение. Отдельно
            // отмечаем факт исполнения, включая операцию с нулевым эффектом.
            repeat(3) { i ->
                val step = steps.getOrNull(i)
                val next = step?.apply(value) ?: value
                trace.add(next.toFloat())
                motion.add(if (step == null) 2 else next.compareTo(value))
                value = next
            }
            val result = checkNotNull(run(x))
            check(result == minOf(value, program.bound))
            outputs.add(result)
        }
        val q8 = checkNotNull(CodePrototype.quantize(trace.toFloatArray()))
        val old = checkNotNull(C.form(before)).values
        val now = checkNotNull(C.form(program.code)).values
        val shape = CodePrototype.pairShape("R164", listOf(canonical(before)), listOf(canonical(program.code)))
        val keys = mapOf(
            View.OUTPUT to outputs.joinToString(),
            View.TRACE to q8.joinToString(),
            View.MOTION to motion.joinToString(),
            View.SHAPE to shape,
            View.LENGTH to steps.size.compareTo(2).toString(),
            View.NOVEL to now.count { it !in old }.toString()
        )
        return Variant(program, keys, CodePrototype.Pattern("R164/trace/3x3", "score(Int):Int",
            shape, canonical(program.code), q8))
    }

    fun describe(trial: Cold161.Trial): Pairing? {
        val options = trial.options
        if (options.size != 2 || options.map { it.affine() ?: return null }.distinct().size != 1) return null
        val d = trial.draft
        val id = canonical(d.code) + "|" + options.map { canonical(it.code) }.sorted().joinToString("|")
        return Pairing(d.source, id, options.map { variant(d.code, it) })
    }

    // Ключ испытателя хранится вне Pairing. Выбор из кода цели поиску недоступен.
    data class Example(val pair: Pairing, val family: P.Kind, val target: String)
    fun collect(tasks: List<P.Task>): List<Example> = tasks.mapNotNull { t ->
        val pair = describe(Cold161.trial(t.draft, t::answer)) ?: return@mapNotNull null
        val target = pair.options.single { t.exact(it.program.code) }
        Example(pair, t.kind, target.program.code)
    }

    class Corpus {
        val school = collect(P.school())
        val first = collect(P.panel())
        val fresh = collect(fresh158())
        val test = first + fresh
        init {
            check(school.size == 13)
            val all = school + test
            check(all.distinctBy { it.pair.origin }.size == all.size)
            check(all.none { it.pair.separates(View.OUTPUT) })
        }
    }
}

fun main() {
    val c = Signals164.Corpus()
    for (group in listOf(c.school, c.first, c.fresh)) {
        println("pairs=" + group.size + " " + group.groupingBy { it.family }.eachCount())
        for (view in Signals164.View.values()) {
            val n = group.count { it.pair.separates(view) }
            check(group.count { it.pair.reverse().separates(view) } == n)
            println("  $view $n")
        }
    }
}
