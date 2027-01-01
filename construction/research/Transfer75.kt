package com.uroboros.will.forge

// Эталон перебирает все пути вне бюджета поиска. Каждый отдельный шаг
// считает в Long с возвратом в Int до ограничения диапазона.
private data class Op75(val a: Int, val b: Int, val clip: Boolean = false) {
    fun evaluate(x: Int): Int {
        val n = (a.toLong() * x + b).toInt()
        return if (clip) n.coerceIn(0, 100) else n
    }
}

fun main(args: Array<String>) {
    val fresh = args.contentEquals(arrayOf("--fresh"))
    require(args.isEmpty() || fresh)
    val libraries = if (fresh) listOf(
        listOf(Op75(-512, 9), Op75(254, -27), Op75(-17, 81)),
        listOf(Op75(-21, -47), Op75(8, 23), Op75(-64, 13, true)),
        listOf(Op75(0, -7, true), Op75(-2, 1, true), Op75(-11, 6)),
        listOf(Op75(333, 991), Op75(-888, -13), Op75(-111, -3)),
        listOf(Op75(3, -9), Op75(3, 10), Op75(3, 0, true))
    ) else listOf(
        listOf(Op75(-7, 11), Op75(9, -17), Op75(12, 4)),
        listOf(Op75(7, 1), Op75(7, -5), Op75(-7, 3)),
        listOf(Op75(0, 7), Op75(-9, 0), Op75(1, 21)),
        listOf(Op75(13, -2, true), Op75(-3, 37), Op75(5, 6)),
        listOf(Op75(2, 3, true), Op75(4, -1, true)),
        listOf(Op75(511, 3), Op75(-233, 81), Op75(997, -13))
    )
    val stops = sortedMapOf<String, Int>()
    var questions = 0
    var checksDone = 0
    val lo = Int.MIN_VALUE
    val hi = Int.MAX_VALUE
    val examples = if (fresh) listOf(
        listOf(hi - 4, lo + 6), listOf(0, -77), listOf(11, -11),
        listOf(-103, 1 shl 30), listOf(2, lo + 2), listOf(23, 55, 87),
        listOf(-734500, 300000001, hi)
    ) else listOf(listOf(1, 3), listOf(2, 5), listOf(-6, 8), listOf(0, 4),
        listOf(lo, 0), listOf(hi, -1), listOf(123456789, 17), listOf(1, 3, -17))
    val held = listOf(lo, hi, -399, 0, 1, -1, 50, 201, 74000)
    val simple = listOf(1, 2, 3, 4, 5, -1, -2, -3).flatMap { a ->
        (-5..5).flatMap { b -> listOf(Op75(a, b), Op75(a, b, true)) }
    }
    fun run(path: List<Op75>, x: Int) = path.fold(x) { v, op -> op.evaluate(v) }
    for ((lib, pool) in libraries.withIndex()) for (offset in pool.indices) {
        val ops = pool.drop(offset) + pool.take(offset)
        val fragments = ops.mapIndexed { i, p ->
            IntFragment(i.toString(), "a".repeat(40), IntChain.compose(p.a, p.b, p.clip))
        }
        val pairs = ops.flatMap { a -> ops.map { b -> listOf(a, b) } }
        val triples = pairs.flatMap { ab -> ops.map { ab + it } }
        for ((group, inputs) in examples.withIndex()) {
            val controls = held.filterNot { it in inputs }
            fun results(path: List<Op75>) = inputs.map { run(path, it) }
            val short = simple.map { results(listOf(it)) }.toSet() + pairs.map(::results)
            val paths = triples.groupBy(::results)
            val requests = paths.keys + paths.keys.map { it.dropLast(1) + (it.last() + 1) }
            for (ys in requests - short) {
                val rows = inputs.zip(ys).map { (x, y) -> IntExamples.Case(x, y) }
                val matching = paths[ys].orEmpty()
                val answers = matching.map { path -> controls.map { run(path, it) } }.distinct()
                val spec = IntExamples.Spec("Напиши функцию по примерам", "", rows, emptyList())
                for (first in inputs.indices) {
                    val result = checkNotNull(ExampleSearch.from(spec, first = first, fragments = fragments))
                    val id = "$lib/$offset/$group/$first/" + ys.joinToString(",")
                    check(result.spent in 1..43) { id }
                    if (result.decision != ForgeCore.Decision.UNIQUE) {
                        check(result.program == null && result.stages == null) { id }
                    }
                    when (result.decision) {
                        ForgeCore.Decision.UNIQUE -> {
                            val plan = checkNotNull(result.stages)
                            check(answers.size == 1 && plan.count == 3) { id }
                            val checks = controls.zip(answers.single()).map { (x,y) -> IntExamples.Case(x, y) }
                            checksDone += checks.size
                            val full = IntExamples.Spec(spec.goal, "", rows, checks)
                            check(plan.check(plan.code, full, false)?.matched == inputs.size &&
                                plan.check(plan.code, full, true)?.matched == controls.size) { id }
                        }
                        ForgeCore.Decision.EXHAUSTED -> check(matching.isEmpty()) { id }
                        ForgeCore.Decision.AMBIGUOUS -> {
                            check(matching.size > 1) { id }
                            result.question?.let { question ->
                                questions++
                                val x = question.toInt()
                                check(x !in inputs && matching.map { run(it, x) }.distinct().size > 1) { id }
                            }
                        }
                        ForgeCore.Decision.BUDGET -> {
                            check(result.question == null) { id }
                            val trial = result.composition
                            val phase = when {
                                trial == null -> "base"
                                trial.review?.tooMany == true -> "endings"
                                trial.selection.nodes < 1 + ops.size + ops.size * ops.size -> "pairs"
                                trial.probes > 0 -> "question"
                                else -> "continuation"
                            }
                            val key = phase + if (matching.isEmpty()) ".empty" else ".possible"
                            stops[key] = (stops[key] ?: 0) + 1
                        }
                        else -> error(id)
                    }
                    println("case $id ${result.decision} ${result.spent}")
                }
            }
        }
    }
    println("stops=$stops questions=$questions controls=$checksDone")
}
