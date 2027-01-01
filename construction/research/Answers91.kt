package com.uroboros.will.forge

import com.uroboros.will.tasks.ForgeDialogue
import java.io.File

/** До первого ограничения арифметика Int даёт m*x+b с переносом.
 * Для одного и того же m сравниваем остатки как функции z=m*x.
 * При смене переноса начинаем новый участок. Проверяются даже те
 * значения z, которых у данного множителя фактически нет. */
internal fun shape91(prefix: List<Pair<Int, Int>>, outputs: List<Int>): Any {
    check(outputs.size == 101)
    var m = 1
    var b = 0
    for ((a, shift) in prefix) {
        m *= a
        b = a * b + shift
    }
    fun value(z: Int) = outputs[(z + b).coerceIn(0, 100)]
    if (m == 0) return value(0)
    val points = (outputs.indices.map { it - b } + listOf(Int.MIN_VALUE, Int.MIN_VALUE - b)).sorted()
    val changes = mutableListOf<Pair<Int, Int>>()
    for (z in points) {
        val y = value(z)
        if (changes.lastOrNull()?.second != y) changes += z to y
    }
    return if (changes.size == 1) changes.single().second else m to changes
}

/** Одинаковая таблица без учёта переноса или сдвига недостаточна. */
private fun checkShapes93() {
    val ramp = (0..100).toList()
    val shifted = List(101) { (it + 1).coerceAtMost(100) }
    val flat = List(101) { 17 }
    val a = listOf(1 to 0)
    check(shape91(a, flat) == shape91(listOf(-3 to Int.MAX_VALUE), flat))
    check(shape91(a, ramp) != shape91(listOf(1 to 1), shifted))
    // Совпадают на малых входах от 0 до 99, расходятся на MAX и -1.
    check(shape91(a, shifted) != shape91(listOf(1 to 1), ramp))
    check(shape91(listOf(2 to 1, 3 to -1), ramp) == shape91(listOf(6 to 2), ramp))
    check(shape91(listOf(2 to Int.MAX_VALUE, 2 to 2), ramp) == shape91(listOf(4 to 0), ramp))
    check(shape91(listOf(0 to 17), ramp) == shape91(a, flat))
    // На самой границе переноса отличаются, хотя внутри ограничения
    // все три значения слева от верхней границы совпадают.
    val step = List(101) { if (it >= 1) 100 else 0 }
    val moved = List(101) { if (it >= 2) 100 else 0 }
    check(shape91(a, step) != shape91(listOf(1 to 1), moved))
}

/** R93. Вычисляется только при остановке, после прохода реального диалога. */
internal class Option91(val apply: (Int) -> Int, val line: (Int) -> IntRegions.Line,
                        val trace: (Int) -> List<Int>, val signature: () -> Any?) {
    operator fun invoke(x: Int) = apply(x)
}

/** Дорогая послепроверка. Никаких вызовов из ExampleSearch. */
private fun cover94(live: List<Option91>): Triple<String, Int?, Int> {
    var x = Int.MIN_VALUE
    repeat(4096) { index ->
        val lines = live.map { it.line(x) }
        val end = lines.minOf { it.range.last }
        check(lines.all { x in it.range })
        for (t in listOf(x, end)) {
            val actual = live.map { it(t) }
            for ((i, line) in lines.withIndex()) {
                check(actual[i].toLong() == line.value + line.slope * (t.toLong() - x))
            }
            if (actual.distinct().size > 1) return Triple("different", t, index + 1)
        }
        // В одной точке наклон несущественен.
        check(end == x || lines.all { it.slope == lines.first().slope })
        if (end == Int.MAX_VALUE) return Triple("equal", null, index + 1)
        x = end + 1
    }
    return Triple("unknown", null, 4096)
}

/** Отвечает независимый перебор R79. При одинаковом ответе оставляем все пути. */
internal class Answers91(args: Array<String>) {
    private val targets = if (args.isEmpty()) mutableSetOf() else
        File(args.first()).readLines().also { check(it.size == it.toSet().size) }.toMutableSet()
    private val output = args.getOrNull(1)?.let { File(it) }
    private val programs = linkedMapOf<String, MutableMap<Int, Int>>()
    private val totals = sortedMapOf<String, Int>()
    private fun count(key: String) { totals[key] = totals.getOrDefault(key, 0) + 1 }

    fun wants(id: String) = targets.remove(id)

