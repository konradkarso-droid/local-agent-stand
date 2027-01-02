package com.uroboros.will.forge

import com.uroboros.will.forge.Supervision184 as S
import com.uroboros.will.forge.Supervision184.Fork

// Только для эксперимента. Два противоположных ответа на R184 можно
// временно подставить в историю, но нельзя записать как опыт владельца.
private class Predictions185(val seed: Fork) {
    private val histories = seed.options.indices.map { S.history + seed.pair(it) }
    private val cache = mutableMapOf<Fork, List<Int?>>()

    fun options(f: Fork) = cache.getOrPut(f) {
        require(f.amount != seed.amount)
        histories.map { f.hint(it)?.option }
    }
}

private data class Rule185(val branch: Int, val divisor: Int, val residue: Int) {
    fun predict(f: Fork, options: List<Int?>): Int? {
        val flip = divisor != 0 && f.amount % divisor == residue
        return options[if (flip) 1 - branch else branch]
    }
}

private fun rules185(wide: Boolean) = (0..1).flatMap { branch ->
    listOf(Rule185(branch, 0, 0)) + (2..12).flatMap { divisor ->
        (0 until if (wide) divisor else 1).map { Rule185(branch, divisor, it) }
    }
}

private data class Session185(val live: List<Rule185>, val asked: List<Int>, val predictions: Int)

// Входы и оценки для закрытого экзамена этому коду не передаются.
// Порядок при ничьей задаёт список. Исключаем уже заданные суммы.
private fun infer185(bank: List<Rule185>, pool: List<Fork>, cache: Predictions185, balanced: Boolean,
                     ask: (Fork) -> StepPreference.Choice?): Session185 {
    var live = bank
    val asked = mutableListOf<Int>()
    var cost = 0
    while (live.size > 1 && S.history.size + asked.size < StepPreference.size.last) {
        var worst = live.size
        var probe: Fork? = null
        var votes = emptyList<Int>()
        for (f in pool) {
            if (f.amount in asked) continue
            val opinions = cache.options(f)
            if (null in opinions || opinions.distinct().size != 2) continue
            val projected = live.map { checkNotNull(it.predict(f, opinions)) }
            cost += projected.size
            val first = projected.count { it == 0 }
            val left = maxOf(first, live.size - first)
            if (left < worst) {
                worst = left
                probe = f
                votes = projected
                if (!balanced || left * 2 <= live.size + 1) break
            }
        }
        val f = probe ?: break
        asked.add(f.amount)
        val choice = ask(f)
        val answer = f.options.indices.singleOrNull { f.pair(it) == choice }
        if (answer == null || choice == null || f.lesson(answer, choice.kept.code) != choice)
            return Session185(emptyList(), asked, cost)
        live = live.filterIndexed { i, _ -> votes[i] == answer }
    }
    return Session185(live, asked, cost)
}

// Независимая разметка по видимым шагам R184. Номера вариантов меняются.
private data class Owner185(val other: Boolean, val period: Int, val residue: Int = 0, val changed: Boolean = false) {
    fun wants(f: Fork, exam: Boolean) =
        other xor (period > 0 && (f.amount - residue) % period == 0) xor (exam && changed)
}

private data class Row185(val session: Session185, val right: Int, val wrong: Int, val scoring: Int)

// Вторая доска R188 проверяет ровно те ответы, которые получил первый
// поиск. Если узкий поиск пуст, его нельзя подменять догадкой второй доски.
private fun guard188(first: Session185, receipts: Map<Fork, StepPreference.Choice>,
                     cache: Predictions185): Session185 {
    if (first.live.isEmpty()) return first
    check(first.asked == receipts.keys.map { it.amount })
    var wider = rules185(true)
    var cost = first.predictions
    for ((probe, choice) in receipts) {
        val vote = probe.options.indices.single { probe.pair(it) == choice }
        cost += wider.size
        wider = wider.filter { it.predict(probe, cache.options(probe)) == vote }
    }
    check(wider.containsAll(first.live))
    return first.copy(live = wider, predictions = cost)
}

private enum class Search185 { NARROW, WIDE, GUARD }

private fun Predictions185.usable(f: Fork) = options(f).let { null !in it && it.distinct().size == 2 }

