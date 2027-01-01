package com.uroboros.will.forge

/** Только синтетические программы из языка StringExamples. Подбор вопроса
 * не получает эталон, прежний ответ контроля или ожидаемую правку. */
internal fun ask(
    programs: List<String>, rows: List<StringExamples.Case>, reserved: Set<String>,
    probes: Sequence<String>, budget: Int = ForgeCore.Profile.MOBILE.budget
): Pair<String?, Int> {
    val ops = programs.map { checkNotNull(StringExamples.parse(it)) }
    var question: String? = null
    val trial = ForgeCore.distinguish(
        listOf(ops.size), ForgeCore.Profile.MOBILE, budget,
        possible = { path -> path.isEmpty() || rows.all { ops[path.single()](it.input) == it.expected } },
        inputs = probes.distinct().filter { x -> x !in reserved && rows.none { it.input == x } },
        predict = { path, x -> ops[path.single()](x) },
        required = { x -> check(question == null); question = x; null },
        stopOnUnknown = true
    )
    check(trial.selection.decision in setOf(ForgeCore.Decision.AMBIGUOUS, ForgeCore.Decision.BUDGET))
    return question to trial.evaluations
}

fun main() {
    val alphabets = listOf("абе", "ёже", "qxw", "ëöe", "mяt", "пzр")
    for (mode in listOf("base", "stock", "operands", "reserved")) {
        var solved = 0
        var checks = 0
        var forecasts = 0
        var rejected = 0
        for (alphabet in alphabets) {
            val (a, b, z) = alphabet.toList()
            val one = ".lowercase().replace('${a.uppercaseChar()}', '$z')"
            val two = """.lowercase().replace("$a$b", "$z$z")"""
            val head = "fun transform(x: String): String = x"
            val original = head + one + two
            val lower = one.lowercase()
            val both = lower + ".replace('$b', '$z')"
            val variants = listOf(head + lower + two, head + one + both)
            val open = listOf(StringExamples.Case("$a", "$z"), StringExamples.Case("в$a", "в$z"))
            check(StringExamples.repair(original, open) == null)
            val stock = StringSearch.questions(open).toList()
            val extra = listOf("$b", "$a$b", "$b$a")
            val retired = if (mode == "reserved") stock.toSet() + "$b" else setOf("$b")
            val inputs = when (mode) {
                "base" -> emptyList()
                "stock" -> stock
                else -> stock + extra
            }
            val (q, cost) = ask(variants, open, retired, inputs.asSequence())
            forecasts += cost
            if (q == null) continue
            check(q !in retired && open.none { it.input == q })
            val bad = open + StringExamples.Case(q, "!")
            check(StringExamples.repair(original, bad) == null)
            rejected++

            // То же наблюдаемое поведение при двух различных местах правки.
            val same = head + one + one
            check(StringExamples.repair(same, open) == null)
            check(ask(listOf(head + one + lower, head + lower + one), open, retired,
                inputs.asSequence()).first == null)
            check(ask(variants, open, retired, inputs.asSequence(), 1).first == null)

            val letters = (alphabet + alphabet.uppercase() + "-").map { it.toString() }
            val pairs = letters.flatMap { u -> letters.map { u + it } }
            val all = letters + pairs + pairs.flatMap { u -> letters.map { u + it } }
            val control = all.filter { x -> x !in inputs && x !in retired && open.none { it.input == x } }
            for (target in variants.indices) {
                // Независимое посимвольное условие. Ответ даём только после выбора вопроса.
                fun expect(s: String) = s.map {
                    val c = it.lowercaseChar()
                    if (c == a || (target == 1 && c == b)) z else c
                }.joinToString("")
                val result = StringExamples.repair(original, open + StringExamples.Case(q, expect(q)))
                check(result == variants[target])
                val actual = checkNotNull(StringExamples.parse(checkNotNull(result)))
                check(control.isNotEmpty())
                for (x in control) {
                    check(actual(x) == expect(x))
                    checks++
                }
                solved++
            }
        }
        println("$mode solved=$solved/12 checks=$checks forecasts=$forecasts rejected=$rejected")
        if (mode in setOf("operands", "reserved")) check(solved == 12 && rejected == 6)
    }
}
