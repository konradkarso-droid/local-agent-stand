package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Forms155 as F
import com.uroboros.will.forge.Panel156 as P

internal fun fresh158() = P.Kind.values().flatMap { kind ->
    (0 until 48).map { i ->
        val a = 41 + i % 8
        P.Task(kind, a, 11 + i / 8, 2 * a + 1 + (5 * i) % 17, "operand3")
    }
}

fun main() {
    val history = P.history()
    val bank = checkNotNull(F.learn(history))
    val reverse = checkNotNull(F.learn(history.reversed()))
    val tasks = fresh158()
    val used = (P.panel().map { it.before } + history.map { it.draft.code }).map { C.form(it)!!.values }.toSet()
    val prefix = "// keep\r\npackage sample\r\n\r\n"
    val suffix = "  \r\n// end\r\n"
    var stops = 0
    var wrapped = 0
    for (t in tasks) {
        val d = t.draft
        check(C.form(t.before)!!.values !in used)
        val probes = P.pool(d, true)
        val choice = checkNotNull(F.choose(bank, d, F.Mode.BOTH, probes))
        check(choice == F.choose(reverse, d, F.Mode.BOTH, probes))
        check(F.choose(bank, d, F.Mode.BOTH, probes, limit = 1) == null)
        for (invalid in listOf(
            d.copy(source = d.source.copy(revision = "other")),
            d.copy(source = d.source.copy(goal = "other")),
            d.copy(code = d.code.replace("score", "foreign")),
            d.copy(code = d.code + " + 0"),
            d.copy(code = d.code + "; sideEffect()"),
            d.copy(open = d.open + d.open.first()),
            d.copy(open = d.open.map { it.copy(expected = Int.MIN_VALUE) })
        )) {
            check(F.choose(bank, invalid, F.Mode.BOTH, probes) == null)
            stops++
        }
        val points = d.open + t.cases(listOfNotNull(choice.query))
        val spec = IntExamples.Spec(d.source.goal, "", points, emptyList())
        val original = checkNotNull(FileRepair.read(prefix + t.before + suffix, spec))
        val answer = choice.decide(choice.query?.let { t.answer(it) }) ?: continue
        val copy = checkNotNull(original.apply(answer, spec))
        check(copy == prefix + answer + suffix && original.diff(copy, spec) != null)
        check(original.diff(copy.replace("keep", "changed"), spec) == null)
        check(original.apply(answer + "\nfun extra() = 0", spec) == null)
        check(original.apply(answer.replace("score", "foreign"), spec) == null)
        wrapped++
    }
    check(F.learn(history + history.first().copy(accepted = false)) == null)
    check(F.learn(history, limit = 2640) == null)
    check(F.learn(List(8) { history.first() }) == null)
    val d = history.first().draft
    check(F.learn(history + history.first().copy(draft = d.copy(source = d.source.copy(goal = "other")))) == null)
    val one = P.Task(P.Kind.ORDER, 5, 3, 11, "s")
    val two = P.Task(P.Kind.DELETE, 5, 3, 11, "s")
    check(one.draft == two.draft && one.correct != two.correct)
    check(F.learn(history + C.Lesson(one.draft, one.correct, true) +
        C.Lesson(two.draft, two.correct, true)) == null)
    val outside = one.draft.copy(open = listOf(IntExamples.Case(997, 11), IntExamples.Case(0, -7777)))
    check(checkNotNull(F.choose(bank, outside, F.Mode.BOTH, P.fixed)).variants.isEmpty())
    println("reversed=" + tasks.size + " stops=$stops files=$wrapped")
    P.measure(bank, tasks)
}
