package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C

/** Различия подтверждённых пар. Входом служат уроки без меток видов правки. */
internal object Forms155 {
    enum class Mode { NUMBER, COPY, BOTH }
    data class Template(val body: List<String>, val fields: List<List<C.Expr>>)
    data class Bank(val source: C.Source, val key: List<String>, val numeric: C.Model?,
                    val templates: List<Template>, val examined: Int)
    private val parameter = Regex("""\(\s*([a-zA-Z_][a-zA-Z_0-9]*)\s*:""")

    private fun broken(d: C.Draft): Boolean {
        val trial = IntExamples.check(d.code, d.open) ?: return false
        return d.open.map { it.input }.distinct().size == d.open.size && trial.matched in 1 until trial.total
    }

    // Неизменные поля и перенос из аргумента дешевле нового поиска.
    // Если две колонки совпадают на обучении, не выбираем одну по номеру.
    private fun field(rows: List<Pair<List<Int>, Int>>, limit: Int): Pair<List<C.Expr>, Int>? {
        val (first, target) = rows.first()
        val copies = first.indices.filter { i -> rows.all { (r, y) -> r[i] == y } }
            .map { i -> C.Expr("n$i", 0) { it[i] } }
        if (copies.isNotEmpty()) return copies to 0
        if (rows.all { it.second == target }) return listOf(C.Expr("$target", 0) { target }) to 0

        // Два прохода как в R152, теперь для отдельного поля изменённого выражения.
        val rules = mutableListOf<C.Expr>()
        var count = 0
        for (residual in listOf(false, true)) {
            for (expr in C.grammar(first.size)) {
                if (residual && expr.cost > 1) break
                if (++count > limit) return null
                val delta = if (residual) target.toLong() - (expr.eval(first) ?: continue) else 0L
                if (delta !in Int.MIN_VALUE..Int.MAX_VALUE) continue
                val rule = if (!residual) expr else C.Expr(expr.text + " + ($delta)", expr.cost + 1) { xs ->
                    expr.eval(xs)?.let { it + delta }?.takeIf { it in 0..Int.MAX_VALUE }?.toInt()
                }
                if (rows.all { (x, y) -> rule.eval(x) == y }) rules.add(rule)
            }
            if (rules.isNotEmpty()) break
        }
        return rules to count
    }

    fun learn(history: List<C.Lesson>, limit: Int = 5000): Bank? {
        val first = history.firstOrNull()?.draft ?: return null
        val key = C.form(first.code)?.key ?: return null
        if (first.source.goal.isBlank() || first.source.revision.isBlank() || "=" !in key) return null
        val seen = mutableMapOf<List<Int>, List<String>>()
        val groups = linkedMapOf<List<String>, MutableList<C.Lesson>>()
        for (lesson in history) {
            val (d, after, accepted) = lesson
            if (!accepted || d.source != first.source || !broken(d) || !C.fits(after, d.open)) return null
            val a = C.form(d.code) ?: return null
            val b = C.form(after) ?: return null
            if (a.key != key || d.code.substringBefore('=') != after.substringBefore('=')) return null
            val signature = b.key + b.values.map { it.toString() }
            val previous = seen.put(a.values, signature)
            if (previous != null && previous != signature) return null
            if (previous == null) groups.getOrPut(b.key) { mutableListOf() }.add(lesson)
        }
        val numeric = groups.remove(key)?.let { Residual152.learn(it, limit) ?: return null }
        val templates = mutableListOf<Template>()
        var examined = numeric?.examined ?: 0
        for ((shape, group) in groups) {
            if (group.size < 3) return null
            val pairs = group.map { C.form(it.draft.code)!!.values to C.form(it.after)!!.values }
            val fields = pairs.first().second.indices.map { index ->
                val (laws, spent) = field(pairs.map { (x, y) -> x to y[index] }, limit) ?: return null
                examined += spent
                if (laws.isEmpty()) return null
                laws
            }
            templates.add(Template(shape.dropWhile { it != "=" }.drop(1), fields))
        }
        return Bank(first.source, key, numeric, templates, examined)
    }

    private fun render(t: Template, d: C.Draft, values: List<Int>): String {
        var index = 0
        val name = checkNotNull(parameter.find(d.code)).groupValues[1]
        val body = t.body.joinToString(" ") { token ->
            when (token) {
                "@" -> name
                "#" -> values[index++].toString()
                else -> token
            }
        }
        return d.code.substringBefore('=') + "= " + body
    }

    fun choose(bank: Bank, d: C.Draft, mode: Mode, probes: List<Int>, limit: Int = 128): C.Choice? {
        if (d.source != bank.source || !broken(d)) return null
        val f = C.form(d.code) ?: return null
        if (f.key != bank.key) return null
        val live = sortedSetOf<String>()
        var tested = 0
        bank.numeric?.let {
            val choice = C.choose(it, d, inputs = emptyList())
            tested += choice.tested
            live.addAll(choice.variants)
        }
        if (tested > limit) return null
        if (mode != Mode.NUMBER) for (t in bank.templates) {
            if (mode == Mode.COPY && t.fields.any { field -> field.none { it.cost == 0 } }) continue
            var rows = listOf(emptyList<Int>())
            for (rules in t.fields) {
                val options = rules.mapNotNull { it.eval(f.values) }.filter { it >= 0 }.distinct()
                if (options.isEmpty() || rows.size.toLong() * options.size > limit - tested) return null
                rows = rows.flatMap { prefix -> options.map { prefix + it } }
            }
            for (numbers in rows) {
                val code = render(t, d, numbers)
                tested++
                if (C.fits(code, d.open)) live.add(code)
            }
        }
        var forecasts = 0
        val variants = live.toList()
        val query = ForgeQuestions.separate(variants, probes, d.open.map { it.input }.toSet(),
            ForgeCore.Profile.MOBILE.budget) { code, x ->
            forecasts++
            IntExamples.operation(code)?.invoke(x)
        }
        return C.Choice(variants, query, forecasts, tested)
    }
}
