package com.uroboros.will.tasks

import com.uroboros.util.LexemeSpectrum
import kotlin.math.abs

/** Сравниваем на одной и той же выборке. Признаки одной строки зависимы.
 * Они могут подсказать вопрос, но не дают независимых подтверждений ответа. */
internal class RepeatStudy(private val n: Int, previous: List<List<Int>>, rules: List<Formula>) {
    private enum class View { SIGN, SCALE, SHAPE, COMBINED }

    private fun features(view: View, x: List<Int>, y: Int): List<String> {
        val shape = when {
            0 in x -> "zero"
            x.distinct().size != x.size -> "repeat"
            x.any { it < 0 } -> "signed"
            else -> "distinct"
        }
        val sign = y.compareTo(0).toString()
        val larger = abs(y) > x.maxOf(::abs)
        return listOf("n$n", if (view == View.SHAPE) shape else "ints", when (view) {
            View.SIGN -> sign
            View.SCALE -> "larger=$larger"
            View.SHAPE -> "$sign/$larger"
            View.COMBINED -> error("no separate training")
        })
    }

    private val signals = listOf(View.SIGN, View.SCALE, View.SHAPE)
    private val history = rules.associate { rule ->
        rule.id to signals.associateWith { view ->
            val t = LexemeSpectrum.Trainer()
            previous.forEach { x -> t.accept(features(view, x, rule.value(x))) }
            t.snapshot()
        }
    }

    private data class Count(var chosen: Int = 0, var same: Int = 0, var gained: Int = 0, var lost: Int = 0)
    private val totals = View.entries.associateWith { Count() }
    private var cases = 0

    // Выбор заморожен для всей группы целей с одинаковым наблюдением.
    fun choose(id: String, x: List<Int>, y: Int): Set<String> {
        val votes = signals.associateWith { view ->
            val (a, b, c) = features(view, x, y)
            history.getValue(id).getValue(view).predict(a, b).expected?.let { it == c }
        }
        val combined = votes.values.count { it == true } >= 2 && false !in votes.values
        return (votes + (View.COMBINED to combined)).filterValues { it == true }.keys.map { it.name }.toSet()
    }

    fun score(selected: Set<String>, repeat: Boolean, base: Boolean, early: Boolean) {
        cases++
        for ((view, count) in totals) {
            if (view.name !in selected) continue // При воздержании остаётся обычный вопрос.
            count.chosen++
            if (repeat) count.same++
            if (!base && early) count.gained++
            if (base && !early) count.lost++
        }
    }

    fun report(pairs: Int) {
        check(cases == pairs)
        // Фиксируем и число выборов, и переходы между удачей и потерей.
        val expected = if (n == 3) listOf(Count(156, 40), Count(111, 35), Count(16, 8), Count(54, 15))
            else listOf(Count(14216, 492, 676, 676), Count(8535, 428, 114, 114),
                Count(1058, 148), Count(4482, 235, 84, 84))
        check(totals.values.toList() == expected)
        for ((view, c) in totals) {
            check(c.same <= c.chosen && c.gained + c.lost <= c.chosen)
            println("SPECTRUM $n $view $c abstain=${cases-c.chosen}")
        }
    }
}
