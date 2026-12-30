package com.uroboros.will.tasks

import com.uroboros.memory.*
import com.uroboros.will.forge.RepairMirror
import java.nio.file.LinkOption
import java.nio.file.attribute.BasicFileAttributes
import java.nio.file.attribute.FileTime
import org.json.JSONArray
import org.json.JSONObject
import java.awt.Component
import java.awt.Dialog
import java.nio.file.Files
import java.nio.file.Path
import java.util.UUID
import java.util.concurrent.TimeUnit
import javax.swing.*

/** A reference to the selected snapshot, never copied to the order journal or the model. */
internal data class MemoryLink(val file: Path, val sha: String, val counts: String, val stamp: MemoryStamp?)

// Изменено для теневого наблюдения Кузницы. Зеркало получает только размер и время.
// Оно не видит путь, текст запроса, записи, дайджест и решение о подключении.
internal data class MemoryStamp(val size: Long, val modified: FileTime)

internal class MemoryWatch(previous: MemoryStamp?, current: MemoryStamp?) {
    private val prediction = if (previous == null || current == null) null else previous != current
    fun compare(changed: Boolean?) = RepairMirror.Check(prediction, changed)

    fun note(skin: Skin, changed: Boolean?): String = with(skin) {
        val observation = compare(changed)
        val predictionText = when (observation.expected) {
            true -> t("ожидалось изменение", "expected a change")
            false -> t("ожидалась прежняя версия", "expected the same version")
            null -> t("без прогноза", "no forecast")
        }
        val fact = when (observation.actual) {
            true -> t("содержимое изменилось", "contents changed")
            false -> t("содержимое совпало", "contents matched")
            null -> t("нет результата сверки", "no verified result")
        }
        val verdict = when (observation.verdict) {
            "MISS" -> t(" · промах", " · forecast missed")
            "MATCH" -> t(" · прогноз совпал", " · forecast matched")
            else -> ""
        }
        t("Часовой Кузницы · наблюдение", "Forge watch · observation") +
            "\n$predictionText · $fact$verdict"
    }
}

/** Только код и номер схемы. Содержимое файла и вывод Python в ошибки не попадают. */
internal class MemoryRefusal(private val reason: String, private val version: Int?) : Exception() {
    val observedChange: Boolean? get() = true.takeIf { reason == "changed" }
    fun explain(skin: Skin) = with(skin) {
        val prefix = version?.let { "v$it · " }.orEmpty()
        prefix + when (reason) {
            "version" -> t("Поддерживаются версии памяти 36, 37 и 38.", "Supported memory versions are 36, 37 and 38.")
            "schema" -> t("Таблицы или поля не соответствуют версии памяти.", "Tables or columns do not match this memory version.")
            "journal" -> t("Рядом есть WAL, SHM или журнал. Выберите отдельную закрытую выгрузку.",
                "A WAL, SHM or journal is present. Select a standalone, closed export.")
            "changed" -> t("Файл изменился. Поиск отключён. Проверьте копию заново.",
                "The file changed. Search disconnected. Verify the copy again.")
            "integrity" -> t("Не удалось проверить целостность SQLite.", "SQLite integrity check could not be completed.")
            else -> t("Нужна отдельная локальная копия .db до 1 ГиБ и комплект Windows.",
                "Use a standalone local .db file up to 1 GiB and the Windows package.")
        }
    }
}

/** One click authorises one fixed local reader. Only data goes through stdin.
 * The selected directory is never used for code, working directory or imports. */
