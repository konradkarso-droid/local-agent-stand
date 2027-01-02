package com.uroboros.will.forge

import com.uroboros.will.CompileResult
import com.uroboros.will.tasks.ForgeDialogue
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.io.path.createTempDirectory
import kotlinx.coroutines.runBlocking
import org.json.JSONArray
import org.json.JSONObject

// Архивный контроль R127, здесь обе регистрации строим с нуля в одной копии.
private data class Entry133(val revision: String, val item: ForgeArchive, val task: String,
                            val refs: JSONArray, val parts: List<ForgeFragment>, val plan: StagePlan)

fun main(args: Array<String>) = runBlocking {
    val root = createTempDirectory("archive133").toFile()
    val mobile = File(args.single())
    var runs = 0
    val wiring = ForgeWiring({ draft ->
        val source = File(root, "Probe.kt").apply { writeText(draft) }
        val jar = File(root, "part-${++runs}.jar")
        val proc = ProcessBuilder("kotlinc", source.path, "-d", jar.path).inheritIO().start()
        if (!proc.waitFor(120, TimeUnit.SECONDS)) {
            proc.destroyForcibly()
            error("Не дождались компилятора")
        }
        check(proc.exitValue() == 0 && jar.isFile)
        CompileResult.Success("")
    }, { _, _ -> error("Модель не участвует") })

    suspend fun register(revision: String, reverse: Boolean): Entry133 {
        fun asset(name: String) = when (name) {
            "revision" -> revision
            "CHECKLIST.md" -> File(mobile, name).readText()
            "audit.map" -> """"util/TextFold.kt":"L1","""
            else -> File(mobile, "docs/orders/$name").readText()
        }
        val order = ForgeAdmission.TASK_ORDER
        suspend fun build(task: String, parts: List<ForgeFragment> = emptyList()) {
            val request = ForgeAdmission.read(order, null, task, null, ::asset, parts)
            val run = wiring.runArchived(root, request, { true }) {}
            check(run.stop == null && run.attempts == 1) { run.toString() }
        }
        for (goal in listOf("Напиши функцию, которая удваивает число и прибавляет 3",
                            "Напиши функцию, которая умножает число на 4 и вычитает 1")) {
            build(checkNotNull(ForgeDialogue().receive(goal, true)?.task))
        }
        val book = FragmentBook().apply { refresh(root, revision) { true } }.entries
        check(book.size == 2)
        val sorted = book.sortedBy { it.program.code }
        val parts = if (reverse) sorted.reversed() else sorted
        val chat = ForgeDialogue { parts }
        check(chat.receive("Напиши функцию по примерам: 0 → 25, 3 → 73", true)?.task == null)
        val task = checkNotNull(chat.receive("-87", false)?.task)
        build(task, parts)
        val item = ForgeArchive.history(root).single {
            val meta = JSONObject(File(it.dir, "run.json").readText())
            meta.getString("revision") == revision && meta.has("fragments")
        }
        check(item.canExport())
        val refs = JSONObject(File(item.dir, "run.json").readText()).getJSONArray("fragments")
        val restored = FragmentBook.restore(root, revision, refs)
        check(restored.map { it.run } == parts.map { it.run })
        val plan = ForgeAdmission.read(order, null, task, null, ::asset, restored).stages as StagePlan
        check(plan.count == 3 && plan.code == File(item.dir, "final.kt").readText())
        return Entry133(revision, item, task, refs, restored, plan)
    }

    fun match(a: Entry133, b: Entry133): List<Int>? {
        if (!a.item.canExport() || !b.item.canExport() || a.task != b.task) return null
        fun codes(entry: Entry133) = FragmentBook.restore(root, entry.revision, entry.refs)
            .map { it.program.code }
        val first = codes(a)
        val second = codes(b)
        if (first.toSet() != second.toSet() || a.plan.helpers != b.plan.helpers) return null
        return first.map(second::indexOf)
    }
    try {
        val a = register("a".repeat(40), false)
        val b = register("b".repeat(40), true)
        val flip = listOf(1, 0)
        check(match(a, b) == flip && match(b, a) == flip)
        check(a.parts.none { old -> b.parts.any { it.run == old.run } })
        for ((old, new) in listOf(a to b, b to a)) {
            val failure = runCatching { FragmentBook.restore(root, new.revision, old.refs) }.exceptionOrNull()
            check(failure is IllegalArgumentException)
            val part = ForgeArchive.open(root, ForgeAdmission.TASK_ORDER, old.parts.first().run)
            val file = File(part.dir, "final.kt")
            val bytes = file.readBytes()
            try {
                file.appendText(" ")
                check(match(old, new) == null && new.item.canExport())
                check(runCatching { FragmentBook.restore(root, old.revision, old.refs) }.isFailure)
            } finally {
                file.writeBytes(bytes)
            }
            check(match(old, new) == flip)
        }
        check(runs == 6)
        println("compiled=$runs exact=2 wrongRevision=2 changed=2 restored=2")
    } finally {
        root.deleteRecursively()
    }
}
