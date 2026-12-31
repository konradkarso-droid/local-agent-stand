package com.uroboros.stock

import com.uroboros.stock.StockJournal.Result
import java.awt.*
import java.nio.file.Path
import java.time.format.DateTimeFormatter
import javax.swing.*
import javax.swing.border.EmptyBorder
import javax.swing.table.DefaultTableModel

/** Движение записывается только по кнопке. После ошибки записи окно требует перечитать диск. */
class StockWindow(private val book: StockJournal) : JPanel(BorderLayout(0, 14)) {
    val amount = JTextField(10)
    val receive = JButton("Приход")
    val issue = JButton("Списать")
    val reload = JButton("Обновить")
    val total = JLabel()
    private val notice = JLabel("Один товар  ·  Введите целое положительное количество")
    private val rows = object : DefaultTableModel(arrayOf("Время", "Приход", "Списание", "Остаток"), 0) {
        override fun isCellEditable(row: Int, column: Int) = false
    }
    private var state = book.read()

    init {
        border = EmptyBorder(20, 22, 18, 22)
        background = Color(0xFAF7F1)
        total.font = total.font.deriveFont(Font.BOLD, 24f)
        total.foreground = Color(0x154741)
        add(JPanel(BorderLayout(0, 12)).apply {
            isOpaque = false
            add(total, BorderLayout.NORTH)
            add(JPanel(FlowLayout(FlowLayout.LEFT, 6, 0)).apply {
                isOpaque = false
                add(JLabel("Количество"))
                add(amount)
                add(receive)
                add(issue)
                add(reload)
            })
        }, BorderLayout.NORTH)
        val table = JTable(rows).apply {
            rowHeight = 28
            tableHeader.reorderingAllowed = false
            columnModel.getColumn(0).preferredWidth = 165
            fillsViewportHeight = true
            preferredScrollableViewportSize = Dimension(590, 290)
        }
        add(JScrollPane(table))
        add(notice, BorderLayout.SOUTH)
        showState(state)
        receive.addActionListener { submit(1) }
        issue.addActionListener { submit(-1) }
        reload.addActionListener { submit(0) }
    }

    private fun showState(value: StockJournal.Snapshot) {
        state = value
        total.text = "Остаток   ${state.balance} ${book.unit}"
        rows.rowCount = 0
        val format = DateTimeFormatter.ofPattern("dd.MM.yyyy  HH:mm:ss")
        for (row in value.rows.asReversed()) rows.addRow(arrayOf(row.time.format(format),
            if (row.change > 0) row.change else "", if (row.change < 0) -row.change else "", row.balance))
    }

    private fun submit(sign: Int) {
        val n = amount.text.trim().toIntOrNull()
        if (sign != 0 && (n == null || n <= 0)) {
            notice.text = "Нужно целое число от 1 до 2 147 483 647."
            return
        }
        receive.isEnabled = false
        issue.isEnabled = false
        reload.isEnabled = false
        amount.isEnabled = false
        val before = state
        val delta = sign * (n ?: 0)
        object : SwingWorker<Pair<StockJournal.Snapshot, Result?>, Unit>() {
            override fun doInBackground() = if (sign == 0) book.read() to null
                else book.apply(before, delta).let { it.state to it.result }

            override fun done() {
                try {
                    val (next, result) = get()
                    showState(next)
                    notice.text = when (result) {
                        Result.SAVED -> "Записано. Данные сохранены в stock.tsv."
                        Result.REFUSED -> "Недостаточно товара. Остаток не изменён."
                        Result.STALE -> "Другое окно изменило журнал. Сверьте новый остаток и введите количество заново."
                        Result.DUPLICATE -> "Эта операция уже учтена."
                        Result.FULL -> "Журнал заполнен (1 МиБ). Запись не добавлена."
                        Result.OVERFLOW -> "Остаток превысит 2 147 483 647. Запись не добавлена."
                        null -> "Журнал перечитан с диска."
                    }
                    receive.isEnabled = true
                    issue.isEnabled = true
                } catch (_: Exception) {
                    total.text = "Остаток требует сверки"
                    notice.text = "Состояние не подтверждено. Нажмите «Обновить» и сверьте журнал перед повтором."
                } finally {
                    reload.isEnabled = true
                    amount.isEnabled = true
                    amount.text = ""
                    amount.requestFocusInWindow()
                }
            }
        }.execute()
    }
}

fun main(args: Array<String>) {
    val root = Path.of(StockJournal::class.java.protectionDomain.codeSource.location.toURI()).parent
    if (args.contentEquals(arrayOf("--check"))) {
        SwingUtilities.invokeAndWait {
            val book = StockJournal.open(root)
            check(StockWindow(book).total.text.endsWith("${book.read().balance} ${book.unit}"))
        }
        return
    }
    require(args.isEmpty())
    SwingUtilities.invokeLater {
        try {
            val panel = StockWindow(StockJournal.open(root))
            JFrame("Складской журнал").apply {
                defaultCloseOperation = JFrame.EXIT_ON_CLOSE
                contentPane = panel
                pack()
                minimumSize = size
                setLocationRelativeTo(null)
                isVisible = true
            }
        } catch (_: Exception) {
            JOptionPane.showMessageDialog(null, "Проверьте stock.txt и stock.tsv в папке приложения. " +
                "Журнал не удалось прочитать. Данные оставлены без изменений.", "Складской журнал", JOptionPane.ERROR_MESSAGE)
        }
    }
}
