package com.uroboros.will.tasks

import com.uroboros.memory.*
import org.json.JSONObject
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.Path
import java.nio.file.StandardOpenOption.*
import java.util.UUID
import java.util.concurrent.TimeUnit

/** A receipt is data only. Reading one never constructs a launch permit or opens its destination. */
internal class OrderJournal(private val directory: Path) {
    enum class Kind(val title: String, val probes: Int) {
        CHAIN("Расчёт", 1), FALCON("Проба Falcon-H1", 1),
        CREATE("Создание калькулятора", 1), REPAIR("Ремонт копии", 2);
        val delivery get() = this == CREATE || this == REPAIR
    }

    companion object {
        fun profile(): OrderJournal {
            val home = Path.of(checkNotNull(System.getenv("LOCALAPPDATA")))
            require(home.isAbsolute && home.root?.toString()?.startsWith("\\\\") == false)
            return OrderJournal(home.resolve("Alexander").resolve("Orders"))
        }

        fun selected(folder: Path, original: Path? = null): OrderJournal {
            val parent = folder.toAbsolutePath().normalize()
            require(parent.root?.toString()?.startsWith("\\\\") == false)
            require(Files.isDirectory(parent, NOFOLLOW_LINKS) && parent.toRealPath() == parent)
            val target = if (parent.fileName?.toString() == "Alexander-orders") parent
                else parent.resolve("Alexander-orders")
            require(original == null || !target.startsWith(original))
            return OrderJournal(target)
        }
    }

    private fun root(): Path {
        val path = directory.toAbsolutePath().normalize()
        require(!Files.isSymbolicLink(path) && Files.isDirectory(path) && path.toRealPath() == path)
        return path
    }

    private fun path(id: String): Path {
        require(UUID.fromString(id).toString() == id)
        return root().resolve("$id.jsonl")
    }

    private fun allow(id: String) {
        val request = ActionRequest(ActionType.FILE_WRITE, "WindowsOrderJournal",
            provenance = ActionProvenance.CODE, crossesDeviceBoundary = false,
            isReversible = true, taskSessionId = id)
        check(ActionGate.evaluate(request).result == GateResult.ALLOW)
    }

    fun begin(kind: Kind): Ticket {
        val id = UUID.randomUUID().toString()
        allow(id)
        var existing = directory.toAbsolutePath().normalize()
        while (Files.notExists(existing, NOFOLLOW_LINKS)) existing = checkNotNull(existing.parent)
        require(existing.toRealPath() == existing && Files.isDirectory(existing, NOFOLLOW_LINKS))
        Files.createDirectories(directory)
        return Ticket(id, kind).also { it.append("BEGIN") }
    }

    // Validate the same sequence on write and on recovery. A broken suffix never implies success.
    private data class Stage(val event: String = "", val probes: Int = 0) {
        fun next(kind: Kind, step: String): Stage {
            check(when (step) {
                "BEGIN" -> event == ""
                "RUN" -> event in setOf("BEGIN", "RUN") && probes < kind.probes
                "DONE" -> event == "RUN" && !kind.delivery
                "VERIFIED" -> event == "RUN" && kind.delivery && probes == kind.probes
                "SAVING" -> event == "VERIFIED"
                "PUBLISHED" -> event == "SAVING"
                "STOP", "CANCEL" -> event in setOf("BEGIN", "RUN", "VERIFIED")
                else -> false
            })
            return Stage(step, probes + if (step == "RUN") 1 else 0)
        }
    }

