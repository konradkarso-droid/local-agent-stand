package com.uroboros.will.forge

import com.uroboros.will.CompileResult
import com.uroboros.will.tasks.ForgeDialogue
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.io.path.createTempDirectory
import kotlinx.coroutines.runBlocking
import org.json.JSONObject

// Как в FragmentSearchTest.failedPairsBecomePrefixesForAThreeStageDraftAndFileRepair,
// с реальными компиляциями. Только собственная временная копия.
private suspend fun archive(root: File, mobile: File) {
    val revision = "6e9a72e67a403fccd065007031732657e2771fab"
    fun asset(name: String) = when (name) {
        "revision" -> revision
        "CHECKLIST.md" -> File(mobile, name).readText()
        "audit.map" -> """"util/TextFold.kt":"L1","""
        else -> File(mobile, "docs/orders/$name").readText()
    }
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

    suspend fun build(task: String, parts: List<ForgeFragment> = emptyList()) {
        val request = ForgeAdmission.read(ForgeAdmission.TASK_ORDER, null, task, null, ::asset, parts)
        val run = wiring.runArchived(root, request, { true }) {}
        check(run.stop == null && run.attempts == 1) { run.toString() }
    }
    for (goal in listOf("Напиши функцию, которая удваивает число и прибавляет 3",
                        "Напиши функцию, которая умножает число на 4 и вычитает 1")) {
        build(checkNotNull(ForgeDialogue().receive(goal, true)?.task))
    }
    val book = FragmentBook().apply { refresh(root, revision) { true } }.entries
    check(book.size == 2)
    val chat = ForgeDialogue { book }
    check(chat.receive("Напиши функцию по примерам: 0 → 25, 3 → 73", true)?.task == null)
    val task = checkNotNull(chat.receive("-87", false)?.task)
    build(task, book)
    val order = ForgeAdmission.TASK_ORDER
    val current = ForgeArchive.history(root).single { item -> book.none { it.run == item.dir.name } }
    val runId = current.dir.name
    // Связь с исходным запросом хранится у вызывающего. Проверки архива
    // не знают, к какому именно прогону намеревался вернуться вызывающий.
    fun restore(item: ForgeArchive, x: Int, expected: Int): List<Int>? {
        if (item.dir.name != runId || !item.canExport() || File(item.dir, "task.txt").readText() != task)
            return null
        val meta = JSONObject(File(item.dir, "run.json").readText())
        if (meta.getString("revision") != revision || meta.getString("runId") != runId) return null
        val restored = FragmentBook.restore(root, revision, meta.getJSONArray("fragments"))
        val plan = ForgeAdmission.read(order, null, task, null, ::asset, restored).stages as? StagePlan
            ?: return null
        if (plan.count != 3 || plan.code != File(item.dir, "final.kt").readText()) return null
        val parts = plan.helpers
        val readings = mutableListOf<Int>()
        var v = x
        for (helper in parts) {
            v = IntExamples.operation(helper)?.invoke(v) ?: return null
            readings.add(v)
        }
        return readings.take(2).takeIf { v == expected }
    }

    val item = ForgeArchive.open(root, order, runId)
    val prior = ForgeArchive.open(root, order, book.first().run)
    check(prior.canExport() && restore(prior, 0, 25) == null)
    check(restore(item, 0, 25) == listOf(3, 11))
    check(restore(item, 3, 73) == listOf(9, 35))
    check(restore(item, -7, -87) == listOf(-11, -45))
    check(restore(item, 0, 24) == null)
    val changes = listOf(File(item.dir, "final.kt"), File(item.dir, "task.txt"),
                         File(item.dir, "draft-1.kt"), File(prior.dir, "final.kt"))
    for (file in changes) {
        val before = file.readBytes()
        try {
            file.appendText(" ")
            check(!item.canExport() && restore(item, 0, 25) == null) { file.name }
        } finally {
            file.writeBytes(before)
        }
        check(restore(item, 0, 25) == listOf(3, 11))
    }
    check(runs == 3)
    println("compiled=$runs recovered=3 wrongRun=1 wrongOutput=1 changed=${changes.size}")
}

fun main(args: Array<String>) = runBlocking {
    val root = createTempDirectory("archive127").toFile()
    try {
        archive(root, File(args.single()))
    } finally {
        root.deleteRecursively()
    }
}
