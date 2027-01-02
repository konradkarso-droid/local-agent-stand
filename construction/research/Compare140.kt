package com.uroboros.will.forge

import com.uroboros.will.forge.Question140.Mode

private typealias Row140 = StringExamples.Case
private const val HEADER = "fun transform(x: String): String = x"

private fun runSeries(name: String, alphabets: List<String>, n: Int) {
    var tasks = 0
    var checks = 0
    var answers = 0
    var moved = 0
    val questions = IntArray(Mode.values().size)
    val calls = IntArray(questions.size)
    val predictions = IntArray(questions.size)
    for (alphabet in alphabets) for (pos in 0 until n) {
        tasks++
        val letters = alphabet.take(n)
        val a = letters.first()
        val z = alphabet.last()
        val order = (1 until n).toMutableList().apply { add(pos, 0) }
        val single = ".lowercase().replace('${a.uppercaseChar()}', '$z')"
        val code = HEADER + order.joinToString("") { i ->
            if (i == 0) single else """.lowercase().replace("$a${letters[i]}", "$z$z")"""
        }
        val open = listOf(Row140("$a", "$z"), Row140("-$a", "-$z"))
        val reserved = setOf(letters[1].toString())
        val stock = StringExamples.review(code, open, reserved)
        check(stock.choices == n && stock.draft == null && (stock.cuts > 0) == (n == 4))
        val picks = Mode.values().associateWith { mode ->
            val choice = Question140.choose(code, open, reserved, mode)
            if (choice.input != null) questions[mode.ordinal]++
            calls[mode.ordinal] += choice.calls
            predictions[mode.ordinal] += choice.predictions
            choice.input
        }
        check(picks[Mode.STOCK] == stock.question)
        val q = checkNotNull(picks[Mode.SELECT])
        check(q !in reserved && open.none { it.input == q })
        check(picks.values.filterNotNull().all { it == q })
        if (n == 4) check(q == stock.question)
        val symbols = (letters + letters.uppercase() + "-").map { it.toString() }
        val pairs = symbols.flatMap { u -> symbols.map { u + it } }
        val all = symbols + pairs + pairs.flatMap { u -> symbols.map { u + it } }
        val controls = all.filter { x -> x !in reserved && x != q && open.none { it.input == x } }
        if (n < 4) {
            check(Question140.choose(code, open, reserved, Mode.SELECT, 1).input == null)
            check(Question140.choose(code, open, all.toSet(), Mode.SELECT).input == null)
            val displaced = Question140.choose(code, open, reserved + q, Mode.SELECT).input
            if (displaced != null) {
                check(displaced != q && displaced !in reserved && open.none { it.input == displaced })
                moved++
            }
        }
        // Только теперь испытатель подставляет цель. Ожидание как в R71,
        // без парсера StringExamples и без вызовов подбора правки.
        val seen = mutableSetOf<String>()
        for (target in order) {
            fun expected(text: String): String {
                var out = text.lowercase()
                for (i in order) {
                    if (target == i) out = out.map { if (it == a || it == letters[i]) z else it }.joinToString("")
                    else if (i != 0) out = out.replace("$a${letters[i]}", "$z$z")
                }
                return out
            }
            val answer = expected(q)
            check(seen.add(answer))
            val final = StringExamples.review(code, open + Row140(q, answer), reserved)
            check(!final.disputed && final.choices == 1)
            val operation = checkNotNull(StringExamples.parse(checkNotNull(final.draft)))
            check((open.map { it.input } + q + controls).all { operation(it) == expected(it) })
            answers++
            checks += controls.size
        }
        check(StringExamples.review(code, open + Row140(q, "!"), reserved).draft == null)
        check(Question140.choose(HEADER + single, open, reserved, Mode.SELECT) == Question140.Pick(null))
        val ok = listOf(Row140("$a", "$a"), Row140("-$a", "-$a"))
        check(Question140.choose(code, ok, reserved, Mode.SELECT) == Question140.Pick(null))
    }
    println("$name choices=$n tasks=$tasks answers=$answers checks=$checks displaced=$moved")
    for (m in Mode.values()) println("  $m asked=${questions[m.ordinal]} calls=${calls[m.ordinal]} forecasts=${predictions[m.ordinal]}")
}

fun main() {
    val first = listOf("щлпкд", "bhdmz", "сөюғэ", "ŋøłþe", "шtжfк", "wгdчe",
        "жзябё", "trixp", "кюёуа", "žбчèн", "юapкu", "тåдnы")
    val last = listOf("гяхшз", "nclab", "камыр", "aкöдс", "яøeхч", "βγδεα")
    for ((name, alphabets) in listOf("first" to first, "last" to last))
        for (n in 2..4) runSeries(name, alphabets, n)
}
