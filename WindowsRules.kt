package com.uroboros.will.tasks

import org.json.JSONObject

internal data class Example(val inputs: List<Int>, val expected: Int) {
    fun line() = inputs.joinToString(" ") + " = $expected"

    companion object {
        fun parse(text: String, size: Int): Example? {
            val halves = text.split('=')
            if (halves.size != 2) return null
            val inputs = halves[0].trim().split(Regex("""\s+""")).map { it.toIntOrNull() ?: return null }
            if (inputs.size != size || inputs.any { it !in -100..100 }) return null
            return Example(inputs, halves[1].trim().toIntOrNull() ?: return null)
        }
    }
}

/** А идёт от входов, Б восстанавливает ограничения от цели. См. program_build.fits. */
internal class Formula private constructor(val id: String, private val root: Term) {
    private class Term(val symbol: Char, val left: Term? = null, val right: Term? = null) {
        fun value(x: List<Int>): Int = when (symbol) {
            '+' -> left!!.value(x) + right!!.value(x)
            '-' -> left!!.value(x) - right!!.value(x)
            '*' -> left!!.value(x) * right!!.value(x)
            else -> x[symbol - 'a']
        }

        fun fits(x: List<Int>, goal: Long): Boolean {
            if (left == null) return x[symbol - 'a'].toLong() == goal
            val known = right!!.value(x).toLong()
            return when (symbol) {
                '+' -> left.fits(x, goal - known)
                '-' -> left.fits(x, goal + known)
                '*' -> if (known == 0L) goal == 0L else goal % known == 0L && left.fits(x, goal / known)
                else -> false
            }
        }

        fun format(names: List<String>): String =
            if (left == null) names[symbol - 'a'] else "(${left.format(names)} $symbol ${right!!.format(names)})"
    }

    fun value(x: List<Int>) = root.value(x)
    fun format(names: List<String>) = root.format(names)
    fun agrees(row: Example): Boolean {
        val forward = value(row.inputs) == row.expected
        check(forward == root.fits(row.inputs, row.expected.toLong())) { "board disagreement" }
        return forward
    }

    fun files(): Map<String, String> {
        val sources = source((id.length + 1) / 2).getJSONObject(id)
        val paths = listOf("kotlin/Main.kt", "kotlin/Parts.kt", "kotlin/Calculation.kt",
            "python/main.py", "python/parts.py", "python/calculation.py")
        check(paths.toSet() == sources.keySet())
        return paths.associateWith { sources.getString(it) }
    }

    companion object {
        private fun source(n: Int): JSONObject {
            require(n == 3 || n == 4)
            return checkNotNull(Formula::class.java.getResourceAsStream("/calculators/$n.json"))
                .bufferedReader(Charsets.UTF_8).use { JSONObject(it.readText()) }
        }

        private fun parse(id: String, n: Int): Formula {
            val remaining = "abcd".take(n).toList().toMutableSet()
            val stack = ArrayDeque<Term>()
            for (s in id) {
                if (remaining.remove(s)) stack.addLast(Term(s))
                else {
                    require(s in "+-*" && stack.size >= 2)
                    val b = stack.removeLast()
                    stack.addLast(Term(s, stack.removeLast(), b))
                }
            }
            require(remaining.isEmpty())
            return Formula(id, stack.single())
        }

        private val catalogue by lazy {
            (3..4).associateWith { n -> source(n).keySet().sorted().map { parse(it, n) } }
        }
        fun all(n: Int) = catalogue.getValue(n)

        // Минимизируем число оставшихся формул в худшем случае, затем число неразличимых пар.
        fun question(matches: List<Formula>, n: Int): List<Int> {
            require(matches.size > 1)
            val probes = (0 until (1 shl n)).map { bits -> List(n) { (bits shr it) and 1 } }.toMutableList()
            fun permutations(prefix: List<Int>, tail: List<Int>) {
                if (tail.isEmpty()) probes.add(prefix)
                for (value in tail) permutations(prefix + value, tail - value)
            }
            permutations(emptyList(), listOf(2, 3, 5, 7).take(n))
            return probes.map { x ->
                val sizes = matches.groupingBy { it.value(x) }.eachCount().values
                Triple(x, sizes.max(), sizes.sumOf { it * it })
            }.minWith(compareBy({ it.second }, { it.third })).also { check(it.second < matches.size) }.first
        }
    }
}
