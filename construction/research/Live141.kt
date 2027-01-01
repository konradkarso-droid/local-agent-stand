package com.uroboros.will.forge

import com.uroboros.will.CompileResult
import java.io.File
import java.util.concurrent.TimeUnit
import kotlin.io.path.createTempDirectory
import kotlinx.coroutines.runBlocking

// Как в FileRepairTest, но исходник короче обоих пределов. Только синтетическая копия.
fun main(args: Array<String>) = runBlocking {
    val root = createTempDirectory("live141").toFile()
    val mobile = File(args.single())
    val id = ForgeAdmission.REPAIR_ORDER
    val assets = mapOf("revision" to "6e9a72e67a403fccd065007031732657e2771fab",
        "CHECKLIST.md" to File(mobile, "CHECKLIST.md").readText(),
        "$id.md" to File(mobile, "docs/orders/$id.md").readText(),
        "audit.map" to """"util/TextFold.kt":"L1",""")
    val code = "fun fold(x: String): String = x.lowercase().replace('А','е').lowercase().replace(\"аб\",\"ее\")"
    val open = listOf(StringExamples.Case("а", "е"), StringExamples.Case("-а", "-е"))
    val reserved = setOf("ББ!")
    var compiled = 0
    var requests = 0
    val wiring = ForgeWiring({ draft ->
        val source = File(root, "Example.kt").apply { writeText(draft) }
        val jar = File(root, "test-${++compiled}.jar")
        val proc = ProcessBuilder("kotlinc", source.path, "-d", jar.path).inheritIO().start()
        if (!proc.waitFor(120, TimeUnit.SECONDS)) {
            proc.destroyForcibly()
            error("Не дождались компилятора")
        }
        check(proc.exitValue() == 0 && jar.isFile)
        CompileResult.Success("")
    }, { _, _ -> requests++; "" }) // Регистрируем обращение, ответ модели не моделируем.
    suspend fun attempt(extra: String, expected: String, reject: Boolean = false) {
        val task = "Исправь замену букв после перевода в нижний регистр.\n" +
            "Примеры: «а» → «е», «-а» → «-е»$extra\nКонтроль: «ББ!» → «$expected»"
        val input = ForgeAdmission.read(id, code, task, assets::getValue)
        check(input.canAskRepair && !input.searchRepair)
        val before = requests
        val dir = File(root, "run-$compiled").apply { mkdir() }
        val report = wiring.runArchived(dir, input, { true }) {}
        val accepted = ForgeArchive.history(dir).single().canExport()
        println("extra=${extra.isNotEmpty()} stop=${report.stop} calls=${requests-before} " +
            "probe=${report.repairProbe} compiled=${report.attempts} export=$accepted")
        if (extra.isEmpty()) {
            check(report.repairProbe == null && !accepted && requests > before)
        } else if (reject) {
            check(report.stop == ForgeRun.Stop.SAMPLES && !accepted && requests == before)
            check(report.exampleMatches == 3 && report.controlMatches == 0)
        } else {
            check(report.stop == null && accepted && requests == before && report.controlMatches == 1)
        }
    }
    try {
        attempt("", "ее!")
        val q = checkNotNull(Question140.choose(code, open, reserved, Question140.Mode.SELECT).input)
        check(q !in reserved && open.none { it.input == q })
        for (split in listOf(false, true)) {
            val answer = q.map { if (it == 'а' || split && it == 'б') 'е' else it }.joinToString("")
            // Новый заказ с открытым примером, без изменения старой квитанции.
            val example = ", «$q» → «$answer»"
            attempt(example, if (split) "ее!" else "бб!")
            attempt(example, if (split) "бб!" else "ее!", reject = true)
        }
        println("compiled=$compiled")
    } finally {
        root.deleteRecursively()
    }
}
