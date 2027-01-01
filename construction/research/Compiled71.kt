package com.uroboros.will.forge

import java.nio.file.Files
import java.nio.file.Path
import java.nio.file.StandardOpenOption.CREATE_NEW

/** Только фиксированные учебные входы R71 и R72. Компилятор запускается отдельно. */
fun main(args: Array<String>) {
    val emit = args.size == 2 && args[0] == "--emit"
    require(emit || args.contentEquals(arrayOf("--check")))
    val source = StringBuilder("package fixtures71\n")
    var count = 0
    var checks = 0
    fun verify(draft: String): (String) -> String {
        val parsed = checkNotNull(StringExamples.parse(draft))
        val name = "Candidate" + count++
        if (emit) {
            source.appendLine("object $name { $draft }")
            return parsed
        }
        val klass = Class.forName("fixtures71.$name")
        val instance = klass.getField("INSTANCE").get(null)
        val transform = klass.getMethod("transform", String::class.java)
        return { input ->
            val actual = transform.invoke(instance, input) as String
            check(actual == parsed(input))
            checks++
            actual
        }
    }
    replay71(::verify)
    check(count == 288)
    replay72(::verify)
    check(count == 386)
    if (emit) Files.writeString(Path.of(args[1]), source, CREATE_NEW)
    else check(checks == 235008 + 98)
    println("generated=$count checks=$checks")
}
