package com.uroboros.will.forge

private typealias Row69 = StringExamples.Case
private data class Search69(val programs: List<String>, val probes: List<String>, val calls: Int)
private val operand = Regex("""\.replace\(\s*(['"])(\p{L}{1,2})\1\s*,\s*\1(\p{L}{1,2})\1\s*\)""")

// Только исходник и открытые данные. Пробные ответы нужны для выявления
// вариантов через имеющийся ремонт. Ни один из них не является свидетельством.
// R70. Разрешена только первая прямая замена одной прописной
// буквы непосредственно после lowercase в заданной форме программы.
private fun compact(code: String): String? {
    val prefix = "fun transform(x: String): String = x.lowercase()"
    if (!code.startsWith(prefix) || StringExamples.parse(code) == null) return null
    val change = operand.matchAt(code, prefix.length) ?: return null
    val from = change.groupValues[2].singleOrNull() ?: return null
    if (!from.isUpperCase() || from.lowercase().length != 1 || from.lowercaseChar() == from) return null
    return code.removeRange(change.range)
}

private fun collect(code: String, rows: List<Row69>, reserved: Set<String>, budget: Int = 128): Search69? {
    if (StringExamples.parse(code) == null || rows.size !in 2..11) return null
    val pairs = operand.findAll(code).map { it.groupValues[2] to it.groupValues[3] }.toList()
    val letters = pairs.flatMap { it.first.lowercase().toList() }.distinct()
    val to = pairs.flatMap { it.second.toList() }.distinct().singleOrNull() ?: return null
    if (letters.size !in 2..4 || to in letters) return null
    val probes = linkedSetOf<String>()
    for (size in 1..3) for (mask in 1 until (1 shl letters.size)) {
        if (mask.countOneBits() != size) continue
        val s = letters.filterIndexed { i, _ -> mask and (1 shl i) != 0 }.joinToString("")
        probes += s
        probes += s.reversed()
    }
    val fresh = probes.filter { x -> x !in reserved && rows.none { it.input == x } }
    val variants = linkedSetOf<String>()
    var calls = 0
    for (x in fresh) for (mask in 0 until (1 shl x.length)) {
        if (calls >= budget) return null
        val y = x.mapIndexed { i, c -> if (mask and (1 shl i) != 0) to else c }.joinToString("")
        calls++
        StringExamples.repair(code, rows + Row69(x, y))?.let { variants += it }
    }
    return Search69(variants.toList(), fresh, calls)
}

