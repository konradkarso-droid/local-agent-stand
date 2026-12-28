/** Состояние ограниченного расчёта. Все правила читают снимок до шага. */
data class Arc(val i: Int, val j: Int, val k: Int, val m: Int, val delta: Int, val target: Int)

class Feedback(base: List<Int>, private val rules: List<Arc>, private val limit: Int = 32,
               snapshot: Set<Int> = emptySet()) {
    var current = base.toList()
        private set
    var steps = 0
        private set
    var period = 0
        private set
    var status = if (limit == 0) "limit" else "running"
        private set

    private val seen = mutableMapOf(current to 0)
    private val watchers = List(base.size) { java.util.TreeMap<Int, MutableList<Int>>() }
    private val applied = IntArray(rules.size)
    private var dirty = rules.indices.toMutableSet()

    init {
        require(limit in 0..32)
        require(snapshot.all { it in rules.indices })
        rules.forEachIndexed { index, r ->
            require(r.i in 0 until r.j && r.j < base.size && (r.target == r.i || r.target == r.j))
            // Первое чтение обязательно. Для исходного снимка оно же последнее.
            if (index in snapshot) return@forEachIndexed
            watchers[r.i].getOrPut(r.k) { mutableListOf() }.add(index)
            watchers[r.j].getOrPut(r.m) { mutableListOf() }.add(index)
        }
    }

    fun step() {
        check(status == "running")
        val next = current.toMutableList()
        for (index in dirty) {
            val r = rules[index]
            val amount = if (current[r.i] >= r.k && current[r.j] >= r.m) r.delta else 0
            next[r.target] += amount - applied[index]
            applied[index] = amount
        }
        steps++
        val before = seen[next]
        if (before != null) {
            period = steps - before
            status = if (period == 1) "stable" else "cycle"
        } else if (steps == limit) {
            status = "limit"
        } else {
            seen[next] = steps
            dirty.clear()
            for (i in current.indices) {
                val a = current[i]
                val b = next[i]
                if (a == b) continue
                val crossed = watchers[i].subMap(minOf(a, b), false, maxOf(a, b), true)
                for (ids in crossed.values) dirty.addAll(ids)
            }
        }
        current = next
    }

    fun report(): String {
        check(status != "running")
        val value = if (status == "stable") current.sum().toString() else "-"
        return "$status $steps $period $value"
    }

    fun finish(): String {
        while (status == "running") step()
        return report()
    }
}

/** У первой попытки остаётся собственная история и полный лимит.
 * Число после исправления отмечаем как предложение для проверки. */
fun retryCycle(base: List<Int>, rules: List<Arc>, snapshot: Set<Int>): String {
    val first = Feedback(base, rules)
    val report = first.finish()
    if (first.status != "cycle" || snapshot.isEmpty()) return report
    val next = Feedback(base, rules, snapshot = snapshot)
    next.finish()
    if (next.status != "stable") return report
    return "candidate ${first.steps} ${first.period} ${next.steps} ${next.current.sum()}"
}
