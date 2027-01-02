package com.uroboros.will.forge

import com.uroboros.memory.Layer
import com.uroboros.memory.SourceKind
import com.uroboros.memory.Sticker
import com.uroboros.memory.dream.DreamWeaver
import com.uroboros.will.forge.Panel156 as P
import com.uroboros.will.forge.Panel165 as Study
import com.uroboros.will.forge.Signals164.Example
import com.uroboros.will.forge.Signals164.Pairing

private fun bridge183(vararg texts: String): String? {
    val directory = listOf("блокнот", "мастерская", "кораблик") + texts
    val entries = directory.mapIndexed { i, text ->
        Sticker(id = i + 1L, content = text, createdAt = (i + 1L) * 3600000L,
            source = SourceKind.USER_STATED.name, layer = Layer.GREEN.name)
    }
    return DreamWeaver.weave(entries, plotWords = null).dreams
        .filter { it.kind == DreamWeaver.Kind.BRIDGE && it.recordIds.first() == 1L }
        .mapNotNull { Study.labels.getOrNull(it.recordIds.last().toInt() - 2) }
        .distinct().singleOrNull()
}

// Ключ без цели, констант и метки задачи. Перестановка предложений его не меняет.
private fun shape183(pair: Pairing) = pair.options.map { variant ->
    checkNotNull(variant.program.steps).joinToString(",") { it.op.name }
}.sorted().joinToString("|")

private enum class Mode183 { BRIDGE, ONE, EACH, DOUBLE }
private class Transfer183(private val books: Map<String, Links165>) {
    fun advice(label: String?, pair: Pairing) = label?.let { books.getValue(it).suggest(pair, it, Study.all) }

    class Review {
        var questions = 0
        var predictions = 0
        val labels = mutableMapOf<String, String?>()
    }

    // Прямой ответ и проверку текста даёт испытатель. Разметка экзамена здесь недоступна.
    fun prepare(bridge: String?, mode: Mode183, probes: List<Pairing>,
                ask: (Pairing, Question168) -> Question168.Button?,
                verify: (Pairing, String) -> Boolean): Review {
        val review = Review()
        if (bridge !in books) return review
        if (mode == Mode183.BRIDGE) {
            review.labels["all"] = bridge
            return review
        }
        val candidates = books.keys.sortedBy { it != bridge }
        val groups = probes.groupBy { if (mode == Mode183.ONE) "all" else shape183(it) }
        val budget = ForgeCore.Profile.MOBILE.budget
        for ((key, group) in groups) {
            val seen = mutableSetOf<String>()
            fun confirm(): String? {
                val predictions = mutableMapOf<String, String?>()
                val probe = ForgeQuestions.separate(candidates, group.filter { it.origin !in seen },
                    budget = budget - review.predictions) { context, p ->
                    review.predictions++
                    advice(context, p).also { predictions[context] = it }
                } ?: return null
                seen.add(probe.origin)
                val question = Question168(probe)
                review.questions++
                val text = question.resolve(probe, ask(probe, question)) ?: return null
                if (!verify(probe, text)) return null
                return candidates.singleOrNull { predictions[it] == text }
            }
            val first = confirm()
            review.labels[key] = if (first != null && mode == Mode183.DOUBLE && confirm() != first) null else first
        }
        return review
    }
}

private enum class Policy183 { LEFT, RIGHT, MIXED, REVERSED, SILENT, FOREIGN, FAILED }

fun main() {
    val data = Signals164.Corpus()
    val engine = Transfer183(Study.labels.associateWith { Study.book(it, data.school) })
    val left = bridge183("блокнот мастерская")
    val right = bridge183("блокнот кораблик")
    check(left == Study.labels.first() && right == Study.labels.last())
    check(bridge183("блокнот мастерская", "блокнот кораблик") == null)
    // Новый промежуток между панелями. Книга остаётся обученной только на 13 парах.
    val tasks = P.Kind.values().flatMap { kind ->
        (0 until 16).map { i ->
            val a = 24 + i % 8
            P.Task(kind, a, 3 + i / 8, 2 * a + 1 + (7 * i) % 9, "probe")
        }
    }
    val fixtures = tasks.mapNotNull { task ->
        Signals164.collect(listOf(task)).singleOrNull()?.let { it.pair.origin to (it to task) }
    }
    val byId = fixtures.toMap()
    val probes = fixtures.map { it.second.first.pair }
    check(fixtures.size == byId.size && (data.school + data.test).none { it.pair.origin in byId })
    val keys = probes.map(::shape183).distinct().sorted()
    check(probes.size == 37 && data.test.size == 207)
    check(keys.size == 3 && probes.all { shape183(it) == shape183(it.reverse()) })
    println("probes=" + probes.size + " groups=" + probes.groupingBy(::shape183).eachCount())
    println("exam=" + data.test.groupingBy { shape183(it.pair) }.eachCount())
    val absent = engine.prepare(null, Mode183.EACH, probes, { _, _ -> error("asked") }, { _, _ -> false })
    check(absent.questions == 0 && absent.labels.isEmpty())
    for (policy in Policy183.values()) for (link in listOf(left, right)) for (mode in Mode183.values()) {
        fun target(e: Example, exam: Boolean): String {
            val alternate = when (policy) {
                Policy183.RIGHT -> true
                Policy183.MIXED -> shape183(e.pair) == keys.first()
                Policy183.REVERSED -> exam
                else -> false
            }
            return if (alternate) Study.alternate(e) else e.target
        }
        val review = engine.prepare(link, mode, probes, { pair, question ->
            val expected = target(byId.getValue(pair.origin).first, false)
            when (policy) {
                Policy183.SILENT -> null
                Policy183.FOREIGN -> simulate168(pair, Question168(pair), expected)
                else -> simulate168(pair, question, expected)
            }
        }, { pair, text ->
            val t = byId.getValue(pair.origin).second
            policy != Policy183.FAILED && Correction144.fits(text, t.cases(P.audit))
        })
        val score = Study.Score()
        for (e in data.test) {
            val key = if (mode == Mode183.EACH || mode == Mode183.DOUBLE) shape183(e.pair) else "all"
            val label = review.labels[key]
            val suggestion = engine.advice(label, e.pair)
            check(suggestion == engine.advice(label, e.pair.reverse()))
            score.add(suggestion, target(e, true))
        }
        println("$policy $link $mode questions=" + review.questions +
            " forecasts=" + review.predictions + " advice=$score")
        check(review.predictions <= ForgeCore.Profile.MOBILE.budget)
        check(score.right + score.wrong + score.silent == data.test.size)
        if (mode != Mode183.BRIDGE) when (policy) {
            Policy183.SILENT, Policy183.FOREIGN, Policy183.FAILED -> check(score.silent == data.test.size)
            Policy183.LEFT, Policy183.RIGHT -> check(score.right == data.test.size)
            Policy183.MIXED -> if (mode == Mode183.ONE) check(score.wrong == 96) else check(score.right == data.test.size)
            Policy183.REVERSED -> check(score.wrong == data.test.size)
        }
    }
}