internal class MemoryRead(private val file: Path, private val sha: String?, private val query: String,
                          private val previous: MemoryStamp? = null) {
    var stamp: MemoryStamp? = null
        private set
    var watch = MemoryWatch(null, null)
        private set
    private val id = UUID.randomUUID().toString()
    private val name = "WindowsMemory"
    private val process = ActionType.EXTERNAL_PROCESS
    private val grant = TaskAuthorization.grantedByHuman(process, name, id, "local-window", lifetimeMs = 60_000)
    private val used = java.util.concurrent.atomic.AtomicBoolean()
    @Volatile private var running: Process? = null
    @Volatile private var stopped = false

    fun cancel() {
        stopped = true
        running?.destroyForcibly()
    }

    fun run(): JSONObject {
        check(used.compareAndSet(false, true))
        require(!file.toString().startsWith("\\\\") && file.isAbsolute && Files.isRegularFile(file) &&
            file == file.toRealPath() && !Files.isSymbolicLink(file))
        val root = ChainProcess().verifiedImage { check(!stopped) }
        val request = ActionRequest(process, name, provenance = ActionProvenance.USER,
            crossesDeviceBoundary = false, isReversible = true, taskSessionId = id)
        check(!stopped && grant.covers(process, name, id, System.currentTimeMillis()))
        check(ActionGate.evaluate(request, authorization = grant).result == GateResult.ALLOW)
        // Один замер в рамках уже разрешённого чтения. Сбой замера не отменяет сверку SQLite.
        stamp = try {
            val attrs = Files.readAttributes(file, BasicFileAttributes::class.java, LinkOption.NOFOLLOW_LINKS)
            if (attrs.isRegularFile) MemoryStamp(attrs.size(), attrs.lastModifiedTime()) else null
        } catch (_: Exception) { null }
        watch = MemoryWatch(previous, stamp)
        val proc = ProcessBuilder(root.resolve("runtime/python.exe").toString(),
            "-I", "-B", "-S", "-X", "utf8", root.resolve("windows_memory.py").toString())
            .directory(root.toFile()).redirectErrorStream(true).start()
        running = proc
        try {
            check(!stopped)
            val limit = 64 * 1024
            val output = java.util.concurrent.CompletableFuture.supplyAsync {
                proc.inputStream.use { it.readNBytes(limit + 1) }
            }
            proc.outputStream.bufferedWriter(Charsets.UTF_8).use {
                it.write(JSONArray().put(file.toString()).put(sha ?: JSONObject.NULL).put(query).toString())
            }
            check(proc.waitFor(60, TimeUnit.SECONDS) && !stopped)
            val data = output.get(2, TimeUnit.SECONDS)
            require(data.size in 1..limit)
            return JSONObject(data.toString(Charsets.UTF_8)).also {
                if (proc.exitValue() == 2) throw MemoryRefusal(it.optString("reason"),
                    if (it.isNull("version")) null else it.getInt("version"))
                check(proc.exitValue() == 0 && it.getInt("version") in 36..38)
                val digest = it.getString("sha")
                require(digest.matches(Regex("[a-f0-9]{64}")) && (sha == null || sha == digest))
                require(it.getJSONArray("rows").length() <= if (sha == null) 0 else 10)
            }
        } finally {
            if (proc.isAlive) proc.destroyForcibly()
            running = null
        }
    }
}

internal class MemoryWizard {
    private var link: MemoryLink? = null

