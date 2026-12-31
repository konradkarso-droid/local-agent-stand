package com.uroboros.calculator

/** В приложения попадают связи проверенных частей, без компилятора и без ответов владельца.
 * Для одного повтора достаточно проекции входов либо одного соединения двух ветвей. */
object Joined {
    private data class Binding(val rule: String, val slots: List<Int>, val join: List<String>) {
        fun run(x: List<Int>): Int {
            val large = compiledRule(rule, slots.map { x[it] })
            if (join.isEmpty()) return large
            fun arg(i: Int) = x[join[i].toInt()]
            val small = if (join.size == 3) arg(2) else combine(join[2], arg(3), arg(4))
            return when (join[0]) {
                "left" -> combine(join[1], large, small)
                "right" -> combine(join[1], small, large)
                else -> error("Сторона соединения не определена")
            }
        }
    }

    private fun combine(op: String, left: Int, right: Int) = when (op) {
        "+" -> Math.addExact(left, right)
        "-" -> Math.subtractExact(left, right)
        "*" -> Math.multiplyExact(left, right)
        else -> error("Операция не определена")
    }

    private val rules = linkedMapOf<String, Binding>()
    private val probes = mutableMapOf<Int, MutableList<List<Int>>>()

    init {
        checkNotNull(javaClass.getResourceAsStream("/compositions.tsv")).bufferedReader().useLines { lines ->
            for (line in lines) {
                val parts = line.split('\t')
                val id = parts.first()
                if (id == "Q3" || id == "Q4") {
                    val n = id.last().digitToInt()
                    val row = parts[1].split(',').map(String::toInt)
                    require(row.size == n && row.all { it in 1..100 })
                    probes.getOrPut(n) { mutableListOf() }.add(java.util.List.copyOf(row))
                } else {
                    val n = id.length / 2
                    val slots = parts[2].map(Char::digitToInt)
                    require(n in 3..4 && slots.all { it in 0 until n } && parts[1].length == slots.size * 2 - 1)
                    require(parts.size in setOf(3, 6, 8))
                    check(rules.put(id, Binding(parts[1], slots, parts.drop(3))) == null)
                }
            }
        }
    }

    fun ids(n: Int) = rules.keys.filter { it.length == 2 * n + 1 }
    fun questions(n: Int): List<List<Int>> = java.util.List.copyOf(probes.getValue(n))
    fun calculate(id: String, x: List<Int>): Int {
        require(id.length == 2 * x.size + 1 && x.all { it in -100..100 })
        return rules.getValue(id).run(x)
    }
}
