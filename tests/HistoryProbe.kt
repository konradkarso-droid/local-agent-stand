package com.uroboros.will.tasks

import com.uroboros.calculator.Product
import java.awt.Component
import java.awt.Container
import java.net.URI
import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardOpenOption.WRITE
import java.nio.channels.FileChannel
import java.util.concurrent.TimeUnit
import java.util.zip.ZipFile
import javax.swing.*

private fun Component.tree(): List<Component> = listOf(this) +
    if (this is Container) components.flatMap { it.tree() } else emptyList()

private class HistoryWindow(dir: Path) {
    private val controls = Product.read(dir).window().tree()
    private val fields = controls.filterIsInstance<JTextField>().filter { it.name == null }
    private fun button(label: String) = controls.filterIsInstance<JButton>().single { it.text == label }
    private val saved = controls.filterIsInstance<JComboBox<*>>().single()
    private val save = button("Сохранить расчёт")
    private val open = button("Открыть")
    private val run = button("Рассчитать")
    private val input = listOf("6", "2", "8", "1")
    private fun result(n: Int) = check(controls.filterIsInstance<JLabel>().any { it.text == "Результат   $n" })

    fun write(expected: Int, values: List<String> = input, total: Int = 1) {
        check(!save.isEnabled && !open.isEnabled && saved.itemCount == 0)
        fields.zip(values).forEach { (field, n) -> field.text = n }
        run.doClick(0)
        result(expected)
        check(save.isEnabled)
        fields.first().text = "101"
        check(!save.isEnabled)
        run.doClick(0)
        check(!save.isEnabled)
        fields.first().text = values.first()
        run.doClick(0)
        save.doClick(0)
        check(!save.isEnabled && saved.itemCount == total)
    }

    fun reopen(expected: Int) {
        check(saved.itemCount == 1 && open.isEnabled)
        open.doClick(0)
        check(fields.map { it.text } == input && !save.isEnabled)
        result(expected)
    }

    fun correction(): String {
        controls.filterIsInstance<JToggleButton>().single { it.text == "Для ремонта" }.doClick(0)
        val expected = controls.filterIsInstance<JTextField>().single { it.name == "expected" }
        val line = controls.filterIsInstance<JTextField>().single { it.name == "example" }
        check(!line.isEditable && expected.parent.isVisible)
        expected.text = "19"
        check('=' !in line.text)
        expected.text = "22"
        return line.text.also { check(it == "6 2 8 1 = 22") }
    }

    fun unavailable() {
        check(!open.isEnabled)
        fields.zip(input).forEach { (field, n) -> field.text = n }
        run.doClick(0)
        result(19)
        check(!save.isEnabled)
    }

    fun locked() {
        reopen(19)
        run.doClick(0)
        save.doClick(0)
        check(saved.itemCount == 1 && save.isEnabled)
    }
}

private fun dataDir(folder: Path) =
    if (Files.isDirectory(folder.resolve("app"))) folder.resolve("app") else folder.resolve("lib/app")

internal fun saveOriginalRow(original: Original): Pair<ByteArray, String> {
    val dir = dataDir(original.folder)
    lateinit var example: String
    SwingUtilities.invokeAndWait {
        val window = HistoryWindow(dir)
        window.write(19)
        example = window.correction()
    }
    return Files.readAllBytes(dir.resolve("calculations.tsv")) to example
}

internal fun checkHistory(original: Path, copy: Path, before: ByteArray) {
    val dir = dataDir(original)
    val next = dataDir(copy)
    val history = dir.resolve("calculations.tsv")
    check(Files.notExists(next.resolve("calculations.tsv")))
    for (folder in listOf(original, copy)) {
        ZipFile(folder.resolve("sources.zip").toFile()).use { archive ->
            check(archive.getEntry("CalculationHistory.kt") != null)
            check(archive.entries().asSequence().none { it.name.endsWith(".tsv") || it.name.endsWith(".lock") })
        }
    }
    SwingUtilities.invokeAndWait {
        HistoryWindow(next).write(22)
        HistoryWindow(dir).reopen(19)
        FileChannel.open(dir.resolve("calculations.lock"), WRITE).use { channel ->
            channel.lock().use { HistoryWindow(dir).locked() }
        }
    }
    // В Windows JDK 17 может заменить кириллицу в аргументах на «?» ещё до main.
    // Проверяем те же каталоги в свежем процессе, передавая только ASCII.
    val locations = listOf(dir, next).map { it.toUri().toASCIIString() }
    check(locations.all { uri -> uri.all { it.code < 128 } })
    val process = ProcessBuilder("java", "-Djava.awt.headless=true", "-Dfile.encoding=UTF-8",
        "-cp", System.getProperty("java.class.path"), "com.uroboros.will.tasks.HistoryProbeKt",
        *locations.toTypedArray()).inheritIO().start()
    try {
        check(process.waitFor(25, TimeUnit.SECONDS) && process.exitValue() == 0)
    } finally { process.destroyForcibly() }
    // Оба окна видели пустую историю. Второе должно сохранить и первую строку.
    val shared = Files.createDirectory(original.parent.resolve("Два окна"))
    Files.copy(dir.resolve("calculation.txt"), shared.resolve("calculation.txt"))
    SwingUtilities.invokeAndWait {
        val first = HistoryWindow(shared)
        val second = HistoryWindow(shared)
        first.write(19)
        second.write(84, listOf("17", "5", "3", "4"), total = 2)
    }
    val lines = Files.readAllLines(shared.resolve("calculations.tsv"))
    check(lines.size == 3 && lines[1].endsWith("\t19") && lines[2].endsWith("\t84"))
    // Испорченные данные и записи с чужой формулой остаются нетронутыми.
    val scratch = Files.createDirectory(original.parent.resolve("Плохая история"))
    Files.copy(dir.resolve("calculation.txt"), scratch.resolve("calculation.txt"))
    val broken = scratch.resolve("calculations.tsv")
    for (bytes in listOf(before.dropLast(1).toByteArray(), Files.readAllBytes(next.resolve("calculations.tsv")),
            ByteArray(256 * 1024 + 1), before.decodeToString().replaceLastResult().toByteArray())) {
        Files.write(broken, bytes)
        SwingUtilities.invokeAndWait { HistoryWindow(scratch).unavailable() }
        check(Files.readAllBytes(broken).contentEquals(bytes))
    }
    check(Files.readAllBytes(history).contentEquals(before))
    println("F33 · после перезапуска прежний расчёт 19, в копии 22. Записи оригинала сохранены.")
}

private fun String.replaceLastResult() = substringBeforeLast('\t') + "\t999\n"

fun main(args: Array<String>) {
    check(args.size == 2)
    SwingUtilities.invokeAndWait {
        HistoryWindow(Path.of(URI.create(args[0]))).reopen(19)
        HistoryWindow(Path.of(URI.create(args[1]))).reopen(22)
    }
}
