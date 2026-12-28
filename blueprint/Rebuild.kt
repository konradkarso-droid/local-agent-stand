package com.uroboros.will.forge

import com.uroboros.memory.nav.LemmaDictionary
import java.io.ByteArrayOutputStream
import java.io.DataInputStream
import java.io.File

/** Адрес находит условие, но не выбирает произвольное из двух правил. */
private fun constants(dictionary: LemmaDictionary): List<ByteArray> =
    File("limits").readLines().map { row ->
        val (name, address, yes, no) = row.split(' ')
        val entry = dictionary.analyze(address).single()
        require(entry.lemma == "обещание" && entry.tags == setOf("NOUN", "slot=$name"))
        val lower = yes.toInt()
        val upper = no.toInt()
        val decision = ForgeCore.select(listOf(10, 10, 10), ForgeCore.Profile.DESKTOP) { prefix ->
            val start = prefix.fold(0) { n, digit -> n * 10 + digit }
            val scale = when (prefix.size) { 0 -> 1000; 1 -> 100; 2 -> 10; else -> 1 }
            start * scale <= upper - 1 && (start + 1) * scale - 1 >= lower
        }
        check(decision.decision == ForgeCore.Decision.UNIQUE) { "$name " + decision.decision }
        val value = decision.picks.fold(0) { n, digit -> n * 10 + digit }
        println("$name UNIQUE $value")
        "    const val $name = $value\n".toByteArray()
    }

private fun DataInputStream.block(limit: Int): ByteArray {
    val size = readInt()
    require(size in 0..limit)
    return ByteArray(size).also { readFully(it) }
}

private data class Parameter(val head: ByteArray, val position: Int, val numeric: Boolean)
private class Pattern(source: DataInputStream) {
    private val slots = List(source.readInt().also { require(it in 0..48) }) {
        Parameter(source.block(65536), source.readUnsignedByte().also { require(it < 16) }, source.readBoolean())
    }
    private val tail = source.block(65536)

    fun write(out: ByteArrayOutputStream, values: DataInputStream, size: Int) {
        val fields = mutableListOf<ByteArray>()
        for ((head, i, numeric) in slots) {
            if (i == fields.size) fields += values.block(512)
            val word = fields[i]
            require(word.isNotEmpty() && word.all { c ->
                val v = c.toInt()
                v in 48..57 || (!numeric && (v == 95 || v in 65..90 || v in 97..122))
            } && (word[0].toInt() in 48..57) == numeric)
            require(out.size() + head.size + word.size <= size)
            out.write(head)
            out.write(word)
        }
        require(out.size() + tail.size <= size)
        out.write(tail)
    }
}

private fun data(name: String) = DataInputStream(File(name).inputStream().buffered())

/** Только нумерованные тела. Пути восстанавливаются после независимой сверки SHA-256. */
fun main(args: Array<String>) {
    val names = listOf("ForgeCore.kt", "TextFold.kt", "LemmaDictionary.kt")
    val target = args.getOrNull(3)?.toInt()
    val count = if (target == null) 0 else args[4].toInt().also { require(it == 2 || it == 4) }
    var generated = 0
    val limits = constants(File(args[2]).bufferedReader().useLines { LemmaDictionary.read(it) })
    val patterns = data("book").use { book ->
        book.skipNBytes(args[0].toLong())
        List(args[1].toInt()) { Pattern(book) }.also { check(book.read() == -1) }
    }
    val bodies = File("bodies")
    check(bodies.mkdir())
    data("plan").use { plan ->
        data("parts").use { parts ->
            data("values").use { values ->
                File("sizes").readLines().forEachIndexed { index, length ->
                    val size = length.toInt()
                    val out = ByteArrayOutputStream(size)
                    while (true) {
                        when (val op = plan.readUnsignedByte()) {
                            0 -> break
                            1 -> out.write(parts.readNBytes(plan.readInt().also { require(it in 1..size - out.size()) }))
                            2 -> patterns[plan.readInt()].write(out, values, size)
                            3 -> out.write(File(names[plan.readUnsignedByte()]).readBytes())
                            4 -> {
                                val previous = plan.readInt()
                                require(previous in 0 until index)
                                val file = File(bodies, previous.toString())
                                require(file.length() == size.toLong() && out.size() == 0)
                                out.write(file.readBytes())
                            }
                            5 -> out.write(limits[plan.readUnsignedByte()])
                            6 -> {
                                require(index == target && generated < count && plan.readUnsignedByte() == generated)
                                out.write(File("generated", generated.toString()).readBytes())
                                generated++
                            }
                            else -> error("Неизвестная операция $op")
                        }
                        check(out.size() <= size)
                    }
                    check(out.size() == size)
                    File(bodies, index.toString()).outputStream().use { out.writeTo(it) }
                }
                check(generated == count)
                check(plan.read() == -1 && parts.read() == -1 && values.read() == -1)
            }
        }
    }
}
