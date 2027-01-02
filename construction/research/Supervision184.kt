package com.uroboros.will.forge

import com.uroboros.will.forge.ForkReview.Goal
import com.uroboros.will.forge.ForkReview.Mode
import com.uroboros.will.forge.StepPreference.Choice

// Вся история в одной просьбе. Порядок вариантов чередуется.
// Ни цель испытателя, ни ответы контроля в поиск вопроса не поступают.
private object Supervision184 {
    private fun add(a: Int, b: Int) = checkNotNull(ForkReview.sum(a, b))

    class Fork(val amount: Int, a: Int, b: Int) {
        val goal = Goal(Mode.CREATE, amount)
        val options = listOf(add(a, amount - a), add(b, amount - b)).let {
            if (amount % 2 == 0) it else it.reversed()
        }

        init {
            check(a != b && options.all { ForkReview.verify(goal, it, it.code) })
        }

        fun pair(i: Int) = Choice(options[i], options[1 - i])
        fun hint(rows: List<Choice>) = StepPreference.suggest(rows, options)

        // Испытатель. Оба замысла выбирают ровно одну запись в каждой паре.
        fun owner(other: Boolean) = options.indices.single { i ->
            val (x, y) = options[i].steps
            if (other) y.n != 120 else x.n < y.n
        }

        // Имитация проверки выбранного текста, без компилятора и архива.
        fun lesson(index: Int?, text: String): Choice? {
            if (index == null || index !in options.indices) return null
            return pair(index).takeIf { ForkReview.verify(goal, it.kept, text) }
        }

        fun ask(other: Boolean): Choice {
            val i = owner(other)
            return checkNotNull(lesson(i, options[i].code))
        }
    }

    private fun aligned(t: Int) = Fork(t, if (t % 2 == 0) 40 else 130, t - 120)
    private fun split(t: Int) = Fork(t, t - 120, t - t / 3)
    private val history = (280..286).map { aligned(it).ask(false) }
    private val pool = (287..289).map(::aligned) + (232..235).map(::split)
    private val test = (181..228).map(::split)

    // Пустая подсказка сама по себе не доказывает спор. Проверяем, что два
    // возможных ответа дают разные подсказки хотя бы на одной другой паре.
    // Обе пробные истории после проверки выбрасываем.
    private fun question(rows: List<Choice>, probes: List<Fork>): Fork? {
        if (rows.size >= StepPreference.size.last) return null
        return probes.firstOrNull { f ->
            val hint = f.hint(rows) ?: return@firstOrNull false
            if (hint.option != null || hint.alternatives == 0) return@firstOrNull false
            val branches = f.options.indices.map { rows + f.pair(it) }
            ForgeQuestions.separate(branches, probes, setOf(f)) { trial, probe ->
                probe.hint(trial)?.option
            } != null
        }
    }

    private fun viaRequest(f: Fork, rows: List<Choice>): Int? {
        fun IntChain.fields() = steps.joinToString("+") { it.n.toString() }
        val text = "Создай функцию, прибавь " + f.amount + " в два шага. Варианты: " +
            f.options.joinToString(" или ") { it.fields() } + ". Прежний выбор: " +
            rows.joinToString(", ") { it.kept.fields() + " вместо " + it.declined.fields() }
        val result = checkNotNull(ForkRequest.review(text))
        check(result.proposal?.steps == f.options.first().steps)
        return result.hint?.option
    }

    private fun boundaries(f: Fork) {
        val x = f.options.first()
        val y = f.options.last()
        check(f.lesson(null, x.code) == null && f.lesson(2, x.code) == null)
        check(f.lesson(0, y.code) == null && f.lesson(0, x.code + " ") == null)
        check(f.hint(history.take(2)) == null)
        check(f.hint(history + history.first()) == null)
        check(f.hint(history + f.ask(false)) == null)
        check(question(history, listOf(f)) == null)
        check(question(history, pool.take(3)) == null)
        val g = f.goal
        val both = ForkReview.decide(g, f.options, history)
        check(both.hint?.option == null && both.proposal?.steps == x.steps)
        val third = ForkReview.decide(g.copy(first = 17), f.options, history)
        check(third.hint == null && third.proposal?.steps == add(17, f.amount - 17).steps)
        check(ForkReview.decide(g.copy(equal = true, first = 17), f.options).proposal == null)
        for (mode in listOf(Mode.ORIGINAL, Mode.ANALYSE, Mode.UNKNOWN)) {
            val result = ForkReview.decide(g.copy(mode = mode), f.options, history)
            check(result.proposal == null && result.hint == null)
        }
        check(ForkReview.decide(g, f.options, history, selected = true).proposal == null)
    }

