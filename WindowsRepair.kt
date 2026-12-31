package com.uroboros.will.tasks

import com.uroboros.calculator.Calculation
import org.json.JSONObject
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.Path
import java.security.MessageDigest
import java.util.concurrent.TimeUnit
import java.util.zip.ZipInputStream

/** Only the fixed, verified source format may be read. Never load a selected JAR or executable. */
internal class Original private constructor(
    val folder: Path, val revision: String, val state: VerifiedCalculation,
    private val digest: ByteArray
) {
    fun unchanged() {
        check(digest.contentEquals(read(folder).digest))
    }

    companion object {
        private fun bytes(file: Path, limit: Int): ByteArray {
            require(file.toRealPath() == file && Files.isRegularFile(file, NOFOLLOW_LINKS))
            return Files.newInputStream(file, NOFOLLOW_LINKS).use { it.readNBytes(limit + 1) }
                .also { require(it.size in 1..limit) }
        }

        fun read(selected: Path): Original {
            val root = selected.toAbsolutePath().normalize()
            require(root.toRealPath() == root && Files.isDirectory(root, NOFOLLOW_LINKS))
            val raw = bytes(root.resolve("sources.zip"), 128 * 1024)
            val receipt = bytes(root.resolve("receipt.json"), 2048).decodeToString(throwOnInvalidSequence = true)
            val app = if (Files.isDirectory(root.resolve("app"), NOFOLLOW_LINKS)) "app" else "lib/app"
            val descriptor = bytes(root.resolve(app).resolve("calculation.txt"), 512).decodeToString(throwOnInvalidSequence = true)
            val data = mutableMapOf<String, String>()
            ZipInputStream(raw.inputStream()).use { archive ->
                while (true) {
                    val entry = archive.nextEntry ?: break
                    require(!entry.isDirectory && entry.name !in data && data.size < 16)
                    val block = archive.readNBytes(16385)
                    require(block.size in 1..16384)
                    data[entry.name] = block.decodeToString(throwOnInvalidSequence = true)
                }
            }
            require(data["calculation.txt"] == descriptor && data["receipt.json"] == receipt)
            val proof = JSONObject(receipt)
            val id = proof.getString("id")
            require(java.util.UUID.fromString(id).toString() == id)
            val lines = descriptor.trimEnd().lines()
            val names = lines.drop(1)
            require(names.size in 3..4 && names.distinctBy { it.lowercase() }.size == names.size &&
                names.all { namePattern.matches(it) })
            val examples = data.getValue("examples.txt").trimEnd().lines().map {
                requireNotNull(Example.parse(it, names.size))
            }
            val count = proof.getInt("control")
            require(examples.size in 1..15 && count in 1..16-examples.size &&
                examples.distinctBy { it.inputs }.size == examples.size)
            val saved = Calculation.read(lines.first(), names.size)
            if (saved.discount != null) require(count == 4)
            val repeated = saved.base.length == names.size * 2 + 1
            val formula = CalculatorBoards.start(names.size, examples, saved.discount, repeated).rules.single()
            require(lines.first() == formula.plan.descriptor)
            val parent = if (proof.has("parent")) proof.getString("parent") else null
            require(parent == null || parent.matches(Regex("[a-f0-9]{64}")))
            val verified = VerifiedCalculation(names, formula, examples, count, parent)
            val legacy = "CalculationHistory.kt" !in data
            require(!legacy || !repeated)
            val expected = Delivery.files(verified, id, legacyWindow = legacy)
            require(expected.keys == data.keys)
            require(expected.all { (key, value) ->
                when (key) {
                    "receipt.json" -> JSONObject(value).similar(proof)
                    "CalculationHistory.kt" -> data.getValue(key).replace("\r\n", "\n") == value.replace("\r\n", "\n")
                    "OfflineCalculator.kt" -> {
                        // Older windows can only represent the conditions they originally supported.
                        val window = data.getValue(key).replace("\r\n", "\n")
                        if (!legacy) window == value.replace("\r\n", "\n") ||
                            (!repeated && java.util.HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256")
                                .digest(window.toByteArray())) == "97d5236d0f6daa3abf398fc391b9658cd04e29013caf7869b169af4a53318fd1")
                        else when (java.util.HexFormat.of().formatHex(
                            MessageDigest.getInstance("SHA-256").digest(window.toByteArray()))) {
                            "8d4935c658f52fd30c5c8aeb4a804cde46cf2972ef635b81171f7eba8dc6b182",
                            "ef1a0e0363fb3d4941bdd37d7b2ee3a6008cb061924064dcbf787b04f8080978" -> saved.discount == null
                            "e7c6813155a0065e0483a0ce9d0ad7386474e3d3de8ca848161ce51b51e2d726" ->
                                saved.discount?.let { !it.first.maximum && !it.second.maximum } ?: true
                            "fb08c44fc0bc0089384744e3ee65962e96698cf74dbd3996e7bb8d9cb03d82bd" -> true
                            else -> false
                        }
                    }
                    else -> value == data[key]
                }
            })
            return Original(root, proof.getString("revision"), verified, MessageDigest.getInstance("SHA-256").digest(raw))
        }
    }
}

