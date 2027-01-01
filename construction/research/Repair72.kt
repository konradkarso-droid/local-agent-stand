package com.uroboros.will.forge

fun main() = replay72 { checkNotNull(StringExamples.parse(it)) }

internal fun replay72(apply: (String) -> (String) -> String) {
    val begin = "fun transform(x: String): String = x"
    val one = ".lowercase().replace('А', 'е')"
    val two = """.lowercase().replace("аб", "ее")"""
    val open = listOf(StringExamples.Case("А", "е"), StringExamples.Case("-а", "-е"))
    for (extra in listOf(0, 4)) {
        var old = 0
        var gaps = 0
        var resolved = 0
        for (size in 2016..2048) {
            val suffix = one + two + ".trim()".repeat(extra)
            val code = begin.padEnd(size - suffix.length) + suffix
            check(code.length == size && StringExamples.parse(code) != null)
            if (StringExamples.archivedRepair(code, open) != null) old++
            val review = StringExamples.review(code, open)
            if (review.draft != null) gaps++
            val q = review.question ?: continue
            check(review.disputed && review.choices == 2)
            for (both in listOf(false, true)) {
                fun goal(s: String) = s.lowercase().map {
                    if (it == 'а' || both && it == 'б') 'е' else it
                }.joinToString("")
                val fixed = StringExamples.repair(code, open + StringExamples.Case(q, goal(q)))
                val op = apply(checkNotNull(fixed))
                check(op("ББ!") == goal("ББ!"))
                resolved++
            }
        }
        check(old == if (extra == 0) 16 else 33)
        check(gaps == 0 && resolved == 2 * old)
        println("ops=${4+extra} old=$old gaps=$gaps restored=$resolved")
    }
}
