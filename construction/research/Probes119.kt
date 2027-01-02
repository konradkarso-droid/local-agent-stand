package com.uroboros.will.forge

private typealias Route119 = List<IntFragment>
private fun String.ints() = split(",").map { it.toInt() }
private fun Route119.at(x: Int) = fold(x) { v, p -> p.chain.apply(v) }

// Обход R94 для двух путей. Пробу возвращаем только после проверки
// концов линейного участка прямым вычислением обоих путей.
private fun cover(a: Route119, b: Route119): Pair<String, Int> {
    var x = Int.MIN_VALUE
    repeat(4096) { n ->
        val lines = listOf(a, b).map { path ->
            path.fold(IntRegions.Line(x)) { line, part -> line.then(part) }
        }
        check(lines.all { x in it.range })
        val end = lines.minOf { it.range.last }
        for (t in listOf(x, end)) {
            val values = listOf(a.at(t), b.at(t))
            for ((i, line) in lines.withIndex()) {
                check(values[i].toLong() == line.value + line.slope * (t.toLong() - x))
            }
            if (values[0] != values[1]) return t.toString() to n + 1
        }
        check(end == x || lines[0].slope == lines[1].slope)
        if (end == Int.MAX_VALUE) return "equal" to n + 1
        x = end + 1
    }
    return "unknown" to 4096
}

// Запрос описывает весь каталог и одну группу возможных путей,
// без номера исполненного варианта и без ответа наблюдателя.
private fun probes(line: String): String {
    val fields = line.split(" ")
    require(fields.size == 8)
    val book = fields[1].split(";").mapIndexed { i, item ->
        val (a, b, clip) = item.ints()
        IntFragment(i.toString(), "b".repeat(40), IntChain.compose(a, b, clip == 1))
    }
    val xs = fields[2].ints()
    val ys = fields[3].ints()
    val rows = xs.zip(ys).map { (x, y) -> IntExamples.Case(x, y) }
    val held = fields[4].ints()
    val routes = fields[5].split(",").map { s -> s.map { book[it.digitToInt()] } }
    val live = fields[6].ints()
    val targets = fields[7].ints()
    check(routes.all { path -> xs.map { path.at(it) } == ys })
    val helpers = routes.map { path -> StagePlan.fromFragments(path.map { it.program }).helpers }
    val labels = helpers.map { parts ->
        parts.indices.map { k -> helpers.map { it[k] }.distinct().indexOf(parts[k]) }
    }
    // Четыре вопроса о каждом этапе. «Помощник равен k?» для k = 0..2
    // либо полная метка (режим 3). Два разных помощника могут давать
    // одну цель, тогда вопрос о третьем всё равно способен её отделить.
    val groups = live.groupBy { targets[it] }.values.toList()
    val slots = mutableSetOf<Int>()
    while (true) {
        val pick = ForgeQuestions.separate(groups, (0..11).toList(), slots) { ids, k ->
            ids.map {
                val v = labels[it][k / 4]
                when {
                    k % 4 == 3 -> v
                    k % 4 == v -> 1
                    else -> 0
                }
            }.distinct().singleOrNull()
        } ?: break
        slots += pick
    }
    val fixed = IntSearch.questions(rows).toList()
    val engine = IntRegions(rows)
    val extra = engine.questions().onEach { x ->
        for (i in live) check(engine.predict(routes[i], x) == routes[i].at(x))
    }.toList()
    val pairs = mutableListOf<String>()
    for (i in live) for (j in live) {
        if (i >= j || targets[i] == targets[j]) continue
        val paths = listOf(routes[i], routes[j])
        if (ForgeQuestions.separate(paths, held) { p, x -> p.at(x) } != null) continue
        val (result, count) = cover(paths[0], paths[1])
        pairs += "$i,$j,$result,$count"
    }
    fun List<*>.csv() = joinToString(",").ifEmpty { "-" }
    return listOf(fields.first(), labels.map { it.joinToString("") }.csv(), slots.toList().csv(),
        fixed.csv(), extra.csv(), pairs.joinToString(";").ifEmpty { "-" }).joinToString(" ")
}

fun main() {
    val zero = "control 1,1,0;1,2,0;0,0,0;1,5,0 0 5 1,2 023,123 0,1 1,2"
    check(probes(zero).contains("0,1,equal,"))
    fun part(a: Int, b: Int) = IntFragment("test", "b".repeat(40), IntChain.compose(a, b, false))
    for (m in 0..1) {
        val paths = (1..2).map { listOf(part(1, it), part(m, 0), part(1, 5)) }
        val pick = ForgeQuestions.separate(paths, listOf(0, 1)) { p, x -> p.at(x) }
        check(if (m == 0) pick == null else pick == 0)
    }
    generateSequence(::readLine).forEach { println(probes(it)) }
}
