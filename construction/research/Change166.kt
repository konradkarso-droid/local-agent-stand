package com.uroboros.will.forge

import com.uroboros.will.forge.Panel165 as Study
import com.uroboros.will.forge.Signals164.Example
import com.uroboros.will.forge.Signals164.View

private const val label = "desk"

private fun checkOrigin(rows: List<Example>) {
    val book = Links165(Panel156.source, label)
    val d = rows[4].pair
    fun hint() = book.suggest(d, label, listOf(View.LENGTH))
    for (e in rows.take(3)) {
        check(hint() == null)
        check(!book.observe(e.pair, label, e.target, false))
        check(!book.observe(e.pair, "other", e.target, true))
        check(book.observe(e.pair, label, e.target, true))
        repeat(30) { check(!book.observe(e.pair.reverse(), label, e.target, true)) }
    }
    check(hint() == rows[4].target)
    check(book.suggest(d, "other", Study.all) == null)
    for (source in listOf(d.source.copy(revision = "other"), d.source.copy(goal = "other"))) {
        val foreign = d.copy(source = source)
        check(book.suggest(foreign, label, Study.all) == null)
        check(!book.observe(foreign, label, rows[4].target, true))
    }
    val first = rows.first()
    book.withdraw(first.pair.origin)
    check(hint() == null)
    check(!book.observe(first.pair, label, first.target, true))
    val more = rows[3]
    check(book.observe(more.pair, label, more.target, true))
    check(hint() == rows[4].target)
    check(!book.observe(more.pair.reverse(), label, Study.alternate(more), true))
    check(hint() == null)
}

private fun series(name: String, rows: List<Example>, answers: List<Boolean>) {
    val book = Links165(Panel156.source, label)
    val scores = listOf(Study.Score(), Study.Score())
    val path = listOf(StringBuilder(), StringBuilder())
    for ((i, e) in rows.withIndex()) {
        val forecasts = listOf(false, true).map { book.suggest(e.pair, label, Study.all, it) }
        val wanted = if (answers[i]) e.target else Study.alternate(e)
        for ((j, forecast) in forecasts.withIndex()) {
            scores[j].add(forecast, wanted)
            path[j].append(when (forecast) { null -> '.'; wanted -> '+'; else -> 'x' })
        }
        check(book.observe(e.pair, label, wanted, true))
    }
    println("$name votes=" + scores.first() + " recent=" + scores.last())
    if (rows.size <= 32) println("  " + path.joinToString(" "))
}

fun main() {
    val c = Signals164.Corpus()
    val rows = c.test.filter { it.family == Panel156.Kind.DELETE }
    checkOrigin(rows)
    series("steady", rows.take(24), List(24) { true })
    series("switch", rows.take(24), List(24) { it < 12 })
    series("outlier", rows.take(24), List(24) { it != 12 })
    series("alternate", rows.take(24), List(24) { it % 2 == 0 })
    val shuffled = c.test.shuffled(kotlin.random.Random(166))
    val random = kotlin.random.Random(16601)
    series("random", shuffled, shuffled.map { random.nextBoolean() })
    series("mixed switch", shuffled, shuffled.mapIndexed { i, _ -> i < shuffled.size / 2 })
    println("scope, repeats, conflict and withdrawal checked")
}
