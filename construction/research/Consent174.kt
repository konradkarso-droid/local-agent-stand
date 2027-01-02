package com.uroboros.will.forge

import com.uroboros.will.CompileResult
import com.uroboros.will.forge.Cold161.Trial
import com.uroboros.will.forge.Panel171 as P
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.io.path.createTempDirectory
import kotlinx.coroutines.runBlocking

// Местная имитация одного вопроса. Внешняя проверка владельца не моделируется.
internal class Consent174 private constructor(private val trial: Trial, private val channel: String,
                                              val ask: Route173.Structure) {
    companion object {
        fun start(t: Trial, channel: String): Consent174? {
            if (channel.isBlank()) return null
            val snapshot = t.copy(draft = t.draft.copy(open = t.draft.open.toList()),
                options = t.options.map { it.copy(steps = it.steps?.toList()) })
            val ask = Route173.ask(snapshot, true) as? Route173.Structure ?: return null
            return Consent174(snapshot, channel, ask)
        }
    }

    class Button internal constructor(val title: String)
    private val specific = ask.question.buttons.associateBy { Button(it.text) }
    val either = Button("Подходит любой из этих двух вариантов")
    val cancel = Button("Оставить открытым")
    val buttons get() = specific.keys + listOf(either, cancel)
    private var waiting = true
    private var allowed = emptySet<String>()
    private var closed = false

    fun simulate(code: String): Button {
        val pick = simulate168(ask.pair, ask.question, code)
        return specific.entries.single { it.value === pick }.key
    }

    fun reply(current: Trial, here: String, button: Button?): Set<String> {
        if (!waiting || here != channel) return emptySet()
        waiting = false
        if (trial != current || button == null || button === cancel) return emptySet()
        allowed = if (button === either) trial.options.map { it.code }.toSet()
        else setOfNotNull(ask.question.resolve(ask.pair, specific[button]))
        return allowed.toSet()
    }

    // Без прохождения контроля нет решения. Свободный выбор не учит точному предпочтению.
    class Result(val code: String, val lesson: Contrast172.Label?)
    fun finish(current: Trial, compiledText: String, archiveAccepted: Boolean): Result? {
        if (waiting || closed) return null
        closed = true
        if (trial != current || !archiveAccepted || compiledText !in allowed) return null
        val label = allowed.singleOrNull()?.let { Contrast172.Label(ask.pair, it) }
        return Result(compiledText, label)
    }
}

private fun controls(t: Trial) {
    val channel = "exercise"
    val one = t.options.first().code
    val two = t.options.last().code
    fun begin() = checkNotNull(Consent174.start(t, channel))
    val stale = t.copy(draft = t.draft.copy(code = t.draft.code + " "))
    val changed = t.copy(draft = t.draft.copy(source = t.draft.source.copy(revision = "different")))
    val cases = listOf(stale, changed, t.copy(options = t.options.reversed()))
    for (other in cases) {
        val q = begin()
        check(q.reply(other, channel, q.either).isEmpty())
        check(q.reply(t, channel, q.either).isEmpty())
        check(q.finish(t, one, true) == null)
        val r = begin()
        check(r.reply(t, channel, r.either).size == 2)
        check(r.finish(other, one, true) == null)
    }
    for (answer in listOf(null, begin().either, begin().simulate(one), Consent174.Button("да"))) {
        val q = begin()
        check(q.reply(t, channel, answer).isEmpty() && q.finish(t, one, true) == null)
    }
    val stop = begin()
    check(stop.reply(t, channel, stop.cancel).isEmpty() && stop.finish(t, one, true) == null)
    for (code in listOf(one, two)) {
        val q = begin()
        val key = q.simulate(code)
        check(q.reply(t, "foreign", key).isEmpty())
        check(q.reply(t, channel, key) == setOf(code))
        check(q.reply(t, channel, q.either).isEmpty())
        check(q.finish(t, code, true)?.lesson?.code == code && q.finish(t, code, true) == null)
        val free = begin()
        check(free.reply(t, channel, free.either) == setOf(one, two))
        check(checkNotNull(free.finish(t, code, true)).lesson == null)
    }
    for ((compiled, ok) in listOf(two to true, one to false, (one + " ") to true)) {
        val q = begin()
        check(q.reply(t, channel, q.simulate(one)) == setOf(one))
        check(q.finish(t, compiled, ok) == null && q.finish(t, one, true) == null)
    }
    check(Consent174.start(Route173.shifted(t), channel) == null)
}

