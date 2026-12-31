package com.uroboros.calculator

import java.awt.*
import java.nio.file.Files
import java.nio.file.Path
import javax.swing.*
import javax.swing.border.EmptyBorder

/** Both the limit and its nearest excluded neighbour must be valid inputs. */
data class Threshold(val index: Int, val limit: Int, val maximum: Boolean = false) {
    val outside = limit + if (maximum) 1 else -1
    val operator = if (maximum) "<=" else ">="

    init {
        require(index in 0..2 && limit in -100..100 && outside in -100..100)
    }

    fun accepts(n: Int) = if (maximum) n <= limit else n >= limit
    fun format(names: List<String>) = names[index] + (if (maximum) " ≤ " else " ≥ ") + limit
}

data class Discount(val first: Threshold, val second: Threshold, val amount: Int) {
    constructor(first: Int, lower: Int, second: Int, other: Int, amount: Int) :
        this(Threshold(first, lower), Threshold(second, other), amount)

    init {
        require(first.index != second.index && amount in 1..100)
    }

    fun condition(names: List<String>) = first.format(names) + " и " + second.format(names)
    fun apply(x: List<Int>) = if (first.accepts(x[first.index]) && second.accepts(x[second.index])) amount else 0

    // Keep existing descriptions byte-for-byte when both limits are lower bounds.
    fun encode(): String {
        val fields = "${first.index},${first.limit},${second.index},${second.limit},$amount"
        return if (!first.maximum && !second.maximum) fields else "$fields,${first.operator},${second.operator}"
    }

    companion object {
        fun decode(text: String): Discount {
            val parts = text.split(',')
            require(parts.size == 5 || parts.size == 7)
            fun bound(i: Int) = Threshold(parts[2 * i].toInt(), parts[2 * i + 1].toInt(),
                parts.getOrNull(5 + i) == "<=")
            return Discount(bound(0), bound(1), parts[4].toInt()).also { require(it.encode() == text) }
        }
    }
}

/** CALC1 and the compiled catalogue see the same fourth operand. */
class Calculation(val base: String, val discount: Discount?) {
    val descriptor = base + (discount?.let { "|" + it.encode() } ?: "")
    val rule = if (discount == null) base else base + "d-"
    fun inputs(x: List<Int>) = if (discount == null) x else x + discount.apply(x)
    fun run(x: List<Int>) = calculate(rule, inputs(x))

    companion object {
        fun read(id: String, size: Int): Calculation {
            val base = id.substringBefore('|')
            require(size in 3..4)
            if (base.length == 2 * size + 1) {
                val letters = "abcd".take(size)
                require(id == base && base.all { it in letters || it in "+-*" })
                require(letters.map { slot -> base.count { it == slot } }.sorted() == List(size - 1) { 1 } + 2)
            } else require(base.length == 2 * size - 1)
            val discount = if (base == id) null else {
                require(size == 3)
                Discount.decode(id.substringAfter('|'))
            }
            return Calculation(base, discount)
        }
    }
}

/** Приложение хранит расчёты только по кнопке, рядом с собственным описанием. */
class Product private constructor(val id: String, val names: List<String>, private val dir: Path) {
    companion object {
        fun read(dir: Path): Product {
            val path = dir.resolve("calculation.txt")
            require(Files.isRegularFile(path) && !Files.isSymbolicLink(path) && Files.size(path) in 1..512)
            val lines = Files.readAllLines(path, Charsets.UTF_8)
            return Product(lines.first(), lines.drop(1), dir)
        }
    }

    private val plan = Calculation.read(id, names.size)
    init {
        require(names.all { Regex("""[\p{L}][\p{L}0-9_]{0,23}""").matches(it) })
        plan.run(List(names.size) { 0 })
    }

