package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Compare145 as Panel

private fun tasks153(family: Panel.Family) = (0 until 96).map { i ->
    Panel.Task(family, 25 + 11 * i % 28, 25 + (17 * i + i / 28 + 1) % 28, 1 + i % 4, "v3")
}.also { list ->
    check(list.map { it.draft.code }.distinct().size == 96)
    check(list.any { it.a > it.b } && list.any { it.a < it.b })
}

fun main() {
    val models = Panel.Family.values().associateWith { checkNotNull(Residual152.learn(Panel.lessons(it))) }
    for (reverse in listOf(false, true)) for (feedback in listOf(false, true)) {
        var correct = 0
        var wrong = 0
        var noQuery = 0
        var noControl = 0
        var failed = 0
        var blocked = 0
        var forecasts = 0
        var checks = 0
        var questions = 0
        val perFamily = mutableListOf<Int>()
        for ((family, model) in models) {
            val series = Feedback150(model)
            val tasks = tasks153(family)
            val start = questions
            for (t in if (reverse) tasks.reversed() else tasks) {
                val d = t.draft
                val choice = if (feedback) series.offer(d) else C.choose(model, d)
                if (choice == null) { blocked++; continue }
                forecasts += choice.predictions
                if (choice.variants.isEmpty() || choice.variants.size > 1 && choice.query == null) {
                    if (feedback && choice.variants.isNotEmpty()) series.abstain()
                    noQuery++
                    continue
                }
                val held = Witness151.select(d, choice, Panel.hold) { forecasts++ }
                if (held == null) {
                    if (feedback) series.abstain()
                    noControl++
                    continue
                }
                check(held != choice.query && held !in t.points)
                val reply = choice.query?.let { questions++; t.answer(it) }
                val patch = choice.decide(reply)
                val accepted = patch != null && C.fits(patch, t.samples(listOf(held))).also { checks++ }
                if (feedback) series.finish(reply, patch, accepted)
                if (!accepted) { failed++; continue }
                // Только итоговая оценка. Испытатель не может изменить выбор или сужение выше.
                if (patch == t.correct() && C.fits(patch, t.samples(Panel.hold))) correct++ else wrong++
            }
            perFamily.add(questions - start)
        }
        check(correct + wrong + noQuery + noControl + failed + blocked == 576)
        println("reverse=$reverse feedback=$feedback correct=$correct wrong=$wrong noQuery=$noQuery " +
            "noControl=$noControl failed=$failed blocked=$blocked questions=$questions $perFamily " +
            "checks=$checks forecasts=$forecasts")
        check(wrong == 0 && correct == 576 && checks == 576)
        check(questions == if (feedback) 4 else 182)
    }
}