    fun walk(id: String, initial: IntExamples.Spec, first: Int, library: List<IntFragment>,
             result: ExampleSearch.Result, options: List<Option91>, controls: List<Int>) {
        count("roots")
        val ordered = initial.examples.toMutableList().apply { add(0, removeAt(first)) }
        // В компилятор пропускаем лишь полный текст одной из связок
        // фиксированной библиотеки R79. Журнал задаёт только номера задач.
        val allowed = library.flatMap { a -> library.map { b -> listOf(a, b) } }.flatMap { pair ->
            listOf(pair) + library.map { pair + it }
        }.map { path -> StagePlan.fromFragments(path.map { it.program }).code }.toSet()
        val goal = initial.goal
        val shown = ordered.joinToString { "${it.input} → ${it.expected}" }
        fun visit(current: ExampleSearch.Result, open: List<IntExamples.Case>,
                  live: List<Option91>, depth: Int) {
            check(current.spent in 1..43 && live.isNotEmpty()) { id }
            val question = current.question
            if (current.decision != ForgeCore.Decision.UNIQUE) {
                check(current.stages == null && current.program == null) { id }
            }
            if (question != null) {
                val x = question.toInt()
                val branches = live.groupBy { it(x) }
                check(current.decision == ForgeCore.Decision.AMBIGUOUS && branches.size > 1) { id }
                check(open.none { it.input == x }) { id }
                count("questions.$depth")
                for ((y, paths) in branches) {
                    val more = open + IntExamples.Case(x, y)
                    val spec = IntExamples.Spec(goal, "", more, emptyList())
                    val next = checkNotNull(ExampleSearch.from(spec, first = first, fragments = library))
                    System.err.println("reply $id $depth $x $y ${next.decision} ${next.spent} ${next.question}")
                    visit(next, more, paths, depth + 1)
                }
                return
            }
            check(depth > 1 && current.decision != ForgeCore.Decision.EXHAUSTED) { id }
            count("ends.${current.decision}")
            if (current.decision == ForgeCore.Decision.BUDGET) {
                val trial = current.composition
                val review = trial?.review
                val left = review?.let { it.required - it.excluded }
                val here = review?.let { it.available - it.cost }
                val variants = controls.filter { x -> open.none { it.input == x } }.count { x ->
                    live.any { it(x) != live.first()(x) }
                }
                System.err.println("stop $id ${current.spent} $left $here ${trial?.probes} " +
                    "${live.size} $variants " + open.joinToString(",") { "${it.input}/${it.expected}" })
            }
            // Отдельно проходим весь разговор, как в Follow82.
            val chat = ForgeDialogue { library }
            var reply = checkNotNull(chat.receive("$goal: $shown", true)) { id }
            for ((x, y) in open.drop(ordered.size)) {
                check(reply.task == null && "для числа $x?" in reply.message) { "$id $x ${reply.message}" }
                reply = checkNotNull(chat.receive(y.toString(), false))
            }
            if (current.decision != ForgeCore.Decision.UNIQUE) {
                val reason = if (current.decision == ForgeCore.Decision.BUDGET)
                    "Достигнут предел поиска" else "Осталось несколько вариантов"
                check(reply.task == null && reason in reply.message) { "$id ${reply.message}" }
                val keys = live.map { it.signature() }.distinct()
                val same = keys.size == 1 && keys.first() != null
                val witness = (controls + (-200..200)).firstOrNull { x ->
                    live.any { it(x) != live.first()(x) }
                }
                check(!same || witness == null)
                val proof = when {
                    live.size == 1 -> "single"
                    same -> "equal"
                    witness != null -> "different"
                    else -> "unknown"
                }
                System.err.println("proof $id $proof $witness")
                count("proof.$proof")
                val classification = if (proof == "unknown") {
                    val (kind, t, cost) = cover94(live)
                    check(open.none { it.input == t })
                    System.err.println("cover $id $kind $t $cost")
                    count("cover.$kind")
                    kind
                } else proof
                // R95. Только открытые входы. Прогнозы не становятся фактами.
                val traces = live.map { option ->
                    open.flatMap { row ->
                        option.trace(row.input).also { check(it.size == 4 && it.last() == row.expected) }
                    }
                }
                System.err.println("inside $id $classification " + traces.joinToString(" ") { it.joinToString(",") })
                count("stopped")
                return
            }
            val plan = checkNotNull(current.stages)
            fun answer(x: Int) = live.map { it(x) }.distinct().single()
            val hidden = controls.filter { x -> open.none { it.input == x } }.map { IntExamples.Case(it, answer(it)) }
            val spec = IntExamples.Spec(goal, "", open, emptyList())
            check(plan.check(plan.code, spec, false)?.matched == open.size)
            for (batch in hidden.chunked(12)) {
                val full = IntExamples.Spec(goal, "", open, batch)
                check(plan.check(plan.code, full, true)?.matched == batch.size)
            }
            val bad = hidden.first().let { it.copy(expected = it.expected + 1) }
            val changed = IntExamples.Spec(goal, "", open, listOf(bad))
            check(plan.check(plan.code, changed, true)?.matched == 0)
            check(ExampleSearch.from(changed, first = first, fragments = library)?.stages?.code == plan.code)
            val control = (-7..5).first { x -> open.none { it.input == x } }
            check(reply.task == null && "для числа $control?" in reply.message) { "$id ${reply.message}" }
            val approved = checkNotNull(chat.receive(answer(control).toString(), false)?.task)
            val task = checkNotNull(TaskExamples.parse(approved))
            check(task.count == open.size && task.controlCount == 1)
            check(ExampleSearch.from(task, fragments = library)?.stages?.code == plan.code)
            check(plan.check(plan.code, task, true)?.matched == 1)
            check(plan.code in allowed)
            val checks = programs.getOrPut(plan.code) { sortedMapOf() }
            for ((x, y) in open + hidden + IntExamples.Case(control, answer(control))) {
                val prior = checks.put(x, y)
                check(prior == null || prior == y)
            }
            count("dialogues")
        }
        visit(result, initial.examples, options, 1)
    }

    fun finish() {
        checkShapes93()
        check(targets.isEmpty()) { "Пропущены вопросы $targets" }
        output?.printWriter()?.use { out ->
            programs.keys.forEachIndexed { i, code -> out.println("object Rule$i {\n$code\n}") }
            out.println("fun main() {")
            programs.values.forEachIndexed { i, checks ->
                out.println("    check(listOf(${checks.keys.joinToString()}).map(Rule$i::transform) " +
                    "== listOf(${checks.values.joinToString()}))")
            }
            val n = programs.values.sumOf { it.size }
            out.println("    println(\"compiled=${programs.size} checks=$n\")")
            out.println("}")
        }
        System.err.println("totals $totals")
    }
}
