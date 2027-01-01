package com.uroboros.will.forge

import com.uroboros.will.tasks.ForgeDialogue
import kotlin.random.Random

// Независимый эталон. Перенос в Int выполняется до ограничения.
private data class Rule85(val m: Int, val b: Int, val clip: Boolean) {
    fun output(x: Int): Int {
        val n = (m.toLong() * x + b).toInt()
        return if (clip) minOf(100, maxOf(0, n)) else n
    }
}

private val catalogue85 = (-3..5).filter { it != 0 }.flatMap { m ->
    (-5..5).flatMap { b -> listOf(Rule85(m, b, false), Rule85(m, b, true)) }
}

private typealias Row85 = IntExamples.Case
private const val goal85 = "Напиши функцию по примерам"
private val held85 = listOf(Int.MIN_VALUE, -103, -17, -11, -7, 0, 1, 11, 99, 101, 109, Int.MAX_VALUE)

private fun requests85() = sequence {
    fun pairs(x: List<Int>, vararg y: Int) = x.zip(y.toList()).map { (a, b) -> Row85(a, b) }
    yield(pairs(listOf(0, -23), 0, 0))
    yield(pairs(listOf(Int.MAX_VALUE - 3, 5), 0, 0))
    for (a in listOf(0, 100)) yield(pairs(listOf(-45, 99), a, 100 - a))
    val limits = listOf(Int.MIN_VALUE + 3, Int.MAX_VALUE - 3, 1)
    for (k in 2..3) yield(pairs(limits, 0, 0, k))
    for (k in 0..7) yield(pairs(limits, 0, 100, k))
    for (k in 0..2) yield(pairs(limits, 100, 0, k))
    yield(pairs(listOf(-101, 27, -2), 0, 100, 0))
    for (a in listOf(0, 100)) yield(pairs(listOf(1234, -1234, 101), a, 100 - a, a))
    for (a in listOf(0, 100)) yield(pairs(listOf(0, 1 shl 28, -78, Int.MAX_VALUE), 0, 100, 0, a))
}

private fun matches85(rows: List<Row85>) = catalogue85.filter { r ->
    rows.all { r.output(it.input) == it.expected }
}

private fun check85(result: IntSearch.Result, rows: List<Row85>, live: List<Rule85>, budget: Int) {
    val question = result.meeting.question
    check(result.spent in 0..budget)
    check(result.meeting.trial.candidates <= live.size)
    if (result.decision != ForgeCore.Decision.BUDGET) {
        check(live.size == result.meeting.trial.candidates) { "$budget $rows $live $result" }
    }
    if (result.decision != ForgeCore.Decision.UNIQUE) check(result.chain == null)
    if (question != null) {
        check(result.decision == ForgeCore.Decision.AMBIGUOUS)
        check(rows.none { it.input == question } && live.map { it.output(question) }.distinct().size > 1)
    }
    when (result.decision) {
        ForgeCore.Decision.EXHAUSTED -> check(live.isEmpty())
        ForgeCore.Decision.UNIQUE -> {
            val oracle = live.single()
            val chain = checkNotNull(result.chain)
            for (x in held85) check(chain.apply(x) == oracle.output(x))
        }
        ForgeCore.Decision.AMBIGUOUS -> check(live.size >= 2)
        ForgeCore.Decision.BUDGET -> Unit
    }
}

private fun sweep85() {
    val random = Random(8501)
    // 0, 7 и 13 соответствуют отсутствию библиотеки и цене полного
    // обхода пар из двух и трёх частей. Проверяем также приоритет ошибки.
    var bounded = 0
    fun run(label: String, rows: List<Row85>, allBudgets: Boolean) {
        val live = matches85(rows)
        for (price in listOf(0, 7, 13)) for (first in listOf(null, rows.lastIndex)) {
            val id = "$label/$price/$first"
            val r = IntSearch.find(rows, first = first, pairCost = price)
            check85(r, rows, live, 43)
            println("case $id ${r.decision} ${r.spent}")
            r.meeting.question?.let { println("ask $id $it") }
            r.chain?.let { println("draft $id ${r.comparisons} ${it.code}") }
            if (allBudgets) for (budget in 0 until 43) {
                val partial = IntSearch.find(rows, budget, first, pairCost = price)
                check85(partial, rows, live, budget)
                bounded++
            }
        }
    }
    requests85().forEachIndexed { i, rows -> run("known/$i", rows, true) }
    repeat(7000) { i ->
        val xs = linkedSetOf<Int>()
        while (xs.size < 2 + i % 11) {
            val m = random.nextInt(1, 6)
            xs += when (random.nextInt(5)) {
                0 -> Int.MIN_VALUE / m + random.nextInt(-8, 9)
                1 -> Int.MAX_VALUE / m + random.nextInt(-8, 9)
                2 -> random.nextInt()
                else -> random.nextInt(-130, 131)
            }
        }
        val rule = catalogue85.random(random)
        val rows = xs.map { x ->
            val y = when (i % 5) {
                0 -> if (random.nextBoolean()) 0 else 100
                1 -> rule.output(x).coerceIn(0, 100)
                2 -> if (x == xs.last()) rule.output(x) + 1 else rule.output(x)
                3 -> if (x == xs.first()) random.nextInt(1, 100) else if (random.nextBoolean()) 0 else 100
                else -> rule.output(x)
            }
            Row85(x, y)
        }
        run("fresh/$i", rows, i < 500)
    }
    check(bounded == 134676)
    System.err.println("smallBudgets=$bounded")
}

