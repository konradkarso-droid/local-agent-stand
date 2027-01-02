package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Compare145 as Panel

fun main() {
    val total = Panel.Stats()
    var rejected = 0
    var reversed = 0
    for (family in Panel.Family.values()) {
        val history = Panel.lessons(family)
        val model = checkNotNull(C.learn(history))
        val back = checkNotNull(C.learn(history.reversed()))
        check(model.examined == 2640 && model.laws.map { it.text } == back.laws.map { it.text })
        val one = history.first()
        check(C.learn(history, limit = model.examined - 1) == null)
        check(C.learn(List(10) { one }) == null)
        check(C.learn(history + one.copy(accepted = false)) == null)
        check(C.learn(history + one.copy(after = " " + one.after)) == null)
        check(C.learn(history + one.copy(draft = one.draft.copy(source = C.Source("чужая", "1")))) == null)
        val train = history.map { C.form(it.draft.code)!!.values }.toSet()
        val previous = Panel.targets(family).map { C.form(it.draft.code)!!.values }.toSet()
        val per = Panel.Stats()
        for (t in Panel.targets(family, shift = 8)) {
            val d = t.draft
            val row = C.form(d.code)!!.values
            check(row !in train && row !in previous)
            val chosen = C.choose(model, d)
            check(chosen == C.choose(back, d))
            reversed++
            for (bad in listOf(
                d.copy(code = t.correct()),
                d.copy(code = d.code.replace("score", "other")),
                d.copy(code = d.code + " + 0"),
                d.copy(source = d.source.copy(revision = "other")),
                d.copy(source = d.source.copy(goal = "other")),
                d.copy(open = d.open + d.open.first())
            )) {
                val stop = C.choose(model, bad)
                check(stop.variants.isEmpty() && stop.query == null)
                rejected++
            }
            per.add(t, chosen)
            total.add(t, chosen)
        }
        println("$family $per")
        if (family == Panel.Family.OUTSIDE) check(model.laws.isEmpty() && per.stop == 24)
        else check(per.right == 24)
    }
    check(total.escaped == 0 && total.wrong == 0 && total.right == 120 && total.stop == 24)
    println("fresh $total reversed=$reversed rejected=$rejected")

    val trap = Panel.Family.TRAP
    val history = Panel.lessons(trap)
    val model = checkNotNull(C.learn(history))
    val repeated = Panel.Task(trap, 7, 5, 1, "x")
    // Два разных числа допустимы на сокращённой открытой части, но в истории противоречат друг другу.
    val conflict = C.Lesson(repeated.draft, repeated.code(8), true)
    check(C.fits(conflict.after, conflict.draft.open) && C.learn(history + conflict) == null)
    val t = Panel.targets(trap).first()
    check(C.repair(t.draft) {} == null)
    val ambiguous = C.choose(model, t.draft)
    check(ambiguous.variants.size > 1 && ambiguous.query != null)
    check(ambiguous.decide() == null && ambiguous.decide(-9999) == null)
    check(C.choose(model, t.draft, budget = 1).query == null)
    val none = C.choose(model, t.draft, inputs = t.points + listOf(-999, 0))
    check(none.query == null && none.decide() == null)
    var weak = 0
    var strong = 0
    for (task in Panel.targets(trap)) {
        // Мир, где правилом всё время был первый аргумент. Все шесть прежних уроков те же.
        val c = C.choose(model, task.draft)
        val q = checkNotNull(c.query)
        check(c.decide(task.answer(q, task.a)) == task.code(task.a))
        check(c.decide(task.answer(q)) == task.correct())
        // И мир с тем же уточнением, но с ошибочным ответом на него.
        val wrong = checkNotNull(c.decide(task.answer(q, task.a)))
        if (C.fits(wrong, task.samples(listOf(-177)))) weak++
        if (C.fits(wrong, task.samples(Panel.hold))) strong++
    }
    check(weak == 24 && strong == 0)
    println("alternate=24 weakMissed=$weak strongMissed=$strong")
}
