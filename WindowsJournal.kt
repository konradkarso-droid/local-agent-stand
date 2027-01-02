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
        STOCK("Складской журнал", 1), CREATE("Создание калькулятора", 1), REPAIR("Ремонт копии", 2);
        val delivery get() = this == CREATE || this == REPAIR || this == STOCK
    }

    // В журнал попадает только одна из известных причин, без текста ошибки и данных задания.
    enum class StopCause(val advice: String, private val block: String? = null) {
        CONTROL("Контроль не сошёлся. Проверь условие и открытые примеры. Для новой проверки нужен новый контроль."),
        EXPERIMENT("Не удалось подтвердить дополнительный пример. Программу не выдал."),
        IMAGE("Не удалось сверить Песочницу. Проверь комплект файлов перед новым заказом."),
        SOURCE("Не смог подтвердить исходную версию. Проверь выбранную папку и исходники."),
        LIMIT("Время серии истекло. Сверь исходную версию перед новым планом."),
        FALCON_ISOLATION("Не удалось подтвердить изоляцию или итог. Проверь комплект Песочницы.", "BLOCKED ISOLATION"),
        FALCON_CARD("Не нашёл ровно одну GeForce RTX 3060. Проверь, видит ли Windows обе карты.", "BLOCKED CARD"),
        FALCON_DRIVER("Не получилось проверить RTX через драйвер NVIDIA.", "BLOCKED DRIVER"),
        FALCON_HEAT("Драйвер сообщил о тепловом ограничении. Дай карте остыть.", "BLOCKED HEAT"),
        FALCON_TIME("Истекли две минуты, отведённые на пробу.", "BLOCKED TIME"),
        FALCON_FILE("Файл недоступен или контрольная сумма изменилась. Проверь GGUF и сборку.", "BLOCKED FILE"),
        FALCON_ENGINE("Не загрузил библиотеки llama.cpp. Проверь сборку и среду Visual C++ x64.", "BLOCKED ENGINE"),
        FALCON_GPU("В Песочнице не удалось открыть RTX 3060 через CUDA.", "BLOCKED GPU"),
        FALCON_LOAD("Движок не смог загрузить Falcon-H1. Проверь файл и свободную видеопамять.", "BLOCKED LOAD"),
        FALCON_DECODE("Модель не завершила короткую генерацию.", "BLOCKED DECODE"),
        FALCON_PLACEMENT("Не подтвердил выполнение основных операций модели на RTX 3060.", "BLOCKED PLACEMENT");

        fun fits(kind: Kind, probes: Int) = when (this) {
            CONTROL, EXPERIMENT -> kind.delivery && probes == kind.probes
            SOURCE -> kind == Kind.REPAIR
            LIMIT -> kind.delivery
            IMAGE -> probes < kind.probes
            FALCON_TIME -> kind == Kind.FALCON
            else -> block != null && kind == Kind.FALCON && probes == 1
        }

        companion object {
            fun falcon(reply: String) = values().firstOrNull { it.block == reply }
            fun from(error: Exception): StopCause? = when (error) {
                is ControlMismatch -> CONTROL
                is ExperimentMismatch -> EXPERIMENT
                is ImageMismatch -> IMAGE
                is OriginalMismatch -> SOURCE
                is SeriesTimeout -> LIMIT
                is FalconStop -> error.reason
                else -> null
            }
        }
    }

    companion object {
        fun profileRoot(): Path {
            val home = Path.of(checkNotNull(System.getenv("LOCALAPPDATA")))
            require(home.isAbsolute && home.root?.toString()?.startsWith("\\\\") == false)
            return home.resolve("Alexander")
        }

        fun profile() = OrderJournal(profileRoot().resolve("Orders"))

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

    fun begin(kind: Kind, id: String = UUID.randomUUID().toString()): Ticket {
        allow(id)
        var existing = directory.toAbsolutePath().normalize()
        while (Files.notExists(existing, NOFOLLOW_LINKS)) existing = checkNotNull(existing.parent)
        require(existing.toRealPath() == existing && Files.isDirectory(existing, NOFOLLOW_LINKS))
        Files.createDirectories(directory)
        return Ticket(id, kind).also { it.append("BEGIN") }
    }

    // Validate the same sequence on write and on recovery. A broken suffix never implies success.
    private data class Stage(val event: String = "", val probes: Int = 0, val reproduced: Boolean = false) {
        fun next(kind: Kind, step: String, legacy: Boolean = false): Stage {
            check(when (step) {
                "BEGIN" -> event == ""
                "RUN" -> (event == "BEGIN" || event == "REPRODUCED" || (legacy && event == "RUN")) &&
                    probes < kind.probes
                "REPRODUCED" -> !legacy && kind == Kind.REPAIR && event == "RUN" && probes == 1
                "DONE" -> event == "RUN" && !kind.delivery
                "VERIFIED" -> event == "RUN" && kind.delivery && probes == kind.probes
                "HELD" -> !legacy && kind == Kind.REPAIR && event in setOf("VERIFIED", "SAVING")
                "SAVING" -> event == "VERIFIED" || event == "HELD"
                "PUBLISHED" -> event == "SAVING"
                "STOP", "CANCEL" -> event in setOf("BEGIN", "RUN", "REPRODUCED", "VERIFIED", "HELD")
                else -> false
            })
            return Stage(step, probes + if (step == "RUN") 1 else 0, reproduced || step == "REPRODUCED")
        }
    }

    inner class Ticket internal constructor(val id: String, val kind: Kind) {
        private var stage = Stage()
        private val start = System.nanoTime()
        private var prefix = ByteArray(0)
        private var calculation: VerifiedProduct? = null
        private var source: Original? = null
        private var experiment: FormulaExperiment? = null

        /** Only the completed non-model order. Never follow a folder or look up a newer receipt. */
        fun audit(): Reading? {
            val (final, expected) = synchronized(this) {
                if (kind == Kind.FALCON || stage.event !in setOf("STOP", "DONE", "PUBLISHED")) return null
                stage to prefix
            }
            // append replaces the byte array. Do not hold the ticket lock across disk I/O.
            val outcome = try { read(id, expected).status } catch (_: Exception) { Status.UNKNOWN }
            if (outcome.name != final.event)
                return Reading("Не смог сверить квитанцию этого заказа. Не повторял запуск или запись.")
            val event = when (outcome) {
                Status.DONE -> "проверка завершена"
                Status.PUBLISHED -> "выдача записана"
                else -> "остановка записана"
            }
            val replay = if (final.reproduced) " Исходное расхождение воспроизведено." else ""
            return Reading("Сверил квитанцию этого заказа — $event. Допущено проб — ${final.probes}.$replay", outcome)
        }

        @Synchronized fun experimentReport() = checkNotNull(experiment).report

        @Synchronized fun verified(result: VerifiedStock) {
            check(kind == Kind.STOCK)
            append("VERIFIED")
            calculation = result
        }

        @Synchronized fun requireDelivery(result: VerifiedStock) {
            check(kind == Kind.STOCK && stage.event == "VERIFIED" && result === calculation)
        }

        @Synchronized fun verified(result: VerifiedCalculation, original: Original?, study: FormulaExperiment) {
            check(kind in setOf(Kind.CREATE, Kind.REPAIR) && (kind == Kind.REPAIR) == (original != null))
            check(result.parent == original?.revision)
            append("VERIFIED")
            calculation = result
            source = original
            experiment = study
        }

        // Из чтения файла после перезапуска нельзя получить право на выдачу.
        @Synchronized fun requireDelivery(result: VerifiedCalculation, original: Original? = null): FormulaExperiment {
            check(stage.event in setOf("VERIFIED", "HELD") && result === calculation && original === source)
            checkSource()
            return checkNotNull(experiment)
        }

        // Вызывается до подготовки каталога и ещё раз перед переносом.
        // Только здесь точно известно, что перенос ещё не начат.
        @Synchronized fun checkSource() {
            val original = source ?: return
            try {
                original.unchanged()
            } catch (e: Exception) {
                if (stage.event != "HELD") append("HELD")
                throw OriginalMismatch(e)
            }
        }

        @Synchronized internal fun cancelIfPending() {
            if (stage.event in setOf("BEGIN", "RUN", "REPRODUCED", "VERIFIED", "HELD")) append("CANCEL")
        }

        @Synchronized internal fun append(
            event: String, destination: Path? = null, cause: StopCause? = null, tokens: Int? = null
        ) {
            val next = stage.next(kind, event)
            require(tokens == null || (kind == Kind.FALCON && event == "DONE" && tokens in 1..8))
            require(cause == null || (event == "STOP" && cause.fits(kind, next.probes)))
            require((event == "SAVING") == (destination != null))
            allow(id)
            val row = JSONObject().put("id", id).put("kind", kind.name).put("event", event)
                .put("launches", next.probes).put("time", System.currentTimeMillis())
                .put("ms", TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - start))
            row.put("version", 2)
            if (tokens != null) row.put("tokens", tokens)
            if (cause != null) row.put("cause", cause.name)
            if (destination != null) row.put("folder", destination.toString())
            val bytes = (row.toString() + "\n").toByteArray()
            val options = if (event == "BEGIN") setOf(CREATE_NEW, READ, WRITE, NOFOLLOW_LINKS)
                          else setOf(READ, WRITE, NOFOLLOW_LINKS)
            FileChannel.open(path(id), options).use { out ->
                checkNotNull(out.tryLock()).use {
                    require(out.size() == prefix.size.toLong() && prefix.size + bytes.size <= 65536)
                    val prior = ByteBuffer.allocate(prefix.size)
                    while (prior.hasRemaining()) check(out.read(prior) > 0)
                    require(prefix.contentEquals(prior.array()))
                    val data = ByteBuffer.wrap(bytes)
                    while (data.hasRemaining()) check(out.write(data) > 0)
                    out.force(true)
                }
            }
            prefix += bytes
            stage = next
            if (stage.event !in setOf("VERIFIED", "HELD", "SAVING")) {
                calculation = null
                source = null
                experiment = null
            }
        }
    }

    enum class Status(val terminal: Boolean) {
        UNKNOWN(false), VERIFIED(false), HELD(false), PUBLISHED(true), DONE(true), STOP(true), CANCEL(true)
    }

    data class Reading(val message: String, val status: Status = Status.UNKNOWN) {
        val known get() = status.terminal
    }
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
    fun reading(id: String): Reading = read(id)
    // Same validation as the window. No paths, prompts, model output or launch authority.
    fun status(id: String): Status = try {
        read(id).status
    } catch (_: Exception) {
        Status.UNKNOWN
    }

    private fun read(id: String, expected: ByteArray? = null): Reading {
        val file = path(id)
        require(Files.isRegularFile(file, NOFOLLOW_LINKS))
        val bytes = Files.newInputStream(file, NOFOLLOW_LINKS).use { it.readNBytes(65537) }
        require(expected == null || expected.contentEquals(bytes))
        val unknown = "Исход неизвестен. Повторно ничего не запускал."
        if (bytes.size !in 1..65536 || bytes.last() != 10.toByte()) return Reading("$id\n$unknown")
        return try {
            val lines = bytes.decodeToString(throwOnInvalidSequence = true).dropLast(1).lines()
            // Повторная сверка после восстановления может добавить этапы.
            // Размер по-прежнему ограничен 64 КиБ, порядок проверяет Stage.
            require(lines.isNotEmpty())
            val rows = lines.map { JSONObject(it) }
            val legacy = !rows.first().has("version")
            var cause: StopCause? = null
            var tokens: Int? = null
            val kind = Kind.valueOf(rows.first().getString("kind"))
            var stage = Stage()
            var folder = ""
            for (row in rows) {
                require(row.getString("id") == id && row.getString("kind") == kind.name)
                if (legacy) require(!row.has("version")) else require(row.get("version") == 2)
                stage = stage.next(kind, row.getString("event"), legacy)
                if (row.has("tokens")) {
                    require(!legacy && kind == Kind.FALCON && stage.event == "DONE")
                    tokens = (row.get("tokens") as Int).also { require(it in 1..8) }
                }
                if (row.has("cause")) {
                    require(!legacy && stage.event == "STOP")
                    cause = StopCause.valueOf(row.getString("cause")).also { require(it.fits(kind, stage.probes)) }
                }
                require(row.getInt("launches") == stage.probes && row.getLong("ms") >= 0L)
                if (stage.event == "SAVING") {
                    folder = row.getString("folder")
                    require(folder.isNotBlank() && folder.none { it.isISOControl() })
                }
            }
            val result = when (stage.event) {
                "PUBLISHED" -> "Программа выдана. Папка $folder."
                "DONE" -> if (kind == Kind.FALCON) {
                    "Генерация на RTX 3060 подтверждена." +
                        (tokens?.let { " Получено токенов — $it." } ?: "") +
                        " Проба не оценивает диалог или суд."
                } else "Расчёт проверен."
                "HELD" -> "Копия проверена. Оригинал не удалось сверить. Выдачи не было. " +
                    "Продолжить можно только в окне с проверенной копией."
                "VERIFIED" -> "Проверка пройдена. Запись программы не подтверждена. По одной квитанции сохранить её нельзя."
                "STOP" -> {
                    val stop = when (kind) {
                        Kind.FALCON -> "Проба остановлена."
                        Kind.CHAIN -> "Проверка остановлена."
                        else -> "Проверка остановлена. Программа не выдана."
                    }
                    val prior = if (stage.reproduced) " Исходное расхождение воспроизведено." else ""
                    val advice = cause?.advice ?: when {
                        stage.probes == 0 -> "Допуска к запуску в журнале нет. Проверь условия запуска."
                        kind == Kind.FALCON -> "Проверь выбранный GGUF и доступность карты."
                        kind == Kind.REPAIR -> "Сверь исходную папку и условия ремонта."
                        else -> "Проверь условия задачи и доступность Песочницы."
                    }
                    "$stop$prior $advice"
                }
                "CANCEL" -> "Заказ отменён."
                "SAVING" -> "$unknown Проверь папку результата.\n$folder"
                "REPRODUCED" -> "Исходное расхождение воспроизведено. Проверка копии не подтверждена. $unknown"
                "RUN" -> if (stage.reproduced) "Исходное расхождение воспроизведено. Допущена проверка копии. $unknown"
                    else "Проба допущена, подтверждения результата нет. $unknown"
                else -> "Заказ зарегистрирован, запись о допуске к запуску отсутствует. $unknown"
            }
            val calls = when {
                kind != Kind.FALCON || stage.probes == 0 -> "0"
                stage.event == "DONE" -> "1"
                else -> "не подтверждено, не более одного"
            }
            Reading("${kind.title} · $id\n$result\nДопущено проб — ${stage.probes}, " +
                "прошло ${rows.last().getLong("ms")} мс. Вызовов модели — $calls.",
                Status.values().firstOrNull { it.name == stage.event } ?: Status.UNKNOWN)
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
        check(runCatching { t.append("RUN") }.isFailure)
        t.append("REPRODUCED")
        val paused = OrderJournal(directory).describe(t.id)
        check("расхождение воспроизведено" in paused && "копии не подтверждена" in paused)
        check("неизвестен" in paused && !book.lastReading().known)
        check(runCatching { t.append("REPRODUCED") }.isFailure)
        t.append("RUN")
        check("Допущена проверка копии" in book.describe(t.id))
        check(runCatching { t.append("RUN") }.isFailure)
        t.append("VERIFIED")
        check("не подтверждена" in book.describe(t.id) && book.status(t.id) == OrderJournal.Status.VERIFIED)
        t.append("SAVING", directory)
        check("неизвестен" in book.describe(t.id) && book.status(t.id) == OrderJournal.Status.UNKNOWN)
        t.append("PUBLISHED")
        check(book.status(t.id) == OrderJournal.Status.PUBLISHED)
        check("выдана" in book.describe(t.id) && book.lastReading().known)
        // Старую квитанцию читаем, но не приписываем ей отдельное свидетельство воспроизведения.
        val path = directory.resolve("${t.id}.jsonl")
        val current = Files.readString(path)
        val rows = current.trimEnd().lines().filterNot { "REPRODUCED" in it }
        Files.writeString(path, rows.joinToString("\n", postfix = "\n"))
        check("неизвестен" in book.describe(t.id))
        val legacy = rows.joinToString("\n", postfix = "\n") {
            JSONObject(it).apply { remove("version") }.toString()
        }
        Files.writeString(path, legacy)
        check("выдана" in book.describe(t.id))
        check(Files.readString(path) == legacy)
        Files.writeString(path, current)
        check(runCatching { t.append("RUN") }.isFailure)
        check(runCatching { book.describe("../other") }.isFailure)
        val second = book.begin(OrderJournal.Kind.CHAIN)
        second.append("CANCEL")
        check("отменён" in book.describe(second.id) && book.status(second.id) == OrderJournal.Status.CANCEL)
        val broken = directory.resolve("${second.id}.jsonl")
        Files.writeString(broken, "{", APPEND)
        check("неизвестен" in book.describe(second.id) && book.status(second.id) == OrderJournal.Status.UNKNOWN)
        val stopped = book.begin(OrderJournal.Kind.CREATE)
        stopped.append("RUN")
        stopped.append("STOP")
        check("остановлена" in book.describe(stopped.id))

        val chain = ChainDialog()
        fun confirm(): ConfirmedOrder<Int> {
            chain.receive("Удвой число")
            chain.receive("7")
            return checkNotNull(chain.receive("Подтверждаю")?.confirmed)
        }
        val held = book.begin(OrderJournal.Kind.REPAIR)
        check(runCatching { held.append("HELD") }.isFailure)
        listOf("RUN", "REPRODUCED", "RUN", "VERIFIED", "HELD").forEach { held.append(it) }
        held.cancelIfPending()
        check("отменён" in book.describe(held.id))
        check(runCatching { held.append("SAVING", directory) }.isFailure)
        val invalid = book.begin(OrderJournal.Kind.CHAIN)
        check(runCatching { invalid.append("REPRODUCED") }.isFailure)
        check(runCatching { invalid.append("STOP", cause = OrderJournal.StopCause.CONTROL) }.isFailure)
        invalid.append("CANCEL")
        val deniedImage = confirm()
        val rejected = ChainProcess()
        check(runCatching {
            rejected.recorded(book, deniedImage) { throw ImageMismatch(Exception("закрытый текст")) }
        }.isFailure)
        val reopened = OrderJournal(directory)
        val reason = reopened.describe(deniedImage.id)
        check(OrderJournal.StopCause.IMAGE.advice in reason && "закрытый текст" !in reason)
        check("закрытый текст" !in Files.readString(directory.resolve("${deniedImage.id}.jsonl")))
        val control = book.begin(OrderJournal.Kind.REPAIR)
        control.append("RUN")
        control.append("REPRODUCED")
        control.append("RUN")
        control.append("STOP", cause = OrderJournal.StopCause.from(ControlMismatch()))
        val message = reopened.describe(control.id)
        check("расхождение воспроизведено" in message && "Контроль не сошёлся" in message)
        check("Программа не выдана." in message && "Программа выдана." !in message)
        val interrupted = book.begin(OrderJournal.Kind.REPAIR)
        interrupted.append("RUN")
        interrupted.append("REPRODUCED")
        interrupted.cancelIfPending()
        check("отменён" in reopened.describe(interrupted.id))
        check(runCatching { interrupted.append("RUN") }.isFailure)
        val permit = confirm()
        val worker = ChainProcess()
        // Нельзя открыть Песочницу без квитанции или подставить другой заказ с теми же данными.
        check(runCatching { worker.execute(permit) }.exceptionOrNull() is IllegalStateException)
        check(runCatching { worker.recorded(book, permit) { worker.execute(confirm()) } }
            .exceptionOrNull() is IllegalStateException)
        check(worker.ticket?.id == permit.id && "Допущено проб — 0" in book.describe(permit.id))
        val cancelled = ChainProcess()
        check(runCatching {
            cancelled.recorded(book, confirm()) {
                cancelled.cancel()
                cancelled.ensureActive()
            }
        }.isFailure)
        check("отменён" in book.describe(checkNotNull(cancelled.ticket).id))
        val missing = confirm()
        check(runCatching { ChainProcess().recorded(book, missing) { 14 } }.isFailure)
        check("остановлена" in book.describe(missing.id))
        val plain = confirm()
        val receipt = book.begin(plain.kind, plain.id)
        val steps = OrderSteps(plain, receipt)
        check(runCatching { steps.start(confirm()) }.isFailure)
        steps.start(plain)
        check(runCatching { steps.start(plain) }.isFailure)
        steps.complete(steps.verify(plain, "INT1 14"))
        check("проверен" in book.describe(plain.id))

        val probe = book.begin(OrderJournal.Kind.FALCON)
        probe.append("RUN")
        check(runCatching { probe.append("RUN") }.isFailure)
        check(runCatching { probe.append("VERIFIED") }.isFailure)
        probe.append("DONE")
        check("Вызовов модели — 1" in book.describe(probe.id))
        val failed = book.begin(OrderJournal.Kind.FALCON)
        failed.append("RUN")
        failed.append("STOP")
        check("не подтверждено" in book.describe(failed.id))
        val denied = OrderJournal(broken.resolve("orders"))
        var ran = false
        check(runCatching {
            ChainProcess().recorded(denied, confirm()) { ran = true }
        }.exceptionOrNull() is JournalFailure && !ran)
        val lostOrder = confirm()
        val removed = book.begin(lostOrder.kind, lostOrder.id)
        val removedPath = directory.resolve("${lostOrder.id}.jsonl")
        Files.delete(removedPath)
        check(runCatching { OrderSteps(lostOrder, removed).start(lostOrder) }.isFailure)
        check(Files.notExists(removedPath))
        val altered = confirm()
        val alteredTicket = book.begin(altered.kind, altered.id)
        val alteredFile = directory.resolve("${altered.id}.jsonl")
        val prefix = Files.readString(alteredFile)
        val changed = prefix.replace("BEGIN", "OTHER")
        check(prefix != changed && prefix.length == changed.length)
        Files.writeString(alteredFile, changed)
        check(runCatching { OrderSteps(altered, alteredTicket).start(altered) }.isFailure)
        check(Files.readString(alteredFile) == changed && "неизвестен" in book.describe(altered.id))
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
