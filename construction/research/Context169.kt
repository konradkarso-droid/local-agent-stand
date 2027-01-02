package com.uroboros.will.forge

import com.uroboros.will.forge.Panel165 as Study
import com.uroboros.will.forge.Signals164.Example
import com.uroboros.will.forge.Signals164.Pairing
import com.uroboros.will.forge.Signals164.View
import kotlin.random.Random

// Связи видят только метки и пару программ. Ни сценарий, ни место задачи в ряду им не известны.
internal data class Observation(val pair: Pairing, val tags: Map<Char, Int>, val answer: String)

internal class Association(val fields: String) {
    private val books = mutableMapOf<String, Links165>()
    private fun key(tags: Map<Char, Int>) = fields.map { it.toString() + tags.getValue(it) }.joinToString("/")

    fun learn(row: Observation) {
        val label = key(row.tags)
        val links = books.getOrPut(label) { Links165(Panel156.source, label) }
        check(links.observe(row.pair, label, row.answer, true))
    }

    fun advice(pair: Pairing, tags: Map<Char, Int>): String? {
        val label = key(tags)
        return books[label]?.suggest(pair, label, listOf(View.LENGTH))
    }
}

internal enum class Scenario { ONE, BOTH, RANDOM, DECOY, UNKNOWN, HIDDEN }

internal fun rows169(examples: List<Example>, scenario: Scenario, shift: Int = 48): List<Observation> {
    val random = Random(16901)
    val ids = examples.indices.chunked(8).flatMap { batch -> batch.map { it % 8 }.shuffled(random) }
    return examples.mapIndexed { i, e ->
        val test = i >= shift
        val a = ids[i] and 1
        val b = (ids[i] shr 1) and 1
        val c = (ids[i] shr 2) and 1
        val parity = a xor b
        val tags = mapOf(
            'A' to (if (scenario == Scenario.UNKNOWN && test) 2 else a),
            'B' to b,
            'C' to (if (scenario == Scenario.DECOY) parity xor (if (test) 1 else 0) else c)
        )
        val pick = when (scenario) {
            Scenario.ONE -> a
            Scenario.BOTH, Scenario.DECOY, Scenario.UNKNOWN -> parity
            Scenario.RANDOM -> random.nextInt(2)
            Scenario.HIDDEN -> c xor (if (test) 1 else 0)
        }
        Observation(e.pair, tags, if (pick == 0) e.target else Study.alternate(e))
    }
}

private fun consensus(models: List<Association>, pair: Pairing, tags: Map<Char, Int>): String? =
    models.map { it.advice(pair, tags) ?: return null }.distinct().singleOrNull()

internal fun learn169(data: List<Observation>): List<Association> {
    require(data.size == 48)
    val lessons = data.take(24)
    val validation = data.subList(24, 48)
    val models = listOf("A", "B", "C", "AB", "AC", "BC").map { fields ->
        Association(fields).also { model -> lessons.forEach(model::learn) }
    }
    return models.filter { book -> validation.all { book.advice(it.pair, it.tags) == it.answer } }
}

private fun evaluate(examples: List<Example>, scenario: Scenario) {
    val data = rows169(examples, scenario)
    val kept = learn169(data.take(48))
    val test = data.drop(48)
    val shortest = kept.minOfOrNull { it.fields.length }
    val modes = mapOf(
        "single" to kept.filter { it.fields.length == 1 },
        "short" to kept.filter { it.fields.length == shortest },
        "all" to kept
    )
    val scores = modes.mapValues { (_, rules) ->
        val score = Study.Score()
        for (row in test) {
            val advice = consensus(rules, row.pair, row.tags)
            check(advice == consensus(rules.reversed(), row.pair.reverse(), row.tags))
            score.add(advice, row.answer)
        }
        score
    }
    println("$scenario kept=" + kept.map { it.fields } + " " + scores)
}

fun main() {
    val c = Signals164.Corpus()
    val examples = c.test.filter { it.family == Panel156.Kind.DELETE }
    check(examples.size == 96 && c.first.count { it.family == Panel156.Kind.DELETE } == 48)
    for (scenario in Scenario.values()) evaluate(examples, scenario)
    // Контроль R164. Стираем только разницу между пропуском (2) и нулевым движением (0).
    for (group in listOf(c.school, c.first, c.fresh)) {
        val collapsed = group.count { e ->
            e.pair.options.map { it.keys.getValue(View.MOTION).replace('2', '0') }.distinct().size == 2
        }
        println("pairs=" + group.size + " motionWithoutPresence=$collapsed withPresence=" +
            group.count { it.pair.separates(View.MOTION) })
    }
}