    data class Score(val right: Int, val wrong: Int, val silent: Int, val asked: Int)

    // Держим историю неизменной. После опровержения прерываем перенос.
    private fun replay(advice: List<Int?>, owner: Boolean, period: Int = 0,
                       changed: IntRange = IntRange.EMPTY): Score {
        var right = 0
        var wrong = 0
        var asked = 0
        var active = true
        for ((i, f) in test.withIndex()) {
            if (!active) break
            val expected = owner xor (i + 1 in changed)
            val index = advice[i]
            if (period > 0 && i % period == 0) {
                val answer = f.ask(expected)
                asked++
                if (f.options.getOrNull(index ?: -1) != answer.kept) active = false
            } else if (index != null) {
                if (index == f.owner(expected)) right++ else wrong++
            }
        }
        return Score(right, wrong, test.size - right - wrong - asked, asked)
    }

    fun run() {
        val f = checkNotNull(question(history, pool))
        check(pool.indexOf(f) == 3)
        boundaries(f)
        val cold = test.map { it.hint(history)?.option }
        check(cold.all { it == null })
        for (other in listOf(false, true)) {
            val first = history + pool.take(3).map { it.ask(other) }
            check(test.all { it.hint(first)?.option == null })
            val active = history + f.ask(other)
            val conflict = active + pool[4].ask(!other)
            check(test.all { it.hint(conflict)?.alternatives == 0 })
            val advice = test.map { viaRequest(it, active) }
            check(advice == test.map { it.hint(active)?.option })
            // Неизвестное условие. При кратности пяти испытатель меняет
            // выбор. В семи исходных парах правила и так совпадают.
            check(f.amount % 5 != 0)
            val unseen = test.indices.count { i ->
                val t = test[i]
                advice[i] != t.owner(other xor (t.amount % 5 == 0))
            }
            check(unseen == 9)
            // Та же оговорка, те же пары. Меняется только порядок вопросов.
            val rotated = pool.take(3) + pool.drop(3).reversed()
            val alternate = checkNotNull(question(history, rotated))
            check(alternate.amount == 235)
            val rotatedHistory = history + alternate.ask(!other)
            val reversed = test.map { viaRequest(it, rotatedHistory) }
            check(reversed.all { it != null })
            val missed = test.indices.count { i ->
                val t = test[i]
                reversed[i] != t.owner(other xor (t.amount % 5 == 0))
            }
            check(missed == 39)
            val checked = rotatedHistory + f.ask(other)
            check(test.all { it.hint(checked)?.alternatives == 0 })
            println("alternate=" + alternate.amount + " wrong=$missed after second check silent=48")
            check(replay(advice, other) == Score(48, 0, 0, 0))
            check(replay(advice, other, 8) == Score(42, 0, 0, 6))
            check(replay(advice, other, 0, 13..48) == Score(12, 36, 0, 0))
            check(replay(advice, other, 8, 13..48) == Score(10, 4, 31, 3))
            check(replay(advice, other, 8, 13..16) == Score(38, 4, 0, 6))
            check(replay(advice, other, 1, 13..16) == Score(0, 0, 35, 13))
            println("other=$other before=0/0/48 first3=0/0/48 ask=4 after=48/0/0 conflict=0/0/48 unseenWrong=$unseen")
            for (period in listOf(4, 8)) for (length in listOf(1, 4, 8)) {
                val starts = 1..(test.size - length + 1)
                val scores = starts.map { replay(advice, other, period, it until it + length) }
                val skipped = scores.count { it.wrong == length }
                val max = scores.maxOf { it.wrong }
                check(max == minOf(length, period - 1))
                check(skipped == (test.size / period) * maxOf(0, period - length))
                println("period=$period shift=$length missed=$skipped/" + scores.size + " maxWrong=$max")
            }
        }
    }
}

fun main() = Supervision184.run()