// Путь R168. Намеренная замена уже после выбора проверяет предел числового контроля.
private suspend fun live174(mobile: File) {
    val base = P.make("x", 18, 18, -6, 810, IntChain.Op.ADD, false).trial
    val d = base.draft.copy(open = base.draft.open + IntExamples.Case(997, 810))
    val t = base.copy(draft = d)
    val x = -20001
    val id = ForgeAdmission.REPAIR_ORDER
    val assets = mapOf("revision" to d.source.revision,
        "CHECKLIST.md" to File(mobile, "CHECKLIST.md").readText(),
        "$id.md" to File(mobile, "docs/orders/$id.md").readText(),
        "audit.map" to """"util/TextFold.kt":"L1",""")
    val prefix = "// keep-prefix\r\npackage sample\r\n\r\n"
    val suffix = "  \r\n// keep-suffix\r\n"
    val original = prefix + d.code + suffix
    val shown = d.open.joinToString(", ") { it.input.toString() + " → " + it.expected }
    var compiled = 0
    suspend fun attempt(mode: String) {
        val q = checkNotNull(Consent174.start(t, "copy"))
        val chosen = t.options[if (mode == "second") 1 else 0].code
        val button = when (mode) {
            "either" -> q.either
            "cancel" -> q.cancel
            else -> q.simulate(chosen)
        }
        val allowed = q.reply(t, "copy", button)
        val answer = if (mode == "swap") t.options.last().code else allowed.sorted().firstOrNull()
        val held = x + 36 + if (mode == "reject") 1 else 0
        val text = d.source.goal + " Примеры: $shown\nКонтроль: $x → $held"
        val input = ForgeAdmission.read(id, original, text, assets::getValue)
        check(!input.searchRepair && input.intake.orderSha == d.source.revision)
        check(input.spec?.goal == d.source.goal)
        val folder = createTempDirectory("live168").toFile()
        try {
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
                answer.orEmpty()
            })
            val r = wiring.runArchived(folder, input, { true }) {}
            val accepted = ForgeArchive.history(folder).single().canExport()
            val actual = r.draft.removePrefix(prefix).removeSuffix(suffix)
            val proof = accepted && r.draft == prefix + actual + suffix &&
                r.stop == null && r.controlMatches == 1
            val result = q.finish(t, actual, proof)
            check(input.initialDraft == original && calls == 1)
            check(accepted == (mode !in listOf("cancel", "reject")))
            check((result != null) == (mode in listOf("first", "second", "either")))
            check((result?.lesson != null) == (mode == "first" || mode == "second"))
            if (answer != null) check(r.attempts == 2 && actual == answer)
            if (mode == "cancel") check(r.stop == ForgeRun.Stop.REPAIR_STOPPED)
            if (mode == "reject") check(r.stop == ForgeRun.Stop.SAMPLES)
            println("$mode archive=$accepted reviewed=" + (result != null) + " teach=" + (result?.lesson != null))
        } finally {
            folder.deleteRecursively()
        }
    }
    for (mode in listOf("first", "second", "either", "swap", "reject", "cancel")) attempt(mode)
    println("compiles=$compiled")
}

fun main(args: Array<String>) = runBlocking {
    val tests = P.Style.values().flatMap { P.panel(it).drop(24) }
    tests.forEach { controls(it.trial) }
    println("controls=" + tests.size)
    live174(File(args.single()))
}
