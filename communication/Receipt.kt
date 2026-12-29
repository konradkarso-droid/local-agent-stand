package com.uroboros.will.tasks

import java.nio.ByteBuffer
import java.security.GeneralSecurityException
import java.security.SecureRandom
import java.util.Base64
import java.util.UUID
import javax.crypto.Cipher
import javax.crypto.spec.GCMParameterSpec
import javax.crypto.spec.SecretKeySpec

/** Offline experiment only. No transport, pairing, retry or execution capability. */
internal class ReceiptLink(secret: ByteArray, private val channel: Channel) {
    enum class Channel(val prefix: String) { ORDER("A1"), TXT("T1") }
    enum class State(val code: Int) {
        UNKNOWN(0), DONE(1), STOP(2), CANCEL(3), VERIFIED(4), HELD(5), PUBLISHED(6), ABSENT(7)
    }

    private val key = SecretKeySpec(secret.also { require(it.size == 32) }, "AES")
    private val question = channel.prefix + "Q"
    private val answer = channel.prefix + "R"
    private val random = SecureRandom()
    private val encoder = Base64.getUrlEncoder().withoutPadding()

    private fun seal(header: String, data: ByteArray, binding: String = ""): String {
        val iv = ByteArray(12).also(random::nextBytes)
        val cipher = Cipher.getInstance("AES/GCM/NoPadding")
        cipher.init(Cipher.ENCRYPT_MODE, key, GCMParameterSpec(128, iv))
        cipher.updateAAD((header + binding).toByteArray(Charsets.US_ASCII))
        return header + encoder.encodeToString(iv + cipher.doFinal(data))
    }

    private fun open(packet: String, header: String, size: Int, binding: String = ""): ByteArray? {
        if (packet.length != size || !packet.startsWith(header)) return null
        return try {
            val payload = packet.substring(header.length)
            val bytes = Base64.getUrlDecoder().decode(payload)
            if (encoder.encodeToString(bytes) != payload) return null
            val cipher = Cipher.getInstance("AES/GCM/NoPadding")
            cipher.init(Cipher.DECRYPT_MODE, key, GCMParameterSpec(128, bytes, 0, 12))
            cipher.updateAAD((header + binding).toByteArray(Charsets.US_ASCII))
            cipher.doFinal(bytes, 12, bytes.size - 12)
        } catch (_: GeneralSecurityException) {
            null
        } catch (_: IllegalArgumentException) {
            null
        }
    }

    private fun fresh(stamp: Long, now: Long) = stamp >= 0 && now >= stamp && now - stamp <= 300

    inner class Pending(id: UUID, private val stamp: Long) {
        val packet = seal(question, ByteBuffer.allocate(24)
            .putLong(id.mostSignificantBits).putLong(id.leastSignificantBits).putLong(stamp).array())
        private var complete = false

        @Synchronized fun receive(reply: String, now: Long): State? {
            if (complete || !fresh(stamp, now)) return null
            val code = open(reply, answer, 42, packet)?.singleOrNull()?.toInt() ?: return null
            val state = State.values().firstOrNull { it.code == code } ?: return null
            if (channel == Channel.TXT && state !in setOf(State.UNKNOWN, State.DONE, State.STOP, State.ABSENT)) return null
            if (channel == Channel.ORDER && state == State.ABSENT) return null
            complete = true
            return state
        }
    }

    /** One locally selected order. A packet cannot select a different row or file. */
    inner class Reader(private val selected: UUID, private val status: () -> State) {
        private val seen = mutableSetOf<String>()

        @Synchronized fun reply(packet: String, now: Long): String? {
            if (seen.size >= 16 || packet in seen) return null
            val body = ByteBuffer.wrap(open(packet, question, 73) ?: return null)
            if (UUID(body.long, body.long) != selected || !fresh(body.long, now)) return null
            seen.add(packet)
            return seal(answer, byteArrayOf(status().code.toByte()), packet)
        }
    }
}
