package com.uroboros.will.forge

import java.io.File

// После остановки R94 проверяем достаточное условие R91 на том же
// маршруте. Ничего из этого обхода не участвует в выборе показаний.
private fun shape(path: List<List<Int>>): Any? {
    val first = path.indexOfFirst { it.last() == 1 }
    if (first < 0) return null
    val rest = path.drop(first + 1).map { (a, b, clip) -> IntChain.compose(a, b, clip == 1) }
    val outputs = (0..100).map { x -> rest.fold(x) { v, c -> c.apply(v) } }
    return shape91(path.take(first + 1).map { it[0] to it[1] }, outputs)
}

fun main(args: Array<String>) {
    var checked = 0
    var proven = 0
    val requests = File(args.single()).readLines().iterator()
    for (line in generateSequence(::readLine)) {
        val fields = requests.next().split(" ")
        check(fields.first() == line.substringBefore(" "))
        if (",unknown," !in line) {
            println(line)
            continue
        }
        val book = fields[1].split(";").map { part -> part.split(",").map { it.toInt() } }
        val paths = fields[5].split(",").map { route -> route.map { book[it.digitToInt()] } }
        val pairs = line.substringAfterLast(" ").split(";").map { entry ->
            val (i, j, label, _) = entry.split(",")
            if (label != "unknown") return@map entry
            checked++
            val a = shape(paths[i.toInt()])
            if (a == null || a != shape(paths[j.toInt()])) return@map entry
            proven++
            entry.replace(",unknown,", ",equal,")
        }
        println(line.substringBeforeLast(" ") + " " + pairs.joinToString(";"))
    }
    check(!requests.hasNext())
    System.err.println("unknown=$checked proven=$proven")
}
