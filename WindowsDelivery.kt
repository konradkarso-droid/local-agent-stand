package com.uroboros.will.tasks

import com.uroboros.memory.*
import org.json.JSONObject
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardOpenOption.CREATE_NEW
import java.security.MessageDigest
import java.util.HexFormat
import java.util.zip.ZipEntry
import java.util.zip.ZipInputStream
import java.util.zip.ZipOutputStream

/** No input archive is ever unpacked. Only the private app image built by windows_product.py. */
internal object Delivery {
    fun revision(files: Map<String, String>): String {
        val hash = MessageDigest.getInstance("SHA-256")
        for ((path, text) in files.toSortedMap()) {
            hash.update(path.toByteArray())
            hash.update(0)
            hash.update(text.toByteArray())
            hash.update(0)
        }
        return HexFormat.of().formatHex(hash.digest())
    }

    fun files(verified: VerifiedCalculation, key: String, legacyWindow: Boolean = false): Map<String, String> {
        val f = verified.formula
        val files = f.files().toMutableMap()
        files["examples.txt"] = verified.examples.joinToString("\n") { it.line() } + "\n"
        files["calculation.txt"] = (listOf(f.plan.descriptor) + verified.labels).joinToString("\n") + "\n"
        val revision = revision(files)
        val receipt = JSONObject().put("id", key).put("version", 1)
            .put("status", "passed").put("revision", revision)
            .put("open", verified.examples.size).put("control", verified.controlCount)
            .put("checked", "compiled-kotlin+isolated-calc1")
        verified.parent?.let { receipt.put("parent", it) }
        files["receipt.json"] = receipt.toString(2)
        fun source(name: String) = checkNotNull(javaClass.getResourceAsStream("/$name"))
            .bufferedReader(Charsets.UTF_8).use { it.readText() }
        files["OfflineCalculator.kt"] = source("OfflineCalculator.kt")
        if (!legacyWindow) files["CalculationHistory.kt"] = source("CalculationHistory.kt")
        val params = (0..f.plan.rule.length / 2).joinToString(", ") { "x[$it]" }
        files["CompiledRule.kt"] = "package com.uroboros.calculator\n\n" +
            files.getValue("kotlin/Parts.kt") + files.getValue("kotlin/Calculation.kt") +
            "fun calculate(id: String, x: List<Int>): Int {\n" +
            "    require(id == \"${f.plan.rule}\")\n    return calculate($params)\n}\n"
        val window = if (legacyWindow) "OfflineCalculator.kt" else "OfflineCalculator.kt CalculationHistory.kt"
        files["README.txt"] = """
            Калькулятор · $key
            ${f.format(verified.labels)}
            По порядку: ${verified.labels.joinToString(", ")}
            Целые входы от −100 до 100. Контрольные ответы в архив не входят.
            Проверены скомпилированный расчёт Kotlin и формула в Песочнице.
            Консольные исходники запускаются отдельно. Python-исходник при заказе не исполнялся.
            python python/main.py ${verified.examples.first().inputs.joinToString(" ")}
            kotlinc kotlin/Main.kt kotlin/Parts.kt kotlin/Calculation.kt -include-runtime -d calc.jar
            java -jar calc.jar ${verified.examples.first().inputs.joinToString(" ")}
            Для окна оставьте calculation.txt рядом с window.jar.
            kotlinc $window CompiledRule.kt -include-runtime -d window.jar
            java -jar window.jar
        """.trimIndent()
        if (!legacyWindow) files["README.txt"] = files.getValue("README.txt") +
            "\nПо кнопке «Сохранить расчёт» история записывается рядом с calculation.txt в calculations.tsv." +
            "\nВ истории могут быть личные данные. В архив исходников и в исправленную копию они не входят."
        return files
    }

    private fun sourceArchive(folder: Path, verified: VerifiedCalculation, key: String): Path {
        val files = files(verified, key)
        ZipOutputStream(Files.newOutputStream(folder.resolve("sources.zip"), CREATE_NEW)).use { zip ->
            for ((path, text) in files) {
                zip.putNextEntry(ZipEntry(path))
                zip.write(text.toByteArray())
                zip.closeEntry()
            }
        }
        Files.writeString(folder.resolve("receipt.json"), files.getValue("receipt.json"), CREATE_NEW)
        val app = if (Files.isDirectory(folder.resolve("app"))) "app" else "lib/app"
        return Files.writeString(folder.resolve(app).resolve("calculation.txt"), files.getValue("calculation.txt"), CREATE_NEW)
    }

    fun save(verified: VerifiedCalculation, selected: Path, worker: ChainProcess, original: Original? = null): Path {
        val parent = selected.toAbsolutePath().normalize()
        require(Files.isDirectory(parent) && parent.toRealPath() == parent && !Files.isSymbolicLink(parent))
        require(verified.parent == original?.revision)
        if (original != null) require(!parent.startsWith(original.folder))
        val ticket = checkNotNull(worker.ticket)
        worker.ensureActive()
        val experiment = ticket.requireDelivery(verified, original)
        val key = ticket.id
        val target = parent.resolve("Calculator-" + key.take(8))
        val request = ActionRequest(ActionType.FILE_WRITE, "WindowsCalculator",
            provenance = ActionProvenance.CODE, crossesDeviceBoundary = false, isReversible = true,
            taskSessionId = key)
        fun checkWrite() {
            worker.ensureActive()
            check(ActionGate.evaluate(request).result == GateResult.ALLOW)
        }
        checkWrite()
        val stage = Files.createTempDirectory(parent, ".alexander-")
        try {
            ZipInputStream(checkNotNull(javaClass.getResourceAsStream("/product.zip")).buffered()).use { zip ->
                while (true) {
                    val entry = zip.nextEntry ?: break
                    worker.ensureActive()
                    val dest = stage.resolve(entry.name).normalize()
                    require(dest.startsWith(stage) && dest != stage && !entry.isDirectory)
                    Files.createDirectories(dest.parent)
                    Files.newOutputStream(dest, CREATE_NEW).use { output -> zip.copyTo(output) }
                }
            }
            val descriptor = sourceArchive(stage, verified, key)
            if (System.getProperty("os.name").startsWith("Windows"))
                require(Files.isRegularFile(stage.resolve("Calculator.exe")))
            worker.ensureActive()
            experiment.checkPrepared(descriptor, verified)
            worker.publish(target) {
                checkWrite()
                Files.move(stage, target)
            }
            return target
        } finally {
            if (Files.isDirectory(stage, java.nio.file.LinkOption.NOFOLLOW_LINKS))
                Files.walk(stage).use { stream ->
                    stream.sorted(Comparator.reverseOrder()).forEach { Files.deleteIfExists(it) }
                }
        }
    }
}
