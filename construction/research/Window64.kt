package com.uroboros.will.tasks

/** Диалоги R63 до первой ошибки. Каждую развилку проверяем заново
 * по скомпилированным правилам, без передачи ответов из Python. */
private class Replay64(val n: Int) {
    private val all = Formula.all(n, expanded = true)
    private var groups = 0
    private var reused = 0
    private var solved = 0
    private var small = 0
    private var sum = 0L
    private var peak = 0
    private var largest = 0

    private fun follow(live: List<Formula>, used: Set<List<Int>>) {
        val simple = live.filterNot { it.repeated }
        if (simple.isEmpty() || live.size == simple.size) return
        val rivals = live.filter { it.repeated }
        if (simple.size > 1) {
            if (used.size == 3) return
            val old = Formula.clarify(simple, n, rivals)
            val row = if (used.size == 2) Formula.resolveAll(old, live) else old
            check(row !in used)
            for (part in live.groupBy { it.plan.run(row) }.values) follow(part, used + listOf(row))
            return
        }
        val original = simple.single()
        val control = original.contrast(rivals)
        check(control !in used)
        val reserved = used + listOf(control)
        val x = checkNotNull(Formula.freshQuestion(live, n, reserved))
        check(x !in reserved && x.all { it in 1..100 })
        check(live.map { it.plan.run(x) }.distinct().size == live.size)
        groups++
        if (Formula.question(live, n, expanded = true) == control) reused += rivals.size
        for (t in rivals) {
            check(t.plan.run(control) != original.plan.run(control))
            val y = kotlin.math.abs(t.plan.run(x))
            peak = maxOf(peak, y)
            sum += y
            largest = maxOf(largest, x.max())
            if (x.max() <= 7) small++
            solved++
        }
    }

    fun run(label: String, starts: List<List<Int>>) {
        for (start in starts) {
            for (live in all.groupBy { it.plan.run(start) }.values) follow(live, setOf(start))
        }
        println(listOf(n, label, groups, reused, solved, small, sum, peak, largest).joinToString(" "))
    }
}

fun main() {
    generateSequence(::readLine).forEach { line ->
        val fields = line.split(' ')
        Replay64(fields[0].toInt()).run(fields[1], fields.drop(2).map { it.split(',').map(String::toInt) })
    }
}
