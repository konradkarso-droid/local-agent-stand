package com.uroboros.will.tasks

import java.nio.file.Files
import java.nio.file.StandardOpenOption.APPEND
import java.security.SecureRandom
import java.util.UUID
import com.uroboros.will.tasks.ReceiptLink.Channel
import com.uroboros.will.tasks.ReceiptLink.State

/** Same validated reading as the desktop window, without the description or file path. */
private fun OrderJournal.reader(id: UUID, secret: ByteArray) =
    ReceiptLink(secret, Channel.ORDER).Reader(id) {
        when (status(id.toString())) {
            OrderJournal.Status.PUBLISHED -> State.PUBLISHED
            OrderJournal.Status.DONE -> State.DONE
            OrderJournal.Status.CANCEL -> State.CANCEL
            OrderJournal.Status.STOP -> State.STOP
            OrderJournal.Status.VERIFIED -> State.VERIFIED
            OrderJournal.Status.HELD -> State.HELD
            OrderJournal.Status.UNKNOWN -> State.UNKNOWN
        }
    }

fun main() {
    val directory = Files.createTempDirectory("receipt-").toRealPath()
    try {
        val journal = OrderJournal(directory)
        val ticket = journal.begin(OrderJournal.Kind.REPAIR)
        val id = UUID.fromString(ticket.id)
        val key = ByteArray(32).also(SecureRandom()::nextBytes)
        val phone = ReceiptLink(key, Channel.ORDER)
        val reader = journal.reader(id, key)
        val now = 1_800_000_000L
        val path = directory.resolve("$id.jsonl")
        val alphabet = Regex("[A-Za-z0-9_-]+")
        fun expect(state: State) {
            val before = Files.readAllBytes(path)
            val pending = phone.Pending(id, now)
            val query = pending.packet
            check(query.length == 73 && alphabet.matches(query))
            val response = checkNotNull(reader.reply(query, now))
            check(response.length == 42 && alphabet.matches(response))
            check(reader.reply(query, now) == null)
            check(phone.Pending(id, now).receive(response, now) == null)
            check(pending.receive(response.dropLast(1), now) == null)
            check(pending.receive(response, now) == state && pending.receive(response, now) == null)
            check(before.contentEquals(Files.readAllBytes(path)))
        }

        expect(State.UNKNOWN)
        ticket.append("RUN")
        ticket.append("REPRODUCED")
        ticket.append("RUN")
        ticket.append("VERIFIED")
        expect(State.VERIFIED)
        ticket.append("HELD")
        expect(State.HELD)
        ticket.append("SAVING", directory)
        expect(State.UNKNOWN)
        ticket.append("PUBLISHED")
        expect(State.PUBLISHED)
        Files.writeString(path, "{", APPEND)
        expect(State.UNKNOWN)

        var reads = 0
        val guarded = ReceiptLink(key, Channel.ORDER).Reader(id) { reads++; State.DONE }
        val pending = phone.Pending(id, now)
        val packet = pending.packet
        fun corrupt(text: String) = text.replaceRange(10, 11, if (text[10] == 'A') "B" else "A")
        for (invalid in listOf(corrupt(packet), packet + "=", packet.dropLast(1),
            phone.Pending(UUID.randomUUID(), now).packet, ReceiptLink(key, Channel.TXT).Pending(id, now).packet,
            ReceiptLink(ByteArray(32), Channel.ORDER).Pending(id, now).packet)) {
            check(guarded.reply(invalid, now) == null)
        }
        check(guarded.reply(packet, now - 1) == null && guarded.reply(packet, now + 301) == null)
        check(reads == 0)
        val result = checkNotNull(guarded.reply(packet, now))
        check(pending.receive(corrupt(result), now) == null)
        check(pending.receive(result, now + 301) == null)
        check(guarded.reply(packet, now) == null && reads == 1)
        repeat(15) { check(guarded.reply(phone.Pending(id, now).packet, now) != null) }
        check(guarded.reply(phone.Pending(id, now).packet, now) == null && reads == 16)
        println("Order receipt OK: request 73, reply 42, no transport")
    } finally {
        directory.toFile().deleteRecursively()
    }
}