    fun open(parent: Component, skin: Skin) = with(skin) {
        val title = t("Память телефона", "Phone memory")
        fun read(reader: MemoryRead, search: Boolean = false): JSONObject? {
            val cancel = t("Отмена", "Cancel")
            val box = JOptionPane(t("Проверяю локальную копию…", "Checking the local copy…"),
                JOptionPane.PLAIN_MESSAGE, JOptionPane.DEFAULT_OPTION, null, arrayOf(cancel), cancel)
            val progress = box.createDialog(parent, title)
            progress.modalityType = Dialog.ModalityType.APPLICATION_MODAL
            var finished = false
            val worker = object : SwingWorker<JSONObject, Unit>() {
                override fun doInBackground() = reader.run()
                override fun done() { finished = true; progress.dispose() }
            }
            worker.execute()
            progress.isVisible = true
            progress.dispose()
            if (!finished || box.value == cancel) {
                reader.cancel()
                return null
            }
            return try { worker.get() } catch (failure: Exception) {
                if (search) link = null
                val refusal = failure.cause as? MemoryRefusal ?: MemoryRefusal("snapshot", null)
                val note = if (search) "\n\n" + reader.watch.note(skin, refusal.observedChange) else ""
                JOptionPane.showMessageDialog(parent, refusal.explain(skin) + note, title, JOptionPane.WARNING_MESSAGE)
                null
            }
        }

        fun sheet(body: String, options: Array<String>): Int {
            val area = JTextArea(body, 11, 45).apply {
                font = face(14)
                lineWrap = true
                wrapStyleWord = true
                isEditable = false
                caretPosition = 0
                margin = java.awt.Insets(8, 10, 8, 10)
            }
            text(area)
            return JOptionPane.showOptionDialog(parent, JScrollPane(area), title, JOptionPane.DEFAULT_OPTION,
                JOptionPane.PLAIN_MESSAGE, null, options, options.last())
        }

        val close = t("Закрыть", "Close")
        val current = link
        if (current != null) {
            when (sheet(current.counts + "\n\n" + t(
                "Поиск запускает локальное чтение ещё раз и сверяет файл. До 10 совпадений, по 320 знаков. Модель и чат их не получают.",
                "Search verifies the file again using the local reader. Up to 10 matches, 320 characters each. No model or chat access."),
                arrayOf(t("Найти", "Search"), t("Отключить", "Disconnect"), close))) {
                1 -> { link = null; return@with }
                0 -> {
                    val q = JOptionPane.showInputDialog(parent, t("Фрагмент текста до 120 знаков", "Text up to 120 characters"),
                        title, JOptionPane.QUESTION_MESSAGE)?.trim() ?: return@with
                    if (q.length !in 1..120) return@with
                    val reader = MemoryRead(current.file, current.sha, q, current.stamp)
                    val rows = read(reader, search = true)?.getJSONArray("rows") ?: return@with
                    val result = (0 until rows.length()).joinToString("\n\n") { i ->
                        val r = rows.getJSONArray(i)
                        "#${r.getLong(0)}  ·  ${r.getString(1)}  ·  ${r.optString(2, "—")}\n${r.getString(3)}"
                    }
                    sheet(reader.watch.note(skin, false) + "\n\n" +
                        result.ifBlank { t("Совпадений нет", "No matches") }, arrayOf(close))
                }
            }
            return@with
        }
        if (sheet(t(
            "1   На телефоне удерживайте «Сохранить». Скопируйте на этот ПК только uroboros_memory_backup_….db.\n\n2   Выберите файл. Один запуск встроенного Python проверит SQLite, версию и связи только для чтения. До 1 ГиБ и 60 секунд.\n\n3   После сверки решите, подключать ли поиск до закрытия окна. Без переноса чатов, записи и передачи модели.",
            "1   Long press «Сохранить» on the phone. Copy only uroboros_memory_backup_….db to this PC.\n\n2   Choose the file. One run of the bundled Python checks SQLite, version and links read-only. Up to 1 GiB and 60 seconds.\n\n3   Decide whether to connect search until the window closes. No chat import, writes or model access."),
                arrayOf(t("Выбрать файл…", "Select file…"), close)) != 0) return@with
        val chooser = JFileChooser().apply {
            dialogTitle = title
            fileFilter = javax.swing.filechooser.FileNameExtensionFilter("SQLite", "db")
            isAcceptAllFileFilterUsed = false
        }
        if (chooser.showDialog(parent, t("Проверить копию", "Check copy")) != JFileChooser.APPROVE_OPTION) return@with
        val file = chooser.selectedFile.toPath()
        val reader = MemoryRead(file, null, "")
        val preview = read(reader) ?: return@with
        val sha = preview.getString("sha")
        val counts = listOf("${file.fileName}   ·   v${preview.getInt("version")}", "SHA-256  $sha", "",
            t("Записей", "Entries") + "   " + preview.getLong("entries"),
            t("Вердиктов", "Verdicts") + "   " + preview.getLong("verdicts"),
            t("Вердиктов без одной или обеих записей", "Verdicts missing records") + "   " + preview.getLong("missing")
        ).joinToString("\n")
        if (sheet(counts + "\n\n" + t("Поиск откроется из этого же меню. Авторство сохранено как в файле.",
                "Reopen this menu to search. Speaker labels are preserved as stored."),
                arrayOf(t("Подключить до закрытия окна", "Connect for this session"), close)) == 0)
            link = MemoryLink(file, sha, counts, reader.stamp)
    }
}
