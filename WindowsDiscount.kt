package com.uroboros.will.tasks

import com.uroboros.calculator.Discount
import com.uroboros.calculator.Threshold
import java.util.BitSet

/** Границы, которые умеет проверять и сохранять готовое окно. */
private const val LOW = -99
private const val HIGH = 100
private const val SIDE = HIGH - LOW + 1

internal class DiscountTerms private constructor(
    val first: Axis, val second: Axis, val amount: Int
) {
    // x ≤ b равносильно −x ≥ −b. Отражение работает в обе стороны.
    class Axis(val index: Int, private val maximum: Boolean, limit: Int?) {
        fun reflect(n: Int) = if (maximum) -n else n
        val known = limit?.let(::reflect)
        fun input(row: Example) = reflect(row.inputs[index])
        fun bound(n: Int) = Threshold(index, reflect(n), maximum)
    }

    fun discount(x: Int, y: Int) = Discount(first.bound(x), second.bound(y), amount)
    val fixed = if (first.known != null && second.known != null) discount(first.known, second.known) else null

    /** В каждой строке базовая формула либо даёт итог сразу, либо даёт итог плюс скидку.
     * Для фиксированного первого порога эти сведения задают интервал вторых порогов.
     * Одна и та же пара у разных формул даёт один вариант ответа. */
    fun possible(open: List<Example>): DiscountChoices {
        val pairs = BitSet(SIDE * SIDE)
        for (rule in Formula.all(3)) {
            val active = mutableListOf<Example>()
            val inactive = mutableListOf<Example>()
            var fits = true
            for (row in open) {
                val before = row.expected.toLong() + amount
                when {
                    rule.agrees(row) -> inactive.add(row)
                    before <= Int.MAX_VALUE && rule.agrees(row.copy(expected = before.toInt())) -> active.add(row)
                    else -> { fits = false; break }
                }
            }
            if (!fits) continue
            val maxFirst = minOf(first.known ?: HIGH, active.minOfOrNull(first::input) ?: HIGH)
            val maxSecond = minOf(second.known ?: HIGH, active.minOfOrNull(second::input) ?: HIGH)
            for (a in (first.known ?: LOW)..maxFirst) {
                var minSecond = second.known ?: LOW
                for (row in inactive) {
                    if (first.input(row) >= a) minSecond = maxOf(minSecond, second.input(row) + 1)
                }
                if (minSecond <= maxSecond) {
                    val offset = (a - LOW) * SIDE
                    pairs.set(offset + minSecond - LOW, offset + maxSecond - LOW + 1)
                }
            }
        }
        return DiscountChoices(this, pairs)
    }

    companion object {
        private val syntax = Regex(
            """скидка\s+([0-9]{1,3})\s+если\s+([\p{L}0-9_]+)\s*(>=|≥|<=|≤)\s*(-?[0-9]{1,3}|\?)""" +
            """\s+и\s+([\p{L}0-9_]+)\s*(>=|≥|<=|≤)\s*(-?[0-9]{1,3}|\?)""", RegexOption.IGNORE_CASE)

        fun parse(text: String, names: List<String>): DiscountTerms? {
            val (value, a, signA, x, b, signB, y) = syntax.matchEntire(text.trim())?.destructured ?: return null
            val first = names.indexOfFirst { it.equals(a, ignoreCase = true) }
            val second = names.indexOfFirst { it.equals(b, ignoreCase = true) }
            if (first !in 0..2 || second !in 0..2 || first == second || value.toInt() !in 1..100) return null
            val left = Axis(first, signA == "<=" || signA == "≤", x.toIntOrNull())
            val right = Axis(second, signB == "<=" || signB == "≤", y.toIntOrNull())
            if (listOfNotNull(left.known, right.known).any { it !in LOW..HIGH }) return null
            return DiscountTerms(left, right, value.toInt())
        }
    }
}

/** Как в R03, сравниваем разбиения по одному условию и по обоим вместе.
 * Нет доступа к ответам контрольных строк или разрешению на запуск. */
internal class DiscountChoices(
    val terms: DiscountTerms, private val pairs: BitSet, val previous: DiscountChoices? = null
) {
    val size = pairs.cardinality()

    fun single(): Discount {
        check(size == 1)
        val index = pairs.nextSetBit(0)
        return terms.discount(LOW + index / SIDE, LOW + index % SIDE)
    }

    data class Question(val x: Int, val y: Int)

    fun prompt(names: List<String>): String {
        val (x, y) = question
        val left = "${names[terms.first.index]} = ${terms.first.reflect(x)}"
        val right = "${names[terms.second.index]} = ${terms.second.reflect(y)}"
        return when {
            y == HIGH -> "Если $left, условие по этой величине уже выполнено?"
            x == HIGH -> "Если $right, условие по этой величине уже выполнено?"
            else -> "Если $left и $right, действует скидка?"
        }
    }

    // Сумма по прямоугольнику до (x, y) — число ответов «да».
    // При равном делении проще спросить об одном пороге.
    val question: Question by lazy {
        check(size > 1)
        val columns = IntArray(SIDE)
        var best = size
        var pick: Question? = null
        var simple = false
        for (a in 0 until SIDE) {
            var yes = 0
            for (b in 0 until SIDE) {
                if (pairs[a * SIDE + b]) columns[b]++
                yes += columns[b]
                if (yes == 0 || yes == size) continue
                val worst = maxOf(yes, size - yes)
                val one = a == SIDE - 1 || b == SIDE - 1
                if (worst < best || (worst == best && one && !simple)) {
                    pick = Question(a + LOW, b + LOW)
                    simple = one
                    best = worst
                }
            }
        }
        checkNotNull(pick)
    }

    fun answer(yes: Boolean): DiscountChoices {
        val q = question
        val next = BitSet(SIDE * SIDE)
        var index = pairs.nextSetBit(0)
        while (index >= 0) {
            val matches = LOW + index / SIDE <= q.x && LOW + index % SIDE <= q.y
            if (matches == yes) next.set(index)
            index = pairs.nextSetBit(index + 1)
        }
        return DiscountChoices(terms, next, this).also { check(it.size in 1 until size) }
    }
}
