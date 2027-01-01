package com.uroboros.will.tasks

import com.uroboros.calculator.Calculation
import com.uroboros.calculator.Joined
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
internal class Formula private constructor(val id: String, val root: Term, val size: Int, val discount: Discount? = null) {
    val repeated = id.length == size * 2 + 1
    val protocol = if (repeated) "CALC2" else "CALC1"
    val plan = Calculation(id, discount)

    fun withDiscount(value: Discount?): Formula {
        require(discount == null)
        if (value == null) return this
        require(id.length == 5 && all(4).any { it.id == id + "d-" })
        return Formula(id, root, size, value)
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

    // R56. Если обе пробы F29 оставляют совпадения, ищем полное
    // разделение, меняя одну координату лучшей пробы за раз.
    fun contrast(rivals: List<Formula>): List<Int> {
        require(rivals.isNotEmpty())
        fun ties(x: List<Int>): Int {
            val answer = value(x)
            return rivals.count { it.value(x) == answer }
        }
        val (first, second) = Joined.questions(size)
        val a = ties(first)
        if (a == 0) return first
        val b = ties(second)
        if (b == 0) return second
        val best = if (a <= b) first else second
        return neighbours(best, -1).firstOrNull { x ->
            val answer = value(x)
            rivals.none { it.value(x) == answer }
        } ?: best
    }

    // Из дерева выбора строим отдельную функцию с исходным числом параметров.
    // Подписи владельца и его примеры не могут стать частью исходного кода.
    private fun generate(files: MutableMap<String, String>) {
        val ops = linkedMapOf<Char, String>()
        fun code(node: Term): String {
            val a = node.left ?: return node.symbol.toString()
            val left = code(a)
            val right = code(checkNotNull(node.right))
            val op = ops.getOrPut(node.symbol) {
                when (node.symbol) {
                    '+' -> "add"
                    '-' -> "subtract"
                    '*' -> "multiply"
                    else -> error("Операция не определена")
                }
            }
            return "$op($left, $right)"
        }
        val expression = code(root)
        val args = "abcd".take(size).toList()
        files["kotlin/Parts.kt"] = ops.entries.joinToString("\n", postfix = "\n") { (op, name) ->
            "fun $name(x: Int, y: Int): Int = x $op y"
        }
        files["python/parts.py"] = ops.entries.joinToString("\n", postfix = "\n") { (op, name) ->
            "def $name(x: int, y: int) -> int: return x $op y"
        }
        files["kotlin/Calculation.kt"] =
            "fun calculate(${args.joinToString { "$it: Int" }}): Int = $expression\n"
        files["python/calculation.py"] = "from parts import ${ops.values.joinToString()}\n\n" +
            "def calculate(${args.joinToString { "$it: int" }}) -> int:\n    return $expression\n"
    }

    fun files(): Map<String, String> {
        // Оболочки ввода и вывода общие для всех функций той же арности.
        val sources = source(size).getJSONObject(if (repeated) all(size).first().id else id)
        val paths = listOf("kotlin/Main.kt", "kotlin/Parts.kt", "kotlin/Calculation.kt",
            "python/main.py", "python/parts.py", "python/calculation.py")
        check(paths.toSet() == sources.keySet())
        val files = paths.associateWith { sources.getString(it) }.toMutableMap()
        if (repeated) generate(files)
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

        private fun parse(id: String, n: Int, repeated: Boolean = false): Formula {
            var extra = repeated
            val remaining = "abcd".take(n).toList().toMutableSet()
            val stack = ArrayDeque<Term>()
            for (s in id) {
                if (remaining.remove(s)) stack.addLast(Term(s))
                else if (extra && s in "abcd".take(n)) {
                    extra = false
                    stack.addLast(Term(s))
                }
                else {
                    require(s in "+-*" && stack.size >= 2)
                    val b = stack.removeLast()
                    stack.addLast(Term(s, stack.removeLast(), b))
                }
            }
            require(remaining.isEmpty() && !extra)
            return Formula(id, stack.single(), n)
        }

        private val catalogue by lazy {
            (3..4).associateWith { n -> source(n).keySet().sorted().map { parse(it, n) } }
        }
        private val extended = (3..4).associateWith { n -> lazy {
            val rules = catalogue.getValue(n) + Joined.ids(n).map { parse(it, n, true) }
            val (first, second) = Joined.questions(n)
            check(rules.mapTo(hashSetOf()) { it.value(first) to it.value(second) }.size == rules.size)
            rules
        } }

        fun all(n: Int, expanded: Boolean = false) =
            if (expanded) extended.getValue(n).value else catalogue.getValue(n)

        fun neighbours(row: List<Int>, first: Int = 1) = sequence {
            for (field in row.indices) for (delta in listOf(first, -first)) {
                val x = row.toMutableList()
                x[field] += delta
                if (x[field] in -100..100) yield(x.toList())
            }
        }

        // R57. Меняем уже необходимый вопрос, только если любая простая
        // формула будет единственной среди всех правил с её ответом.
        fun clarify(simple: List<Formula>, n: Int, rivals: List<Formula>): List<Int> {
            val original = question(simple, n)
            if (rivals.isEmpty()) return original
            fun separates(x: List<Int>): Boolean {
                val answers = hashSetOf<Int>()
                return simple.all { answers.add(it.value(x)) } && rivals.none { it.value(x) in answers }
            }
            if (separates(original)) return original
            val pair = Joined.questions(n)
            pair.firstOrNull { it != original && separates(it) }?.let { return it }

            // R61. Если и у пары остались совпадения, проверяем соседей.
            // Нельзя снова смешать ответы, которые при подтверждении
            // строки сразу определяли правило с повтором.
            val keep by lazy {
                val counts = (simple + rivals).groupingBy { it.value(original) }.eachCount()
                rivals.filter { counts[it.value(original)] == 1 }
            }
            for (row in pair) for (x in neighbours(row, -1)) {
                if (!separates(x)) continue
                if (keep.isEmpty()) return x
                val counts = rivals.groupingBy { it.value(x) }.eachCount()
                if (keep.all { counts[it.value(x)] == 1 }) return x
            }
            return original
        }

        private fun separatesAll(matches: List<Formula>, x: List<Int>): Boolean {
            val seen = hashSetOf<Int>()
            return matches.all { seen.add(it.value(x)) }
        }

        // R62–63. На следующем уточнении можно избежать ещё одного
        // числового вопроса даже при подтверждении спорной строки.
        // Вне полного разделения не меняем выбор R61.
        fun resolveAll(current: List<Int>, matches: List<Formula>): List<Int> {
            val choices = sequenceOf(current) + extendedQuestions(current.size)
            return choices.distinct().firstOrNull { separatesAll(matches, it) } ?: current
        }

        private fun extendedQuestions(n: Int) = sequence {
            val pair = Joined.questions(n)
            yieldAll(pair)
            for (row in pair) yieldAll(neighbours(row, -1))
            for (k in 1..5) for (a in pair.indices) {
                val x = pair[a].zip(pair[1 - a]) { u, v -> u + k * v }
                if (x.all { it in 1..100 }) yield(x)
            }
        }

        private fun smallQuestions(n: Int) = buildList<List<Int>> {
            fun permutations(prefix: List<Int>, tail: List<Int>) {
                if (tail.isEmpty()) add(prefix)
                for (value in tail) permutations(prefix + value, tail - value)
            }
            permutations(emptyList(), listOf(2, 3, 5, 7).take(n))
        }

        // R64–67. Один новый вопрос должен разделить все живые правила,
        // включая исходное. Из прежнего контроля известны только занятые входы.
        fun freshQuestion(matches: List<Formula>, n: Int, occupied: Set<List<Int>>): List<Int>? {
            require(matches.size > 1)
            val small = smallQuestions(n)
            val first = (small.asSequence() + extendedQuestions(n)).distinct().firstOrNull {
                it !in occupied && separatesAll(matches, it)
            } ?: return null
            val limit = first.max()
            if (limit <= 7) return first
            // Меньшие входы иногда требуют большего ответа. Сравниваем
            // по каждому правилу, пока ни один из ответов владельца не известен.
            val bounds = matches.map { kotlin.math.abs(it.value(first)) }
            val extra = small.asSequence().flatMap { neighbours(it, -1) } +
                small.asSequence().map { row -> row.map { 2 * it + 1 } }
            return extra.distinct().firstOrNull { x ->
                if (x in occupied || x.max() > limit) return@firstOrNull false
                val seen = hashSetOf<Int>()
                matches.indices.all { i ->
                    val y = matches[i].value(x)
                    seen.add(y) && kotlin.math.abs(y) <= bounds[i]
                }
            } ?: first
        }

        // R58–59. Сохраняем срок каждой цели, которая раньше закрывалась
        // первым вопросом после «Проверь повтор». Второй вопрос пары F29
        // разделяет остаток. Соседа берём лишь при полном разделении.
        fun afterConfirmation(previous: List<Formula>, matches: List<Formula>, n: Int): List<Int> {
            val current = question(matches, n, expanded = true)
            val counts = matches.groupingBy { it.value(current) }.eachCount()
            if (counts.size == matches.size) return current
            for (row in Joined.questions(n)) for (x in neighbours(row, -1)) {
                if (separatesAll(matches, x)) return x
            }
            val old = question(previous, n, expanded = true)
            if (old == current) return current
            val prior = previous.groupingBy { it.value(old) }.eachCount()
            return if (matches.any { prior[it.value(old)] == 1 && counts[it.value(current)] != 1 })
                old else current
        }

        // Минимизируем число оставшихся формул в худшем случае, затем число неразличимых пар.
        fun question(matches: List<Formula>, n: Int, expanded: Boolean = false) =
            tiedQuestions(matches, n, expanded).first()

        // В окне сохраняется первый минимум в прежнем порядке.
        // Остальные равные пробы нужны для сравнения на стенде.
        fun tiedQuestions(matches: List<Formula>, n: Int, expanded: Boolean = false): List<List<Int>> {
            require(matches.size > 1)
            if (expanded || matches.any { it.repeated }) {
                // На 0 и 1 квадрат совпадает с исходным числом. Берём различающую
                // пару F29, начиная с вопроса с наименьшим числом оставшихся ничьих.
                val scores = Joined.questions(n).map { row ->
                    val groups = matches.groupingBy { it.value(row) }.eachCount().values
                    row to groups.filter { it > 1 }.sum()
                }.filter { (row, _) -> matches.any { it.value(row) != matches.first().value(row) } }
                val best = scores.minOf { it.second }
                return scores.filter { it.second == best }.map { it.first }
            }
            val probes = (0 until (1 shl n)).map { bits -> List(n) { (bits shr it) and 1 } }.toMutableList()
            probes.addAll(smallQuestions(n))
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
        fun start(n: Int, open: List<Example>, discount: Discount? = null,
                  expanded: Boolean = false): CalculatorBoards {
            require(!expanded || discount == null)
            return review(Formula.all(n, expanded).map { it.withDiscount(discount) }, open, null)
        }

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
