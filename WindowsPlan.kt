package com.uroboros.will.tasks

import com.uroboros.will.forge.ApplicationPlan
import java.awt.*
import java.awt.event.WindowAdapter
import java.awt.event.WindowEvent
import javax.swing.*
import javax.swing.border.EmptyBorder
import javax.swing.text.SimpleAttributeSet
import javax.swing.text.StyleConstants

/** Планирование проекта отдельно от разового согласия на целочисленный расчёт. */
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
    private val chain = ChainDialog()
    private val calculator = CalculatorDialogue()
    private val save = JButton("Сохранить программу…").apply { isVisible = false }
    private var ready: VerifiedCalculation? = null
    private var original: Original? = null
    private var active: ChainProcess? = null

    init {
        background = paper
        border = EmptyBorder(22, 26, 22, 26)
        preferredSize = Dimension(790, 650)
        val top = JPanel(BorderLayout(20, 0)).apply { isOpaque = false }
        top.add(JLabel("Александр").apply { font = font(26, true); foreground = ink }, BorderLayout.WEST)
        top.add(JLabel("КУЗНИЦА").apply { font = font(13, true); foreground = teal })
        top.add(JPanel(FlowLayout(FlowLayout.RIGHT, 8, 0)).apply {
            isOpaque = false
            add(save)
            add(reset)
        }, BorderLayout.EAST)
        save.addActionListener {
            val result = ready ?: return@addActionListener
            val chooser = JFileChooser().apply {
                fileSelectionMode = JFileChooser.DIRECTORIES_ONLY
                dialogTitle = "Где создать новую папку с программой?"
            }
            if (chooser.showDialog(this, "Создать здесь") == JFileChooser.APPROVE_OPTION) {
                val path = chooser.selectedFile.toPath()
                work("Готовлю папку программы", { Delivery.save(result, path, it, original) }) { directory ->
                    ready = null
                    original = null
                    save.isVisible = false
                    "Калькулятор готов. Открой Calculator.exe в папке $directory. " +
                        "Рядом находятся исходники в sources.zip и квитанция receipt.json."
                }
            }
        }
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
        bottom.add(JLabel("Расчёты без модели. История остаётся в этом окне до его закрытия.")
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

    fun cancel(): Boolean {
        if (active?.cancel() == false) return false
        active = null
        chain.clear()
        calculator.clear()
        ready = null
        original = null
        save.isVisible = false
        planning.clear()
        return true
    }

    private fun startOver() {
        if (!cancel()) return
        reset.text = "Новая задача"
        send.isEnabled = true
        field.isEnabled = true
        log.text = ""
        field.text = ""
        status.text = "Опиши задачу"
        write("Александр", "Могу собрать калькулятор, обсудить проект или проверить расчёт.\n\n" +
            "«Сделай мне калькулятор стоимости заказа»\n" +
            "«Исправь калькулятор»\n" +
            "«Создай приложение для заметок на компьютере»\n" +
            "«Умножь число на три, затем прибавь пять»\n\n" +
            "Перед расчётом покажу план и спрошу разрешение.")
        field.requestFocusInWindow()
    }

    private fun <T> work(title: String, run: (ChainProcess) -> T, success: (T) -> String) {
        val worker = ChainProcess()
        active = worker
        field.isEnabled = false
        send.isEnabled = false
        reset.text = "Остановить"
        save.isEnabled = false
        status.text = title
        object : SwingWorker<T, Unit>() {
            override fun doInBackground() = run(worker)
            override fun done() {
                if (active !== worker) return
                active = null
                val message = try {
                    success(get())
                } catch (e: java.util.concurrent.ExecutionException) {
                    if (e.cause is ControlMismatch)
                        "Контроль не сошёлся. Программу не выдал. Проверь условие или начни новый заказ."
                    else if (title == "Сверяю квитанцию и исходники")
                        "Не смог подтвердить версию. Укажи целую папку Calculator-… с исходниками и квитанцией."
                    else if (ready != null)
                        "Не удалось сохранить папку. Выбери другое место. Повторять расчёт не нужно."
                    else if (e.cause is ImageMismatch)
                        "Файлы Песочницы не прошли сверку. Расчёт не запускал. Распакуй проверенную сборку в новую папку."
                    else "Не удалось подтвердить защиту или результат. Расчёт остановлен. Повтора не будет."
                } catch (e: InterruptedException) {
                    Thread.currentThread().interrupt()
                    "Расчёт прерван."
                }
                write("Александр", message)
                save.isEnabled = true
                status.text = when {
                    ready != null -> "Выбери папку или начни новую задачу"
                    calculator.active -> "Введи пример или напиши «Отмена»"
                    else -> "Опиши задачу"
                }
                reset.text = "Новая задача"
                field.isEnabled = ready == null
                send.isEnabled = ready == null
                field.requestFocusInWindow()
            }
        }.execute()
    }

    private fun submit() {
        if (active != null || ready != null) return
        val text = field.text.trim()
        if (text.isEmpty() && !calculator.awaitingRows) return
        field.text = ""
        if (text.isNotEmpty()) write("Вы", text.take(1600))
        if (!planning.waiting && !chain.active && !calculator.active && direction(text) == "review") {
            val chooser = JFileChooser().apply {
                fileSelectionMode = JFileChooser.DIRECTORIES_ONLY
                dialogTitle = "Укажи папку выданного калькулятора"
            }
            if (chooser.showOpenDialog(this) != JFileChooser.APPROVE_OPTION) {
                write("Александр", "Проверка отменена.")
                return
            }
            val path = chooser.selectedFile.toPath()
            work("Сверяю квитанцию и исходники", { Original.read(path) }) { snapshot ->
                calculator.repair(snapshot).text
            }
            return
        }
        val build = if (planning.waiting || chain.active) null else calculator.receive(text)
        if (build != null) {
            write("Александр", build.text)
            status.text = if (calculator.active) "Продолжи или напиши «Отмена»" else "Опиши задачу"
            if (build.permit != null) {
                val series = build.run()
                work("Проверяю калькулятор", { series.execute(it) }) { result ->
                    original = build.original
                    ready = result
                    save.isVisible = true
                    "Совпали все примеры. Открытых — ${result.examples.size}, контрольных — ${result.controlCount}. " +
                        "Нажми «Сохранить программу…» и выбери, где создать папку с калькулятором."
                }
            }
            field.requestFocusInWindow()
            return
        }
        val next = if (planning.waiting) null else chain.receive(text)
        write("Александр", next?.text ?: planning.turn(text))
        next?.confirmed?.let {
            val permit = it
            work("Песочница проверяет расчёт", { it.execute(permit) }) { result ->
                "Получилось $result. Моя проверка и Песочница дали одинаковый ответ."
            }
            return
        }
        status.text = if (planning.waiting || chain.active) "Уточни условие или напиши «Отмена»" else "Опиши задачу"
        field.requestFocusInWindow()
    }
}

private fun smokeTest() {
    checkCalculator()
    var now = 0L
    val trial = ChainDialog { now }
    trial.receive("Удвой число")
    trial.receive("7")
    now = java.util.concurrent.TimeUnit.MINUTES.toNanos(5)
    check(trial.receive("Подтверждаю")?.confirmed == null)
    trial.receive("Удвой число")
    trial.receive("7")
    val single = checkNotNull(trial.receive("Подтверждаю")?.confirmed)
    check(single.consume() == """["INT1",7,[["MULTIPLY",2]]]""")
    check(runCatching { single.consume() }.isFailure)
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
    panel.field.text = "Умножь число на три, затем прибавь пять"
    panel.send.doClick()
    check("С какого целого" in panel.log.text)
    panel.field.text = "7"
    panel.send.doClick()
    check("План для числа 7" in panel.log.text)
    panel.field.text = "Отмена"
    panel.send.doClick()
    check("Расчёт отменён" in panel.log.text)
    panel.reset.doClick()
    for (line in listOf("Сделай калькулятор", "цена количество доставка", "12 3 5 = 41", "6 2 8 = 20", "", "7 4 1 = 29", "")) {
        panel.field.text = line
        panel.field.postActionEvent()
    }
    check("План калькулятора" in panel.log.text)
    panel.field.text = "Отмена"
    panel.send.doClick()
    check("Заказ отменён" in panel.log.text)
    panel.reset.doClick()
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
    if (args.contentEquals(arrayOf("--check-chain"))) {
        val dialog = ChainDialog()
        check(dialog.receive("Не умножай на три") == null)
        check(dialog.receive("Умножь число на три, затем прибавь пять")!!.confirmed == null)
        check(dialog.receive("7")!!.confirmed == null)
        check(dialog.receive("да")!!.confirmed == null)
        check(!dialog.active)
        dialog.receive("Умножь число на три, затем прибавь пять")
        dialog.receive("7")
        val plan = checkNotNull(dialog.receive("Подтверждаю")?.confirmed)
        check(!dialog.active && dialog.receive("Подтверждаю") == null)
        check(runCatching { plan.order.checked("INT1 25") }.isFailure)
        try {
            check(ChainProcess().execute(plan) == 26)
        } catch (e: ImageMismatch) {
            kotlin.system.exitProcess(3)
        } catch (e: Exception) {
            kotlin.system.exitProcess(2)
        }
        return
    }
    if (args.size == 2 && args[0] == "--check-calculator") {
        try {
            val worker = ChainProcess()
            val result = worker.execute(sampleCalculator(twoRows = true))
            val parent = java.nio.file.Path.of(args[1])
            val folder = Delivery.save(result, parent, worker)
            checkRepair(folder, parent)
        } catch (e: Exception) {
            kotlin.system.exitProcess(4)
        }
        return
    }
    require(args.isEmpty())
    SwingUtilities.invokeLater {
        val window = JFrame("Александр · Кузница")
        val content = Window()
        window.defaultCloseOperation = JFrame.EXIT_ON_CLOSE
        window.addWindowListener(object : WindowAdapter() {
            override fun windowClosing(event: WindowEvent) { content.cancel() }
        })
        window.contentPane = content
        window.minimumSize = Dimension(680, 460)
        window.pack()
        window.setLocationRelativeTo(null)
        window.isVisible = true
        content.field.requestFocusInWindow()
    }
}
