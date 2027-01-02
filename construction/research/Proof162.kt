package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Forms155 as F
import com.uroboros.will.forge.Panel156 as P

fun main() {
    val hold = listOf(-20001, 20001)
    val tasks = P.school()
    val trials = tasks.map { t -> Cold161.trial(t.draft, t::answer) }
    println("generated=" + trials.sumOf { it.tested } + " predictions=" + trials.sumOf { it.predictions } +
        " questions=" + trials.sumOf { it.draft.open.size - 2 } +
        " options=" + trials.groupingBy { it.options.size }.eachCount())
    for (collapse in listOf(false, true)) {
        val history = mutableListOf<C.Lesson>()
        var identical = 0
        val perKind = P.Kind.values().associateWith { 0 }.toMutableMap()
        for ((t, trial) in tasks.zip(trials)) {
            val program = Cold161.representative(trial, collapse) ?: continue
            check(trial.draft.open.none { it.input in hold })
            check(trial.draft.open.size + hold.size <= 12)
            val held = t.cases(hold)
            if (!C.fits(program.code, held) || C.fits(t.before, held)) continue
            history.add(C.Lesson(trial.draft, program.code, true))
            perKind[t.kind] = perKind.getValue(t.kind) + 1
            if (t.exact(program.code)) identical++
            check(C.fits(program.code, t.cases(P.audit)))
        }
        val model = F.learn(history)
        println("proof=$collapse learned=" + history.size + " exact=$identical $perKind bank=" + (model != null))
        if (model == null) continue
        for (panel in listOf(P.panel(), fresh158())) {
            var right = 0
            var wrong = 0
            var stopped = 0
            var asked = 0
            var checks = 0
            for (t in panel) {
                val d = t.draft
                val pool = P.pool(d, true)
                val pick = checkNotNull(F.choose(model, d, F.Mode.BOTH, pool))
                val x = Witness151.select(d, pick, listOf(-9999, 9999) + pool) {}
                if (x == null || pick.variants.size > 1 && pick.query == null) { stopped++; continue }
                val patch = pick.decide(pick.query?.let { asked++; t.answer(it) })
                if (patch == null || !C.fits(patch, t.cases(listOf(x))).also { checks++ }) stopped++
                else if (t.exact(patch)) right++ else wrong++
            }
            println("  first=" + panel.first().a + " right=$right wrong=$wrong stopped=$stopped questions=$asked checks=$checks")
            check(wrong == 0 && right + stopped == 336)
        }
    }
}
