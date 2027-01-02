package com.uroboros.will.forge

import com.uroboros.memory.Layer
import com.uroboros.memory.SourceKind
import com.uroboros.memory.Sticker
import com.uroboros.memory.dream.DreamWeaver
import com.uroboros.will.forge.Panel165 as Study
import com.uroboros.will.forge.Signals164.Example

// Связь между псевдонимами контекста в одном эксперименте. Личных записей нет.
private fun note(id: Long, text: String, hidden: Boolean = false) =
    Sticker(id = id, content = text, createdAt = id * 3600000L, source = SourceKind.USER_STATED.name,
        layer = Layer.GREEN.name, reviewPending = hidden)

private val desks = mapOf(2L to Study.labels[0], 3L to Study.labels[1])
private val directory = listOf(note(1, "блокнот"), note(2, "мастерская"), note(3, "кораблик"))

private fun lookup(notes: List<Sticker>): String? {
    val night = DreamWeaver.weave(notes, plotWords = null)
    val links = night.dreams.filter { it.kind == DreamWeaver.Kind.BRIDGE && it.recordIds.first() == 1L }
    return links.mapNotNull { desks[it.recordIds.last()] }.distinct().singleOrNull()
}

private fun evaluate(name: String, more: List<Sticker>, test: List<Example>, books: Map<String, Links165>) {
    val records = directory + more
    val link = lookup(records)
    check(link == lookup(records.reversed()))
    val score = Study.Score()
    for (e in test) score.add(link?.let { books.getValue(it).suggest(e.pair, it, Study.all) }, e.target)
    println("$name link=$link advice=$score")
}

fun main() {
    val c = Signals164.Corpus()
    val books = Study.labels.associateWith { Study.book(it, c.school) }
    val left = note(4, "блокнот мастерская")
    val right = note(5, "блокнот кораблик")
    val cases = mapOf(
        "absent" to emptyList(),
        "one" to listOf(left),
        "repeat" to listOf(left, note(6, left.content)),
        "conflict" to listOf(left, right),
        "hidden" to listOf(note(4, left.content, hidden = true)),
        "long" to listOf(note(4, left.content + " яблоко радуга закат рисунок кисточка тетрадь зеркало")),
        "swapped" to listOf(right)
    )
    for ((name, more) in cases) evaluate(name, more, c.test, books)
    // У двух крайних записей общий префикс слова. Для BRIDGE они не отдельные концы.
    check(lookup(listOf(note(1, "мастер"), note(2, "мастерская"), left)) == null)
    check(lookup(directory + left) == Study.labels[0])
    check(lookup(directory + listOf(left, right)) == null)
    check(lookup(directory + right) == Study.labels[1])
    check(lookup(directory + cases.getValue("hidden")) == null)
    check(lookup(directory + cases.getValue("long")) == null)
}
