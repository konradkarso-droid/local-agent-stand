package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Signals164.Pairing
import com.uroboros.will.forge.Panel171 as P

// Учим не текст программы, а проверяемое различие между двумя текстами.
internal object Contrast172 {
    data class Label(val pair: Pairing, val code: String)
    data class Rule(val expr: C.Expr, val value: Int, val keep: Boolean) {
        override fun toString() = expr.text + (if (keep) " == " else " != ") + value
    }
    class Model(val source: C.Source, val rules: List<Rule>, val examined: Int, val evaluations: Int) {
        fun votes(pair: Pairing): List<String?> {
            if (pair.source != source) return emptyList()
            val fields = read(pair) ?: return emptyList()
            return rules.map { law ->
                val x = law.expr.eval(fields[0]) ?: return@map null
                val y = law.expr.eval(fields[1]) ?: return@map null
                if ((x == law.value) == (y == law.value)) return@map null
                pair.options[if ((x == law.value) == law.keep) 0 else 1].program.code
            }
        }
        fun advise(pair: Pairing) = votes(pair).distinct().singleOrNull()
    }

    private fun read(pair: Pairing): List<List<Int>>? {
        val options = pair.options.map { it.program }
        if (options.size != 2 || options.map { it.affine() ?: return null }.distinct().size != 1) return null
        return options.map { p ->
            val steps = p.steps ?: return null
            if (steps.size != 2 || steps.any { it.op !in setOf(IntChain.Op.ADD, IntChain.Op.SUBTRACT) }) return null
            val form = C.form(p.code) ?: return null
            if (form.values.size != 3 || form.values != steps.map { it.n } + p.bound) return null
            form.values
        }
    }

    // Первая запись предлагает значения для обеих сторон. Коэффициенты,
    // смещение и сторона выбора заранее неизвестны. Вторая часть только отсеивает.
    fun learn(history: List<Label>, validation: List<Label> = emptyList(),
              depth: Int = 2, limit: Int = 5000): Model? {
        val source = history.firstOrNull()?.pair?.source ?: return null
        if (source.revision.isBlank() || source.goal.isBlank() || depth !in 0..2) return null
        val seen = mutableSetOf<String>()
        val rows = (history + validation).map { (p, choice) ->
            if (p.source != source || !seen.add(p.origin)) return null
            val fields = read(p) ?: return null
            val i = p.options.indexOfFirst { it.program.code == choice }
            if (i < 0) return null
            fields[i] to fields[1 - i]
        }
        var examined = 0
        var calls = 0
        val kept = mutableListOf<Rule>()
        for (expr in C.grammar(3)) {
            if (expr.cost > depth) continue
            if (++examined > limit) return null
            fun eval(xs: List<Int>): Int? {
                calls++
                return expr.eval(xs)
            }
            val yes = eval(rows.first().first) ?: continue
            val no = eval(rows.first().second) ?: continue
            if (yes == no) continue
            var selected = true
            var rejected = true
            for (i in 1 until rows.size) {
                val x = eval(rows[i].first)
                val y = eval(rows[i].second)
                if (x == null || y == null || x == y) {
                    selected = false
                    rejected = false
                }
                selected = selected && x == yes
                rejected = rejected && y == no
                if (!selected && !rejected) break
            }
            if (selected) kept.add(Rule(expr, yes, true))
            if (rejected) kept.add(Rule(expr, no, false))
        }
        return Model(source, kept, examined, calls)
    }

    // При отсутствии ответа старой памяти можно запросить другой способ сравнения.
    // Состояние вызывающего кода определяет, есть ли явные подтверждения.
    class Fallback(private val prior: Links165, private val labels: List<Label>) {
        var searches = 0
            private set
        private val model by lazy {
            searches++
            learn(labels.take(12), labels.drop(12))
        }
        fun advise(pair: Pairing) = prior.suggest(pair, P.tag, Panel165.all) ?: model?.advise(pair)
    }
}

fun main() {
    for (style in P.Style.values()) {
        val data = P.panel(style)
        for (inverse in listOf(false, true)) {
            val history = data.take(24).map { Contrast172.Label(it.pair, it.answer(inverse)) }
            val prior = Links165(Panel156.source, P.tag)
            history.forEach { check(prior.observe(it.pair, P.tag, it.code, true)) }
            val fallback = Contrast172.Fallback(prior, history)
            check(Contrast172.learn(history, limit = 1) == null)
            check(Contrast172.learn(history + history.first()) == null)
            check(Contrast172.learn(history + history.first().copy(code = "other")) == null)
            for (depth in 0..2) {
                val fit = checkNotNull(Contrast172.learn(history.take(12), history.drop(12), depth))
                val other = checkNotNull(Contrast172.learn(history.reversed(), depth = depth))
                check(fit.rules.map { it.toString() } == other.rules.map { it.toString() })
                val scores = List(3) { Panel165.Score() }
                for ((i, t) in data.drop(24).withIndex()) {
                    val result = fit.advise(t.pair)
                    check(result == other.advise(t.pair.reverse()))
                    check(fit.advise(t.pair.copy(source = Panel156.source.copy(goal = "other"))) == null)
                    scores[i / 48].add(result, t.answer(inverse))
                    if (depth == 2) scores[2].add(fallback.advise(t.pair), t.answer(inverse))
                }
                println("$style inv=$inverse depth=$depth tried=" + fit.examined + " eval=" + fit.evaluations +
                    " rules=" + fit.rules.size + " first=" + fit.rules.firstOrNull() + " test=" + scores.take(2) +
                    if (depth == 2) " fallback=" + scores.last() + " searches=" + fallback.searches else "")
            }
        }
        val random = kotlin.random.Random(172 + style.ordinal)
        val noise = data.take(24).map { Contrast172.Label(it.pair, it.answer(random.nextBoolean())) }
        println("$style random rules=" + checkNotNull(Contrast172.learn(noise)).rules.size)
    }
}
