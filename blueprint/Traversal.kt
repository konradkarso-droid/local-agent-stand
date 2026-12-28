package com.uroboros.will.forge

/** The unknown child of an inverse call. The other child provides its known argument. */
internal enum class Side(val child: String, val known: String) {
    LEFT("left", "right"), RIGHT("right", "left");

    fun test(rule: Inverse, a: Int, b: Int, goal: Int) =
        if (this == LEFT) rule.test(a, b, goal) else rule.test(b, a, goal)
}

internal data class Node(val key: Char, val left: Node? = null, val right: Node? = null) {
    val index get() = key - '0'
    val leaf get() = left == null
}

private fun tree(id: String): Node {
    require(id.length == 7 && id.filter { it in 'a'..'d' }.toSet() == "abcd".toSet())
    val stack = ArrayDeque<Node>()
    for (c in id) {
        if (c in 'a'..'d') stack.addLast(Node(c))
        else {
            require(c in '0'..'2' && stack.size >= 2)
            val b = stack.removeLast()
            stack.addLast(Node(c, stack.removeLast(), b))
        }
    }
    return stack.single()
}

internal data class Query(val id: String, val x: List<Int>, val goal: Int) {
    val root = tree(id)
    init {
        require(x.size == 4 && x.all { it in -100..100 } && goal in -10000..10000)
    }
    fun line() = "$id " + x.joinToString(" ") + " $goal"
}

private data class Observation(val query: Query, val value: Int?, val reads: String?) {
    // Missing evidence never implies an absent read. A signed observation refers
    // to the entire, successfully completed call; an interrupted trace is unusable.
    fun matches(log: String): Boolean = when (reads?.firstOrNull()) {
        null -> true
        '!' -> reads[1] !in log
        '+' -> reads[1] in log
        else -> log == reads
    }

    companion object {
        fun parse(line: String): Observation {
            val p = line.split(' ')
            require(p.size in 8..9 && p[0] == "tree")
            val reads = p.getOrNull(8)
            require(reads == null || reads.matches(Regex("[a-d]{1,4}|[!+][a-d]")))
            val value = if (p[7] == "?") null else p[7].toInt()
            require(value != null || reads != null)
            return Observation(Query(p[1], p.subList(2, 6).map(String::toInt), p[6].toInt()), value, reads)
        }
    }
}

internal enum class Walk(val recurseLeft: Boolean, val recurseRight: Boolean) {
    SHALLOW(false, false), LEFT_ONLY(true, false), RIGHT_ONLY(false, true),
    TREE(true, true), FOLD_LEFT(true, true), FOLD_RIGHT(true, true);

    fun arrange(root: Node): Node {
        if (this != FOLD_LEFT && this != FOLD_RIGHT) return root
        val leaves = mutableListOf<Node>()
        val ops = mutableListOf<Char>()
        fun visit(t: Node) {
            if (t.leaf) leaves += t else {
                visit(t.left!!)
                ops += t.key
                visit(t.right!!)
            }
        }
        visit(root)
        return if (this == FOLD_LEFT) ops.indices.fold(leaves.first()) { acc, i ->
            Node(ops[i], acc, leaves[i + 1])
        } else ops.indices.reversed().fold(leaves.last()) { acc, i ->
            Node(ops[i], leaves[i], acc)
        }
    }
}

internal data class Prediction(val value: Int, val reads: String, val first: Char)

