package com.uroboros.calculator

import java.awt.*
import java.nio.file.Files
import java.nio.file.Path
import javax.swing.*
import javax.swing.border.EmptyBorder

/** Standalone product. Reads only the shipped calculation descriptor next to its JAR. */
private class Product(val id: String, val names: List<String>) {
    init {
        require(names.size in 3..4 && id.length == 2 * names.size - 1)
        require(names.all { Regex("""[\p{L}][\p{L}0-9_]{0,23}""").matches(it) })
        calculate(id, List(names.size) { 0 })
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
        add(1, 0, label("Введите целые числа от −100 до 100", 15), 2)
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
            } else answer.text = "Результат   ${calculate(id, x.filterNotNull())}"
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
    val test = repaired || args.contentEquals(arrayOf("--check"))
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
                check(fields.size == 4)
                val cases = listOf(listOf(12, 3, 5, 2) to 39,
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
