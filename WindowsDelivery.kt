package com.uroboros.will.tasks

import com.uroboros.memory.*
import com.uroboros.stock.StockJournal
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
            .put("checked", "compiled-kotlin+isolated-" + f.protocol.lowercase())
        verified.parent?.let { receipt.put("parent", it) }
        files["receipt.json"] = receipt.toString(2)
        fun source(name: String) = checkNotNull(javaClass.getResourceAsStream("/$name"))
            .bufferedReader(Charsets.UTF_8).use { it.readText() }
        files["OfflineCalculator.kt"] = source("OfflineCalculator.kt")
        if (!legacyWindow) files["CalculationHistory.kt"] = source("CalculationHistory.kt")
        val params = (0 until if (f.discount == null) f.size else 4).joinToString(", ") { "x[$it]" }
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

    private fun sourceArchive(folder: Path, files: Map<String, String>): Path {
        ZipOutputStream(Files.newOutputStream(folder.resolve("sources.zip"), CREATE_NEW)).use { zip ->
            for ((path, text) in files) {
                zip.putNextEntry(ZipEntry(path))
                zip.write(text.toByteArray())
                zip.closeEntry()
            }
        }
        Files.writeString(folder.resolve("receipt.json"), files.getValue("receipt.json"), CREATE_NEW)
        val app = if (Files.isDirectory(folder.resolve("app"))) "app" else "lib/app"
        return folder.resolve(app)
    }

    private fun prepareStock(stage: Path, key: String, result: VerifiedStock) {
        val files = mutableMapOf<String, String>()
        for (name in listOf("StockJournal.kt", "StockWindow.kt"))
            files[name] = checkNotNull(javaClass.getResourceAsStream("/$name"))
                .bufferedReader(Charsets.UTF_8).use { it.readText() }
        files[StockJournal.PLAN] = StockJournal(stage, result.unit).descriptor
        files["README.txt"] = """
            Складской журнал одного товара. Открой StockJournal.exe в папке программы.
            Единица — ${result.unit}. Записи находятся в app/stock.tsv, в архив не входят.
            Переноси всю папку при закрытой программе. Предел файла истории — 1 МиБ.
            Пример служил для проверки. Первая запись рабочего журнала — твой приход.
            Повторная сборка окна для JDK 17 с Kotlin и файлами stock.txt и stock.tsv рядом с JAR
            kotlinc StockJournal.kt StockWindow.kt -include-runtime -d stock.jar
            java -jar stock.jar
        """.trimIndent()
        files["receipt.json"] = JSONObject().put("id", key).put("version", 1)
            .put("status", "passed").put("revision", revision(files))
            .put("checked", "isolated-stock1+reopen").put("open", result.moves)
            .put("control", result.controls).toString(2)
        val app = sourceArchive(stage, files)
        StockJournal(app, result.unit).initialize()
        val loaded = StockJournal.open(app)
        check(loaded.descriptor == files.getValue(StockJournal.PLAN) && loaded.read().rows.isEmpty())
    }

    fun save(verified: VerifiedProduct, selected: Path, worker: ChainProcess, original: Original? = null): Path {
        val parent = selected.toAbsolutePath().normalize()
        require(Files.isDirectory(parent) && parent.toRealPath() == parent && !Files.isSymbolicLink(parent))
        val ticket = checkNotNull(worker.ticket)
        worker.ensureActive()
        val key = ticket.id
        val stock = verified is VerifiedStock
        val experiment = when (verified) {
            is VerifiedStock -> {
                require(original == null)
                ticket.requireDelivery(verified)
                null
            }
            is VerifiedCalculation -> {
                require(verified.parent == original?.revision)
                if (original != null) require(!parent.startsWith(original.folder))
                ticket.requireDelivery(verified, original)
            }
        }
        val name = if (stock) "StockJournal" else "Calculator"
        val image = if (stock) "/stock.zip" else "/product.zip"
        val target = parent.resolve("$name-" + key.take(8))
        val request = ActionRequest(ActionType.FILE_WRITE, if (stock) "WindowsStock" else "WindowsCalculator",
            provenance = ActionProvenance.CODE, crossesDeviceBoundary = false, isReversible = true,
            taskSessionId = key)
        fun checkWrite() {
            worker.ensureActive()
            check(ActionGate.evaluate(request).result == GateResult.ALLOW)
        }
        checkWrite()
        val stage = Files.createTempDirectory(parent, ".alexander-")
        try {
            ZipInputStream(checkNotNull(javaClass.getResourceAsStream(image)).buffered()).use { zip ->
                while (true) {
                    val entry = zip.nextEntry ?: break
                    worker.ensureActive()
                    val dest = stage.resolve(entry.name).normalize()
                    require(dest.startsWith(stage) && dest != stage && !entry.isDirectory)
                    Files.createDirectories(dest.parent)
                    Files.newOutputStream(dest, CREATE_NEW).use { output -> zip.copyTo(output) }
                }
            }
            if (System.getProperty("os.name").startsWith("Windows"))
                require(Files.isRegularFile(stage.resolve("$name.exe")))
            worker.ensureActive()
            when (verified) {
                is VerifiedStock -> prepareStock(stage, key, verified)
                is VerifiedCalculation -> {
                    val files = files(verified, key)
                    val descriptor = sourceArchive(stage, files).resolve("calculation.txt")
                    Files.writeString(descriptor, files.getValue("calculation.txt"), CREATE_NEW)
                    checkNotNull(experiment).checkPrepared(descriptor, verified)
                }
            }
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
