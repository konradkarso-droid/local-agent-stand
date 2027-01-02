package com.uroboros.will.forge

import com.uroboros.will.CompileResult
import com.uroboros.will.forge.Correction144 as C
import com.uroboros.will.forge.Compare145 as Panel
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.io.path.createTempDirectory
import kotlinx.coroutines.runBlocking

// Реальные архив, проверка и компилятор. Вместо языковой модели — фиксированный черновик
// и явно переданный экспериментальный ответ на запрос ремонта.
fun main(args: Array<String>) = runBlocking {
    val root = createTempDirectory("live147").toFile()
    val mobile = File(args.single())
    val id = ForgeAdmission.TASK_ORDER
    val assets = mapOf("revision" to "6e9a72e67a403fccd065007031732657e2771fab",
        "CHECKLIST.md" to File(mobile, "CHECKLIST.md").readText(),
        "$id.md" to File(mobile, "docs/orders/$id.md").readText(),
        "audit.map" to """"util/TextFold.kt":"L1",""")
    var compiled = 0
    var run = 0
    val goal = "В Кузнице напиши функцию Kotlin score по примерам."
    val source = C.Source(goal, assets.getValue("revision"))
    suspend fun attempt(label: String, d: C.Draft, patch: String, expected: Int, pass: Boolean,
                        reused: Boolean = false): C.Lesson {
        val x = 1700 + ++run
        check(d.source == source && d.open.none { it.input == x })
        val examples = d.open.joinToString(", ") { it.input.toString() + " → " + it.expected }
        val text = "$goal Примеры: $examples\nКонтроль: $x → $expected"
        val input = ForgeAdmission.read(id, null, text, assets::getValue)
        val spec = input.spec as IntExamples.Spec
        check(input.intake.orderSha == source.revision && spec.goal == goal && spec.examples == d.open)
        check(!input.localFirst)
        var calls = 0
        val wiring = ForgeWiring({ draft ->
            val file = File(root, "Example.kt").apply { writeText(draft) }
            val jar = File(root, (++compiled).toString() + ".jar")
            val proc = ProcessBuilder("kotlinc", file.path, "-d", jar.path).inheritIO().start()
            if (!proc.waitFor(120, TimeUnit.SECONDS)) {
                proc.destroyForcibly()
                error("Нет ответа компилятора")
            }
            check(proc.exitValue() == 0 && jar.isFile)
            CompileResult.Success("")
        }, { system, message ->
            check("Контроль" !in message && x.toString() !in message)
            if (system.startsWith(ForgeRepair.CREATE)) d.code else {
                check(system == ForgeRepair.FIX_EXAMPLE)
                calls++
                patch
            }
        })
        val old = ForgeArchive.history(root).map { it.dir }.toSet()
        val r = wiring.runArchived(root, input, { true }) {}
        val accepted = ForgeArchive.history(root).single { it.dir !in old }.canExport()
        println("$label repairCalls=$calls compiled=" + r.attempts + " reused=" + r.lessonApplied +
            " stop=" + r.stop + " held=" + r.controlMatches + " export=$accepted")
        check(accepted == pass && r.lessonApplied == reused && calls == (if (reused) 0 else 1))
        if (pass) check(r.stop == null && r.controlMatches == 1 && r.attempts == 2)
        else if (patch.isNotEmpty()) check(r.stop == ForgeRun.Stop.SAMPLES && r.controlMatches == 0)
        return C.Lesson(d, r.draft, accepted)
    }
    try {
        val family = Panel.Family.SUM
        val lessons = Panel.train.mapIndexed { i, (a, b) ->
            val t = Panel.Task(family, a, b, Panel.gaps[i], "x")
            val d = t.draft.copy(source = source, open = t.samples(t.points + 256))
            val patch = checkNotNull(C.repair(d) {})
            attempt("train", d, patch, t.answer(1701 + i), true)
        }
        check(lessons.first().after.endsWith("coerceIn(5, 12)"))
        val same = lessons.first().draft
        attempt("same", same.copy(code = same.code.replace("x", "arg2")), "", 12, true, reused = true)
        val model = checkNotNull(C.learn(lessons))
        val t = Panel.targets(family).first()
        val new = t.draft.copy(source = source)
        val choice = C.choose(model, new)
        val q = checkNotNull(choice.query)
        val answer = t.answer(q)
        val patch = checkNotNull(choice.decide(answer))
        check(patch == t.correct())
        val d = new.copy(open = new.open + IntExamples.Case(q, answer))
        println("question=$q reply=$answer code=$patch")
        attempt("stock", d, "", t.answer(1708), false)
        attempt("wrong-control", d, patch, t.answer(1709) + 1, false)
        attempt("law", d, patch, t.answer(1710), true)
        attempt("replay", d, "", t.answer(1711), true, reused = true)
        println("runs=$run compiles=$compiled")
    } finally {
        root.deleteRecursively()
    }
}
