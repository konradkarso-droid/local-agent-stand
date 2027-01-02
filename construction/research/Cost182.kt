package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Forms155 as F
import com.uroboros.will.forge.Panel156 as P

// Меняем лишь порядок контрольных входов после построения вариантов.
// Доступны черновик, живые тексты и прежний набор точек.
private enum class Order182 { LOCAL, ZERO, HIGH }

private fun ordered(d: C.Draft, pick: C.Choice, pool: List<Int>, mode: Order182): List<Int> {
    if (mode == Order182.LOCAL || pick.variants.isEmpty()) return pool
    val key = C.form(d.code)?.key ?: return pool
    if (pick.variants.any { C.form(it)?.key != key }) return pool
    val first = if (mode == Order182.ZERO) 0 else pool.maxOrNull() ?: return pool
    return if (first in pool) listOf(first) + (pool - first) else pool
}

private data class Cost182(val checks: Int, val predictions: Int, val caught: Int, val accepted: Boolean)

private fun measure(t: P.Task, pick: C.Choice, mode: Order182): Cost182 {
    val d = t.draft
    val pool = P.pool(d, true)
    val inputs = ordered(d, pick, pool, mode)
    check(inputs.size == pool.size && inputs.toSet() == pool.toSet())
    var count = 0
    var caught = 0
    fun result(ok: Boolean, checks: Int) = Cost182(checks, pick.predictions + count, caught, ok)
    if (pick.variants.isEmpty() || pick.variants.size > 1 && pick.query == null) return result(false, 0)
    val held = Witness151.select(d, pick, inputs) { count++ } ?: return result(false, 0)
    check(held != pick.query && d.open.none { it.input == held })
    check(count <= ForgeCore.Profile.MOBILE.budget && pick.predictions <= ForgeCore.Profile.MOBILE.budget)
    val patch = pick.decide(pick.query?.let(t::answer))
    val ref = t.cases(listOf(held))
    if (patch == null || !C.fits(patch, ref)) return result(false, 1)
    check(t.exact(patch))
    // После выбора воспроизводим каждый подставной ответ.
    pick.query?.let { x ->
        for (code in pick.variants.filterNot(t::exact)) {
            val wrong = checkNotNull(pick.decide(checkNotNull(IntExamples.operation(code)?.invoke(x))))
            check(wrong == code && !C.fits(wrong, ref))
            caught++
        }
    }
    return result(true, 1)
}

internal fun extra182() = P.Kind.values().flatMap { kind ->
    (0 until 48).map { i ->
        val a = 53 + i % 8
        P.Task(kind, a, 2 + i / 8, 2 * a + 1 + (7 * i) % 17, "operand4")
    }
}

fun main() {
    val bank = checkNotNull(F.learn(P.history()))
    val panels = listOf(P.panel(), fresh158(), extra182())
    for ((index, tasks) in panels.withIndex()) {
        val choices = tasks.map { t ->
            checkNotNull(F.choose(bank, t.draft, F.Mode.BOTH, P.pool(t.draft, true)))
        }
        val baseline = tasks.indices.map { measure(tasks[it], choices[it], Order182.LOCAL) }
        for (mode in Order182.values()) {
            val rows = tasks.indices.map { measure(tasks[it], choices[it], mode) }
            val changes = rows.zip(baseline)
            check(changes.none { (row, old) -> old.accepted && !row.accepted })
            val costs = P.Kind.values().map { k ->
                tasks.indices.filter { tasks[it].kind == k }.sumOf { rows[it].predictions }
            }
            println("panel=$index $mode ok=" + rows.count { it.accepted } +
                " checks=" + rows.sumOf { it.checks } + " questions=" + choices.count { it.query != null } +
                " predictions=" + costs.sum() + " $costs caught=" + rows.sumOf { it.caught } +
                " less=" + changes.count { it.first.predictions < it.second.predictions } +
                " more=" + changes.count { it.first.predictions > it.second.predictions })
            check(rows.all { it.accepted } && rows.sumOf { it.caught } == 144)
            check(choices.count { it.query != null } == 144)
            if (mode == Order182.LOCAL) check(costs.sum() == 1296)
            if (mode == Order182.HIGH) {
                check(costs.sum() == 1104 && changes.none { it.first.predictions > it.second.predictions })
            }
            if (mode == Order182.ZERO && index == 2) check(changes.count { it.first.predictions > it.second.predictions } == 8)
        }
    }
}
