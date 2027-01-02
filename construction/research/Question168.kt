package com.uroboros.will.forge

import com.uroboros.will.CompileResult
import com.uroboros.will.forge.Panel156 as P
import com.uroboros.will.forge.Signals164.Pairing
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.io.path.createTempDirectory
import kotlinx.coroutines.runBlocking

// Выбор кнопки в пределах одного вопроса. Ввод произвольного кода не предусмотрен.
internal class Question168(private val pair: Pairing) {
    class Button(val text: String)
    private val choices: Map<Button, String>
    val buttons get() = choices.keys
    val question: String

    init {
        val programs = pair.options.map { it.program }
        require(programs.size == 2 && programs[0].affine() != null && programs[0].affine() == programs[1].affine())
        val steps = programs.map { checkNotNull(it.steps) }
        val index = (0 until steps.maxOf { it.size }).first { steps[0].getOrNull(it) != steps[1].getOrNull(it) }
        choices = programs.associate { p ->
            val action = p.steps?.getOrNull(index)?.describe() ?: "сразу применить верхнюю границу " + p.bound
            Button(action) to p.code
        }.entries.sortedBy { it.key.text }.associate { it.toPair() }
        require(buttons.map { it.text }.distinct().size == 2)
        question = "Шаг " + (index + 1) + ". Что выбрать — " + buttons.joinToString(" или ") { it.text } + "?"
    }

    fun resolve(current: Pairing, reply: Button?): String? {
        if (reply == null || (current != pair && current != pair.reverse())) return null
        return choices[reply]
    }
}

// Испытатель имитирует выбор автора по его цепочке, без доступа к таблице кнопка → код.
internal fun simulate168(pair: Pairing, q: Question168, wanted: String): Question168.Button {
    val program = pair.options.single { it.program.code == wanted }.program
    val other = pair.options.single { it.program.code != wanted }.program
    val chain = checkNotNull(program.steps)
    val common = chain.zip(checkNotNull(other.steps)).takeWhile { it.first == it.second }.size
    val next = chain.getOrNull(common)?.describe() ?: "сразу применить верхнюю границу " + program.bound
    return q.buttons.single { it.text == next }
}

private fun verify(group: List<Signals164.Example>) {
    var replies = 0
    var checks = 0
    for (e in group) {
        val pair = e.pair
        val q = Question168(pair)
        val reversed = Question168(pair.reverse())
        check(q.question == reversed.question)
        check(q.resolve(pair, null) == null)
        val operations = pair.options.map { checkNotNull(IntExamples.operation(it.program.code)) }
        for (x in P.audit) {
            check(operations.map { checkNotNull(it(x)) }.distinct().size == 1)
            checks++
        }
        for (option in pair.options) {
            val text = option.program.code
            val reply = simulate168(pair, q, text)
            check(q.resolve(pair.reverse(), reply) == text)
            check(reversed.resolve(pair, reply) == null)
            check(q.resolve(pair.copy(source = pair.source.copy(revision = "changed")), reply) == null)
            check(q.resolve(pair, Question168.Button(reply.text)) == null)
            replies++
        }
    }
    println("pairs=" + group.size + " equalOutputs=$checks replies=$replies")
}

// Как в Live159, отдельная копия и архив для каждого решения.
private suspend fun live(mobile: File) {
    val t = P.panel().first { it.kind == P.Kind.DELETE }
    val trial = Cold161.trial(t.draft, t::answer)
    val d = trial.draft
    val pair = checkNotNull(Signals164.describe(trial))
    val q = Question168(pair)
    println(q.question)
    val x = -20001
    check(d.open.none { it.input == x })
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
    suspend fun attempt(button: Question168.Button?, reject: Boolean) {
        val answer = q.resolve(pair, button)
        val held = t.answer(x) + if (reject) 1 else 0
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
            println("choice=" + button?.text + " reject=$reject export=$accepted stop=" + r.stop)
            check(calls == 1 && accepted == (answer != null && !reject))
            check(input.initialDraft == original)
            if (answer == null) {
                check(r.stop == ForgeRun.Stop.REPAIR_STOPPED && r.attempts == 1)
            } else {
                check(r.attempts == 2 && r.draft == prefix + answer + suffix)
                if (accepted) check(r.stop == null && r.controlMatches == 1)
                else check(r.stop == ForgeRun.Stop.SAMPLES && r.controlMatches == 0)
            }
        } finally {
            folder.deleteRecursively()
        }
    }
    attempt(null, false)
    attempt(q.buttons.first(), true)
    q.buttons.forEach { attempt(it, false) }
    println("compiles=$compiled")
}

fun main(args: Array<String>) = runBlocking {
    val c = Signals164.Corpus()
    verify(c.school)
    verify(c.test)
    live(File(args.single()))
}
