package com.uroboros.will.forge

import java.io.File

/**
 * One bit per (operator, shape). A set bit descends right. For two leaves
 * there is no subtree to skip, so retain the original direction.
 */
private fun cell(op: Int, shape: Int) = 1 shl (3 * op + shape)

private fun Node.choice(): Int {
    val a = left ?: return 0
    val b = checkNotNull(right)
    return when {
        a.leaf && b.leaf -> 0
        a.leaf -> cell(index, 0)
        b.leaf -> cell(index, 1)
        else -> cell(index, 2)
    }
}

private fun Node.relevant(): Int = if (leaf) 0 else choice() or left!!.relevant() or right!!.relevant()

private class Policy(val mask: Int, val plans: List<Candidate>) {
    fun predict(q: Query) = checkNotNull(plans.first().predict(q) { t ->
        if (mask and t.choice() != 0) plans.last() else plans.first()
    })

    fun render(): String {
        if (mask == 0) return plans.first().render().second
        val shapes = listOf("left.left == null && right.left != null",
            "left.left != null && right.left == null", "left.left != null && right.left != null")
        val tests = (0..2).map { op ->
            shapes.filterIndexed { i, _ -> mask and cell(op, i) != 0 }.joinToString(" || ").ifEmpty { "false" }
        }
        fun arms(plan: Candidate) = plan.inverse.map { rule ->
            rule.render { y -> plan.side!!.child + ".fits(x, $y)" }
        }
        return buildString {
            appendLine(" {")
            appendLine("            if (left == null) return x[symbol - 'a'].toLong() == goal")
            appendLine("            checkNotNull(right)")
            val test = tests.distinct().singleOrNull() ?: cases(tests, "false", "            ")
            appendLine("            val descendRight = " + test)
            appendLine("            if (descendRight) {")
            appendLine("                val known = left.value(x).toLong()")
            appendLine("                return " + cases(arms(plans.last()), "false", "                "))
            appendLine("            }")
            appendLine("            val known = right.value(x).toLong()")
            appendLine("            return " + cases(arms(plans.first()), "false", "            "))
            appendLine("        }")
        }
    }
}

private fun traceMatches(policy: Policy, p: Probe): Boolean {
    val id = p.id.map { if (it in "+-*") '0' + "+-*".indexOf(it) else it }.joinToString("")
    val prediction = policy.predict(Query(id, p.x, p.goal))
    return (p.read == "+a") == ('a' in prediction.reads) &&
        (p.first == "+a") == (prediction.first == 'a')
}

fun main(args: Array<String>) {
    require(args.size == 3 && args[0] in listOf("behavior", "trace"))
    val limit = args[1].toInt().also { require(it in 0..9) }
    val lines = generateSequence(::readLine).take(17).toList()
    val probes = lines.filter { it.startsWith("probe ") }.map(Probe::read)
    val trace = args[0] == "trace"
    if (trace) require(probes.all { it.read != "?" && it.first != "?" }) { "Missing trace" }

    val catalogue = File(args[2]).readLines()
    require(catalogue.size == 2129 || catalogue.size == 4257)
    // The existing constructor supplies the meaning of tags, not Kotlin code.
    val mapping = catalogue.first().split(' ').map { y ->
        Expr.entries.single { it.eval(7, 3) == y.toInt() }
    }
    require(mapping.size == 3 && mapping.toSet().size == 3)
    val forward = lines.map { line ->
        if (!line.startsWith("probe ")) line else line.split(' ', limit = 11)
            .toMutableList().apply { set(8, "?"); set(9, "?") }.joinToString(" ")
    }
    val bodies = solve(forward, mapping).toMutableList()
    val plans = directions(mapping)
    val workload = catalogue.drop(1).map { line ->
        val p = line.split(' ')
        require(p.size == 7)
        val q = Query(p[0], p.subList(1, 5).map(String::toInt), p[5].toInt())
        check(plans.first().predict(q)?.value == p[6].toInt())
        q
    }
    // First enforce constraints. Only then rank equivalent solutions. Ties
    // prefer fewer changed cells, followed by stable enumeration order.
    val allowed = (0 until 512).filter { it.countOneBits() <= limit }.map { Policy(it, plans) }
        .filter { policy -> !trace || probes.all { traceMatches(policy, it) } }
    check(allowed.isNotEmpty()) { "No policy satisfies the requested trace and budget" }
    // At most two of nine bits can affect a four-input query. Share each
    // forecast across all policies indistinguishable on this tree. Include
    // the baseline for comparison even if the trace ruled it out.
    val scores = IntArray(512)
    var forecasts = 0
    val measured = if (allowed.first().mask == 0) allowed else allowed + Policy(0, plans)
    for ((bits, rows) in workload.groupBy { it.root.relevant() }) {
        for (group in measured.groupBy { it.mask and bits }.values) {
            val reads = rows.sumOf { group.first().predict(it).reads.length }
            forecasts += rows.size
            for (p in group) scores[p.mask] += reads
        }
    }
    val best = allowed.minWith(compareBy({ scores[it.mask] }, { it.mask.countOneBits() }, { it.mask }))
    println("precision=" + args[0] + " samples=" + workload.size + " policies=" + allowed.size +
        " forecasts=" + forecasts + " mask=" + best.mask +
        " changes=" + best.mask.countOneBits() + " readsBefore=" + scores[0] + " readsAfter=" + scores[best.mask])
    bodies[1] = best.render()
    bodies.forEachIndexed { index, text -> File(index.toString()).writeText(text) }
}
