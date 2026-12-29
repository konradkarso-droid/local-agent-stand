package com.uroboros.will.tasks

import com.uroboros.calculator.Calculation
import com.uroboros.calculator.Discount
import com.uroboros.calculator.Threshold
import com.uroboros.will.forge.RepairBoards
import org.json.JSONObject

internal data class Example(val inputs: List<Int>, val expected: Int) {
    fun line() = inputs.joinToString(" ") + " = $expected"

    companion object {
        fun parse(text: String, size: Int): Example? {
            val halves = text.split('=')
            if (halves.size != 2) return null
            val inputs = halves[0].trim().split(Regex("""\s+""")).map { it.toIntOrNull() ?: return null }
            if (inputs.size != size || inputs.any { it !in -100..100 }) return null
            return Example(inputs, halves[1].trim().toIntOrNull() ?: return null)
        }
    }
}

/** А идёт от входов, Б восстанавливает ограничения от цели. См. program_build.fits. */
internal class Formula private constructor(val id: String, val root: Term, val discount: Discount? = null) {
    val plan = Calculation(id, discount)

    fun withDiscount(value: Discount?): Formula {
        require(discount == null)
        if (value == null) return this
        require(id.length == 5 && all(4).any { it.id == id + "d-" })
        return Formula(id, root, value)
    }

    class Term(val symbol: Char, val left: Term? = null, val right: Term? = null) {
        fun value(x: List<Int>): Int = when (symbol) {
            '+' -> left!!.value(x) + right!!.value(x)
            '-' -> left!!.value(x) - right!!.value(x)
            '*' -> left!!.value(x) * right!!.value(x)
            else -> x[symbol - 'a']
        }

        fun fits(x: List<Int>, goal: Long): Boolean {
            if (left == null) return x[symbol - 'a'].toLong() == goal
            val known = right!!.value(x).toLong()
            return when (symbol) {
                '+' -> left.fits(x, goal - known)
                '-' -> left.fits(x, goal + known)
                '*' -> if (known == 0L) goal == 0L else goal % known == 0L && left.fits(x, goal / known)
                else -> false
            }
        }

        fun format(names: List<String>): String =
            if (left == null) names[symbol - 'a'] else "(${left.format(names)} $symbol ${right!!.format(names)})"
    }

    fun value(x: List<Int>) = root.value(x) - (discount?.apply(x) ?: 0)
    fun format(names: List<String>) = root.format(names) + (discount?.let {
        " − ${it.amount}, если ${it.condition(names)}. Иначе без скидки."
    } ?: "")

    fun fits(row: Example): Boolean {
        // Обратная доска восстанавливает сумму до скидки независимо от проекции CALC1.
        val d = discount
        fun excluded(t: Threshold) =
            if (t.maximum) row.inputs[t.index] > t.limit else row.inputs[t.index] < t.limit
        val restore = if (d == null || excluded(d.first) || excluded(d.second)) 0 else d.amount
        return root.fits(row.inputs, row.expected.toLong() + restore)
    }
    fun agrees(row: Example): Boolean {
        val forward = value(row.inputs) == row.expected
        check(forward == fits(row)) { "board disagreement" }
        return forward
    }

    fun files(): Map<String, String> {
        val sources = source((id.length + 1) / 2).getJSONObject(id)
        val paths = listOf("kotlin/Main.kt", "kotlin/Parts.kt", "kotlin/Calculation.kt",
            "python/main.py", "python/parts.py", "python/calculation.py")
        check(paths.toSet() == sources.keySet())
        val files = paths.associateWith { sources.getString(it) }.toMutableMap()
        val d = discount ?: return files
        // Входы у консольных версий те же три. Четвёртый операнд вычисляется внутри.
        val expanded = source(4).getJSONObject(plan.rule)
        for (path in paths.filterNot { it.endsWith("/Main.kt") || it.endsWith("/main.py") })
            files[path] = expanded.getString(path)
        fun condition(t: Threshold) = "${"abc"[t.index]} ${t.operator} ${t.limit}"
        val left = condition(d.first)
        val right = condition(d.second)
        files["kotlin/Calculation.kt"] = files.getValue("kotlin/Calculation.kt") +
            "\nfun calculate(a: Int, b: Int, c: Int): Int =\n" +
            "    calculate(a, b, c, if ($left && $right) ${d.amount} else 0)\n"
        files["python/calculation.py"] = files.getValue("python/calculation.py")
            .replaceFirst("def calculate(", "def _base(") +
            "\ndef calculate(a: int, b: int, c: int) -> int:\n" +
            "    return _base(a, b, c, ${d.amount} if $left and $right else 0)\n"
        return files
    }

