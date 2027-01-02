package com.uroboros.will.forge

import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Forms155 as F
import com.uroboros.will.forge.Panel156 as P
import java.io.File
import kotlinx.coroutines.runBlocking

fun main(args: Array<String>) = runBlocking {
    val hold = listOf(-20001, 20001)
    var disputed = 0
    var sameText = 0
    var sameBehavior = 0
    var refused = 0
    val history = P.school().map { t ->
        val trial = Cold161.trial(t.draft, t::answer)
        val chosen = checkNotNull(Cold161.representative(trial, true))
        val checks = t.cases(hold)
        check(C.fits(chosen.code, checks) && !C.fits(t.before, checks))
        val alternatives = trial.options.filter { it != chosen }
        val wanted = if (alternatives.isEmpty()) chosen else {
            disputed++
            val other = alternatives.single()
            check(other.affine() != null && other.affine() == chosen.affine())
            val bound = other.bound + 1
            val body = other.code.substringAfter(" = ").substringBefore(".coerceAtMost(")
            val changed = IntChain.Step(IntChain.Op.ADD, 1)
            val steps = checkNotNull(other.steps) + changed
            val variants = listOf(
                other.copy(bound = bound, code = other.code.substringBeforeLast('(') + "($bound)"),
                other.copy(steps = steps, code = other.code.replace(body, changed.render(body))),
                other.copy(steps = null),
                other.copy(code = other.code.replace(body, changed.render(body)))
            )
            check(variants[0].affine() != null && variants[1].affine() != null)
            for (bad in variants) {
                val conflict = trial.copy(options = listOf(chosen, bad))
                check(Cold161.representative(conflict, true) == null)
                refused++
            }
            other
        }
        if (wanted.code == chosen.code) sameText++
        val audit = (P.audit + hold + trial.draft.open.map { it.input }).distinct()
        val left = checkNotNull(IntExamples.operation(chosen.code))
        val right = checkNotNull(IntExamples.operation(wanted.code))
        if (audit.all { left(it) == t.answer(it) && right(it) == t.answer(it) }) sameBehavior++
        C.Lesson(trial.draft, chosen.code, true)
    }
    println("disputed=$disputed sameText=$sameText sameBehavior=$sameBehavior refused=$refused")
    check(disputed == 13 && sameText == 29 && sameBehavior == 42 && refused == 52)
    val bank = checkNotNull(F.learn(history))
    archived159(File(args.single()), bank, setOf(P.Kind.NUMBER, P.Kind.ORDER, P.Kind.MIX))
}
