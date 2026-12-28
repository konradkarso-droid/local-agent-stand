package com.uroboros.will.forge

import java.io.File

/**
 * Restricted grammar for binary trees. The search gets anonymous tags and observations.
 * No source, inventory, test evaluator or digest is a search input.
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

internal enum class Expr {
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

internal enum class OnZero(val code: String) {
    REJECT("false"), ACCEPT("true"), CHECK_GOAL("goal == 0L");

    fun test(goal: Int) = when (this) {
        REJECT -> false
        ACCEPT -> true
        CHECK_GOAL -> goal == 0
    }
}

/** Candidates for a relational fold. Division needs both a zero policy and a rounding policy. */
internal sealed interface Inverse {
    // null means that the answer is known without reading the remaining child.
    fun next(known: Int, goal: Int): Int?
    fun test(a: Int, b: Int, goal: Int): Boolean
    fun render(recurse: (String) -> String): String

    data class Ordinary(val expr: Expr) : Inverse {
        override fun next(known: Int, goal: Int) = expr.eval(goal, known)
        override fun test(a: Int, b: Int, goal: Int) = a == next(b, goal)
        override fun render(recurse: (String) -> String) = recurse(expr.render("goal", "known"))
    }

    data class Divide(val zero: OnZero, val exact: Boolean) : Inverse {
        override fun next(known: Int, goal: Int) =
            if (known == 0 || (exact && goal % known != 0)) null else goal / known
        override fun test(a: Int, b: Int, goal: Int): Boolean {
            if (b == 0) return zero.test(goal)
            return next(b, goal) == a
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
internal fun link(tag: Int, forward: List<Expr>, backward: List<Inverse>, side: Side): Pair<Expr, Inverse> {
    check(forward.isNotEmpty() && backward.isNotEmpty()) { "EXHAUSTED tag=$tag" }
    var checks = 0
    fun agrees(expr: Expr, test: Inverse): Boolean {
        for (a in -4..4) for (b in -4..4) {
            val value = expr.eval(a, b)
            for (goal in -17..17) {
                checks++
                if (side.test(test, a, b, goal) != (goal == value)) return false
            }
        }
        return true
    }
    val decision = ForgeCore.select(listOf(forward.size, backward.size), ForgeCore.Profile.DESKTOP) { ids ->
        ids.size < 2 || agrees(forward[ids[0]], backward[ids[1]])
    }
    println("joint[$side,$tag] " + decision.decision + " relation_checks=$checks")
    check(decision.decision == ForgeCore.Decision.UNIQUE) { "tag=$tag " + decision.decision }
    return forward[decision.picks[0]] to backward[decision.picks[1]]
}

internal fun cases(arms: List<String>, otherwise: String, indent: String): String {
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

internal val inverseOptions = Expr.entries.map { Inverse.Ordinary(it) } +
    OnZero.entries.flatMap { zero -> listOf(false, true).map { Inverse.Divide(zero, it) } }

fun main() {
    val lines = generateSequence(::readLine).take(81).toList()
    val (observations, arithmetic) = lines.partition { it.startsWith("tree ") }
    val samples = arithmetic.map(::parse)
    require(samples.size in 1..64)
    require(observations.size <= 16)
    val groups = (0..2).map { tag -> samples.filter { it.tag == tag } }
    val forward = groups.mapIndexed { i, rows ->
        infer("value[$i]", Expr.entries, rows, { e, s -> e.eval(s.a, s.b) }, Sample::output)
    }
    val backwards = Side.entries.associateWith { side ->
        groups.mapIndexed { i, rows ->
            infer("fits[$side,$i]", inverseOptions, rows.filter { it.goal != null },
                { rule, s -> side.test(rule, s.a, s.b, checkNotNull(s.goal)) }, { checkNotNull(it.accepts) })
        }
    }
    val linked = backwards.mapValues { (side, rules) ->
        groups.indices.map { link(it, forward[it], rules[it], side) }.unzip()
    }
    val direct = linked.values.map { it.first }.distinct().single()
    val reverse = linked.mapValues { it.value.second }
    val (value, fits) = inferTraversal(direct, reverse, observations)
    File("0").writeText(value)
    File("1").writeText(fits)
}