internal class Candidate(
    val walk: Walk, val side: Side?, val direct: List<Expr>, val inverse: List<Inverse>,
) {
    fun predict(q: Query, route: ((Node) -> Candidate)? = null): Prediction? {
        val reads = StringBuilder()
        fun value(t: Node): Int {
            if (t.leaf) {
                reads.append(t.key)
                return q.x[t.key - 'a']
            }
            // Simulate the order of the emitted Kotlin operands, including b - a.
            return when (val op = direct[t.index]) {
                Expr.REVERSED -> value(t.right!!) - value(t.left!!)
                Expr.FIRST -> value(t.left!!)
                Expr.SECOND -> value(t.right!!)
                else -> op.eval(value(t.left!!), value(t.right!!))
            }
        }
        val root = walk.arrange(q.root)
        fun supported(t: Node): Boolean = t.leaf ||
            ((walk.recurseLeft || t.left!!.leaf) && (walk.recurseRight || t.right!!.leaf) &&
                supported(t.left!!) && supported(t.right!!))
        if (!supported(root)) return null
        val answer = value(root)
        val flat = walk == Walk.FOLD_LEFT || walk == Walk.FOLD_RIGHT
        // The flat implementation collects every leaf in source order before folding.
        val first = if (flat) q.id.first() else reads.first()
        reads.clear()
        // Only model the reads of fits. Its Boolean answer is never requested here.
        fun follow(t: Node, goal: Int) {
            if (side == null || t.leaf) {
                value(t)
                return
            }
            val step = route?.invoke(t) ?: this
            val known = if (step.side == Side.LEFT) t.right!! else t.left!!
            val pending = if (step.side == Side.LEFT) t.left!! else t.right!!
            val next = step.inverse[t.index].next(value(known), goal) ?: return
            follow(pending, next)
        }
        follow(root, q.goal)
        return Prediction(answer, if (flat) q.id.filter { it in 'a'..'d' } else reads.toString(), first)
    }

    private fun flatBody(): String {
        val left = walk == Walk.FOLD_LEFT
        val args = if (left) "acc" to "parts[i + 1]" else "parts[i]" to "acc"
        val arms = direct.map { it.render(args.first, args.second) }
        return buildString {
            appendLine(" {")
            appendLine("            val parts = mutableListOf<Int>()")
            appendLine("            val ops = mutableListOf<Char>()")
            appendLine("            fun visit(t: Term) {")
            appendLine("                if (t.left == null) parts.add(x[t.symbol - 'a']) else {")
            appendLine("                    visit(t.left); ops.add(t.symbol); visit(t.right!!)")
            appendLine("                }")
            appendLine("            }")
            appendLine("            visit(this)")
            appendLine("            var acc = " + if (left) "parts.first()" else "parts.last()")
            appendLine("            for (i in " + (if (left) "ops.indices" else "ops.indices.reversed()") + ") {")
            appendLine("                val symbol = ops[i]")
            appendLine("                acc = " + cases(arms, "error(\"tag\")", "                "))
            appendLine("            }")
            appendLine("            return acc")
            appendLine("        }")
        }
    }

    fun render(): Pair<String, String> {
        val leaf = "x[symbol - 'a']"
        fun arg(child: String, recur: Boolean) =
            if (recur) "$child!!.value(x)" else "x[$child!!.symbol - 'a']"
        val a = arg("left", walk.recurseLeft)
        val b = arg("right", walk.recurseRight)
        val value = if (walk == Walk.FOLD_LEFT || walk == Walk.FOLD_RIGHT) flatBody()
            else " = " + cases(direct.map { it.render(a, b) }, leaf, "        ") + "\n"
        if (side == null) return value to " = value(x).toLong() == goal\n"
        val arms = inverse.map { rule -> rule.render { y -> side.child + ".fits(x, $y)" } }
        val fits = buildString {
            appendLine(" {")
            appendLine("            if (" + side.child + " == null) return $leaf.toLong() == goal")
            appendLine("            val known = " + side.known + "!!.value(x).toLong()")
            appendLine("            return " + cases(arms, "false", "            "))
            appendLine("        }")
        }
        return value to fits
    }
}

/** Seek a probe with the smallest worst-case tie among successful observations. */
private fun question(live: List<Candidate>): Query {
    val choices = mutableListOf<Query>()
    for (a in 0..2) for (b in 0..2) for (c in 0..2)
        choices += Query("ab" + a + "cd" + b + c, listOf(11, 13, 17, 19), 1)
    return choices.minBy { q ->
        val counts = live.mapNotNull { it.predict(q) }.groupingBy { it.value to it.reads }.eachCount()
        counts.values.maxOrNull() ?: Int.MAX_VALUE
    }
}

internal fun candidates(direct: List<Expr>, reverse: Map<Side, List<Inverse>>) =
    Walk.entries.map { Candidate(it, null, direct, emptyList()) } +
        Side.entries.map { Candidate(Walk.TREE, it, direct, reverse.getValue(it)) }

internal fun inferTraversal(
    direct: List<Expr>, reverse: Map<Side, List<Inverse>>, evidence: List<String>,
): Pair<String, String> {
    val candidates = candidates(direct, reverse)
    val observed = evidence.map(Observation::parse)
    val fitsValue = candidates.filter { c -> observed.all { it.value == null || c.predict(it.query)?.value == it.value } }
    val survivors = fitsValue.filter { c -> observed.all { row ->
        row.reads == null || c.predict(row.query)?.let { row.matches(it.reads) } == true
    } }
    val trial = ForgeCore.select(listOf(candidates.size), ForgeCore.Profile.DESKTOP) { ids ->
        ids.isEmpty() || candidates[ids.single()] in survivors
    }
    println("structures=" + candidates.size + " outputs=" + fitsValue.size +
        " traces=" + survivors.size + " decision=" + trial.decision)
    if (trial.decision == ForgeCore.Decision.AMBIGUOUS) println("ask " + question(survivors).line())
    check(trial.decision == ForgeCore.Decision.UNIQUE) { "structure " + trial.decision }
    val selected = candidates[trial.picks.single()]
    println("walk=" + selected.walk + " inverse=" + (selected.side?.name ?: "COMPARE"))
    return selected.render()
}