internal class Reproduce(val original: Original, val failure: Example) : WindowOrder<Boolean> {
    override val component = "WindowsCalculatorOriginal"
    private val formula = original.state.formula
    override fun wire(): String {
        val x = formula.plan.inputs(failure.inputs).joinToString(",", "[", "]")
        return """["${formula.protocol}","${formula.plan.rule}",[$x]]"""
    }

    override fun checked(reply: String): Boolean {
        val old = formula.plan.run(failure.inputs)
        check(old == formula.value(failure.inputs) && old != failure.expected && reply == "${formula.protocol} $old")
        return true
    }
}

internal class OriginalMismatch(cause: Exception) : Exception(cause)
internal class SeriesTimeout : IllegalStateException()

/** At most two actual probes here, even if a future policy allows more. One confirmation, no retries. */
internal class CalculatorRun(
    val candidate: ConfirmedOrder<VerifiedCalculation>,
    private val previous: ConfirmedOrder<Boolean>? = null, val original: Original? = null,
    private val clock: () -> Long = System::nanoTime
) {
    private val created = clock()
    private var used = false
    init {
        require(previous === candidate.before)
        require((previous?.order as? Reproduce)?.original === original)
    }

    @Synchronized fun execute(process: ChainProcess): VerifiedCalculation {
        check(!used)
        used = true
        fun gate() {
            process.ensureActive()
            try { original?.unchanged() } catch (e: Exception) { throw OriginalMismatch(e) }
            if (clock() - created >= TimeUnit.MINUTES.toNanos(5)) throw SeriesTimeout()
        }
        val deadline = created + TimeUnit.MINUTES.toNanos(5)
        gate()
        if (previous != null) {
            check(process.execute(previous, deadline))
            gate()
        }
        val checked = process.execute(candidate, deadline)
        gate()
        return checked
    }
}

internal fun repairSample(snapshot: Original): CalculatorDialogue.Reply {
    val chat = CalculatorDialogue()
    chat.repair(snapshot)
    check("раньше было 19" in chat.receive("6 2 8 1 = 22")!!.text)
    check(chat.receive("Подтверждаю")!!.permit == null)
    check(chat.receive("Ошибка в примере")!!.permit == null)
    check("не проявилась" in chat.receive("6 2 8 1 = 19")!!.text)
    chat.receive("6 2 8 1 = 22")
    check(chat.receive("Отмена")!!.permit == null && !chat.active)
    chat.repair(snapshot)
    chat.receive("6 2 8 1 = 22")
    check("контрольный" in chat.receive("Условие изменилось")!!.text)
    check(chat.receive("7 4 0 3 = 21")!!.permit == null)
    check("Ремонт копии" in chat.receive("")!!.text)
    val selected = checkNotNull(chat.receive("Подтверждаю"))
    check(selected.permit != null && selected.before != null && !chat.active)
    return selected
}

internal fun checkRepair(folder: Path, parent: Path, book: OrderJournal) {
    val source = Original.read(folder)
    var now = 0L
    val plan = repairSample(source)
    val expired = CalculatorRun(checkNotNull(plan.permit), plan.before, source) { now }
    now = TimeUnit.MINUTES.toNanos(5)
    val timed = ChainProcess()
    check(runCatching {
        timed.recorded(book, expired.candidate) { expired.execute(timed) }
    }.exceptionOrNull() is SeriesTimeout)
    val stopped = book.describe(expired.candidate.id)
    check(OrderJournal.StopCause.LIMIT.advice in stopped && "Допущено проб — 0" in stopped)
    now = 0L
    check(runCatching { expired.execute(ChainProcess()) }.exceptionOrNull() is IllegalStateException)
    val run = repairSample(source).run()
    val worker = ChainProcess()
    val result = worker.recorded(book, run.candidate) { run.execute(worker) }
    val id = checkNotNull(worker.ticket).id
    check(runCatching { run.execute(worker) }.isFailure)
    check(result.formula.value(listOf(6, 2, 8, 1)) == 22)
    check(result.parent == source.revision)
    val copy = Delivery.save(result, Files.createDirectory(parent.resolve("repair")), worker, source)
    check("Допущено проб — 2" in book.describe(id) && copy.toString() in book.describe(id))
    check(JSONObject(Files.readString(copy.resolve("receipt.json"))).getString("id") == id)
    val checked = Original.read(copy)
    check(checked.state.parent == source.revision && source.revision != checked.revision)
    check(checked.state.formula.value(listOf(17, 5, 3, 4)) == 83)
    source.unchanged()
    // Refuse to place a repair in the original, or accept a stale receipt.
    check(runCatching { Delivery.save(result, source.folder, ChainProcess(), source) }.isFailure)
    val receipt = copy.resolve("receipt.json")
    val saved = Files.readAllBytes(receipt)
    try {
        Files.writeString(receipt, "{}")
        check(runCatching { checked.unchanged() }.isFailure)
    } finally {
        Files.write(receipt, saved)
    }
    checked.unchanged()
    source.unchanged()
}
