package com.uroboros.will.forge

// Лабораторные уроки из синтетических задач. Не формат LessonBook.
internal object Correction144 {
    data class Source(val goal: String, val revision: String)
    data class Draft(val source: Source, val code: String, val open: List<IntExamples.Case>)
    data class Lesson(val draft: Draft, val after: String, val accepted: Boolean)
    data class Form(val key: List<String>, val values: List<Int>, val ranges: List<IntRange>) {
        fun edit(code: String, index: Int, number: Int) = code.replaceRange(ranges[index], number.toString())
    }

    private val literal = Regex("""(?<![a-zA-Z_0-9])[0-9]+""")
    fun form(code: String): Form? {
        val tokens = IntExamples.pattern(code, 0)?.split('\u0000') ?: return null
        val numbers = literal.findAll(code).toList()
        if (numbers.size !in 1..4 || tokens.filter { it.first().isDigit() } != numbers.map { it.value }) return null
        val values = numbers.map { n -> n.value.toIntOrNull()?.takeIf { it.toString() == n.value } ?: return null }
        return Form(tokens.map { if (it.first().isDigit()) "#" else it }, values, numbers.map { it.range })
    }

    private fun needsFix(d: Draft): Boolean {
        val trial = IntExamples.check(d.code, d.open) ?: return false
        return d.open.distinctBy { it.input }.size == d.open.size && trial.matched in 1 until trial.total
    }

    fun fits(code: String, points: List<IntExamples.Case>) = IntExamples.check(code, points)?.failures?.isEmpty() == true

    // Ни эталонной программы, ни закрытых ответов у перебора нет.
    fun repair(d: Draft, count: () -> Unit): String? {
        val f = form(d.code) ?: return null
        if (!needsFix(d)) return null
        var only: String? = null
        for (i in f.values.indices) for (value in 0..255) {
            if (value == f.values[i]) continue
            count()
            val variant = f.edit(d.code, i, value)
            if (fits(variant, d.open)) {
                if (only != null) return null
                only = variant
            }
        }
        return only
    }

    // Long достаточен для одного действия над двумя Int. Переполнение отбрасываем на каждом шаге.
    data class Expr(val text: String, val cost: Int, val eval: (List<Int>) -> Int?)
    private fun combine(op: String, a: Expr, b: Expr) =
        Expr(op + "(" + a.text + "," + b.text + ")", 1 + a.cost + b.cost) { row ->
            val x = a.eval(row)?.toLong()
            val y = b.eval(row)?.toLong()
            if (x == null || y == null) null else when (op) {
                "+" -> x + y
                "-" -> x - y
                "*" -> x * y
                "min" -> minOf(x, y)
                "max" -> maxOf(x, y)
                else -> error(op)
            }.takeIf { it in Int.MIN_VALUE..Int.MAX_VALUE }?.toInt()
        }

    private fun grammar(width: Int): Sequence<Expr> = sequence {
        val leaves = (0 until width).map { i -> Expr("n" + i, 0) { it[i] } } +
            listOf(Expr("0", 0) { 0 }, Expr("1", 0) { 1 })
        val operators = listOf("+", "-", "*", "min", "max")
        yieldAll(leaves)
        val pairs = mutableListOf<Expr>()
        for (a in leaves) for (b in leaves) for (op in operators) {
            if (op == "-" || a.text <= b.text) pairs.add(combine(op, a, b))
        }
        yieldAll(pairs)
        for (a in pairs) for (b in leaves) {
            for (op in operators) yield(combine(op, a, b))
            yield(combine("-", b, a))
        }
    }

    data class Model(val source: Source, val key: List<String>, val slot: Int,
                     val last: Int, val delta: Int, val laws: List<Expr>, val examined: Int)

    fun learn(history: List<Lesson>, limit: Int = 5000): Model? {
        val first = history.firstOrNull()?.draft ?: return null
        val shape = form(first.code) ?: return null
        if (first.source.goal.isBlank() || first.source.revision.isBlank()) return null
        val rows = linkedMapOf<List<Int>, Int>()
        var slot: Int? = null
        for ((d, after, accepted) in history) {
            if (!accepted || d.source != first.source || !needsFix(d) || !fits(after, d.open)) return null
            val a = form(d.code) ?: return null
            val b = form(after) ?: return null
            if (a.key != shape.key || a.key != b.key) return null
            val i = a.values.indices.singleOrNull { a.values[it] != b.values[it] } ?: return null
            if (slot != null && slot != i || a.edit(d.code, i, b.values[i]) != after) return null
            slot = i
            val old = rows.put(a.values, b.values[i])
            if (old != null && old != b.values[i]) return null
        }
        if (rows.size < 3 || slot == null) return null
        var examined = 0
        val laws = mutableListOf<Expr>()
        for (candidate in grammar(shape.values.size)) {
            if (++examined > limit) return null // Неполный поиск не даёт права считать решение единственным.
            if (rows.all { (row, result) -> candidate.eval(row) == result }) laws.add(candidate)
        }
        val last = form(history.last().after)!!.values[slot]
        return Model(first.source, shape.key, slot, last,
            last - form(history.last().draft.code)!!.values[slot], laws, examined)
    }

    enum class Mode { COPY, DELTA, SHORTEST, ALL }
    data class Choice(val variants: List<String>, val query: Int?, val predictions: Int, val tested: Int) {
        fun decide(reply: Int? = null): String? {
            if (reply == null) return variants.singleOrNull()
            val x = query ?: return null
            return variants.singleOrNull { fits(it, listOf(IntExamples.Case(x, reply))) }
        }
    }

    fun choose(model: Model, d: Draft, mode: Mode = Mode.ALL,
               inputs: List<Int> = listOf(0, -16, 16, -128, 128, -1024, 1024),
               budget: Int = ForgeCore.Profile.MOBILE.budget): Choice {
        val none = Choice(emptyList(), null, 0, 0)
        if (model.source != d.source || !needsFix(d)) return none
        val f = form(d.code) ?: return none
        if (f.key != model.key) return none
        val values = when (mode) {
            Mode.COPY -> listOf(model.last)
            Mode.DELTA -> listOfNotNull((f.values[model.slot].toLong() + model.delta)
                .takeIf { it in 0..Int.MAX_VALUE }?.toInt())
            Mode.SHORTEST, Mode.ALL -> {
                val min = model.laws.minOfOrNull { it.cost }
                model.laws.filter { mode == Mode.ALL || it.cost == min }.mapNotNull { it.eval(f.values) }
            }
        }.filter { it >= 0 }.distinct()
        val live = values.map { f.edit(d.code, model.slot, it) }.filter { fits(it, d.open) }
        var forecasts = 0
        val query = ForgeQuestions.separate(live, inputs, d.open.map { it.input }.toSet(), budget) { code, x ->
            forecasts++
            IntExamples.operation(code)?.invoke(x)
        }
        return Choice(live, query, forecasts, values.size)
    }
}
