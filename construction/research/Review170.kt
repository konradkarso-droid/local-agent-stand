package com.uroboros.will.forge

import com.uroboros.will.forge.Signals164.Pairing

// Только явный выбор между показанными вариантами может сузить список связей.
// Согласие нескольких прогнозов на том же материале само себя не обучает.
private class Review170(private var active: List<Association>) {
    fun votes(pair: Pairing, tags: Map<Char, Int>) =
        active.associateWith { it.advice(pair, tags) }

    fun finish(pair: Pairing, tags: Map<Char, Int>, q: Question168, button: Question168.Button?,
               checked: String?, accepted: Boolean): String? {
        val choice = q.resolve(pair, button)
        if (active.isEmpty() || !accepted || choice == null || choice != checked) {
            active = emptyList()
            return null
        }
        active = active.filter { it.advice(pair, tags) == choice }
        return choice
    }
}

private enum class Mode { NONE, FIRST, CONFLICT, AUDIT }

private fun experiment(rows: List<Observation>, mode: Mode, audit: List<Panel156.Task>) {
    val learner = Review170(learn169(rows.take(48)))
    val score = Panel165.Score()
    val asked = mutableListOf<Int>()
    for ((i, row) in rows.drop(48).withIndex()) {
        val votes = learner.votes(row.pair, row.tags).values.distinct()
        val conflict = votes.size > 1
        val ask = votes.isNotEmpty() && when (mode) {
            Mode.NONE -> false
            Mode.FIRST -> i == 0
            Mode.CONFLICT -> asked.isEmpty() && conflict
            Mode.AUDIT -> i % 8 == 0 || conflict
        }
        if (!ask) {
            score.add(votes.singleOrNull(), row.answer)
            continue
        }
        asked.add(i + 1)
        val q = Question168(row.pair)
        val button = simulate168(row.pair, q, row.answer)
        val text = checkNotNull(q.resolve(row.pair, button))
        // Настоящие ответы функции из R158 доступны лишь испытателю, после выбора.
        val ok = Correction144.fits(text, audit[i].cases(Panel156.audit))
        check(learner.finish(row.pair, row.tags, q, button, text, ok) == row.answer)
    }
    check(asked.size + score.right + score.wrong + score.silent == 48)
    println("$mode asked=$asked advice=$score")
}

private fun failures(data: List<Observation>) {
    val (pair, tags, answer) = data[60]
    val q = Question168(pair)
    val reply = simulate168(pair, q, answer)
    val foreign = simulate168(pair, Question168(pair), answer)
    val other = pair.options.single { it.program.code != answer }.program.code
    for ((button, checked, ok) in listOf(
        Triple(null, answer, true), Triple(foreign, answer, true),
        Triple(reply, other, true), Triple(reply, answer, false)
    )) {
        val trial = Review170(learn169(data.take(48)))
        check(trial.votes(pair, tags).values.distinct().size == 2)
        check(trial.finish(pair, tags, q, button, checked, ok) == null)
        check(trial.votes(pair, tags).isEmpty())
    }
}

fun main() {
    val examples = Signals164.Corpus().test.filter { it.family == Panel156.Kind.DELETE }
    val audit = fresh158().filter { it.kind == Panel156.Kind.DELETE }
    check(audit.size == 48 && audit.zip(examples.drop(48)).all { (task, e) -> task.exact(e.target) })
    val byPair = rows169(examples, Scenario.DECOY, shift = 60)
    failures(byPair)
    val byTag = byPair.mapIndexed { i, row ->
        if (i < 60) row else row.copy(answer = row.pair.options.single { it.program.code != row.answer }.program.code)
    }
    val hidden = rows169(examples, Scenario.HIDDEN, shift = 60)
    for ((name, data) in mapOf("AB" to byPair, "C" to byTag, "hidden" to hidden)) {
        println(name)
        for (mode in Mode.values()) experiment(data, mode, audit)
    }
}
