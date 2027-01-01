package com.uroboros.will.forge

private typealias Row = StringExamples.Case
private const val HEAD = "fun transform(x: String): String = x"

private fun replay(label: String, alphabets: List<String>, apply: (String) -> (String) -> String) {
    var wrong = 0
    var rescued = 0
    var held = 0
    var direct = 0
    var calls = 0
    var displaced = 0
    for (alphabet in alphabets) for (position in 0..3) {
        val letters = alphabet.take(4)
        val a = letters.first()
        val z = alphabet.last()
        val order = mutableListOf(1, 2, 3).apply { add(position, 0) }
        val simple = ".lowercase().replace('${a.uppercaseChar()}', '$z')"
        val code = HEAD + order.joinToString("") { i ->
            if (i == 0) simple else """.lowercase().replace("$a${letters[i]}", "$z$z")"""
        }
        val open = listOf(Row("$a", "$z"), Row("-$a", "-$z"))
        val reserved = setOf(letters[1].toString())
        val old = checkNotNull(StringExamples.parse(checkNotNull(StringExamples.archivedRepair(code, open))))
        val review = StringExamples.review(code, open, reserved)
        check(review.draft == null && review.disputed && review.cuts == 3)
        check(review.restored == 3 && review.choices == 4)
        val q = checkNotNull(review.question)
        check(q !in reserved && open.none { it.input == q })
        calls++
        val next = StringExamples.review(code, open, reserved + q)
        check(next.disputed && next.draft == null && next.question != q)
        if (next.question != null) displaced++
        val symbols = (letters + letters.uppercase() + "-").map { it.toString() }
        val pairs = symbols.flatMap { u -> symbols.map { u + it } }
        val all = symbols + pairs + pairs.flatMap { u -> symbols.map { u + it } }
        val control = all.filter { x -> x !in reserved && x != q && open.none { it.input == x } }
        val answers = mutableSetOf<String>()
        for (target in order) {
            // Отдельное вычисление по условию. Запускается только после выбора вопроса.
            fun expected(text: String): String {
                var out = text.lowercase()
                for (i in order) {
                    if (target == i) out = out.map { if (it == a || it == letters[i]) z else it }.joinToString("")
                    else if (i != 0) out = out.replace("$a${letters[i]}", "$z$z")
                }
                return out
            }
            if (control.any { old(it) != expected(it) }) wrong++
            val answer = expected(q)
            check(answers.add(answer))
            val rows = open + Row(q, answer)
            val chosen = StringExamples.review(code, rows, reserved)
            check(!chosen.disputed && chosen.choices == 1 && chosen.question == null)
            val op = apply(checkNotNull(chosen.draft))
            if (target == 0) {
                check(chosen.draft == StringExamples.archivedRepair(code, rows))
                direct++
            } else {
                check(chosen.restored == 1)
                rescued++
            }
            check(control.all { op(it) == expected(it) })
            held += control.size
        }
        val unrelated = StringExamples.review(code, open + Row(q, "!"), reserved)
        check(unrelated.draft == null && !unrelated.disputed)
        val correct = StringExamples.review(code, listOf(Row("$a", "$a")))
        check(correct.cuts == 0 && correct.draft == null)
        val eight = HEAD + simple + ".trim()".repeat(6)
        val unique = StringExamples.review(eight, open)
        check(unique.draft != null && unique.cuts == 0 && !unique.disputed)
        check(StringExamples.review("$eight.trim()", open).draft == null)
        val none = StringExamples.review(HEAD + ".trim()".repeat(6) +
            """.lowercase().replace("$a${letters[1]}", "$z$z")""", open)
        check(none.cuts == 1 && none.draft == null && !none.disputed)
    }
    check(wrong == 3*calls && direct == calls && rescued == 3*calls)
    check(displaced == calls)
    println("$label cases=$calls earlyWrong=$wrong retained=$direct restored=$rescued held=$held moved=$displaced")
}

fun main() = replay71 { checkNotNull(StringExamples.parse(it)) }

internal fun replay71(apply: (String) -> (String) -> String) {
    replay("R70", listOf("щлпкд", "bhdmz", "сөюғэ", "ŋøłþe", "шtжfк", "wгdчe",
        "жзябё", "trixp", "кюёуа", "žбчèн", "юapкu", "тåдnы"), apply)
    replay("other", listOf("гяхшз", "nclab", "камыр", "aкöдс", "яøeхч", "βγδεα"), apply)
}
