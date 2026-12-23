package com.uroboros.will.tasks

import com.uroboros.will.forge.ApplicationPlan
import java.awt.*
import javax.swing.*
import javax.swing.border.EmptyBorder
import javax.swing.text.SimpleAttributeSet
import javax.swing.text.StyleConstants

/** Чат планирования. У окна нет пути к выполнению, сети и содержимому чужих файлов. */
private class Planning {
    private val session = ForgeDialogue()
    private var detail = false

    fun clear() {
        session.clear()
        detail = false
    }

    fun turn(text: String): String {
        if (text.lowercase().trimEnd('.', '!') in setOf("стоп", "отмени", "отмена", "не надо", "нет")) {
            clear()
            return "Остановился. Можно начать новую задачу."
        }
        if (text.length > 1600 || text.any { it.isISOControl() }) {
            return "Пришли одну реплику до 1600 знаков. Уточнения можно добавить следующим сообщением."
        }
        ChatTaskPlan.projectDiscussion(text)?.let {
            clear()
            return ApplicationPlan.design(it).describe()
        }
        val project = ChatTaskPlan.applicationRequest(text)
        if (!project && !session.active) {
            return "Пока я могу составить план приложения. Попробуй «Создай приложение для заметок на компьютере»."
        }
        val reply = ChatTaskPlan.receiveForge(session, text, project)
        if (reply == null) {
            clear()
            return "Не смог связать уточнение с проектом. Опиши, какое приложение тебе нужно и для чего."
        }
        detail = session.active
        return reply.message
    }

    val waiting get() = detail
}

private val ink = Color(0x153539)
private val teal = Color(0x09655F)
private val paper = Color(0xF5F9F8)
private val muted = Color(0x426466)
private fun font(size: Int, bold: Boolean = false) =
    Font(if (System.getProperty("os.name").startsWith("Windows")) "Segoe UI" else "Dialog",
        if (bold) Font.BOLD else Font.PLAIN, size)

private class Window : JPanel(BorderLayout(0, 16)) {
    val log = JTextPane()
    val field = JTextField()
    val send = JButton("Отправить")
    val reset = JButton("Новая задача")
    private val status = JLabel()
    private val planning = Planning()

    init {
        background = paper
        border = EmptyBorder(22, 26, 22, 26)
        preferredSize = Dimension(790, 650)
        val top = JPanel(BorderLayout(20, 0)).apply { isOpaque = false }
        top.add(JLabel("Александр").apply { font = font(26, true); foreground = ink }, BorderLayout.WEST)
        top.add(JLabel("КУЗНИЦА   /   ПЛАН").apply { font = font(13, true); foreground = teal })
        top.add(reset, BorderLayout.EAST)
        add(top, BorderLayout.NORTH)
        log.isEditable = false
        log.background = Color.WHITE
        log.border = EmptyBorder(16, 20, 16, 20)
        log.accessibleContext.accessibleName = "Диалог о проекте"
        add(JScrollPane(log).apply {
            border = BorderFactory.createLineBorder(Color(0xC5DAD6))
            verticalScrollBar.unitIncrement = 18
        })
        val bottom = JPanel(BorderLayout(0, 9)).apply { isOpaque = false }
        status.font = font(14, true)
        status.foreground = teal
        status.labelFor = field
        bottom.add(status, BorderLayout.NORTH)
        val row = JPanel(BorderLayout(10, 0)).apply { isOpaque = false }
        field.font = font(17)
        field.margin = Insets(9, 10, 9, 10)
        field.foreground = ink
        row.add(field)
        send.font = font(15, true)
        send.foreground = teal
        reset.font = font(14)
        row.add(send, BorderLayout.EAST)
        bottom.add(row)
        bottom.add(JLabel("Локальный диалог без модели. Запуск программ отключён. История живёт до закрытия окна.")
            .apply { foreground = muted; font = font(13) }, BorderLayout.SOUTH)
        add(bottom, BorderLayout.SOUTH)
        field.addActionListener { submit() }
        send.addActionListener { submit() }
        reset.addActionListener { startOver() }
        startOver()
    }

    private fun write(label: String, text: String) {
        fun append(value: String, heading: Boolean) {
            val attributes = SimpleAttributeSet()
            StyleConstants.setFontFamily(attributes, font(16).family)
            StyleConstants.setFontSize(attributes, if (heading) 14 else 16)
            StyleConstants.setBold(attributes, heading)
            StyleConstants.setForeground(attributes, if (heading) teal else ink)
            log.styledDocument.insertString(log.document.length, value, attributes)
        }
        val offset = log.document.length
        append("$label\n", true)
        append("$text\n\n", false)
        log.caretPosition = offset
    }

    private fun startOver() {
        planning.clear()
        log.text = ""
        field.text = ""
        status.text = "Опиши задачу"
        write("Александр", "Какое приложение ты хочешь сделать? Я помогу уточнить условия и составить план проверки.\n\n" +
            "Например, напиши «Создай приложение для заметок на компьютере».")
        field.requestFocusInWindow()
    }

    private fun submit() {
        val text = field.text.trim()
        if (text.isEmpty()) return
        field.text = ""
        write("Вы", text.take(1600))
        val answer = planning.turn(text)
        write("Александр", answer)
        status.text = if (planning.waiting) "Уточни условие или напиши «Отмена»" else "Опиши задачу"
        field.requestFocusInWindow()
    }
}

private fun smokeTest() {
    val panel = Window()
    panel.field.text = "Создай приложение для заметок на компьютере"
    panel.field.postActionEvent()
    check("Черновик проекта" in panel.log.text && "Приведи один пример" in panel.log.text)
    panel.field.text = "Например, записал молоко → вижу молоко после перезапуска"
    panel.send.doClick()
    check(panel.log.text.substringAfterLast("Александр").contains("молоко"))
    panel.reset.doClick()
    check("молоко" !in panel.log.text)
    panel.field.text = "Создай приложение"
    panel.send.doClick()
    check("Что должна делать" in panel.log.text)
    panel.field.text = "Отмена"
    panel.send.doClick()
    check("Остановился" in panel.log.text)
    panel.field.text = "Подтверждаю"
    panel.send.doClick()
    check("Пока я могу составить план" in panel.log.text)
    val canvas = java.awt.image.BufferedImage(790, 650, java.awt.image.BufferedImage.TYPE_INT_RGB)
    panel.setSize(790, 650)
    fun layout(c: Container) {
        c.doLayout()
        c.components.filterIsInstance<Container>().forEach { layout(it) }
    }
    layout(panel)
    check(panel.field.width > 180 && panel.log.width > 300)
    val g = canvas.createGraphics()
    panel.printAll(g)
    g.dispose()
    println("ALEXANDER-PLAN-OK")
}

fun main(args: Array<String>) {
    if (args.contentEquals(arrayOf("--check"))) {
        System.setProperty("java.awt.headless", "true")
        SwingUtilities.invokeAndWait { smokeTest() }
        return
    }
    require(args.isEmpty())
    SwingUtilities.invokeLater {
        val window = JFrame("Александр · Кузница")
        val content = Window()
        window.defaultCloseOperation = JFrame.EXIT_ON_CLOSE
        window.contentPane = content
        window.minimumSize = Dimension(680, 460)
        window.pack()
        window.setLocationRelativeTo(null)
        window.isVisible = true
        content.field.requestFocusInWindow()
    }
}
