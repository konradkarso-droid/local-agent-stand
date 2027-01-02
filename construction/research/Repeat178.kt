package com.uroboros.will.forge

import com.uroboros.will.forge.Panel156 as P
import com.uroboros.will.forge.Scope177 as S

// Правило результата из конструкции задачи. Значение первого и второго варианта
// не используется для вывода цели. Число действий задаём отдельным условием.
private fun effect(t: P.Task): S.Effect {
    val (a, b) = t.a to t.b
    return when (t.kind) {
        P.Kind.DELETE -> S.Effect(1, a, t.c)
        P.Kind.INSERT -> S.Effect(b, a * b - b, t.c)
        P.Kind.ORDER -> S.Effect(b, a, t.c)
        else -> error("Новая семья требует отдельной проверки")
    }
}

fun main() {
    var pairs = 0
    var exact = 0
    var unknown = 0
    var grouped = 0
    var one = 0
    var unresolved = 0
    val groups = mutableMapOf<P.Kind, Int>()
    for (task in P.panel() + fresh158()) {
        val trial = Cold161.trial(task.draft, task::answer)
        if (Signals164.describe(trial) == null) continue
        check(Route173.ask(trial, true) is Route173.Structure)
        pairs++
        groups[task.kind] = (groups[task.kind] ?: 0) + 1
        val paths = trial.options.map { checkNotNull(S.Path.bounded(it)) }
        val s = trial.draft.source
        val spec = S.Requirement(s, S.Goal.EFFECT, effect(task), null)
        val r = S.review(s, paths, spec)
        check(r.decision == S.Decision.GROUP && r.alternatives.size == 2 && ChecklistGraph.questions(r.graph).isEmpty())
        grouped++
        for (path in paths) {
            val counted = S.review(s, paths, spec.copy(count = path.steps.size))
            check(path.code in counted.alternatives && ChecklistGraph.questions(counted.graph).isEmpty())
            when (counted.decision) {
                S.Decision.SINGLE -> one++
                S.Decision.GROUP -> unresolved++
                else -> error("Пропущено требование")
            }
        }
        fun requires(goal: S.Goal, decision: S.Decision) {
            val check = S.review(s, paths, spec.copy(goal = goal))
            check(check.decision == decision && ChecklistGraph.questions(check.graph).size == 1)
        }
        requires(S.Goal.ORIGINAL, S.Decision.ASK_STEP)
        exact++
        requires(S.Goal.UNKNOWN, S.Decision.ASK_GOAL)
        unknown++
        check(S.review(s.copy(revision = ""), paths, spec).decision == S.Decision.STOP)
        check(S.review(s, emptyList(), spec).decision == S.Decision.STOP)
        check(S.review(s, paths, spec.copy(count = 0)).decision == S.Decision.STOP)
        check(S.review(s, paths, spec.copy(effect = spec.effect.copy(shift = spec.effect.shift + 1))).decision ==
            S.Decision.STOP)
    }
    check(pairs == 207 && one + unresolved == pairs * 2)
    println("original=$pairs families=$groups effectGroups=$grouped exactQuestions=$exact goalQuestions=$unknown")
    println("countSpecified single=$one stillEquivalent=$unresolved questions=0")
}
