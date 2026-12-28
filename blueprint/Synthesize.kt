package com.uroboros.will.forge

import java.io.File

/**
 * Restricted grammar for binary trees. The search gets anonymous tags and observations
 * on two leaves. No source, inventory, test evaluator or digest is a search input.
 */
private data class Sample(val tag: Int, val a: Int, val b: Int, val output: Int,
                          val goal: Int? = null, val accepts: Boolean? = null)

private fun parse(line: String): Sample {
    val v = line.split(' ').map(String::toInt)
    require((v.size == 4 || v.size == 6) && v[0] in 0..2)
    require(v[1] in -100..100 && v[2] in -100..100 && v[3] in -10000..10000)
    if (v.size == 4) return Sample(v[0], v[1], v[2], v[3])
    require(v[4] in -10000..10000 && v[5] in 0..1)
    return Sample(v[0], v[1], v[2], v[3], v[4], v[5] == 1)
}

private enum class Expr {
    FIRST, SECOND, ADD, SUBTRACT, REVERSED, MULTIPLY;

    fun eval(a: Int, b: Int) = when (this) {
        FIRST -> a
        SECOND -> b
        ADD -> a + b
        SUBTRACT -> a - b
        REVERSED -> b - a
        MULTIPLY -> a * b
    }

    fun render(a: String, b: String) = when (this) {
        FIRST -> a
        SECOND -> b
        ADD -> "$a + $b"
        SUBTRACT -> "$a - $b"
        REVERSED -> "$b - $a"
        MULTIPLY -> "$a * $b"
    }
}

private enum class OnZero(val code: String) {
    REJECT("false"), ACCEPT("true"), CHECK_GOAL("goal == 0L");

    fun test(goal: Int) = when (this) {
        REJECT -> false
        ACCEPT -> true
        CHECK_GOAL -> goal == 0
    }
}

/** Candidates for a relational fold. Division needs both a zero policy and a rounding policy. */
private sealed interface Inverse {
    fun test(a: Int, b: Int, goal: Int): Boolean
    fun render(recurse: (String) -> String): String

    data class Ordinary(val expr: Expr) : Inverse {
        override fun test(a: Int, b: Int, goal: Int) = a == expr.eval(goal, b)
        override fun render(recurse: (String) -> String) = recurse(expr.render("goal", "known"))
    }

    data class Divide(val zero: OnZero, val exact: Boolean) : Inverse {
        override fun test(a: Int, b: Int, goal: Int): Boolean {
            if (b == 0) return zero.test(goal)
            return (!exact || goal % b == 0) && a == goal / b
        }

        override fun render(recurse: (String) -> String): String {
            val guard = if (exact) "goal % known == 0L && " else ""
            return "if (known == 0L) " + zero.code + " else " + guard + recurse("goal / known")
        }
    }
}

private fun <C, T : Any> infer(
    name: String, choices: List<C>, probes: List<Sample>,
    predict: (C, Sample) -> T, expected: (Sample) -> T,
): List<C> {
    val trial = ForgeCore.distinguish(
        listOf(choices.size), ForgeCore.Profile.DESKTOP, possible = { true },
        inputs = probes.asSequence(), predict = { ids, row -> predict(choices[ids.single()], row) },
        required = expected,
    )
    val result = trial.selection
    // distinguish can stop at a single solution or ignore a unanimous prediction.
    // Recheck unused evidence and retain *all* ties until the relational test.
    val remaining = when (result.decision) {
        ForgeCore.Decision.UNIQUE -> listOf(choices[result.picks.single()])
        ForgeCore.Decision.AMBIGUOUS -> choices
        ForgeCore.Decision.EXHAUSTED -> emptyList()
        ForgeCore.Decision.BUDGET -> error("BUDGET")
    }.filter { c -> probes.all { predict(c, it) == expected(it) } }
    println("$name candidates=" + trial.candidates + " queries=" + trial.witnesses.size +
        " cost=" + trial.evaluations + " remaining=" + remaining.size)
    return remaining
}

/**
 * A separate requirement on the API, independent of the mapping from tags to operations.
 * Each pair must agree on every exact result and reject its alternatives. Bounded check,
 * not a proof over all integers. The check cannot certify the meaning of either tag.
 */
private fun link(tag: Int, forward: List<Expr>, backward: List<Inverse>): Pair<Expr, Inverse> {
    check(forward.isNotEmpty() && backward.isNotEmpty()) { "EXHAUSTED tag=$tag" }
    var checks = 0
    fun agrees(expr: Expr, test: Inverse): Boolean {
        for (a in -4..4) for (b in -4..4) {
            val value = expr.eval(a, b)
            for (goal in -17..17) {
                checks++
                if (test.test(a, b, goal) != (goal == value)) return false
            }
        }
        return true
    }
    val decision = ForgeCore.select(listOf(forward.size, backward.size), ForgeCore.Profile.DESKTOP) { ids ->
        ids.size < 2 || agrees(forward[ids[0]], backward[ids[1]])
    }
    println("joint[$tag] " + decision.decision + " relation_checks=$checks")
    check(decision.decision == ForgeCore.Decision.UNIQUE) { "tag=$tag " + decision.decision }
    return forward[decision.picks[0]] to backward[decision.picks[1]]
}

private fun cases(arms: List<String>, otherwise: String, indent: String): String {
    val labels = "+-*"
    return buildString {
        appendLine("when (symbol) {")
        arms.forEachIndexed { index, text ->
            appendLine(indent + "    '" + labels[index] + "' -> " + text)
        }
        appendLine(indent + "    else -> " + otherwise)
        append(indent + "}")
    }
}

fun main() {
    val samples = generateSequence(::readLine).take(65).map(::parse).toList()
    require(samples.size in 1..64)
    val groups = (0..2).map { tag -> samples.filter { it.tag == tag } }
    val inverse = Expr.entries.map { Inverse.Ordinary(it) } +
        OnZero.entries.flatMap { zero -> listOf(false, true).map { Inverse.Divide(zero, it) } }

    val forward = groups.mapIndexed { i, rows ->
        infer("value[$i]", Expr.entries, rows, { e, s -> e.eval(s.a, s.b) }, Sample::output)
    }
    val backward = groups.mapIndexed { i, rows ->
        infer("fits[$i]", inverse, rows.filter { it.goal != null },
            { rule, s -> rule.test(s.a, s.b, checkNotNull(s.goal)) }, { checkNotNull(it.accepts) })
    }

    val (direct, reverse) = groups.indices.map { link(it, forward[it], backward[it]) }.unzip()

    // Kotlin adapter for the declared tree API. Names, recursion direction and leaf binding
    // are part of the adapter. The choice of operations and guards comes from the search.
    val leaf = "x[symbol - 'a']"
    val forwardArms = direct.map { it.render("left!!.value(x)", "right!!.value(x)") }
    val reverseArms = reverse.map { rule -> rule.render { arg -> "left.fits(x, $arg)" } }
    val value = " = " + cases(forwardArms, leaf, "        ") + "\n"
    val fits = buildString {
        appendLine(" {")
        appendLine("            if (left == null) return $leaf.toLong() == goal")
        appendLine("            val known = right!!.value(x).toLong()")
        appendLine("            return " + cases(reverseArms, "false", "            "))
        appendLine("        }")
    }
    File("0").writeText(value)
    File("1").writeText(fits)
}
