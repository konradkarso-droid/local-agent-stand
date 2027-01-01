package com.uroboros.will.forge

/** Проверка общего механизма независимо от выражений и языка ремонта.
 * Три варианта, три вопроса, в каждой ячейке один из трёх прогнозов
 * или неизвестность. Эталон — прямое сравнение трёх ответов. */
fun main() {
    val live = listOf(0, 1, 2)
    val inputs = listOf(0, 0, 1, 2)
    val occupied = listOf(emptySet(), setOf(0), setOf(1), setOf(2))
    var tests = 0
    var solved = 0
    for (table in 0 until (1 shl 18)) {
        fun value(t: Int, x: Int) = (table shr (2 * (3 * x + t))) and 3
        fun full(x: Int): Boolean {
            val a = value(0, x)
            val b = value(1, x)
            val c = value(2, x)
            return a < 3 && b < 3 && c < 3 && a != b && b != c && a != c
        }
        for (used in occupied) {
            val expected = (0..2).firstOrNull { it !in used && full(it) }
            for (budget in listOf(0, 2, 4, 9)) {
                var calls = 0
                var visited = 0
                val result = ForgeQuestions.separate(live, inputs, used, budget) { rule, x ->
                    val key = 1 shl (3 * x + rule)
                    check((visited and key) == 0 && x !in used)
                    visited = visited or key
                    calls++
                    value(rule, x).takeUnless { it == 3 }
                }
                check(calls <= budget)
                if (budget == 9) {
                    check(result == expected)
                    if (result != null) solved++
                }
                if (result != null) check(result == expected)
                tests++
            }
        }
    }
    println("matrices=262144 tests=$tests fullBudgetQuestions=$solved")
}
