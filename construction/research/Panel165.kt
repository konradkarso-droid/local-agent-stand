package com.uroboros.will.forge

import com.uroboros.will.forge.Signals164.Example
import com.uroboros.will.forge.Signals164.View

internal object Panel165 {
    val labels = listOf("amber", "slate")
    val all = View.values().toList()

    fun alternate(e: Example) = e.pair.options.single { it.program.code != e.target }.program.code
    fun target(e: Example, label: String) = if (label == labels.first()) e.target else alternate(e)
    fun book(label: String, examples: List<Example>): Links165 {
        val links = Links165(Panel156.source, label)
        for (e in examples) check(links.observe(e.pair, label, target(e, label), true))
        return links
    }

    class Score {
        var right = 0
        var wrong = 0
        var silent = 0
        fun add(advice: String?, wanted: String) {
            when (advice) {
                null -> silent++
                wanted -> right++
                else -> wrong++
            }
        }
        override fun toString() = "$right/$wrong/$silent"
    }
}

fun main() {
    val c = Signals164.Corpus()
    val fixed = Panel165.Score()
    for (e in c.test) for (label in Panel165.labels) fixed.add(e.target, Panel165.target(e, label))
    println("same decision for both contexts $fixed")
    for (absent in listOf(null) + c.school.map { it.family }.distinct()) {
        val scores = linkedMapOf<String, Panel165.Score>()
        val history = c.school.filter { it.family != absent }
        val test = c.test.filter { absent == null || it.family == absent }
        for (label in Panel165.labels) {
            val model = Panel165.book(label, history)
            for (e in test) {
                val pair = e.pair
                val wanted = Panel165.target(e, label)
                fun score(id: String, guess: String?) {
                    scores.getOrPut(id) { Panel165.Score() }.add(guess, wanted)
                }
                val near = model.nearest(pair, label)
                check(model.nearest(pair.reverse(), label) == near)
                score("nearest", near)
                for (view in Panel165.all) score(view.name, model.suggest(pair, label, listOf(view)))
                val joint = model.suggest(pair, label, Panel165.all)
                check(joint == model.suggest(pair.reverse(), label, Panel165.all.reversed()))
                score("joint", joint)
                score("majority", model.suggest(pair, label, Panel165.all, strict = false))
                score("no-context", model.suggest(pair, "", Panel165.all))
            }
        }
        println("absent=$absent rows=" + test.size + " $scores")
    }
}
