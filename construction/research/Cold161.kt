package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.IntChain.Op
import com.uroboros.will.forge.IntChain.Step

/** Исходная форма ограничена двумя арифметическими шагами и верхней границей.
 * Никаких пар до/после и списка известных исправлений на входе. */
internal object Cold161 {
    private val ops = listOf(Op.ADD, Op.SUBTRACT, Op.MULTIPLY)
    private val pattern = Regex("""fun score\((\w+): Int\): Int = \(\(\1 ([+*-]) (\d+)\) ([+*-]) (\d+)\)\.coerceAtMost\((\d+)\)""")
    private fun op(symbol: String) = when (symbol) {
        "+" -> Op.ADD
        "-" -> Op.SUBTRACT
        "*" -> Op.MULTIPLY
        else -> error(symbol)
    }

    data class Program(val code: String, val steps: List<Step>?, val bound: Int) {
        fun affine(): Triple<Int, Int, Int>? {
            val chain = steps ?: return null
            val parameter = code.substringAfter("fun score(").substringBefore(':')
            val body = chain.fold(parameter) { text, step -> step.render(text) }
            if (code != "fun score($parameter: Int): Int = $body.coerceAtMost($bound)") return null
            val parsed = IntChain.segment(chain.joinToString(", затем ") { it.describe() }) ?: return null
            if (parsed.steps != chain) return null
            val (k, n) = parsed.affineAfter() ?: return null
            return Triple(k, n, bound)
        }
    }

    private fun generate(d: C.Draft): List<Program> {
        val fields = pattern.matchEntire(d.code)?.groupValues ?: return emptyList()
        val numbers = C.form(d.code)?.values ?: return emptyList()
        val (a, b, bound) = numbers
        val source = listOf(Step(op(fields[2]), a), Step(op(fields[4]), b))
        val x = fields[1]
        val programs = linkedMapOf<String, Program>()
        fun emit(body: String, steps: List<Step>?, cap: Int) {
            val code = d.code.substringBefore('=') + "= $body.coerceAtMost($cap)"
            if (code != d.code) programs[code] = Program(code, steps, cap)
        }
        fun put(chain: List<Step>, cap: Int = bound) {
            emit(chain.fold(x) { text, step -> step.render(text) }, chain, cap)
        }
        put(source.reversed())
        for (i in source.indices) {
            put(source.filterIndexed { pos, _ -> pos != i })
            val old = source[i]
            fun edit(step: Step) = source.mapIndexed { pos, item -> if (pos == i) step else item }
            for (k in 0..255) put(edit(Step(old.op, k)))
            for (symbol in ops.filter { it != old.op }) {
                val revised = edit(Step(symbol, old.n))
                put(revised)
                for (k in 0..255) put(revised, k)
            }
        }
        for (cap in 0..255) put(source, cap)
        for (i in 0..source.size) for (value in numbers) for (symbol in ops)
            put(source.take(i) + Step(symbol, value) + source.drop(i))
        emit("($x " + fields[2] + " ($a " + fields[4] + " $b))", null, bound)
        return programs.values.toList()
    }

    data class Trial(val tested: Int, val predictions: Int, val draft: C.Draft, val options: List<Program>)
    fun trial(d: C.Draft, answer: (Int) -> Int): Trial {
        val initial = checkNotNull(IntExamples.check(d.code, d.open))
        require(initial.matched in 1 until initial.total && d.open.size == 2)
        val all = generate(d)
        require(all.size <= 5000)
        var live = all.filter { C.fits(it.code, d.open) }
        val points = d.open.toMutableList()
        val pool = (listOf(-9999, 9999) + Panel156.pool(d, true)).distinct()
        var predictions = 0
        while (live.size > 1 && points.size < 10) {
            val evaluate = live.map { checkNotNull(IntExamples.operation(it.code)) }
            var best = live.size
            var probe: Int? = null
            for (x in pool) {
                if (points.any { it.input == x }) continue
                val buckets = evaluate.groupingBy { predict ->
                    predictions++
                    checkNotNull(predict(x))
                }.eachCount()
                val worst = buckets.values.max()
                if (worst < best) {
                    best = worst
                    probe = x
                    if (best == 1) break
                }
            }
            val q = probe ?: break
            points.add(IntExamples.Case(q, answer(q)))
            live = live.filter { C.fits(it.code, points) }
        }
        return Trial(all.size, predictions, d.copy(open = points), live)
    }

    fun representative(trial: Trial, collapse: Boolean): Program? {
        val options = trial.options
        if (!collapse || options.size < 2) return options.singleOrNull()
        val signatures = options.map { it.affine() ?: return null }
        if (signatures.distinct().size != 1) return null
        val old = checkNotNull(C.form(trial.draft.code)).values
        val ranked = options.groupBy { p ->
            val changes = checkNotNull(C.form(p.code)).values.count { it !in old }
            changes to checkNotNull(p.steps).size
        }
        return ranked.getValue(ranked.keys.minWith(compareBy({ it.first }, { it.second }))).singleOrNull()
    }
}
