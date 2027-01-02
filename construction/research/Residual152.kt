package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Compare145 as Panel

internal object Residual152 {
    fun learn(history: List<C.Lesson>, limit: Int = 5000): C.Model? {
        val original = C.learn(history, limit) ?: return null
        if (original.laws.isNotEmpty()) return original
        val rows = history.map { lesson ->
            checkNotNull(C.form(lesson.draft.code)).values to
                checkNotNull(C.form(lesson.after)).values[original.slot]
        }
        val (first, target) = rows.first()
        var spent = original.examined
        val rules = mutableListOf<C.Expr>()
        for (expr in C.grammar(first.size).takeWhile { it.cost <= 1 }) {
            if (++spent > limit) return null
            val offset = target.toLong() - (expr.eval(first) ?: continue)
            if (offset !in Int.MIN_VALUE..Int.MAX_VALUE) continue
            val law = C.Expr(expr.text + " + ($offset)", expr.cost + 1) { xs ->
                expr.eval(xs)?.let { it + offset }?.takeIf { it in 0..Int.MAX_VALUE }?.toInt()
            }
            if (rows.all { (row, result) -> law.eval(row) == result }) rules.add(law)
        }
        return original.copy(laws = rules, examined = spent)
    }
}

fun main() {
    for (family in Panel.Family.values()) {
        val history = Panel.lessons(family)
        val original = checkNotNull(C.learn(history))
        val revised = checkNotNull(Residual152.learn(history))
        check(Residual152.learn(history.reversed(), revised.examined - 1) == null)
        check(checkNotNull(Residual152.learn(history.reversed())).laws.map { it.text } ==
            revised.laws.map { it.text })
        for (shift in listOf(0, 8)) {
            val stats = Panel.Stats()
            for (t in Panel.targets(family, shift)) {
                val c = C.choose(revised, t.draft)
                if (original.laws.isNotEmpty()) check(c == C.choose(original, t.draft))
                stats.add(t, c)
            }
            check(stats.right == 24 && stats.escaped == 0)
            println("$family shift=$shift search=" + revised.examined + " first=" + revised.laws.first().text +
                " rules=" + revised.laws.size + " $stats")
        }
    }

    // Эти функции доступны только генератору учебных случаев и независимой проверке.
    val laws = listOf<(Int, Int) -> Int>(
        { a, b -> a + b + 5 }, { a, b -> a + b + 11 }, { a, b -> a + b + 17 },
        { a, b -> a + b - 5 }, { a, b -> a * a + b * b }
    )
    for ((id, law) in laws.withIndex()) {
        val source = C.Source("новая группа $id", "r152")
        val history = Panel.train.mapIndexed { i, (a, b) ->
            val t = Panel.Task(Panel.Family.OUTSIDE, a, b, Panel.gaps[i], "x")
            val bound = law(a, b)
            val d = t.draft.copy(source = source, open = t.samples(t.points + 256, bound))
            val patch = checkNotNull(C.repair(d) {})
            val held = t.samples(Panel.hold, bound)
            C.Lesson(d, patch, !C.fits(d.code, held) && C.fits(patch, held))
        }
        val base = checkNotNull(C.learn(history))
        val model = checkNotNull(Residual152.learn(history))
        var right = 0
        var wrong = 0
        var stopped = 0
        var questions = 0
        for (shift in listOf(0, 8)) for (t in Panel.targets(Panel.Family.OUTSIDE, shift)) {
            val bound = law(t.a, t.b)
            val d = t.draft.copy(source = source, open = t.samples(t.points, bound))
            val c = C.choose(model, d)
            val patch = c.decide(c.query?.let { questions++; t.answer(it, bound) })
            if (patch == null) stopped++
            else if (patch == t.code(bound) && C.fits(patch, t.samples(Panel.hold, bound))) right++
            else wrong++
        }
        println("id=$id base=" + base.laws.size + " law=" + model.laws.firstOrNull()?.text +
            " right=$right wrong=$wrong stopped=$stopped questions=$questions")
        check(wrong == 0 && if (id == laws.lastIndex) stopped == 48 else right == 48)
    }
}