    fun window(): JPanel {
        val ink = Color(0x143B38)
        val accent = Color(0x106B61)
        val panel = JPanel(GridBagLayout())
        panel.background = Color(0xF5FAF8)
        panel.border = EmptyBorder(15, 20, 15, 20)
        val c = GridBagConstraints().apply {
            anchor = GridBagConstraints.WEST
            fill = GridBagConstraints.HORIZONTAL
            insets = Insets(7, 8, 7, 8)
        }
        fun add(row: Int, column: Int, part: JComponent, span: Int = 1) {
            c.gridy = row
            c.gridx = column
            c.gridwidth = span
            c.weightx = if (column == 1 || span == 2) 1.0 else 0.0
            panel.add(part, c)
        }
        fun label(text: String, size: Int) = JLabel(text).apply {
            foreground = ink
            font = Font("Segoe UI", if (size >= 22) Font.BOLD else Font.PLAIN, size)
        }
        add(0, 0, label("Калькулятор", 26), 2)
        val hint = plan.discount?.let {
            "Скидка ${it.amount}, если ${it.condition(names)}"
        }
        add(1, 0, label("Целые числа от −100 до 100" + (hint?.let { " · $it" } ?: ""), 15), 2)
        val answer = label("Результат   —", 22)
        val fields = names.mapIndexed { i, name ->
            val field = JTextField(10).apply {
                font = Font("Segoe UI", Font.PLAIN, 18)
                horizontalAlignment = SwingConstants.RIGHT
                margin = Insets(5, 9, 5, 9)
            }
            add(i + 2, 0, label(name, 17).apply { labelFor = field })
            add(i + 2, 1, field)
            field
        }
        val run = JButton("Рассчитать").apply {
            background = accent
            foreground = Color.WHITE
            font = Font("Segoe UI", Font.BOLD, 17)
            margin = Insets(10, 14, 10, 14)
        }
        add(names.size + 2, 0, run, 2)
        add(names.size + 3, 0, answer, 2)
        val history = CalculationHistory(dir, plan, names)
        val save = JButton("Сохранить расчёт").apply { isEnabled = false }
        val select = JComboBox<CalculationHistory.Row>().apply {
            maximumRowCount = 8
            prototypeDisplayValue = CalculationHistory.Row(java.time.LocalDateTime.now(), List(names.size) { -100 }, -100000000)
        }
        val restore = JButton("Открыть")
        val repair = JToggleButton("Для ремонта")
        val expected = JTextField(7).apply { name = "expected" }
        val example = JTextField(17).apply {
            name = "example"
            isEditable = false
            toolTipText = "Скопируйте строку в диалог ремонта Кузницы"
        }
        val correction = JPanel(BorderLayout(8, 0)).apply {
            isOpaque = false
            isVisible = false
            add(label("Нужный итог", 14), BorderLayout.WEST)
            add(expected, BorderLayout.CENTER)
            add(example, BorderLayout.EAST)
        }
        fun refreshExample() {
            val row = select.selectedItem as? CalculationHistory.Row
            val n = expected.text.trim().toIntOrNull()
            example.text = when {
                row == null || n == null -> ""
                row.result == n -> "Итог не изменился"
                else -> row.inputs.joinToString(" ") + " = $n"
            }
        }
        expected.document.addDocumentListener(object : javax.swing.event.DocumentListener {
            override fun insertUpdate(e: javax.swing.event.DocumentEvent) = refreshExample()
            override fun removeUpdate(e: javax.swing.event.DocumentEvent) = refreshExample()
            override fun changedUpdate(e: javax.swing.event.DocumentEvent) = refreshExample()
        })
        select.addActionListener { expected.text = "" }
        repair.addActionListener {
            expected.text = ""
            correction.isVisible = repair.isSelected
            SwingUtilities.getWindowAncestor(panel)?.pack()
            if (repair.isSelected) expected.requestFocusInWindow()
        }
        val note = label("", 14)
        val actions = JPanel(BorderLayout(8, 0)).apply {
            isOpaque = false
            add(save, BorderLayout.WEST)
            add(note, BorderLayout.CENTER)
        }
        val saved = JPanel(BorderLayout(8, 0)).apply {
            isOpaque = false
            add(select, BorderLayout.CENTER)
            add(restore, BorderLayout.WEST)
            add(repair, BorderLayout.EAST)
        }
        add(names.size + 4, 0, actions, 2)
        add(names.size + 5, 0, saved, 2)
        add(names.size + 6, 0, correction, 2)
        fun showRows(rows: List<CalculationHistory.Row>) {
            expected.text = ""
            repair.isEnabled = rows.isNotEmpty()
            select.model = DefaultComboBoxModel(rows.asReversed().toTypedArray())
            select.isEnabled = rows.isNotEmpty()
            restore.isEnabled = rows.isNotEmpty()
            note.text = if (rows.isEmpty()) "История пока пуста" else "В истории · ${rows.size}"
        }
        var available = true
        try {
            showRows(history.read())
        } catch (_: Exception) {
            available = false
            showRows(emptyList())
            note.text = "История недоступна. Проверьте calculations.tsv"
        }
        var current: List<Int>? = null
        fun reset() {
            current = null
            save.isEnabled = false
            answer.text = "Результат   —"
        }
        run.addActionListener {
            reset()
            val x = fields.map { it.text.trim().toIntOrNull() }
            val bad = x.indexOfFirst { it == null || it !in -100..100 }
            if (bad >= 0) {
                answer.text = "Проверьте поле № ${bad + 1}"
                fields[bad].requestFocusInWindow()
            } else {
                val values = x.filterNotNull()
                answer.text = "Результат   ${plan.run(values)}"
                current = values
                save.isEnabled = available
            }
        }
        save.addActionListener {
            val inputs = current ?: return@addActionListener
            try {
                showRows(history.save(inputs))
                save.isEnabled = false
            } catch (_: CalculationHistory.Full) {
                note.text = "Нет места. Скопируйте и уберите calculations.tsv"
            } catch (_: Exception) {
                note.text = "Не сохранено. Проверьте папку и историю"
            }
        }
        restore.addActionListener {
            val row = select.selectedItem as? CalculationHistory.Row ?: return@addActionListener
            fields.zip(row.inputs).forEach { (field, n) -> field.text = n.toString() }
            answer.text = "Результат   ${plan.run(row.inputs)}"
        }
        fields.forEach { field ->
            field.addActionListener { run.doClick() }
            field.document.addDocumentListener(object : javax.swing.event.DocumentListener {
                override fun insertUpdate(e: javax.swing.event.DocumentEvent) = reset()
                override fun removeUpdate(e: javax.swing.event.DocumentEvent) = insertUpdate(e)
                override fun changedUpdate(e: javax.swing.event.DocumentEvent) = insertUpdate(e)
            })
        }
        return panel
    }
}