private fun study185(repair: Boolean, adaptive: Boolean = false) {
    val all = ((121..180) + (229..239)).map(S::split)
    val default = all.single { it.amount == 232 }
    val seeds = if (adaptive) listOf(default, all.first(), all[all.size / 2], all.last()) else listOf(default)
    val coverage = seeds.associate { seed ->
        val trial = Predictions185(seed)
        trial to all.count { it !== seed && trial.usable(it) }
    }
    val cache = coverage.maxBy { it.value }.key
    if (adaptive) check(cache.seed.amount == 121 && coverage.getValue(cache) == 69)
    println("coverage=" + coverage.mapKeys { it.key.seed.amount })
    val original = all - cache.seed
    fun usable(f: Fork) = cache.usable(f)
    val pool = original.map { f ->
        if (usable(f) || !repair) f else Fork(f.amount, f.amount - 120, f.amount - 1)
    }
    val changed = pool.indices.count { pool[it] !== original[it] }
    if (!adaptive) check(pool.count(::usable) == 10)
    println("seed=" + cache.seed.amount + " repair=$repair before=" + original.count(::usable) + " after=" + pool.count(::usable) +
        " changed=$changed hints=" + 2 * (original.size * seeds.size + changed))
    for (f in pool) check(f.owner(false) != f.owner(true))
    val test = (181..228).map(S::split)
    check(pool.size == 70 && (pool + test).distinctBy { it.amount }.size == 118)
    val narrow = listOf(0) + (2..12)
    val owners = listOf(false, true).flatMap { other ->
        narrow.map { Owner185(other, it) } + (2..12).flatMap { d -> (1 until d).map { Owner185(other, d, it) } }
    }
    val series = linkedMapOf(
        "base" to owners.filter { it.residue == 0 },
        "offset" to owners.filter { it.residue != 0 },
        "outside" to listOf(Owner185(false, 13), Owner185(false, 17)),
        "changed" to listOf(Owner185(false, 0, changed = true)),
        "five" to listOf(Owner185(false, 5))
    )
    for (method in Search185.values()) {
        if (method == Search185.GUARD && !adaptive) continue
        val bank = rules185(method == Search185.WIDE)
        check(infer185(bank, pool, cache, true) { null }.live.isEmpty())
        check(infer185(bank, pool, cache, true) { S.history.first() }.live.isEmpty())
        for (balanced in listOf(false, true)) for (reverse in listOf(false, true)) {
            val inputs = if (reverse) pool.reversed() else pool
            for ((kind, people) in series) {
                val rows = people.map { owner ->
                    val receipts = linkedMapOf<Fork, StepPreference.Choice>()
                    val first = infer185(bank, inputs, cache, balanced) { probe ->
                        probe.ask(owner.wants(probe, false)).also { receipts[probe] = it }
                    }
                    val session = if (method == Search185.GUARD) guard188(first, receipts, cache) else first
                    check(session.asked.size <= 5 && session.asked.distinct() == session.asked)
                    var right = 0
                    var wrong = 0
                    for (f in test) {
                        val advice = session.live.map { it.predict(f, cache.options(f)) }.distinct().singleOrNull() ?: continue
                        if (advice == f.owner(owner.wants(f, true))) right++ else wrong++
                    }
                    Row185(session, right, wrong, test.size * session.live.size)
                }
                val accepted = rows.sumOf { it.right }
                val errors = rows.sumOf { it.wrong }
                if (kind == "base" || kind == "five" || method != Search185.NARROW && kind == "offset") check(errors == 0)
                val total = 48 * rows.size
                if (adaptive && balanced && method == Search185.NARROW && kind == "base") {
                    check(accepted == 1152 && rows.sumOf { it.session.asked.size } == 112)
                }
                if (adaptive && balanced && kind == "offset") {
                    when (method) {
                        Search185.NARROW -> check(errors == if (reverse) 1188 else 1460)
                        Search185.GUARD -> check(accepted == if (reverse) 1220 else 890)
                        Search185.WIDE -> check(accepted == if (reverse) 2538 else 2898)
                    }
                }
                val path = if (kind == "five") " path=" + rows.single().session.asked else ""
                println("seed=" + cache.seed.amount + " repair=$repair method=$method balance=$balanced reverse=$reverse $kind full=" +
                    rows.count { it.right == 48 } + "/" + rows.size + " advice=$accepted/$errors/" +
                    (total - accepted - errors) + " questions=" + rows.sumOf { it.session.asked.size } +
                    " predictions=" + rows.sumOf { it.session.predictions } +
                    " scoring=" + rows.sumOf { it.scoring } + path)
            }
        }
    }
}

fun main() {
    // Именно этот признак входит в перебор min(a+a,b) из StepPreference.
    val extra = S.split(232).ask(true)
    fun same(v: IntChain): Boolean {
        val (a, b) = v.steps
        return (minOf(2 * a.n, b.n) == 120) == (b.n == 120)
    }
    check((S.history + extra).all { same(it.kept) && same(it.declined) })
    check(!same(S.split(155).ask(true).declined))
    study185(false)
    study185(true)
    study185(false, adaptive = true)
}
