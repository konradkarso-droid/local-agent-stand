package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Compare145 as Panel

internal object Witness151 {
    // Здесь ещё нет ответа на вопрос и нет доступа к контролю.
    fun select(draft: C.Draft, choice: C.Choice, pool: List<Int>, count: () -> Unit): Int? {
        if (choice.variants.isEmpty()) return null
        val candidates = (choice.variants + draft.code).distinct()
        val occupied = draft.open.map { it.input }.toSet() + listOfNotNull(choice.query)
        return ForgeQuestions.separate(candidates, pool, occupied, ForgeCore.Profile.MOBILE.budget) { code, x ->
            count()
            IntExamples.operation(code)?.invoke(x)
        }
    }
}

fun main() {
    val models = Panel.Family.values().associateWith { checkNotNull(C.learn(Panel.lessons(it))) }
    for (shift in listOf(0, 8)) {
        var asked = 0
        var probes = 0
        var stopped = 0
        var forecasts = 0
        var wrong = 0
        var weak = 0
        var missed = 0
        var echo = 0
        var right = 0
        for ((family, model) in models) for (t in Panel.targets(family, shift)) {
            val choice = C.choose(model, t.draft)
            val q = choice.query ?: continue
            asked++
            val first = Panel.hold.first()
            val test = Witness151.select(t.draft, choice, Panel.hold) { forecasts++ }
            check(Witness151.select(t.draft, choice, listOf(first, q) + t.points) {} == null)
            if (test == null) { stopped++; continue }
            check(test != q && test !in t.points)
            for (alternative in choice.variants) {
                val predict = checkNotNull(IntExamples.operation(alternative))
                val reply = checkNotNull(predict(q))
                val patch = checkNotNull(choice.decide(reply))
                check(patch == alternative)
                probes++
                val weakPass = C.fits(patch, t.samples(listOf(first)))
                val pass = C.fits(patch, t.samples(listOf(test)))
                if (alternative == t.correct()) {
                    check(weakPass && pass)
                    right++
                } else {
                    wrong++
                    if (weakPass) weak++
                    if (pass) missed++
                    // Тот же ошибочный источник даёт и ответ, и контроль.
                    val biased = IntExamples.Case(test, checkNotNull(predict(test)))
                    if (C.fits(patch, listOf(biased))) echo++
                }
            }
        }
        check(asked == 93 && right + stopped == asked && probes == right + wrong)
        check(missed == 0 && wrong > 0 && echo == wrong)
        println("shift=$shift asked=$asked stopped=$stopped probes=$probes forecasts=$forecasts " +
            "right=$right wrong=$wrong weakMissed=$weak missed=$missed echoMissed=$echo")
    }
}
