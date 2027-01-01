package com.uroboros.will.forge

// Эталон независимо выполняет все упорядоченные пары, затем все тройки.
// Контроль по 0 и 1 определяет оба коэффициента линейного выражения.
private data class Step74(val factor: Int, val add: Int) {
    fun value(x: Int) = (factor.toLong() * x + add).toInt()
}

fun main(args: Array<String>) {
    val trace = args.contentEquals(arrayOf("--trace"))
    require(trace || args.isEmpty())
    val parts = listOf(Step74(2, 3), Step74(4, -1), Step74(6, 5), Step74(8, 2),
        Step74(3, -2), Step74(-4, 9), Step74(-2, -3), Step74(5, 0))
    val held = listOf(0, 1, 17, -31, Int.MIN_VALUE, Int.MAX_VALUE)
    fun run(path: List<Step74>, x: Int) = path.fold(x) { v, step -> step.value(v) }
    for (width in 2..3) {
        var solved = 0
        var eligible = 0
        var total = 0
        var budget = 0
        var spent = 0
        var checked = 0
        var unchanged = 0
        val pools = parts.flatMap { a -> parts.filter { it != a }.map { b -> listOf(a,b) } }
        for (library in if (width == 2) pools else pools.flatMap { pair ->
            parts.filter { it !in pair }.map { pair + it }
        }) {
            val fragments = library.mapIndexed { i, part ->
                IntFragment(i.toString(), "a".repeat(40), IntChain.compose(part.factor, part.add, false))
            }
            val two = library.flatMap { a -> library.map { b -> listOf(a,b) } }
            val three = two.flatMap { p -> library.map { p + it } }
            for (inputs in listOf(listOf(1, 3), listOf(0, 3), listOf(-7, 19))) {
                val paired = two.map { path -> inputs.map { run(path, it) } }.toSet()
                for ((answers, paths) in three.groupBy { path -> inputs.map { run(path, it) } }) {
                    if (answers in paired) continue
                    val rows = inputs.zip(answers).map { (x, y) -> IntExamples.Case(x, y) }
                    if (IntSearch.find(rows).decision != ForgeCore.Decision.EXHAUSTED) continue
                    val spec = IntExamples.Spec("Напиши функцию по примерам", "", rows, emptyList())
                    val result = checkNotNull(ExampleSearch.from(spec, fragments = fragments))
                    val distinct = paths.distinctBy { run(it, 0) to run(it, 1) }
                    if (trace) {
                        val pool = library.joinToString(",") { parts.indexOf(it).toString() }
                        val key = listOf(pool, inputs.joinToString(","), answers.joinToString(",")).joinToString("/")
                        println("case $key ${result.decision} ${result.spent}")
                    }
                    total++
                    if (distinct.size == 1) eligible++
                    check(result.spent <= 43)
                    spent += result.spent
                    if (result.decision == ForgeCore.Decision.BUDGET) {
                        check(result.program == null && result.question == null)
                        budget++
                        continue
                    }
                    val trial = checkNotNull(result.composition)
                    check(trial.candidates == distinct.size)
                    if (distinct.size > 1) {
                        check(result.decision == ForgeCore.Decision.AMBIGUOUS && result.program == null)
                        continue
                    }
                    val plan = checkNotNull(result.stages)
                    val control = held.filter { it !in inputs }.map { IntExamples.Case(it, run(distinct.single(), it)) }
                    val test = IntExamples.Spec(spec.goal, "", rows, control)
                    check(plan.count == 3 && plan.check(plan.code, test, true)?.matched == control.size)
                    checked += control.size
                    solved++
                    if (0 in inputs) unchanged++
                }
            }
        }
        println("width=$width total=$total unique=$eligible solved=$solved zeroInput=$unchanged budget=$budget spent=$spent checked=$checked")
    }
}
