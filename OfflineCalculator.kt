package com.uroboros.calculator

import java.awt.*
import java.nio.file.Files
import java.nio.file.Path
import javax.swing.*
import javax.swing.border.EmptyBorder

/** The two input positions are zero-based. Only numbers enter the descriptor. */
data class Discount(val first: Int, val lower: Int, val second: Int, val other: Int, val amount: Int) {
    init {
        require(first in 0..2 && second in 0..2 && first != second)
        require(lower in -99..100 && other in -99..100 && amount in 1..100)
    }

    fun encode() = listOf(first, lower, second, other, amount).joinToString(",")
    fun apply(x: List<Int>): Int = if (x[first] >= lower && x[second] >= other) amount else 0

    companion object {
        fun decode(text: String): Discount {
            val n = text.split(',').map(String::toInt)
            require(n.size == 5)
            return Discount(n[0], n[1], n[2], n[3], n[4]).also { require(it.encode() == text) }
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
            require(size in 3..4 && base.length == 2 * size - 1)
            val discount = if (base == id) null else {
                require(size == 3)
                Discount.decode(id.substringAfter('|'))
            }
            return Calculation(base, discount)
        }
    }
}

/** Standalone product. Reads only the shipped calculation descriptor next to its JAR. */
private class Product(val id: String, val names: List<String>) {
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
            "Скидка ${it.amount}, если ${names[it.first]} ≥ ${it.lower} и ${names[it.second]} ≥ ${it.other}"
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
        run.addActionListener {
            val x = fields.map { it.text.trim().toIntOrNull() }
            val bad = x.indexOfFirst { it == null || it !in -100..100 }
            if (bad >= 0) {
                answer.text = "Проверьте поле № ${bad + 1}"
                fields[bad].requestFocusInWindow()
            } else answer.text = "Результат   ${plan.run(x.filterNotNull())}"
        }
        fields.forEach { field ->
            field.addActionListener { run.doClick() }
            field.document.addDocumentListener(object : javax.swing.event.DocumentListener {
                override fun insertUpdate(e: javax.swing.event.DocumentEvent) { answer.text = "Результат   —" }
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
    val test = repaired || conditional || args.contentEquals(arrayOf("--check"))
    if (test) System.setProperty("java.awt.headless", "true")
    try {
        require(test || args.isEmpty())
        val dir = Path.of(Product::class.java.protectionDomain.codeSource.location.toURI()).toRealPath().parent
        val path = dir.resolve("calculation.txt")
        require(Files.isRegularFile(path) && !Files.isSymbolicLink(path) && Files.size(path) in 1..512)
        val lines = Files.readAllLines(path, Charsets.UTF_8)
        val app = Product(lines.first(), lines.drop(1))
        SwingUtilities.invokeAndWait {
            val panel = app.window()
            if (test) {
                val fields = panel.components.filterIsInstance<JTextField>()
                val button = panel.components.filterIsInstance<JButton>().single()
                val answer = panel.components.filterIsInstance<JLabel>().last()
                check(fields.size == if (conditional) 3 else 4)
                val cases = if (conditional) listOf(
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
