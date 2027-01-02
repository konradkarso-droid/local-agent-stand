package com.uroboros.will.forge

import com.uroboros.will.CompileResult
import com.uroboros.will.forge.Forms155 as F
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.io.path.createTempDirectory
import kotlinx.coroutines.runBlocking

// По образцу FileRepairTest и Live147. В модельном слоте отвечает испытуемый поиск.
fun main(args: Array<String>) = runBlocking {
    archived159(File(args.single()), checkNotNull(F.learn(Panel156.history())), Panel156.Kind.values().toSet())
}

internal suspend fun archived159(mobile: File, bank: F.Bank, kinds: Set<Panel156.Kind>) {
    val root = createTempDirectory("live159").toFile()
    val id = ForgeAdmission.REPAIR_ORDER
    val assets = mapOf("revision" to Panel156.source.revision,
        "CHECKLIST.md" to File(mobile, "CHECKLIST.md").readText(),
        "$id.md" to File(mobile, "docs/orders/$id.md").readText(),
        "audit.map" to """"util/TextFold.kt":"L1",""")
    val prefix = "// keep-prefix\r\npackage sample\r\n\r\n"
    val suffix = "  \r\n// keep-suffix\r\n"
    var compiled = 0
    var run = 0
    suspend fun attempt(t: Panel156.Task, scenario: String) {
        val d = t.draft
        val pool = Panel156.pool(d, true)
        val choice = checkNotNull(F.choose(bank, d, F.Mode.BOTH, pool))
        val x = checkNotNull(Witness151.select(d, choice, pool) {})
        val q = choice.query
        val reply = q?.let { t.answer(it) }
        val answer = checkNotNull(choice.decide(reply))
        val open = d.open + t.cases(listOfNotNull(q))
        val shown = open.joinToString(", ") { it.input.toString() + " → " + it.expected }
        val held = t.answer(x) + if (scenario == "reject") 1 else 0
        val text = d.source.goal + " Примеры: $shown\nКонтроль: $x → $held"
        val original = prefix + d.code + suffix
        val input = ForgeAdmission.read(id, original, text, assets::getValue)
        check(!input.searchRepair && input.intake.orderSha == d.source.revision)
        check(input.spec?.goal == d.source.goal)
        val folder = File(root, (++run).toString()).apply { mkdir() }
        var calls = 0
        val wiring = ForgeWiring({ draft ->
            val file = File(folder, "Example.kt").apply { writeText(draft) }
            val jar = File(folder, (++compiled).toString() + ".jar")
            val proc = ProcessBuilder("kotlinc", file.path, "-d", jar.path).inheritIO().start()
            if (!proc.waitFor(120, TimeUnit.SECONDS)) {
                proc.destroyForcibly()
                error("Нет ответа компилятора")
            }
            check(proc.exitValue() == 0 && jar.isFile)
            CompileResult.Success("")
        }, { system, message ->
            check(system == ForgeRepair.FIX_EXAMPLE)
            check("Контроль" !in message && "keep-" !in message)
            calls++
            if (scenario == "empty") "" else answer
        })
        val r = wiring.runArchived(folder, input, { true }) {}
        val accepted = ForgeArchive.history(folder).single().canExport()
        println(t.kind.toString() + " $scenario q=$q control=$x calls=$calls attempts=" +
            r.attempts + " export=$accepted stop=" + r.stop)
        check(calls == 1 && accepted == (scenario == "ok"))
        if (scenario == "empty") {
            check(r.stop == ForgeRun.Stop.REPAIR_STOPPED && r.attempts == 1)
            return
        }
        check(r.attempts == 2 && r.draft == prefix + answer + suffix && input.initialDraft == original)
        if (accepted) check(r.stop == null && r.controlMatches == 1 && t.exact(answer))
        else check(r.stop == ForgeRun.Stop.SAMPLES && r.controlMatches == 0)
    }
    try {
        val tasks = Panel156.panel().filter { it.kind in kinds }.distinctBy { it.kind }
        val mixed = tasks.single { it.kind == Panel156.Kind.MIX }
        attempt(mixed, "empty")
        attempt(mixed, "reject")
        tasks.forEach { attempt(it, "ok") }
        println("runs=$run compiles=$compiled")
    } finally {
        root.deleteRecursively()
    }
}