    inner class Ticket internal constructor(val id: String, val kind: Kind) {
        private var stage = Stage()
        private val start = System.nanoTime()
        private var size = 0L
        @Synchronized internal fun cancelIfPending() {
            if (stage.event in setOf("BEGIN", "RUN", "VERIFIED")) append("CANCEL")
        }

        @Synchronized internal fun append(event: String, destination: Path? = null) {
            val next = stage.next(kind, event)
            require((event == "SAVING") == (destination != null))
            allow(id)
            val row = JSONObject().put("id", id).put("kind", kind.name).put("event", event)
                .put("launches", next.probes).put("time", System.currentTimeMillis())
                .put("ms", TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start))
            if (destination != null) row.put("folder", destination.toString())
            val data = ByteBuffer.wrap((row.toString() + "\n").toByteArray())
            val options = if (event == "BEGIN") setOf(CREATE_NEW, WRITE, NOFOLLOW_LINKS)
                          else setOf(APPEND, WRITE, NOFOLLOW_LINKS)
            FileChannel.open(path(id), options).use { out ->
                require(out.size() == size && size + data.remaining() <= 65536)
                while (data.hasRemaining()) check(out.write(data) > 0)
                out.force(true)
                size = out.size()
            }
            stage = next
        }
    }

    data class Reading(val message: String, val known: Boolean = false)
    fun last(): String = lastReading().message
    fun lastReading(): Reading {
        if (Files.notExists(directory, NOFOLLOW_LINKS)) return Reading("Здесь ещё нет квитанций.")
        val name = Files.list(root()).use { files ->
            files.filter { file ->
                val key = file.fileName.toString().removeSuffix(".jsonl")
                file.fileName.toString() == "$key.jsonl" && Files.isRegularFile(file, NOFOLLOW_LINKS) &&
                    runCatching { UUID.fromString(key).toString() == key }.getOrDefault(false)
            }.max(compareBy<Path>({ Files.getLastModifiedTime(it, NOFOLLOW_LINKS) }, { it.fileName }))
                .orElse(null)?.fileName?.toString()
        } ?: return Reading("Здесь ещё нет квитанций.")
        return read(name.removeSuffix(".jsonl"))
    }

    fun describe(id: String): String = read(id).message
    private fun read(id: String): Reading {
        val file = path(id)
        require(Files.isRegularFile(file, NOFOLLOW_LINKS))
        val bytes = Files.newInputStream(file, NOFOLLOW_LINKS).use { it.readNBytes(65537) }
        val unknown = "Исход неизвестен. Проверь папку результата. Повторно ничего не запускал."
        if (bytes.size !in 1..65536 || bytes.last() != 10.toByte()) return Reading("$id\n$unknown")
        return try {
            val lines = bytes.decodeToString(throwOnInvalidSequence = true).dropLast(1).lines()
            require(lines.size in 1..6)
            val rows = lines.map { JSONObject(it) }
            val kind = Kind.valueOf(rows.first().getString("kind"))
            var stage = Stage()
            var folder = ""
            for (row in rows) {
                require(row.getString("id") == id && row.getString("kind") == kind.name)
                stage = stage.next(kind, row.getString("event"))
                require(row.getInt("launches") == stage.probes && row.getLong("ms") >= 0L)
                if (stage.event == "SAVING") {
                    folder = row.getString("folder")
                    require(folder.isNotBlank() && folder.none { it.isISOControl() })
                }
            }
            val result = when (stage.event) {
                "PUBLISHED" -> "Программа выдана. Папка $folder."
                "DONE" -> if (kind == Kind.FALCON) "Генерация на RTX 3060 подтверждена." else "Расчёт проверен."
                "VERIFIED" -> "Проверка пройдена. Запись программы не подтверждена."
                "STOP" -> if (kind == Kind.FALCON) "Проба остановлена." else "Проверка остановлена. Программа не выдана."
                "CANCEL" -> "Заказ отменён."
                "SAVING" -> "$unknown\n$folder"
                else -> unknown
            }
            val calls = when {
                kind != Kind.FALCON || stage.probes == 0 -> "0"
                stage.event == "DONE" -> "1"
                else -> "не подтверждено, не более одного"
            }
            Reading("${kind.title} · $id\n$result\nДопущено проб — ${stage.probes}, " +
                "прошло ${rows.last().getLong("ms")} мс. Вызовов модели — $calls.",
                stage.event in setOf("PUBLISHED", "DONE", "STOP", "CANCEL"))
        } catch (_: Exception) {
            Reading("$id\n$unknown")
        }
    }
}

