package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Forms155 as F
import com.uroboros.will.forge.Panel156 as P

private enum class CheckPoint { FIRST, FAR, EDGE }

fun main() {
    val bank = checkNotNull(F.learn(P.history()))
    val panel = P.panel() + fresh158()
    for (mode in CheckPoint.values()) {
        var known = 0
        var noWitness = 0
        var noWitnessOrder = 0
        var missed = 0
        var refused = 0
        var interior = 0
        var forecasts = 0
        for (t in panel) {
            val d = t.draft
            val local = P.pool(d, true)
            val pick = checkNotNull(F.choose(bank, d, F.Mode.BOTH, local))
            val pool = when (mode) {
                CheckPoint.FIRST -> local
                CheckPoint.FAR -> listOf(-9999, 9999) + local
                CheckPoint.EDGE -> listOf(Int.MIN_VALUE, Int.MAX_VALUE)
            }
            // Выбираем контроль до того, как испытатель раскрыл хоть один новый ответ.
            val x = Witness151.select(d, pick, pool) { forecasts++ }
            if (x == null) {
                noWitness++
                if (t.kind == P.Kind.ORDER) noWitnessOrder++
                continue
            }
            val patch = checkNotNull(pick.decide(pick.query?.let { t.answer(it) }))
            check(t.exact(patch) && C.fits(patch, t.cases(listOf(x))))
            known++
            if (t.kind != P.Kind.ORDER) continue
            fun clipped(z: Int) = maxOf(-1000, t.answer(z))
            check(d.open.all { clipped(it.input) == it.expected } && clipped(-9999) != t.answer(-9999))
            val proposal = pick.decide(pick.query?.let(::clipped))
            if (proposal != null && C.fits(proposal, listOf(IntExamples.Case(x, clipped(x))))) missed++
            else refused++
            // Внутреннее исключение, отсутствующее в языке вариантов и на обоих каналах.
            fun changed(z: Int) = if (z == 659) t.answer(z) - 1 else t.answer(z)
            check(d.open.all { changed(it.input) == it.expected })
            val other = checkNotNull(pick.decide(pick.query?.let(::changed)))
            if (C.fits(other, listOf(IntExamples.Case(x, changed(x)))) &&
                !C.fits(other, listOf(IntExamples.Case(659, changed(659))))) interior++
        }
        check(known + noWitness == 672 && missed + refused + noWitnessOrder == 96)
        println("$mode known=$known noControl=$noWitness orderNoControl=$noWitnessOrder " +
            "missed=$missed rejected=$refused interiorMissed=$interior predictions=$forecasts")
    }
}
