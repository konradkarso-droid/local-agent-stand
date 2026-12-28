package com.uroboros.will.forge

import java.io.File

private const val SIGNS = "+-*"
private val flags = listOf(false, true)

/** Stack grammar. Subtrees are keyed by anonymous postfix tags for the computation board. */
private data class Parser(
    val backwards: Boolean, val swap: Boolean, val unique: Boolean, val complete: Boolean, val single: Boolean,
) {
    fun parse(id: String, n: Int): String? {
        val letters = "abcd".take(n)
        val unused = letters.toList().toMutableSet()
        val stack = ArrayDeque<String>()
        for (c in if (backwards) id.reversed() else id) {
            if (c in letters) {
                if (!unused.remove(c) && unique) return null
                stack.addLast(c.toString())
            } else {
                if (c !in SIGNS || stack.size < 2) return null
                val b = stack.removeLast()
                val a = stack.removeLast()
                stack.addLast((if (swap) b + a else a + b) + SIGNS.indexOf(c))
            }
        }
        if (complete && unused.isNotEmpty()) return null
        return if (single) stack.singleOrNull() else stack.lastOrNull()
    }

    fun render() = buildString {
        val source = if (backwards) "id.reversed()" else "id"
        val take = "stack.removeLast()"
        val args = if (swap) "b, $take" else "$take, b"
        val result = if (single) "single" else "last"
        appendLine(" {")
        appendLine("            val remaining = \"abcd\".take(n).toList().toMutableSet()")
        appendLine("            val stack = ArrayDeque<Term>()")
        appendLine("            for (s in $source) {")
        if (unique) appendLine("                if (remaining.remove(s)) stack.addLast(Term(s))")
        else {
            appendLine("                if (s in \"abcd\".take(n)) {")
            appendLine("                    remaining.remove(s)")
            appendLine("                    stack.addLast(Term(s))")
            appendLine("                }")
        }
        appendLine("                else {")
        appendLine("                    require(s in \"$SIGNS\" && stack.size >= 2)")
        appendLine("                    val b = $take")
        appendLine("                    stack.addLast(Term(s, $args))")
        appendLine("                }")
        appendLine("            }")
        if (complete) appendLine("            require(remaining.isEmpty())")
        appendLine("            return Formula(id, stack.$result())")
        appendLine("        }")
    }
}

private data class Printer(val swap: Boolean, val position: Int, val spaced: Boolean, val grouped: Boolean) {
    private fun join(a: String, b: String, sign: String): String {
        val parts = if (swap) mutableListOf(b, a) else mutableListOf(a, b)
        parts.add(position, sign)
        val result = parts.joinToString(if (spaced) " " else "")
        return if (grouped) "($result)" else result
    }

    fun format(t: Node): String = if (t.leaf) t.key.uppercase()
        else join(format(t.left!!), format(t.right!!), SIGNS[t.index].toString())

    fun render(): String {
        val pattern = join("\${left.format(names)}", "\${right!!.format(names)}", "\$symbol")
        return " =\n            if (left == null) names[symbol - 'a'] else \"$pattern\"\n"
    }
}

private val parsers = buildList {
    for (reverse in flags) for (swap in flags) for (unique in flags)
        for (complete in flags) for (single in flags) add(Parser(reverse, swap, unique, complete, single))
}
private val printers = buildList {
    for (swap in flags) for (pos in 0..2) for (space in flags) for (group in flags)
        add(Printer(swap, pos, space, group))
}

// Both operands must participate. The same binary operation may occur on several tags.
// Compute the inverse library once, using the independent relational test of format 3.
private val plans by lazy {
    val ops = Expr.entries.filter { it != Expr.FIRST && it != Expr.SECOND }
    val inverses = Side.entries.associateWith { side ->
        ops.associateWith { op -> link(op.ordinal, listOf(op), inverseOptions, side).second }
    }
    buildList {
        for (a in ops) for (b in ops) for (c in ops) {
            val mapping = listOf(a, b, c)
            addAll(candidates(mapping, inverses.mapValues { (_, rules) -> mapping.map { rules.getValue(it) } }))
        }
    }
}

internal data class Probe(
    val id: String, val x: List<Int>, val goal: Int, val result: String, val read: String,
    val first: String, val text: String,
) {
    companion object {
        fun read(line: String): Probe {
            val p = line.split(' ', limit = 11)
            require(p.size == 11 && p[0] == "probe")
            require(p[1].matches(Regex("[a-d+*-]{7}")) && p[1].filter { it in 'a'..'d' }.toSet().size == 4)
            require(p[7].let { it == "?" || it.toIntOrNull() != null })
            require(p.slice(8..9).all { it in listOf("?", "+a", "!a") })
            return Probe(p[1], p.subList(2, 6).map(String::toInt), p[6].toInt(), p[7], p[8], p[9], p[10])
        }
    }
}

private data class Syntax(val parser: Parser, val printer: Printer, val key: List<String>, val printed: List<String>)
private data class Computation(val plan: Candidate, val key: List<String>, val predictions: List<Prediction>)
private fun marker(b: Boolean) = if (b) "+a" else "!a"
private fun matches(expected: String, actual: String) = expected == "?" || expected == actual

private data class Request(val index: Int, val field: String, val alternative: String? = null)

