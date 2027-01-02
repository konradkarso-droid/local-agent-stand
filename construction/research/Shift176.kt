package com.uroboros.will.forge

import com.uroboros.will.forge.Panel171 as P

// Советы и проверенные решения считаются раздельно. Совет не становится уроком.
private enum class Check176 { NEVER, EIGHT, EACH }

private fun experiment176(name: String, data: List<P.Task>, model: Contrast172.Model,
                          invert: (Int) -> Boolean) {
    for (mode in Check176.values()) {
        val suggestions = Panel165.Score()
        val asked = mutableListOf<Int>()
        var active = true
        for ((i, t) in data.withIndex()) {
            val advice = if (active) model.advise(t.pair) else null
            val review = when (mode) {
                Check176.NEVER -> false
                Check176.EIGHT -> active && i % 8 == 0
                Check176.EACH -> true
            }
            val chosen = t.answer(invert(i))
            if (!review) {
                suggestions.add(advice, chosen)
                continue
            }
            val p = t.trial.options.first()
            val sum = checkNotNull(p.steps).sumOf { it.n }
            val label = Active175.checked(t, chosen) { x -> minOf(x + sum, p.bound) }
            asked.add(i + 1)
            if (advice != label.code) active = false
        }
        check(asked.size + suggestions.right + suggestions.wrong + suggestions.silent == data.size)
        println("$name $mode confirmed=" + asked.size + " last=" + asked.lastOrNull() + " advice=$suggestions")
    }
}

fun main() {
    val panel = P.panel(P.Style.OFFSET)
    val lessons = panel.take(24).map { t ->
        val p = t.trial.options.first()
        val sum = checkNotNull(p.steps).sumOf { it.n }
        Active175.checked(t, t.first) { x -> minOf(x + sum, p.bound) }
    }
    val fit = checkNotNull(Contrast172.learn(lessons.take(12), lessons.drop(12)))
    check(fit.rules.isNotEmpty())
    val test = panel.drop(24).take(48)
    experiment176("steady", test, fit) { false }
    experiment176("switch", test, fit) { it >= 12 }
    experiment176("between", test, fit) { it in 12..15 }
    experiment176("opposite", test, fit) { true }
}
