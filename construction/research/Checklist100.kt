package com.uroboros.will.forge

// Строки verdict поступают от внешнего контролёра синтетического опыта.
// ChecklistGraph сам не проверяет достоверность предъявленного свидетельства.
fun main() {
    val graph = ChecklistGraph
    val before = "- [ ] id:source gate:test stage:result"
    val result = "- [ ] id:confirm gate:test stage:result"
    val weak = graph.parse("$before\n$result assumes:source")
    val strict = graph.parse("$before\n$result depends:source")
    check(graph.close(graph.parse("$before\n$result"), "confirm", "guess") != null)
    check(graph.close(weak, "confirm", "guess") != null)
    check("confirm" in graph.reconcile(weak, weak).dismantled)
    check(graph.design(strict) == listOf("source", "confirm"))
    check(graph.close(strict, "confirm", "guess") == null)
    check(graph.close(strict, "source", " ") == null)
    check(ForgeGates.stages("$before\n$result assumes:source").refused.isNotEmpty())
    check(ForgeGates.stages("$before\n$result depends:source").refused.isEmpty())
    val once = checkNotNull(graph.close(strict, "source", "single"))
    check("source" in graph.reconcile(strict, once).closed)
    val counts = mutableMapOf<String, Int>()
    for (line in generateSequence(::readLine)) {
        val (verdict, n) = line.split(' ')
        check(verdict in setOf("blocked", "open", "match", "invalid", "conflict"))
        check(n.toInt() > 0 && verdict !in counts)
        // Одна проверка состояний на класс. Частоты передаёт Python.
        val checked = if (verdict == "blocked") strict else once
        val confirmed = if (verdict == "match")
            checkNotNull(graph.close(checked, "confirm", "independent"))
        else checked
        val state = graph.state(confirmed, "confirm")
        check((state == ChecklistGraph.State.CLOSED) == (verdict == "match"))
        check((state == ChecklistGraph.State.BLOCKED) == (verdict == "blocked"))
        counts[verdict] = n.toInt()
        println("$verdict $state $n")
    }
    check(counts.size == 5)
}
