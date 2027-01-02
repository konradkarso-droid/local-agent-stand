package com.uroboros.will.forge

// Проверяем форму индексной записи. Квитанций принятой сборки у панели нет.
fun main() {
    val pools = generateSequence(::readLine).distinct().toList()
    require(pools.isNotEmpty())
    var accepted = 0
    var missing = 0
    var changed = 0
    for (pool in pools) {
        fun build() = pool.split(";").mapIndexed { i, raw ->
            val (a, b, clip) = raw.split(",").map { it.toInt() }
            IntFragment(i.toString(), "b".repeat(40), IntChain.compose(a, b, clip == 1))
        }
        fun refs(items: List<IntFragment>): List<Pair<String, String>> {
            val snapshot = FragmentBook.snapshot(items)
            return List(snapshot.length()) {
                val entry = snapshot.getJSONObject(it)
                entry.getString("run") to entry.getString("hash")
            }
        }
        val original = refs(build())
        check(original == refs(build()))
        accepted++
        for (i in original.indices) {
            val parts = build().toMutableList()
            val old = parts.removeAt(i)
            check(original != refs(parts))
            missing++
            parts.add(i, IntFragment(old.run, old.revision, IntChain.compose(9999, 0, false)))
            check(original != refs(parts))
            changed++
        }
    }
    println("books=$accepted removed=$missing changed=$changed")
}
