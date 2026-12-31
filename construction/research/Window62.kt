package com.uroboros.will.tasks

/** До и после R63 на одинаковых началах, с повторной проверкой
 * каждой замены непосредственно по скомпилированному расчёту. */
fun main() {
    generateSequence(::readLine).forEach { line ->
        val fields = line.split(' ')
        val n = fields[0].toInt()
        val rows = fields.drop(2).map { it.split(',').map(String::toInt) }
        Replay56(n).run(fields[1] + "-before", rows)
        Replay56(n) { old, live ->
            val x = Formula.resolveAll(old, live)
            if (x != old) {
                check(x.all { it in 1..100 })
                check(live.map { it.plan.run(x) }.distinct().size == live.size)
            }
            x
        }.run(fields[1] + "-after", rows)
    }
}
