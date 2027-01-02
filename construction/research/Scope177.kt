package com.uroboros.will.forge

import com.uroboros.will.forge.ChecklistGraph as Graph
import com.uroboros.will.forge.Correction144 as C

/** Число действий — свойство плана IntChain, не число инструкций процессора.
 * Поддержаны только чистые цепочки Int. Условие приходит от постановщика,
 * не восстанавливается по молчанию или частоте выбора. Экспорта здесь нет. */
internal object Scope177 {
    enum class Goal { EFFECT, ORIGINAL, UNKNOWN }
    enum class Decision { GROUP, SINGLE, ASK_STEP, ASK_GOAL, STOP }

    data class Effect(val scale: Int, val shift: Int, val cap: Int?)
    data class Requirement(val source: C.Source, val goal: Goal, val effect: Effect,
                           val count: Int?, val first: IntChain.Step? = null)
    class Path private constructor(val code: String, val steps: List<IntChain.Step>, val effect: Effect) {
        companion object {
            fun plain(chain: IntChain): Path? {
                val (k, n) = chain.affineAfter() ?: return null
                return Path(chain.code, chain.steps, Effect(k, n, null))
            }
            fun bounded(program: Cold161.Program): Path? {
                val (k, n, cap) = program.affine() ?: return null
                return Path(program.code, checkNotNull(program.steps), Effect(k, n, cap))
            }
        }
    }

    class Review(val decision: Decision, val alternatives: Set<String>, val graph: Graph.Graph)

    fun review(source: C.Source, paths: List<Path?>, spec: Requirement): Review {
        // Отдельно проверяем область, соответствие заданию и возможность считать
        // тексты заменяемыми. Граф учитывает порядок. Доказательства строятся до close.
        val before = "- [ ] id:scope gate:test\n- [ ] id:match gate:test depends:scope"
        var g = Graph.parse(before)
        fun stop() = Review(Decision.STOP, emptySet(), g)
        if (source != spec.source || source.goal.isBlank() || source.revision.isBlank() ||
            paths.isEmpty() || paths.any { it == null } || (spec.count != null && spec.count <= 0)) return stop()
        g = checkNotNull(Graph.close(g, "scope", "typed Int paths, same task"))
        val fits = paths.filterNotNull().filter { p ->
            p.effect == spec.effect && (spec.count == null || p.steps.size == spec.count) &&
                (spec.first == null || p.steps.first() == spec.first)
        }.map { it.code }.toSet()
        if (fits.isEmpty()) return stop()
        val decision = when (spec.goal) {
            Goal.UNKNOWN -> Decision.ASK_GOAL
            Goal.ORIGINAL -> Decision.ASK_STEP
            Goal.EFFECT -> if (fits.size == 1) Decision.SINGLE else Decision.GROUP
        }
        val ask = when (decision) {
            Decision.ASK_GOAL -> "Достаточно указанного результата или нужно сохранить и способ вычисления?"
            Decision.ASK_STEP -> "Какой именно текст следует восстановить?"
            else -> null
        }
        val end = if (ask == null) "gate:test" else "gate:human ask:\"$ask\""
        val plan = Graph.parse(before + "\n- [ ] id:intent depends:match " + end)
        check(Graph.design(plan) == listOf("scope", "match", "intent"))
        check(Graph.close(plan, "intent", "premature") == null)
        g = checkNotNull(Graph.close(plan, "scope", g.byId.getValue("scope").evidence!!))
        g = checkNotNull(Graph.close(g, "match", "effect and required steps verified"))
        if (ask == null) g = checkNotNull(Graph.close(g, "intent", "complete effect contract"))
        check(Graph.questions(g) == listOfNotNull(ask))
        check((Graph.state(g, "intent") == Graph.State.CLOSED) == (ask == null))
        return Review(decision, fits, g)
    }
}

