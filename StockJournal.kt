package com.uroboros.stock

import java.nio.channels.FileChannel
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.Path
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import java.nio.file.StandardOpenOption.*
import java.security.MessageDigest
import java.time.LocalDateTime
import java.util.HexFormat
import java.util.UUID

/** Один товар. Каждая принятая операция добавляет ровно одну строку.
 * Отказ не меняет ни остаток, ни редакцию. Сумма выявляет повреждения,
 * но не защищает от намеренной замены всей папки. */
class StockJournal(private val dir: Path, val unit: String) {
    companion object {
        const val FILE = "stock.tsv"
        const val PLAN = "stock.txt"
        private const val LIMIT = 1024 * 1024

        fun open(dir: Path): StockJournal {
            val file = dir.resolve(PLAN)
            require(Files.isRegularFile(file, NOFOLLOW_LINKS))
            val text = Files.newInputStream(file, NOFOLLOW_LINKS).use { it.readNBytes(64) }
                .decodeToString(throwOnInvalidSequence = true)
            return StockJournal(dir, text.substringAfter('\t').trimEnd()).also { require(text == it.descriptor) }
        }
    }

    init { require(unit in setOf("шт", "кг", "ед.")) }

    val descriptor = "STOCK1\t$unit\n"
    private val file = dir.resolve(FILE)
    data class Row(val id: UUID, val time: LocalDateTime, val change: Int, val balance: Int) {
        fun encode() = "$id\t$time\t$change\t$balance\n"
    }
    class Snapshot internal constructor(val rows: List<Row>, val revision: String) {
        val balance get() = rows.lastOrNull()?.balance ?: 0
    }

    enum class Result { SAVED, REFUSED, DUPLICATE, STALE, OVERFLOW, FULL }
    data class Reply(val result: Result, val state: Snapshot)

    private fun digest(body: String) =
        HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(body.toByteArray()))

    private fun encode(rows: List<Row>): ByteArray {
        val body = rows.joinToString("", descriptor) { it.encode() }
        return (body + digest(body) + "\n").toByteArray()
    }

    // Только при создании в пустой копии. Открытие никогда не обнуляет пропавшую историю.
    fun initialize() {
        Files.writeString(dir.resolve(PLAN), descriptor, CREATE_NEW)
        Files.write(file, encode(emptyList()), CREATE_NEW)
    }

    fun read(): Snapshot {
        require(Files.isRegularFile(file, NOFOLLOW_LINKS))
        val bytes = Files.newInputStream(file, NOFOLLOW_LINKS).use { it.readNBytes(LIMIT + 1) }
        require(bytes.size in 1..LIMIT)
        val text = bytes.decodeToString(throwOnInvalidSequence = true)
        val body = text.dropLast(65)
        val revision = digest(body)
        require(body.startsWith(descriptor) && body.endsWith('\n') && text == body + revision + "\n")
        val ids = HashSet<UUID>()
        val rows = ArrayList<Row>()
        var balance = 0
        for (line in body.removePrefix(descriptor).dropLast(1).let { if (it.isEmpty()) emptyList() else it.split('\n') }) {
            val fields = line.split('\t')
            require(fields.size == 4)
            val row = Row(UUID.fromString(fields[0]), LocalDateTime.parse(fields[1]), fields[2].toInt(), fields[3].toInt())
            require(row.encode() == line + "\n" && ids.add(row.id) && row.change != 0)
            balance = Math.addExact(balance, row.change)
            require(balance >= 0 && balance == row.balance)
            rows.add(row)
        }
        return Snapshot(java.util.List.copyOf(rows), revision)
    }

    /** Повтор той же операции после потери ответа и новая операция
     * по устаревшей редакции различаются под одной блокировкой. */
    fun apply(before: Snapshot, change: Int, id: UUID = UUID.randomUUID()): Reply {
        require(change != 0 && change != Int.MIN_VALUE)
        FileChannel.open(dir.resolve("stock.lock"), CREATE, WRITE, NOFOLLOW_LINKS).use { channel ->
            checkNotNull(channel.tryLock()).use {
                val current = read()
                current.rows.find { it.id == id }?.let {
                    require(it.change == change)
                    return Reply(Result.DUPLICATE, current)
                }
                if (before.revision != current.revision) return Reply(Result.STALE, current)
                val total = current.balance.toLong() + change
                if (total < 0) return Reply(Result.REFUSED, current)
                if (total > Int.MAX_VALUE) return Reply(Result.OVERFLOW, current)
                val row = Row(id, LocalDateTime.now().withNano(0), change, total.toInt())
                val bytes = encode(current.rows + row)
                if (bytes.size > LIMIT) return Reply(Result.FULL, current)
                val temp = Files.createTempFile(dir, ".stock-", ".tmp")
                try {
                    Files.write(temp, bytes, WRITE, TRUNCATE_EXISTING, NOFOLLOW_LINKS, SYNC)
                    Files.move(temp, file, ATOMIC_MOVE, REPLACE_EXISTING)
                } finally {
                    Files.deleteIfExists(temp)
                }
                return Reply(Result.SAVED, read())
            }
        }
    }
}
