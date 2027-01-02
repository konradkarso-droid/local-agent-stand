package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Compare145 as Panel

// Привязка ответа к единственной ожидающей задаче. Внутри нет контрольных пар.
internal class Feedback150(private var model: C.Model) {
    private var pending: Pair<C.Draft, C.Choice>? = null
    var blocked = false
        private set
    val remaining get() = model.laws.size

    fun offer(d: C.Draft): C.Choice? {
        if (blocked || pending != null) return null
        val choice = C.choose(model, d)
        if (choice.variants.isNotEmpty()) pending = d to choice
        return choice
    }

    // Проверяющий ещё не опрошен, предложений наружу не выдавали.
    fun abstain() {
        checkNotNull(pending)
        pending = null
    }

    // Вызов только испытателем, после проверки именно выбранного текста.
    fun finish(answer: Int?, checkedCode: String?, accepted: Boolean) {
        val (draft, choice) = checkNotNull(pending)
        pending = null
        if (!accepted || checkedCode == null || choice.decide(answer) != checkedCode) {
            blocked = true
            return
        }
        if (answer == null) return
        val row = checkNotNull(C.form(draft.code))
        val kept = model.laws.filter { law ->
            val n = law.eval(row.values)
            n != null && n >= 0 && row.edit(draft.code, model.slot, n) == checkedCode
        }
        check(kept.isNotEmpty())
        model = model.copy(laws = kept)
    }
}

fun main() {
    val models = Panel.Family.values().associateWith { checkNotNull(C.learn(Panel.lessons(it))) }
    for (shift in listOf(0, 8)) for (reverse in listOf(false, true)) {
        val fresh = Panel.Stats()
        val reused = Panel.Stats()
        val left = mutableListOf<Int>()
        val questions = mutableListOf<Int>()
        for ((family, model) in models) {
            val series = Feedback150(model)
            val tasks = Panel.targets(family, shift)
            val start = reused.asked
            for (t in if (reverse) tasks.reversed() else tasks) {
                fresh.add(t, C.choose(model, t.draft))
                val c = checkNotNull(series.offer(t.draft))
                reused.add(t, c)
                if (c.variants.isEmpty()) continue
                val reply = c.query?.let { t.answer(it) }
                val patch = c.decide(reply)
                series.finish(reply, patch, patch != null && C.fits(patch, t.samples(Panel.hold)))
                check(!series.blocked)
            }
            left.add(series.remaining)
            questions.add(reused.asked - start)
        }
        check(reused.wrong == 0 && reused.right == 120 && reused.stop == 24)
        check(fresh.asked == 93 && reused.asked == 4 && reused.escaped == 0)
        println("shift=$shift reverse=$reverse fresh=$fresh")
        println("  reuse=$reused laws=$left questions=$questions")
    }

    val trap = Panel.Family.TRAP
    val tasks = Panel.targets(trap)
    val first = tasks.first()
    for (which in listOf("incorrect", "other-code", "absent", "change", "opposite")) {
        val series = Feedback150(models.getValue(trap))
        val c = checkNotNull(series.offer(first.draft))
        check(series.offer(tasks[1].draft) == null)
        val q = checkNotNull(c.query)
        val answer = if (which == "opposite") first.answer(q, first.a) else first.answer(q)
        val patch = checkNotNull(c.decide(answer))
        when (which) {
            "incorrect" -> series.finish(answer, patch, false)
            "other-code" -> series.finish(answer, first.draft.code, true)
            "absent" -> series.finish(null, null, false)
            else -> {
                val limit = if (which == "opposite") first.a else first.b
                series.finish(answer, patch, C.fits(patch, first.samples(Panel.hold, limit)))
                check(!series.blocked)
                val t = tasks[1]
                val choice = checkNotNull(series.offer(t.draft))
                val value = choice.query?.let { t.answer(it, t.a) }
                val result = choice.decide(value)
                series.finish(value, result, result != null && C.fits(result, t.samples(Panel.hold, t.a)))
                check(result == t.code(t.a) || series.blocked)
                println("$which blocked=" + series.blocked + " at=1")
            }
        }
        if (which == "opposite") check(!series.blocked)
        else check(series.blocked && series.offer(first.draft) == null)
    }
}
