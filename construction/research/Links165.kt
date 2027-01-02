package com.uroboros.will.forge

import com.uroboros.util.LexemeSpectrum
import com.uroboros.will.forge.Signals164.Pairing
import com.uroboros.will.forge.Signals164.View

/** Один класс подтверждённых наблюдений на редакцию, цель и контекст.
 * Ассоциация может дать подсказку. Она не свидетель успешного ремонта. */
internal class Links165(private val source: Correction144.Source, private val context: String) {
    private data class Event(val pair: Pairing, val winner: Int)
    private val events = linkedMapOf<String, Event>()
    private val withdrawn = mutableSetOf<String>()
    private val cues = mutableMapOf<Pair<View, String>, List<Boolean>>()
    private var spectrum: LexemeSpectrum? = null

    init { require(context.isNotBlank()) }

    fun observe(pair: Pairing, label: String, chosen: String, confirmed: Boolean): Boolean {
        if (!confirmed || label != context || source != pair.source || pair.origin in withdrawn) return false
        val winner = pair.options.indexOfFirst { it.program.code == chosen }
        if (winner == -1) return false
        val prior = events[pair.origin]
        if (prior != null) {
            if (prior.pair.options[prior.winner].program.code != chosen) withdraw(pair.origin)
            return false // повтор того же источника не обновляет и его давность
        }
        events[pair.origin] = Event(pair, winner)
        if (events.size > ProbeOrder.HISTORY) events.remove(events.keys.first())
        spectrum = null
        return true
    }

    fun withdraw(origin: String) {
        withdrawn.add(origin)
        events.remove(origin)
        spectrum = null
    }

    private fun channel(view: View, key: String) = view.name + "/" + key

    private fun train(): LexemeSpectrum {
        val trainer = LexemeSpectrum.Trainer()
        cues.clear()
        for ((pair, winner) in events.values) for (view in View.values()) {
            if (!pair.separates(view)) continue
            for ((i, candidate) in pair.options.withIndex()) {
                val key = view to candidate.keys.getValue(view)
                cues[key] = (cues[key].orEmpty() + (winner == i)).takeLast(8)
            }
        }
        for ((key, votes) in cues) for (vote in votes)
            trainer.accept(listOf(context, channel(key.first, key.second), vote.toString()))
        return trainer.snapshot().also { spectrum = it }
    }

    private fun vote(view: View, key: String, strict: Boolean): Boolean? {
        val prediction = (spectrum ?: train()).predict(context, channel(view, key))
        if (prediction.contextLength != 2) return null
        if (!strict) return prediction.expected?.toBooleanStrictOrNull()
        val recent = cues.getValue(view to key).takeLast(3)
        return if (recent.size == 3) recent.distinct().singleOrNull() else null
    }

    // Два признака, полученные из одних наблюдений, не добавляют второй голос.
    fun suggest(pair: Pairing, label: String, views: List<View>, strict: Boolean = true): String? {
        if (label != context || pair.source != source || pair.origin in withdrawn) return null
        val directions = mutableSetOf<Int>()
        for (view in views) if (pair.separates(view)) {
            for ((i, candidate) in pair.options.withIndex()) {
                val accepted = vote(view, candidate.keys.getValue(view), strict) ?: continue
                directions.add(if (accepted) i else 1 - i)
            }
        }
        return directions.singleOrNull()?.let { pair.options[it].program.code }
    }

    // Q8 — траектория вычисления, не измерение скрытого слоя модели.
    fun nearest(pair: Pairing, label: String): String? {
        if (label != context || pair.source != source || pair.origin in withdrawn) return null
        val prior = events.values.map { (old, winner) ->
            CodePrototype.Example(old.origin, old.options[winner].path, compiled = false)
        }
        val scores = pair.options.map { CodePrototype.nearest(it.path, prior.asSequence())?.cosine ?: return null }
        if (scores[0] == scores[1]) return null
        return pair.options[if (scores[0] > scores[1]) 0 else 1].program.code
    }
}