private fun series(alphabets: List<String>, size: Int, shorten: Boolean = false) {
    var premature = 0
    var blocked = 0
    var calls = 0
    var checks = 0
    var first = 0
    var complete = 0
    var partial = 0
    var forecasts = 0
    var baseline = 0
    for (alphabet in alphabets) {
        val letters = alphabet.take(size)
        val a = letters.first()
        val z = alphabet.last()
        val one = ".lowercase().replace('${a.uppercaseChar()}', '$z')"
        val head = "fun transform(x: String): String = x"
        val code = head + one + letters.drop(1).map { b ->
            """.lowercase().replace("$a$b", "$z$z")"""
        }.joinToString("")
        val open = listOf(Row69("$a", "$z"), Row69("в$a", "в$z"))
        val retired = setOf(letters[1].toString())
        val preliminary = StringExamples.repair(code, open)
        check((preliminary != null) == (size == 4))
        val sources = if (shorten) listOf(code, checkNotNull(compact(code))) else listOf(code)
        check(compact(head + one.lowercase() + one) == null)
        check(collect(code, open, retired, 1) == null)
        check(collect("unsupported", open, retired) == null)
        check(collect(head + one + one, open, retired) == null)
        val result = checkNotNull(collect(sources.last(), open, retired, 127))
        val (found, probes, cost) = result
        val programs = (listOfNotNull(preliminary) + found).distinct()
        calls += cost + 1
        check(cost + 1 <= 128)
        check(programs.size == if (size == 4 && !shorten) 1 else size)
        val empty = checkNotNull(collect(sources.last(), open, retired + probes))
        check(empty.programs.isEmpty() && empty.probes.isEmpty())
        val ops = programs.map { checkNotNull(StringExamples.parse(it)) }
        val (old, amount) = if (programs.size < 2) null to 0
            else ask(programs, open, retired, probes.asSequence())
        baseline += amount
        val q = ForgeQuestions.separate(ops, probes, retired, 128) { op, x -> forecasts++; op(x) }
        if (programs.size > 1) {
            check(ForgeQuestions.separate(ops, probes, retired, ops.size - 1) { op, x -> op(x) } == null)
            check(q != null && old != null && q !in retired && old !in retired)
            check(sources.all { StringExamples.repair(it, open + Row69(q, "!")) == null })
        }
        val symbols = (letters + letters.uppercase() + "-").map { it.toString() }
        val pairs = symbols.flatMap { u -> symbols.map { u + it } }
        val all = symbols + pairs + pairs.flatMap { u -> symbols.map { u + it } }
        val held = all.filter { x -> x !in probes && x !in retired && open.none { it.input == x } }
        check(held.isNotEmpty())
        if (shorten) {
            val before = checkNotNull(StringExamples.parse(code))
            val after = checkNotNull(StringExamples.parse(sources.last()))
            check(all.all { before(it) == after(it) })
        }
        // Эталон появляется после выбора обоих вопросов. Каждый раз
        // повторяем штатный ремонт с нуля на одном настоящем ответе.
        for (i in letters.indices) {
            fun truth(text: String): String {
                var s = text.lowercase()
                if (i == 0) s = s.replace(a, z)
                for (j in 1 until size) s = if (i == j) s.map { c ->
                    if (c == a || c == letters[j]) z else c
                }.joinToString("") else s.replace("$a${letters[j]}", "$z$z")
                return s
            }
            fun verify(x: String): Boolean {
                val answer = truth(x)
                val pick = ops.indices.singleOrNull { ops[it](x) == answer } ?: return false
                val fixed = sources.mapNotNull { StringExamples.repair(it, open + Row69(x, answer)) }
                    .distinct().singleOrNull() ?: return false
                check(fixed == programs[pick])
                val run = checkNotNull(StringExamples.parse(fixed))
                check(held.all { run(it) == truth(it) })
                return true
            }
            if (preliminary != null) {
                val run = checkNotNull(StringExamples.parse(preliminary))
                if (held.any { run(it) != truth(it) }) premature++
            }
            if (old == null || q == null) {
                blocked++
                continue
            }
            if (verify(old)) first++
            check(verify(q))
            complete++
            checks += held.size
        }
        // Убрав все различающие строки, обязаны остановиться.
        val ties = probes.filter { x -> ops.map { it(x) }.distinct().size < ops.size }
        if (ties.isNotEmpty()) {
            check(ForgeQuestions.separate(ops, ties) { op, x -> op(x) } == null)
            partial++
        }
    }
    check(complete + blocked == alphabets.size * size)
    check(blocked == if (size == 4 && !shorten) alphabets.size * size else 0)
    check(premature == if (size == 4) alphabets.size * 3 else 0)
    println("width=$size compact=$shorten earlyWrong=$premature blocked=$blocked " +
        "puzzles=${alphabets.size} first=$first complete=$complete held=$checks " +
        "calls=$calls forecasts=$baseline/$forecasts ties=$partial")
}

fun main() {
    series(listOf("абе", "ёже", "qxw", "ëöe", "mяt", "пzр"), 2)
    val fresh = listOf("щлпкд", "bhdmz", "сөюғэ", "ŋøłþe", "шtжfк", "wгdчe")
    for (size in 2..4) series(fresh, size)
    series(fresh, 4, shorten = true)
    series(listOf("жзябё", "trixp", "кюёуа", "žбчèн", "юapкu", "тåдnы"), 4, shorten = true)
}
