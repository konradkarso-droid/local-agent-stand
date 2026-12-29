package com.uroboros.calculator

import java.nio.channels.FileChannel
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.Path
import java.nio.file.StandardCopyOption.ATOMIC_MOVE
import java.nio.file.StandardCopyOption.REPLACE_EXISTING
import java.nio.file.StandardOpenOption.*
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter

/** Ввод и результат принадлежат конкретной формуле с именованными полями. */
internal class CalculationHistory(
    private val dir: Path, private val plan: Calculation, private val names: List<String>
) {
    private val file = dir.resolve("calculations.tsv")
    private val header = (listOf("CALC-H1", plan.descriptor) + names).joinToString("\t")
    private val maxBytes = 256 * 1024

    data class Row(val time: LocalDateTime, val inputs: List<Int>, val result: Int) {
        fun encode() = (listOf(time.toString()) + inputs.map(Int::toString) + result.toString()).joinToString("\t")
        override fun toString() =
            time.format(DateTimeFormatter.ofPattern("dd.MM.yyyy HH:mm")) + "    " + inputs.joinToString("   ") + "   →   " + result
    }

    /** Неполную или чужую историю не перезаписываем. Расчёт остаётся доступен. */
    fun read(): List<Row> {
        if (Files.notExists(file, NOFOLLOW_LINKS)) return emptyList()
        require(Files.isRegularFile(file, NOFOLLOW_LINKS))
        val bytes = Files.newInputStream(file, NOFOLLOW_LINKS).use { it.readNBytes(maxBytes + 1) }
        require(bytes.size in 1..maxBytes)
        val lines = bytes.decodeToString(throwOnInvalidSequence = true).split('\n')
        require(lines.first() == header && lines.last().isEmpty())
        return lines.subList(1, lines.lastIndex).map { line ->
            val parts = line.split('\t')
            require(parts.size == names.size + 2)
            val inputs = parts.subList(1, parts.lastIndex).map { it.toInt() }
            require(inputs.all { it in -100..100 })
            Row(LocalDateTime.parse(parts.first()), inputs, plan.run(inputs)).also {
                require(it.encode() == line)
            }
        }
    }

    class Full : Exception()

    /** Несколько окон могут быть открыты одновременно. Перечитываем под общей блокировкой. */
    fun save(inputs: List<Int>): List<Row> {
        require(inputs.size == names.size && inputs.all { it in -100..100 })
        val guard = dir.resolve("calculations.lock")
        FileChannel.open(guard, CREATE, WRITE, NOFOLLOW_LINKS).use { channel ->
            checkNotNull(channel.tryLock()).use {
                val rows = read() + Row(LocalDateTime.now().withNano(0), inputs.toList(), plan.run(inputs))
                val bytes = rows.joinToString("\n", header + "\n", "\n") { it.encode() }.toByteArray()
                if (bytes.size > maxBytes) throw Full()
                val temp = Files.createTempFile(dir, ".calculations-", ".tmp")
                try {
                    Files.write(temp, bytes, WRITE, TRUNCATE_EXISTING, NOFOLLOW_LINKS, SYNC)
                    Files.move(temp, file, ATOMIC_MOVE, REPLACE_EXISTING)
                } finally {
                    Files.deleteIfExists(temp)
                }
                return rows
            }
        }
    }
}
