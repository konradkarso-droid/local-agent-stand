package com.uroboros.will.forge

import com.uroboros.will.tasks.ForgeDialogue

// Три библиотеки с потерянными вопросами из Transfer75. Проверяем каждый
// ответ своим вычислителем, без IntChain и без результатов поиска в эталоне.
private data class Part82(val a: Int, val b: Int, val clip: Boolean = false) {
    fun evaluate(x: Int): Int {
        val n = (a.toLong() * x + b).toInt()
        return if (clip) n.coerceIn(0, 100) else n
    }
}

fun main() {
    val books = listOf(
        listOf(Part82(13, -2, true), Part82(-3, 37), Part82(5, 6)),
        listOf(Part82(-21, -47), Part82(8, 23), Part82(-64, 13, true)),
        listOf(Part82(0, -7, true), Part82(-2, 1, true), Part82(-11, 6))
    )
    val lo = Int.MIN_VALUE
    val hi = Int.MAX_VALUE
    val batches = listOf(
        listOf(listOf(1, 3), listOf(-6, 8), listOf(0, 4), listOf(1, 3, -17)),
        listOf(listOf(-734500, 300000001, hi)),
        listOf(listOf(hi - 4, lo + 6), listOf(11, -11), listOf(-103, 1 shl 30))
    )
    val controls = listOf(lo, hi, -200, -7, 0, 1, 2, 77, 1 shl 29, 1 shl 30)
    val goal = "Напиши функцию по примерам"
    fun run(path: List<Part82>, x: Int) = path.fold(x) { v, p -> p.evaluate(v) }
    val totals = sortedMapOf<String, Int>()
    fun count(s: String) { totals[s] = totals.getOrDefault(s, 0) + 1 }
    for ((lib, book) in books.withIndex()) for (offset in book.indices) {
        val ops = book.drop(offset) + book.take(offset)
        val library = ops.mapIndexed { i, p ->
            IntFragment(i.toString(), "a".repeat(40), IntChain.compose(p.a, p.b, p.clip))
        }
        val triples = ops.flatMap { a -> ops.flatMap { b -> ops.map { c -> listOf(a, b, c) } } }
        for ((group, xs) in batches[lib].withIndex()) {
            val cases = triples.groupBy { path -> xs.map { run(path, it) } }
            for ((ys, paths) in cases) {
                if (paths.size < 2) continue
                val rows = xs.zip(ys).map { (x, y) -> IntExamples.Case(x, y) }
                for (first in xs.indices) {
                    val spec = IntExamples.Spec(goal, "", rows, emptyList())
                    val result = checkNotNull(ExampleSearch.from(spec, first = first, fragments = library))
                    if ((result.composition?.selection?.nodes ?: 0) <= 13) continue
                    val key = "$lib/$offset/$group/$first/" + ys.joinToString(",")
                    if (result.question == null) {
                        println("skip $key ${result.decision}")
                        count("skip.${result.decision}")
                        continue
                    }
                    fun walk(current: ExampleSearch.Result, open: List<IntExamples.Case>,
                             live: List<List<Part82>>, depth: Int) {
                        val x = checkNotNull(current.question).toInt()
                        val answers = live.groupBy { run(it, x) }
                        check(current.decision == ForgeCore.Decision.AMBIGUOUS && current.spent in 1..43)
                        check(current.program == null && current.stages == null)
                        check(open.none { it.input == x } && answers.size > 1)
                        count("ask.$depth")
                        for ((y, options) in answers) {
                            val more = open + IntExamples.Case(x, y)
                            val again = IntExamples.Spec(goal, "", more, emptyList())
                            val next = checkNotNull(ExampleSearch.from(again, first = first, fragments = library))
                            check(next.spent in 1..43)
                            if (next.decision == ForgeCore.Decision.UNIQUE) {
                                val plan = checkNotNull(next.stages)
                                check(plan.check(plan.code, again, false)?.matched == more.size)
                                val hidden = controls.filter { z -> more.none { it.input == z } }.map { t ->
                                    IntExamples.Case(t, options.map { run(it, t) }.distinct().single())
                                }
                                val full = IntExamples.Spec(goal, "", more, hidden)
                                check(plan.check(plan.code, full, true)?.matched == hidden.size)
                                val wrong = hidden.first().let { it.copy(expected = it.expected + 1) }
                                val changed = IntExamples.Spec(goal, "", more, listOf(wrong))
                                check(plan.check(plan.code, changed, true)?.matched == 0)
                                val replay = ExampleSearch.from(changed, first = first, fragments = library)
                                check(replay?.stages?.code == plan.code)

                                // В обычном диалоге нет номера первой строки. Ставим её
                                // первой и проходим весь обмен до отдельного подтверждения.
                                val ordered = rows.toMutableList().apply { add(0, removeAt(first)) }
                                val chat = ForgeDialogue { library }
                                val shown = ordered.joinToString { "${it.input} → ${it.expected}" }
                                var reply = checkNotNull(chat.receive("$goal: $shown", true))
                                for ((input, expected) in more.drop(rows.size)) {
                                    check(reply.task == null && "для числа $input?" in reply.message) {
                                        "$key $input ${reply.message}"
                                    }
                                    reply = checkNotNull(chat.receive(expected.toString(), false))
                                }
                                val control = (-7..5).first { t -> more.none { it.input == t } }
                                check("для числа $control?" in reply.message && reply.task == null)
                                val answer = options.map { run(it, control) }.distinct().single()
                                val approved = checkNotNull(chat.receive(answer.toString(), false)?.task)
                                val task = checkNotNull(TaskExamples.parse(approved))
                                check(task.count == more.size && task.controlCount == 1)
                                check(ExampleSearch.from(task, fragments = library)?.stages?.code == plan.code)
                                check(plan.check(plan.code, task, true)?.matched == 1)
                                count("dialogue")
                            } else {
                                check(next.program == null && next.stages == null)
                                check(next.decision != ForgeCore.Decision.EXHAUSTED)
                            }
                            count("reply.$depth.${next.decision}")
                            println("reply $key $depth $x $y ${current.spent} ${next.decision} ${next.spent} ${next.question}")
                            if (next.question != null) walk(next, more, options, depth + 1)
                        }
                    }
                    walk(result, rows, paths, 1)
                }
            }
        }
    }
    println(totals)
}
