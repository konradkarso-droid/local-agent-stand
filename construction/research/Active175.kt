package com.uroboros.will.forge

import com.uroboros.will.forge.Contrast172.Label
import com.uroboros.will.forge.Panel171 as P
import com.uroboros.will.forge.Signals164.Pairing

internal object Active175 {
    // Здесь проверяем ответ испытателя на числах. Реальная компиляция отдельно в R174.
    fun checked(t: P.Task, code: String, reference: (Int) -> Int): Label {
        val scope = "local"
        val q = checkNotNull(Consent174.start(t.trial, scope))
        val answer = q.reply(t.trial, scope, q.simulate(code)).single()
        val audit = Panel156.audit.map { IntExamples.Case(it, reference(it)) }
        val ok = Correction144.fits(answer, audit)
        return checkNotNull(q.finish(t.trial, answer, ok)?.lesson)
    }

    // Два возможных смысла. Сначала оба указывают на одну программу.
    // Флаги и формула желаемого ответа остаются у испытателя.
    class Item(val task: P.Task, private val total: Int, private val cap: Int, val changed: Boolean) {
        fun wanted(reserve: Boolean) = task.answer(reserve && changed)
        fun ask(reserve: Boolean) = checked(task, wanted(reserve)) { x -> minOf(x + total, cap) }
    }

    fun series(): List<Item> {
        val random = kotlin.random.Random(175)
        return List(84) { i ->
            val a = 145 + i
            val b = a * 2 + 7
            val shift = random.nextInt(1, 8) * (if (random.nextBoolean()) 1 else -1)
            val split = i >= 24
            val cap = 500 + b - if (split) shift else 0
            val task = P.make(if (i < 36) "example" else "newInput", a, b, shift, cap,
                IntChain.Op.ADD, random.nextBoolean())
            Item(task, a + b, cap, split)
        }.also { rows -> check(rows.distinctBy { it.task.pair.origin }.size == rows.size) }
    }

    class Session(private val labels: MutableList<Label>) {
        var predictions = 0
            private set
        var evaluations = 0
            private set
        val asked = mutableListOf<Int>()
        var model = fit()
            private set

        private fun fit(): Contrast172.Model {
            val current = checkNotNull(Contrast172.learn(labels))
            evaluations += current.evaluations
            return current
        }

        // Как R39 и R170, ищем первый разделяющий вопрос. Эквивалентные
        // записи одной идеи не получают преимущества за число голосов.
        fun choose(pool: List<Pairing>, active: Boolean): Int? {
            if (model.rules.isEmpty()) return null
            return pool.indices.firstOrNull { i ->
                if (i in asked) false else if (!active) true else {
                    val votes = model.votes(pool[i])
                    predictions += votes.size
                    votes.distinct().size > 1
                }
            }
        }

        fun observe(index: Int, label: Label) {
            check(index !in asked)
            asked.add(index)
            labels.add(label)
            model = fit()
        }
    }
}

fun main() {
    val rows = Active175.series()
    val pool = rows.subList(12, 36)
    val test = rows.drop(36)
    val pairs = pool.map { it.task.pair }
    for (reserve in listOf(false, true)) for (active in listOf(false, true)) {
        val initial = rows.take(12).map { it.ask(reserve) }.toMutableList()
        val session = Active175.Session(initial)
        val before = session.model.rules.size
        while (session.asked.size < 3) {
            val i = session.choose(pairs, active) ?: break
            session.observe(i, pool[i].ask(reserve))
        }
        val score = Panel165.Score()
        for (row in test) score.add(session.model.advise(row.task.pair), row.wanted(reserve))
        println("reserve=$reserve active=$active rules=$before->" + session.model.rules.size +
            " questions=" + session.asked.map { it + 1 } + " lookups=" + session.predictions +
            " eval=" + session.evaluations + " test=$score")
    }
}
