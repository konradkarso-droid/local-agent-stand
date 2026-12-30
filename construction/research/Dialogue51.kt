package com.uroboros.will.tasks

import com.uroboros.will.forge.ApplicationPlan

private const val buy = "Создай приложение для расчёта стоимости покупки на компьютере по цене и количеству"
private const val trip = "Создай приложение для расчёта расстояния на компьютере по скорости и времени"
private const val stock = "Создай приложение для учёта материалов на компьютере, приход и списание, запрет ухода в минус"

private fun ForgeDialogue.turn(line: String): String? {
    val reply = ChatTaskPlan.receiveForge(this, line, ChatTaskPlan.forgeBuildRequest(line)) ?: return null
    check(reply.task == null && reply.project == null && reply.selected == null)
    return reply.message
}

private fun ForgeDialogue.waitFor(line: String, contains: String = "?") {
    val text = turn(line).orEmpty()
    check(active && contains in text && "Твой пример" !in text) { "$line → $text" }
}

private fun ForgeDialogue.accept(goal: String, answer: String, saved: String) {
    val result = turn(answer)
    val fresh = ApplicationPlan.design(goal, saved, ProjectWords())
    check(fresh.example == saved && result == fresh.describe() && !active) { "$answer → $result" }
}

fun main() {
    val scores = linkedMapOf<String, Int>()
    fun scenario(name: String, run: ForgeDialogue.() -> Unit) {
        ForgeDialogue().run()
        scores[name] = 1 + scores.getOrDefault(name, 0)
    }
    for (q in listOf(0, 1, 12, 31)) for (r in listOf(0, 7, 28, 91)) {
        val n = List(q) { r }.sum()
        val purchase = "взяли $q шт по $r руб"
        val wrong = "Например, $purchase, получилось ${n + 2} руб"
        val drive = "ехали $q ч со скоростью $r км/ч"
        val exact = "$drive, проехали $n км"
        scenario("correct") {
            waitFor(buy)
            waitFor(wrong, "$r × $q = $n")
            waitFor("Итог ${n + 1}", "$r × $q = $n")
            accept(buy, "Итог $n", "взяли $q шт, по $r руб, Итог $n")
        }
        scenario("replace") {
            waitFor(trip)
            waitFor("Например, ехали 9 ч со скоростью 33 км/ч, путь 298 км", " = 297")
            accept(trip, exact, exact)
        }
        scenario("cancel") {
            waitFor(buy)
            waitFor(wrong)
            check("Оставил проект" in turn("Отмена").orEmpty())
            check(!active && turn("Итог $n") == null)
        }
        scenario("switch") {
            waitFor(buy)
            waitFor(wrong)
            waitFor(trip)
            accept(trip, "Например, $exact", "Например, $exact")
        }
        scenario("rejected") {
            waitFor(stock)
            for (p in listOf("на склад со склада поступило", "со склада поступило", "не поступило")) {
                waitFor("Например, было $q, $p $r, списали 0, осталось ${q + r}")
            }
            waitFor("Например, было $q, поступило $r, поступило $r, списали 0, осталось ${q + r + r}")
            val sample = "было $q, поступило $r, затем поступило $r, списали 0, осталось ${q + r + r}"
            accept(stock, sample, sample)
        }
        scenario("missing") {
            waitFor(trip)
            waitFor("Например, $drive", "расстояние")
            accept(trip, "$n", "например, $drive, расстояние $n".removePrefix("например, "))
        }
    }
    println(scores)
}