// Ask about a missing field before proposing another run. For a balanced tree,
// try the other placements of the same three operators, keeping inputs and goal
// fixed. No results of those runs are available to the forecast.
private fun questions(probes: List<Probe>) = sequence {
    for ((i, p) in probes.withIndex()) {
        if (p.result == "?") yield(Request(i, "value"))
        if (p.read == "?") yield(Request(i, "read"))
        if (p.first == "?") yield(Request(i, "first"))
        if (p.text == "?") yield(Request(i, "text"))
    }
    val p = probes.first()
    if (!p.id.matches(Regex("ab[+*-]cd[+*-]{2}"))) return@sequence
    val ops = p.id.filter { it in SIGNS }
    if (ops.toSet().size != 3) return@sequence
    for (a in ops) for (b in ops) if (a != b) {
        val c = ops.first { it != a && it != b }
        val id = "ab" + a + "cd" + b + c
        if (probes.any { it.id == id && it.x == p.x && it.goal == p.goal }) continue
        for (field in listOf("value", "read", "first")) yield(Request(0, field, id))
    }
}

/** A full program must use the very same intermediate trees for both boards.
 * Forecasts only name a missing measurement. They never supply its value. */
internal fun solve(lines: List<String>, operations: List<Expr>? = null): List<String> {
    require(lines.size in 1..16 && lines.all { it.length in 1..160 })
    val (failures, observations) = lines.partition { it.startsWith("reject ") }
    val rejected = failures.map {
        val fields = it.split(' ')
        require(fields.size == 3 && fields[1] in listOf("3", "4") && fields[2].matches(Regex("[a-d+*-]{1,15}")))
        fields[2] to fields[1].toInt()
    }
    val probes = observations.map(Probe::read)
    require(probes.isNotEmpty())
    val parses = parsers.mapNotNull { parser ->
        // A consumer of Formula.root needs the original operand order even
        // when an equivalent implementation is permitted.
        if (operations != null && (parser.swap || parser.backwards)) return@mapNotNull null
        if (rejected.any { (id, n) -> parser.parse(id, n) != null }) return@mapNotNull null
        parser to probes.map { parser.parse(it.id, 4) ?: return@mapNotNull null }
    }
    val queries = parses.map { it.second }.distinct().associateWith { key ->
        probes.mapIndexed { i, p -> Query(key[i], p.x, p.goal) }
    }
    val syntax = buildList {
        for ((parser, key) in parses) for (printer in printers) {
            val text = queries.getValue(key).map { printer.format(it.root) }
            if (probes.indices.all { matches(probes[it].text, text[it]) })
                add(Syntax(parser, printer, key, text))
        }
    }
    val values = buildList {
        for ((key, tests) in queries) for (plan in plans) {
            // In contract mode select only the forward body here. PrecisionKt
            // constructs the inverse separately, before any bodies are written.
            if (operations != null && (plan.direct != operations || plan.side != Side.LEFT)) continue
            val out = tests.mapNotNull { plan.predict(it) }
            if (out.size == tests.size && probes.indices.all { matches(probes[it].result, out[it].value.toString()) })
                add(Computation(plan, key, out))
        }
    }
    val reads = values.filter { c -> probes.indices.all { matches(probes[it].read, marker('a' in c.predictions[it].reads)) } }
    val numeric = reads.filter { c -> probes.indices.all { matches(probes[it].first, marker(c.predictions[it].first == 'a')) } }
    val meeting = ForgeCore.meet(
        syntax.size, numeric.size, ForgeCore.Profile.DESKTOP,
        forward = { syntax[it].key }, backward = { numeric[it].key },
        accepts = { i, j -> syntax[i].key == numeric[j].key },
        inputs = questions(probes),
        predict = { left, right, question ->
            val (i, field, alternative) = question
            val prediction = if (alternative == null) numeric[right].predictions[i] else {
                val key = checkNotNull(syntax[left].parser.parse(alternative, 4))
                checkNotNull(numeric[right].plan.predict(Query(key, probes[i].x, probes[i].goal)))
            }
            when (field) {
                "value" -> prediction.value.toString()
                "read" -> marker('a' in prediction.reads)
                "first" -> marker(prediction.first == 'a')
                else -> syntax[left].printed[i]
            }
        },
    )
    val trial = meeting.trial
    val evaluations = queries.size * (if (operations == null) plans.size else 1)
    println("parsers=" + parses.size + " syntax=" + syntax.size + " evaluations=" + evaluations +
        " values=" + values.size + " reads=" + reads.size + " numeric=" + numeric.size +
        " joint=" + trial.candidates + " decision=" + trial.selection.decision +
        " forecast=" + trial.evaluations)
    meeting.question?.let { (i, field, id) ->
        println("ask $i $field" + if (id == null) "" else " $id")
    }
    check(trial.selection.decision == ForgeCore.Decision.UNIQUE) { trial.selection.decision.toString() }
    val (l, r) = trial.selection.picks
    val form = syntax[l]
    val plan = numeric[r].plan
    println("mirror=" + form.parser.swap + " signs=" + plan.direct + " walk=" + plan.walk +
        " inverse=" + if (operations == null) plan.side else "deferred")
    val (value, fits) = plan.render()
    return listOf(value, fits, form.printer.render(), form.parser.render())
}

internal fun directions(operations: List<Expr>) = Side.entries.map { side ->
    plans.single { it.direct == operations && it.side == side }
}

fun main(args: Array<String>) {
    require(args.isEmpty())
    val bodies = solve(generateSequence(::readLine).take(17).toList())
    bodies.forEachIndexed { index, text -> File(index.toString()).writeText(text) }
}
