package com.uroboros.will.tasks

import java.util.Base64
import java.util.UUID

/** Test pipe only. Input key and UUID are synthetic, local and never printed. */
fun main() {
    val key = Base64.getDecoder().decode(readln())
    val id = UUID.fromString(readln())
    val phone = ReceiptLink(key, ReceiptLink.Channel.TXT)
    val time = 1_800_000_000L
    val current = phone.Pending(id, time)
    println(current.packet)
    println(phone.Pending(UUID.randomUUID(), time).packet)
    println(ReceiptLink(key, ReceiptLink.Channel.ORDER).Pending(id, time).packet)
    println(phone.Pending(id, time - 301).packet)
    println(phone.Pending(id, time + 1).packet)
    val result = readln()
    check(phone.Pending(id, time).receive(result, time) == null)
    check(current.receive(result, time) == ReceiptLink.State.DONE)
    check(current.receive(result, time) == null)
    println("OK")
}
