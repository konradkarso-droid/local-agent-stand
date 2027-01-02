package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Compare145 as Panel

private fun panel181(family: Panel.Family) = (0 until 96).map { i ->
    Panel.Task(family, 25 + 11 * i % 28, 25 + (17 * i + i / 28 + 1) % 28, 1 + i % 4, "v3")
}

// Вторая запись условий эксперимента. Не использует answer, correct или исполнение
// текста кандидата. Разные реализации по-прежнему могут разделять ошибку в условии.
private fun reference(t: Panel.Task, x: Int): Int = with(t) {
    when (family) {
        Panel.Family.STEP -> x.coerceIn(a, a + gap + 1) + b
        Panel.Family.SUM -> (x + a).coerceIn(b, a + b)
        Panel.Family.PRODUCT -> (x * a + b).coerceAtMost(a * b)
        Panel.Family.COMPOSE -> x.coerceIn(a, a * b + a) + b
        Panel.Family.TRAP -> x.coerceAtMost(if (a > b) a else b) + a + b
        Panel.Family.OUTSIDE -> x.coerceAtMost(a + b + 7) + a + b
    }
}

// Единственный запрос драйверу — метаданные. Он не получает ни ответов,
// ни выбранного варианта. Только после выбора канала читаем значение.
private fun route(mode: String, d: C.Draft, pick: C.Choice, x: Int): String {
    val used = d.open.map { it.input } + listOfNotNull(pick.query)
    check(x !in used)
    println(listOf("SELECT", mode, d.source.goal, d.source.revision, d.code,
        used.joinToString(","), x).joinToString("\t"))
    return checkNotNull(readLine())
}

private fun substitutions(t: Panel.Task, model: C.Model, totals: Map<String, IntArray>) {
    val d = t.draft
    val pick = C.choose(model, d)
    val q = pick.query ?: return
    val x = checkNotNull(Witness151.select(d, pick, Panel.hold) {})
    for (mode in totals.keys) {
        val path = route(mode, d, pick, x)
        for (code in pick.variants) {
            val run = checkNotNull(IntExamples.operation(code))
            val patch = checkNotNull(pick.decide(run(q)))
            val valid = patch == t.correct()
            val expected = when (path) {
                "none" -> null
                "mirror", "sameMistake" -> run(x)
                "reference" -> reference(t, x)
                else -> error(path)
            }
            val key = when {
                expected == null -> 3
                !C.fits(patch, listOf(IntExamples.Case(x, expected))) -> if (valid) 4 else 2
                valid -> 0
                else -> 1
            }
            totals.getValue(mode)[key]++
        }
    }
}

// Серия одной редакции и цели. Квитанции обычных проверок не сужают
// формулы. При отзыве пересобираем состояние из исходной школы R152.
private class Series181(private val initial: C.Model) {
    private val sources = mutableSetOf<Int>()
    private val dependencies = mutableMapOf<Int, Set<Int>>()
    private var feedback = Feedback150(initial)
    val active get() = dependencies.size

    fun answer(i: Int, t: Panel.Task): Pair<Boolean, Int> {
        check(i !in dependencies)
        val d = t.draft
        val pick = checkNotNull(feedback.offer(d))
        var cost = pick.predictions
        val x = checkNotNull(Witness151.select(d, pick, Panel.hold) { cost++ })
        check(route("both", d, pick, x) == "reference")
        val answer = pick.query?.let { t.answer(it) }
        val patch = checkNotNull(pick.decide(answer))
        val ok = C.fits(patch, listOf(IntExamples.Case(x, reference(t, x))))
        feedback.finish(answer, patch, ok)
        check(ok && !feedback.blocked)
        if (answer != null) sources.add(i)
        dependencies[i] = sources + i
        check(patch == t.correct() && C.fits(patch, t.samples(Panel.hold)))
        return (answer != null) to cost
    }

    fun withdraw(id: Int): Int {
        val before = active
        dependencies.entries.removeAll { id in it.value }
        if (id in sources) {
            // Все последующие сужения зависели от этого ответа. При нескольких
            // сужениях не переиспользуем даже уцелевший префикс без повтора.
            feedback = Feedback150(initial)
            sources.clear()
        }
        return before - active
    }
}

fun main() {
    val models = Panel.Family.values().associateWith { checkNotNull(Residual152.learn(Panel.lessons(it))) }
    val totals = listOf("first", "copy", "both", "absent", "common").associateWith { IntArray(5) }
    for ((family, model) in models) for (t in panel181(family)) substitutions(t, model, totals)
    for ((mode, row) in totals) {
        println("probe=$mode good/bad/stopped/missing/lost=" + row.toList())
        val (good, bad, stopped, missing, lost) = row
        check(lost == 0)
        when (mode) {
            "first", "common" -> check(good == 182 && bad > 0 && stopped + missing == 0)
            "copy", "absent" -> check(missing == totals.getValue("first").sum())
            "both" -> check(good == 182 && bad + missing == 0 && stopped == totals.getValue("first")[1])
        }
    }
    for (reverse in listOf(false, true)) for (withdraw in listOf(false, true)) {
        val series = models.mapValues { Series181(it.value) }
        val tasks = models.mapValues { (family, _) -> panel181(family).let { if (reverse) it.reversed() else it } }
        var questions = 0
        var checks = 0
        var forecasts = 0
        var retired = 0
        val focus = Panel.Family.TRAP
        var proof: Int? = null
        for (i in 0 until 96) {
            if (i == 48 && withdraw) {
                val book = series.getValue(focus)
                retired = book.withdraw(checkNotNull(proof))
                check(retired > 1 && book.withdraw(checkNotNull(proof)) == 0)
                check(series.filterKeys { it != focus }.values.all { it.active == 48 })
            }
            for ((f, book) in series) {
                val (asked, cost) = book.answer(i, tasks.getValue(f)[i])
                if (asked) {
                    questions++
                    if (f == focus && proof == null) proof = i
                }
                forecasts += cost
                checks++
            }
        }
        val active = series.values.sumOf { it.active }
        println("reverse=$reverse revoke=$withdraw questions=$questions checks=$checks " +
            "predictions=$forecasts retired=$retired active=$active")
        check(checks == 576 && active + retired == checks && questions == if (withdraw) 5 else 4)
    }
}