private fun plain177() {
    val source = C.Source("Прибавить 36 в два действия", Panel156.source.revision)
    val raw = listOf("прибавить 18, затем прибавить 18", "прибавить 12, затем прибавить 24",
        "прибавить 36", "прибавить 12, затем прибавить 23")
    val chains = raw.map { checkNotNull(IntChain.segment(it)) }
    val paths = chains.map { checkNotNull(Scope177.Path.plain(it)) }
    val spec = Scope177.Requirement(source, Scope177.Goal.EFFECT, Scope177.Effect(1, 36, null), 2)
    val reviewed = Scope177.review(source, paths, spec)
    check(reviewed.decision == Scope177.Decision.GROUP)
    check(reviewed.alternatives == paths.take(2).map { it.code }.toSet())
    check(Graph.questions(reviewed.graph).isEmpty())
    for ((i, chain) in chains.withIndex()) {
        val run = checkNotNull(IntExamples.operation(paths[i].code))
        for (x in Panel156.audit + listOf(Int.MAX_VALUE - 36, Int.MAX_VALUE - 15)) {
            val expected = x + if (i == 3) 35 else 36
            check(chain.apply(x) == expected && run(x) == expected)
        }
    }
    for (i in 0..1) {
        val required = spec.copy(first = chains[i].steps.first())
        val result = Scope177.review(source, paths, required)
        check(result.decision == Scope177.Decision.SINGLE && result.alternatives.single() == paths[i].code)
    }
    val wrong = spec.copy(first = IntChain.Step(IntChain.Op.ADD, 17))
    check(Scope177.review(source, paths, wrong).decision == Scope177.Decision.STOP)
    check(Scope177.Path.plain(checkNotNull(IntChain.segment("ограничить от 0 до 10"))) == null)
    println("plain accepted=" + reviewed.alternatives.size + "/4 questions=" + Graph.questions(reviewed.graph).size)
    for (path in paths) println(path.code + " accepted=" + (path.code in reviewed.alternatives))
}

fun main() {
    plain177()
    val tasks = Panel171.Style.values().flatMap { Panel171.panel(it).drop(24) }
    val totals = linkedMapOf<String, Int>()
    for (task in tasks) {
        val trial = task.trial
        val source = trial.draft.source
        val paths = trial.options.map { checkNotNull(Scope177.Path.bounded(it)) }
        val spec = Scope177.Requirement(source, Scope177.Goal.EFFECT,
            Scope177.Effect(1, task.expectedShift, task.expectedCap), 2)
        fun verify(id: String, req: Scope177.Requirement, expected: Scope177.Decision,
                   options: List<Scope177.Path?> = paths) {
            val r = Scope177.review(source, options, req)
            check(r.decision == expected)
            val flipped = Scope177.review(source, options.reversed(), req)
            check(flipped.decision == r.decision && flipped.alternatives == r.alternatives)
            if (expected == Scope177.Decision.GROUP) check(r.alternatives.size == 2)
            if (expected == Scope177.Decision.SINGLE) check(r.alternatives.single() == paths.first().code)
            totals[id] = totals.getOrDefault(id, 0) + 1
        }
        check(Route173.ask(trial, true) is Route173.Structure)
        verify("effect", spec, Scope177.Decision.GROUP)
        verify("first", spec.copy(first = paths.first().steps.first()), Scope177.Decision.SINGLE)
        verify("original", spec.copy(goal = Scope177.Goal.ORIGINAL), Scope177.Decision.ASK_STEP)
        verify("unknown", spec.copy(goal = Scope177.Goal.UNKNOWN), Scope177.Decision.ASK_GOAL)
        verify("stale", spec.copy(source = source.copy(revision = "old")), Scope177.Decision.STOP)
        verify("missing", spec, Scope177.Decision.STOP, paths.take(1) + listOf(null))
        verify("bound", spec, Scope177.Decision.SINGLE,
            Route173.shifted(trial).options.map { Scope177.Path.bounded(it) })
    }
    println(totals)
}
