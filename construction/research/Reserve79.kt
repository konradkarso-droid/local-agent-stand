package com.uroboros.will.forge

// Эталон не вызывает поиск. Для каждого входа выполняет операции по одной,
// возвращая результат в Int перед применением ограничения.
private data class Part79(val a: Int, val b: Int, val bounded: Boolean = false) {
    fun apply(x: Int): Int {
        val n = (a.toLong() * x + b).toInt()
        return if (bounded) n.coerceIn(0, 100) else n
    }
}

fun main() {
    val small = listOf(1, 2, 3, 4, 5, -1, -2, -3).flatMap { a ->
        (-5..5).flatMap { b -> listOf(false, true).map { listOf(Part79(a, b, it)) } }
    }
    val books = listOf(
        listOf(Part79(7, -9), Part79(3, -17, true), Part79(-3, 7)),
        listOf(Part79(-4, 1, true), Part79(2, 13, true)),
        listOf(Part79(8, -15), Part79(8, 3), Part79(8, -15, true)),
        listOf(Part79(511, -19), Part79(-12, 3, true), Part79(0, 2)),
        listOf(Part79(1, 1), Part79(-1, 4, true)),
        listOf(Part79(11, -1, true), Part79(-4, 27), Part79(4, 7, true))
    )
    val lo = Int.MIN_VALUE
    val hi = Int.MAX_VALUE
    val samples = listOf(listOf(0, 6), listOf(4, 9), listOf(-3, 11),
        listOf(lo + 1, hi - 1), listOf(1 shl 30, -7), listOf(22, 99, -55),
        listOf(1, lo + 1, 0), listOf(-2, 0, 101), listOf(-13, 31, 74, 200))
    val held = listOf(lo, hi, -200, -103, -10, -1, 0, 1, 2, 50, 100, 101, 200, 1 shl 29, 1 shl 30)
    fun run(path: List<Part79>, x: Int) = path.fold(x) { v, p -> p.apply(v) }
    for ((lib, pool) in books.withIndex()) {
        val fragments = pool.mapIndexed { i, p ->
            IntFragment(i.toString(), "b".repeat(40), IntChain.compose(p.a, p.b, p.bounded))
        }
        val pairs = pool.flatMap { a -> pool.map { b -> listOf(a, b) } }
        val triples = pairs.flatMap { ab -> pool.map { ab + it } }
        for ((group, xs) in samples.withIndex()) {
            val levels = listOf(small, pairs, triples).map { paths ->
                paths.groupBy { path -> xs.map { run(path, it) } }
            }
            val requests = levels.flatMap { it.keys }.toSet()
            val mixed = requests.map { it.dropLast(1) + (it.last() + 1) }
            for (ys in requests + mixed) {
                val options = levels.firstNotNullOfOrNull { it[ys] }.orEmpty()
                val rows = xs.zip(ys).map { (x, y) -> IntExamples.Case(x, y) }
                val spec = IntExamples.Spec("Напиши функцию по примерам", "", rows, emptyList())
                for (first in listOf(0, rows.lastIndex)) {
                    val result = checkNotNull(ExampleSearch.from(spec, first = first, fragments = fragments))
                    val id = "$lib/$group/$first/" + ys.joinToString(",")
                    val question = result.question?.toInt()
                    check(result.spent in 1..43) { id }
                    if (result.decision != ForgeCore.Decision.UNIQUE) {
                        check(result.program == null && result.stages == null) { id }
                    }
                    when (result.decision) {
                        ForgeCore.Decision.EXHAUSTED -> check(options.isEmpty()) { id }
                        ForgeCore.Decision.UNIQUE -> {
                            val inputs = held.filterNot { it in xs }
                            val outputs = options.map { p -> inputs.map { run(p, it) } }.distinct().single()
                            val controls = inputs.zip(outputs).map { (x, y) -> IntExamples.Case(x, y) }
                            val plan = result.stages
                            val depth = options.first().size
                            check((plan?.count ?: 1) == depth) { id }
                            // Штатная проверка принимает до 12 строк за один вызов.
                            fun verify(full: IntExamples.Spec, hidden: Boolean) {
                                val report = if (plan == null) full.check(result.program!!.code, hidden)
                                    else plan.check(plan.code, full, hidden)
                                check(report?.matched == if (hidden) full.controlCount else full.count) { id }
                            }
                            verify(spec, false)
                            for (batch in controls.chunked(12)) {
                                verify(IntExamples.Spec(spec.goal, "", rows, batch), true)
                            }
                        }
                        ForgeCore.Decision.AMBIGUOUS -> {
                            check(options.size > 1) { id }
                            if (question != null) {
                                check(question !in xs && options.map { run(it, question) }.distinct().size > 1) { id }
                            }
                        }
                        ForgeCore.Decision.BUDGET -> check(question == null) { id }
                        else -> error(id)
                    }
                    println("case $id ${result.decision} ${result.spent}")
                    if (question != null) println("ask $id $question")
                    result.program?.let { println("draft $id ${result.comparisons} ${it.code}") }
                }
            }
        }
    }
}
