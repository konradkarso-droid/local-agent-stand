package com.uroboros.will.forge

// R69 на текущем ядре. Наружу уходит только вход вопроса, без пробных ответов.
internal object Question140 {
    enum class Mode { STOCK, FIRST, FULL, SELECT }
    data class Pick(val input: String?, val calls: Int = 0, val predictions: Int = 0)

    fun choose(code: String, rows: List<StringExamples.Case>, reserved: Set<String>,
               mode: Mode, limit: Int = 128): Pick {
        require(limit in 0..128)
        if (rows.size !in 2..11 || rows.distinctBy { it.input }.size != rows.size) return Pick(null)
        val current = StringExamples.review(code, rows, reserved)
        if (mode == Mode.STOCK || current.question != null || current.draft != null ||
            current.cuts != 0 || current.choices !in 2..4) return Pick(current.question)
        val left = linkedSetOf<Char>()
        val right = linkedSetOf<Char>()
        val original = StringExamples.read(code, { change ->
            left.addAll(change.groupValues[2].lowercase().toList())
            right.addAll(change.groupValues[3].toList())
        }) ?: return Pick(null)
        val failed = rows.indexOfFirst { original(it.input) != it.expected }
        if (failed < 0 || RepairBoards.trial(code, rows, failed) != null) return Pick(null)
        val to = right.singleOrNull() ?: return Pick(null)
        if (left.size !in 2..4 || to in left || (left + to).any { !it.isLetter() }) return Pick(null)
        val inputs = linkedSetOf<String>()
        for (size in 1..3) for (mask in 1 until (1 shl left.size)) {
            if (mask.countOneBits() != size) continue
            val s = left.filterIndexed { i, _ -> mask and (1 shl i) != 0 }.joinToString("")
            inputs += s
            inputs += s.reversed()
        }
        val probes = inputs.filter { x -> x !in reserved && rows.none { it.input == x } }
        var calls = 0
        var predictions = 0
        val found = linkedSetOf<String>()
        fun decide(): Pick {
            if (found.size != current.choices) return Pick(null, calls, predictions)
            val ops = found.map { checkNotNull(StringExamples.parse(it)) }
            val q = ForgeQuestions.separate(ops, probes, budget = ForgeCore.Profile.MOBILE.budget) { op, x ->
                predictions++
                op(x)
            }
            return Pick(q, calls, predictions)
        }
        for (x in probes) {
            for (mask in 0 until (1 shl x.length)) {
                if (calls >= limit) return Pick(null, calls)
                val y = x.mapIndexed { i, c -> if (mask and (1 shl i) != 0) to else c }.joinToString("")
                calls++
                val trial = StringExamples.review(code, rows + StringExamples.Case(x, y), reserved)
                trial.draft?.let { found.add(it) }
                // Пока известна лишь часть правок, их согласие не разрешает вопрос.
                if (mode == Mode.SELECT && found.size == current.choices) return decide()
            }
            if (mode == Mode.FIRST) return decide()
        }
        return decide()
    }
}