fun main(args: Array<String>) {
    val repaired = args.contentEquals(arrayOf("--check-repair"))
    val conditional = args.contentEquals(arrayOf("--check-discount"))
    val range = args.contentEquals(arrayOf("--check-range"))
    val square = args.contentEquals(arrayOf("--check-square"))
    val joined = args.contentEquals(arrayOf("--check-joined"))
    val test = square || joined || range || repaired || conditional || args.contentEquals(arrayOf("--check"))
    if (test) System.setProperty("java.awt.headless", "true")
    try {
        require(test || args.isEmpty())
        val dir = Path.of(Product::class.java.protectionDomain.codeSource.location.toURI()).toRealPath().parent
        val app = Product.read(dir)
        SwingUtilities.invokeAndWait {
            val panel = app.window()
            if (test) {
                val fields = panel.components.filterIsInstance<JTextField>()
                val button = panel.components.filterIsInstance<JButton>().single()
                val answer = panel.components.filterIsInstance<JLabel>().last()
                check(fields.size == if (conditional || range || square) 3 else 4)
                val cases = if (square) listOf(
                    listOf(4, 3, 7) to 55, listOf(-4, 3, 7) to 55, listOf(100, 100, -100) to 999900
                ) else if (joined) listOf(
                    listOf(4, 3, 7, 5) to 50, listOf(-3, 2, 6, 9) to 15,
                    listOf(100, 100, -100, 100) to 999800
                ) else if (range) listOf(
                    listOf(5, 2, 11) to 21, listOf(5, 2, 10) to 20,
                    listOf(5, 3, 11) to 26, listOf(5, 3, 10) to 21,
                    listOf(100, 100, -100) to 9896, listOf(100, 100, 100) to 10100
                ) else if (conditional) listOf(
                    listOf(9, 2, 5) to 23, listOf(9, 3, 5) to 32,
                    listOf(10, 2, 5) to 25, listOf(10, 3, 5) to 31,
                    listOf(100, 100, -100) to 9896
                ) else listOf(listOf(12, 3, 5, 2) to 39,
                    listOf(6, 2, 8, 1) to (if (repaired) 22 else 19),
                    listOf(17, 5, 3, 4) to (if (repaired) 83 else 84))
                for ((inputs, expected) in cases) {
                    fields.zip(inputs).forEach { (field, n) -> field.text = n.toString() }
                    button.doClick()
                    check(answer.text == "Результат   $expected")
                }
                fields[0].text = "101"
                button.doClick()
                check(answer.text.startsWith("Проверьте"))
            } else {
                JFrame("Калькулятор").apply {
                    defaultCloseOperation = JFrame.EXIT_ON_CLOSE
                    contentPane = panel
                    pack()
                    minimumSize = size
                    setLocationRelativeTo(null)
                    isVisible = true
                }
            }
        }
    } catch (e: Exception) {
        if (!test) JOptionPane.showMessageDialog(null, "Проверьте комплектность папки калькулятора.")
        kotlin.system.exitProcess(2)
    }
}