// В отдельную единицу компиляции идут только разрешённые формулы
// из этого же запуска. Ни путь к файлу, ни произвольный код не принимаются.
private fun emit85(programs: Map<Rule85, String>) {
    check(programs.keys == catalogue85.filter { it.clip }.toSet())
    programs.entries.forEachIndexed { index, (rule, code) ->
        check(code == IntChain.compose(rule.m, rule.b, rule.clip).code)
        println("object Sample$index { $code }")
    }
    println("fun main() {")
    println("    val inputs = listOf(${held85.joinToString()})")
    programs.keys.forEachIndexed { index, rule ->
        val results = held85.map(rule::output).joinToString()
        println("    check(inputs.map(Sample$index::transform) == listOf($results))")
    }
    println("    println(\"compiled=${programs.size} checks=${programs.size * held85.size}\")")
    println("}")
}

private fun dialogue85(compile: Boolean) {
    val programs = mutableMapOf<Rule85, String>()
    val fragments = listOf(13 to -2, -3 to 37, 5 to 6).mapIndexed { i, (a, b) ->
        IntFragment(i.toString(), "a".repeat(40), IntChain.compose(a, b, i == 0))
    }
    val totals = sortedMapOf<String, Int>()
    fun count(s: String) { totals[s] = totals.getOrDefault(s, 0) + 1 }
    requests85().forEachIndexed { index, rows ->
        val live = matches85(rows)
        check(live.isNotEmpty())
        for (width in listOf(0, 2, 3)) for (oracle in live) {
            val book = fragments.take(width)
            val chat = ForgeDialogue { book }
            val shown = rows.joinToString { "${it.input} → ${it.expected}" }
            var reply = checkNotNull(chat.receive("$goal85: $shown", true))
            val open = rows.toMutableList()
            var cost = 0
            val id = "$index/$width/${catalogue85.indexOf(oracle)}"
            while (true) {
                val task = IntExamples.Spec(goal85, "", open.toList(), emptyList())
                val result = checkNotNull(ExampleSearch.from(task, fragments = book))
                check(result.spent <= 43 && reply.task == null && result.composition == null)
                cost += result.spent
                val x = result.question?.toInt()
                if (x != null) {
                    check("для числа $x?" in reply.message && open.none { it.input == x })
                    val candidates = matches85(open)
                    check(candidates.map { it.output(x) }.distinct().size > 1 && result.program == null)
                    open += Row85(x, oracle.output(x))
                    check(matches85(open).size < candidates.size)
                    reply = checkNotNull(chat.receive(oracle.output(x).toString(), false))
                    continue
                }
                val program = result.program
                if (program == null) {
                    count(result.decision.name)
                    check(!compile)
                    println("stop $id ${result.decision} $cost")
                    break
                }
                check(matches85(open).single() == oracle)
                val control = (-7..5).first { n -> open.none { it.input == n } }
                check("для числа $control?" in reply.message)
                val y = oracle.output(control)
                val confirmed = checkNotNull(chat.receive(y.toString(), false)?.task)
                val spec = TaskExamples.parse(confirmed) as IntExamples.Spec
                check(spec.examples == open && spec.controls == listOf(Row85(control, y)))
                check(spec.check(program.code, false)?.matched == open.size)
                check(spec.check(program.code, true)?.matched == 1)
                val bad = IntExamples.Spec(goal85, "", open, listOf(Row85(control, y + 1)))
                check(bad.check(program.code, true)?.matched == 0)
                for (test in listOf(spec, bad)) {
                    check(ExampleSearch.from(test, fragments = book)?.program?.code == program.code)
                }
                count("done.${open.size - rows.size}")
                val previous = programs.put(oracle, program.code)
                check(previous == null || previous == program.code)
                if (!compile) println("done $id ${open.size - rows.size} $cost ${program.code}")
                break
            }
        }
    }
    check(totals.values.sum() == 876)
    if (compile) emit85(programs)
    System.err.println(totals)
}

fun main(args: Array<String>) {
    when (args.single()) {
        "sweep" -> sweep85()
        "dialogue" -> dialogue85(false)
        "compile" -> dialogue85(true)
        else -> error("Ожидается sweep, dialogue либо compile")
    }
}
