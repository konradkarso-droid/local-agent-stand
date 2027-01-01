package com.uroboros.will.forge

/** Один вопрос для всех ещё возможных решений. Источник проб задаёт
 * конечный список, предметная область вычисляет прогноз или возвращает
 * null, если его нет или цена ответа неприемлема. Ответ владельца,
 * правильное решение и контрольные числа сюда не передаются. */
internal object ForgeQuestions {
    fun <Rule, Input : Any, Answer : Any> separate(
        live: List<Rule>, inputs: List<Input>, occupied: Set<Input> = emptySet(),
        budget: Int = Int.MAX_VALUE, predict: (Rule, Input) -> Answer?
    ): Input? {
        require(budget >= 0)
        if (live.size < 2) return null
        var left = budget
        val tried = occupied.toMutableSet()
        for (x in inputs) {
            if (!tried.add(x)) continue
            if (left < live.size) return null
            val seen = hashSetOf<Answer>()
            if (live.all { rule ->
                    left--
                    val answer = predict(rule, x)
                    answer != null && seen.add(answer)
                }) return x
        }
        return null
    }
}