internal fun checkJournal() {
    val directory = Files.createTempDirectory("alexander-orders-").toRealPath()
    try {
        val book = OrderJournal(directory)
        check("ещё нет" in book.last() && !book.lastReading().known)
        val t = book.begin(OrderJournal.Kind.REPAIR)
        t.append("RUN")
        check("неизвестен" in OrderJournal(directory).last())
        check(runCatching { t.append("VERIFIED") }.isFailure)
        t.append("RUN")
        check(runCatching { t.append("RUN") }.isFailure)
        t.append("VERIFIED")
        check("не подтверждена" in book.describe(t.id))
        t.append("SAVING", directory)
        check("неизвестен" in book.describe(t.id))
        t.append("PUBLISHED")
        check("выдана" in book.describe(t.id) && book.lastReading().known)
        check(runCatching { t.append("RUN") }.isFailure)
        check(runCatching { book.describe("../other") }.isFailure)
        val second = book.begin(OrderJournal.Kind.CHAIN)
        second.append("CANCEL")
        check("отменён" in book.describe(second.id))
        val broken = directory.resolve("${second.id}.jsonl")
        Files.writeString(broken, "{", APPEND)
        check("неизвестен" in book.describe(second.id))
        val stopped = book.begin(OrderJournal.Kind.CREATE)
        stopped.append("RUN")
        stopped.append("STOP")
        check("остановлена" in book.describe(stopped.id))

        val chain = ChainProcess()
        chain.recorded(book, OrderJournal.Kind.CHAIN) { checkNotNull(chain.ticket).append("RUN") }
        check("проверен" in book.describe(checkNotNull(chain.ticket).id))
        val cancelled = ChainProcess()
        check(runCatching {
            cancelled.recorded(book, OrderJournal.Kind.REPAIR) {
                val receipt = checkNotNull(cancelled.ticket)
                receipt.append("RUN")
                cancelled.cancel()
                cancelled.ensureActive()
                receipt.append("RUN")
            }
        }.isFailure)
        check("отменён" in book.describe(checkNotNull(cancelled.ticket).id))
        val probe = ChainProcess()
        probe.recorded(book, OrderJournal.Kind.FALCON) {
            val receipt = checkNotNull(probe.ticket)
            receipt.append("RUN")
            check(runCatching { receipt.append("RUN") }.isFailure)
            check(runCatching { receipt.append("VERIFIED") }.isFailure)
        }
        check("Вызовов модели — 1" in book.describe(checkNotNull(probe.ticket).id))
        val failed = book.begin(OrderJournal.Kind.FALCON)
        failed.append("RUN")
        failed.append("STOP")
        check("не подтверждено" in book.describe(failed.id))
        val denied = OrderJournal(broken.resolve("orders"))
        var ran = false
        check(runCatching {
            ChainProcess().recorded(denied, OrderJournal.Kind.CHAIN) { ran = true }
        }.exceptionOrNull() is JournalFailure && !ran)
        val selected = OrderJournal.selected(directory)
        val alternate = selected.begin(OrderJournal.Kind.CHAIN)
        alternate.append("CANCEL")
        check("отменён" in OrderJournal.selected(directory.resolve("Alexander-orders")).last())
        check(runCatching { OrderJournal.selected(directory, directory) }.isFailure)
        // The folder may exist even when the last write was lost.
        val lost = book.begin(OrderJournal.Kind.CREATE)
        lost.append("RUN")
        lost.append("VERIFIED")
        val writer = ChainProcess(continuation = lost)
        var published = 0
        writer.publish(directory) {
            published++
            Files.writeString(directory.resolve("${lost.id}.jsonl"), "{", APPEND)
        }
        check(writer.journalWarning && !writer.cancel())
        check(runCatching { writer.publish(directory) { published++ } }.isFailure)
        check(published == 1 && "неизвестен" in book.describe(lost.id))
    } finally {
        Files.walk(directory).use { entries ->
            entries.sorted(Comparator.reverseOrder()).forEach { Files.delete(it) }
        }
    }
}