    companion object {
        private fun source(n: Int): JSONObject {
            require(n == 3 || n == 4)
            return checkNotNull(Formula::class.java.getResourceAsStream("/calculators/$n.json"))
                .bufferedReader(Charsets.UTF_8).use { JSONObject(it.readText()) }
        }

        private fun parse(id: String, n: Int): Formula {
            val remaining = "abcd".take(n).toList().toMutableSet()
            val stack = ArrayDeque<Term>()
            for (s in id) {
                if (remaining.remove(s)) stack.addLast(Term(s))
                else {
                    require(s in "+-*" && stack.size >= 2)
                    val b = stack.removeLast()
                    stack.addLast(Term(s, stack.removeLast(), b))
                }
            }
            require(remaining.isEmpty())
            return Formula(id, stack.single())
        }

        private val catalogue by lazy {
            (3..4).associateWith { n -> source(n).keySet().sorted().map { parse(it, n) } }
        }
        fun all(n: Int) = catalogue.getValue(n)

        // Минимизируем число оставшихся формул в худшем случае, затем число неразличимых пар.
        fun question(matches: List<Formula>, n: Int) = tiedQuestions(matches, n).first()

        // В окне сохраняется первый минимум в прежнем порядке.
        // Остальные равные пробы нужны для сравнения на стенде.
        fun tiedQuestions(matches: List<Formula>, n: Int): List<List<Int>> {
            require(matches.size > 1)
            val probes = (0 until (1 shl n)).map { bits -> List(n) { (bits shr it) and 1 } }.toMutableList()
            fun permutations(prefix: List<Int>, tail: List<Int>) {
                if (tail.isEmpty()) probes.add(prefix)
                for (value in tail) permutations(prefix + value, tail - value)
            }
            permutations(emptyList(), listOf(2, 3, 5, 7).take(n))
            val scored = probes.map { x ->
                val sizes = matches.groupingBy { it.value(x) }.eachCount().values
                Triple(x, sizes.max(), sizes.sumOf { it * it })
            }
            val best = scored.minWith(compareBy({ it.second }, { it.third }))
            check(best.second < matches.size)
            return scored.filter { it.second == best.second && it.third == best.third }.map { it.first }
        }
    }
}

/** Снимок после открытых примеров или одного принятого уточнения.
 * На обеих досках Чеклист снимает вариант по номеру опровергшей строки.
 * Ответы контроля сюда не поступают. Снимки живут только в этом диалоге. */
internal class CalculatorBoards private constructor(
    val rules: List<Formula>, val size: Int, val previous: CalculatorBoards?
) {
    val initialSize: Int = previous?.initialSize ?: size

    fun answer(row: Example): CalculatorBoards =
        review(rules, listOf(row), this)

    fun before(index: Int): CalculatorBoards {
        require(index in initialSize until size)
        var snapshot = this
        while (snapshot.size > index) snapshot = checkNotNull(snapshot.previous)
        return snapshot
    }

    companion object {
        fun start(n: Int, open: List<Example>, discount: Discount? = null): CalculatorBoards =
            review(Formula.all(n).map { it.withDiscount(discount) }, open, null)

        private fun review(rules: List<Formula>, rows: List<Example>, prior: CalculatorBoards?): CalculatorBoards {
            val offset = prior?.size ?: 0
            fun refutations(match: (Formula, Example) -> Boolean) = rules.associate { rule ->
                val failed = rows.indexOfFirst { !match(rule, it) }
                rule.id to if (failed < 0) null else offset + failed + 1
            }
            val direct = refutations { rule, row -> rule.value(row.inputs) == row.expected }
            val reverse = refutations(Formula::fits)
            // Общий Чеклист принимает свидетельство любой стороны. Для числовой
            // задачи дополнительно требуем совпадения обеих независимых проверок.
            check(direct == reverse) { "board disagreement" }
            val pending = RepairBoards.review(direct.keys.toList(), direct, reverse).pending.toSet()
            return CalculatorBoards(rules.filter { it.id in pending }, offset + rows.size, prior)
        }
    }
}
