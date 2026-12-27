package com.uroboros.will.tasks

import com.uroboros.will.forge.ApplicationPlan
import java.awt.*
import java.awt.event.WindowAdapter
import java.awt.event.WindowEvent
import java.nio.file.Path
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

private class Window(private val journal: () -> OrderJournal) : JPanel(BorderLayout(0, 16)) {
    val log = JTextPane()
    val field = JTextField()
    val send = JButton("Отправить")
    val reset = JButton("Новая задача")
    private val status = JLabel()
    private val model = JButton("Выбрать GGUF…")
    private val probe = JButton("Проба на RTX")
    private val planning = Planning()
    private val study = WindowStudy()
    private val chain = ChainDialog()
    private val calculator = CalculatorDialogue()
    private val save = JButton("Сохранить программу…").apply { isVisible = false }
    private var ready: VerifiedCalculation? = null
    private var original: Original? = null
    private var active: ChainProcess? = null
    private var pendingTicket: OrderJournal.Ticket? = null
    private var alternative: Path? = null

    private fun chooseJournal(saveReceipt: Boolean): Path? {
        val chooser = JFileChooser().apply {
            fileSelectionMode = JFileChooser.DIRECTORIES_ONLY
            dialogTitle = if (saveReceipt) "Журнал недоступен. Где сохранить квитанции до закрытия окна?"
                else "Выбери папку с квитанциями Alexander-orders"
        }
        val confirm = if (saveReceipt) "Сохранять здесь" else "Читать здесь"
        return if (chooser.showDialog(this, confirm) == JFileChooser.APPROVE_OPTION)
            chooser.selectedFile.toPath() else null
    }

    init {
        background = paper
        border = EmptyBorder(22, 26, 22, 26)
        preferredSize = Dimension(790, 650)
        val top = JPanel(BorderLayout(20, 0)).apply { isOpaque = false }
        top.add(JLabel("Александр").apply { font = font(26, true); foreground = ink }, BorderLayout.WEST)
        top.add(JLabel("КУЗНИЦА").apply { font = font(13, true); foreground = teal })
        top.add(JPanel(FlowLayout(FlowLayout.RIGHT, 8, 0)).apply {
            isOpaque = false
            add(model)
            add(probe)
            add(save)
            add(reset)
        }, BorderLayout.EAST)
        probe.addActionListener { offerFalcon() }
        model.addActionListener {
            if (active != null || ready != null || chain.active || calculator.active || planning.waiting) return@addActionListener
            val chooser = JFileChooser().apply {
                fileSelectionMode = JFileChooser.FILES_ONLY
                dialogTitle = "Выбери скачанный GGUF для Александра и суда"
                fileFilter = javax.swing.filechooser.FileNameExtensionFilter("Модель GGUF", "gguf")
                isAcceptAllFileFilterUsed = false
            }
            if (chooser.showDialog(this, "Выбрать и запомнить") == JFileChooser.APPROVE_OPTION) {
                study.leaveTopic()
                val path = chooser.selectedFile.toPath()
                work("Читаю заголовок и считаю SHA-256…", { worker ->
                    ModelProfile.local().select(path, worker)
                }, modelCheck = true) { weights -> "Запомнил путь к файлу. " + weights.report() }
            }
        }
        save.addActionListener {
            val result = ready ?: return@addActionListener
            val chooser = JFileChooser().apply {
                fileSelectionMode = JFileChooser.DIRECTORIES_ONLY
                dialogTitle = "Где создать новую папку с программой?"
            }
            if (chooser.showDialog(this, "Создать здесь") == JFileChooser.APPROVE_OPTION) {
                val path = chooser.selectedFile.toPath()
                val source = original
                work("Готовлю папку программы", { Delivery.save(result, path, it, source) },
                    continuation = checkNotNull(pendingTicket)) { directory ->
                    pendingTicket = null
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
        bottom.add(JLabel("Переписка остаётся в окне. Пробу модели запускаю только с разрешения.")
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
        if (active == null) runCatching { pendingTicket?.cancelIfPending() }
        pendingTicket = null
        active = null
        chain.clear()
        calculator.clear()
        ready = null
        original = null
        save.isVisible = false
        planning.clear()
        study.leaveTopic()
        return true
    }

    private fun updateModelButton() {
        model.isEnabled = active == null && ready == null && !chain.active && !calculator.active && !planning.waiting
        probe.isVisible = ready == null
        probe.isEnabled = model.isEnabled
    }

    private fun offerFalcon() {
        if (!probe.isEnabled || active != null || ready != null) return
        study.leaveTopic()
        val saved = runCatching { ModelProfile.local().saved() }.getOrNull()
        if (saved == null || saved.architecture != "falcon-h1") {
            write("Александр", "Сначала выбери локальный GGUF Falcon-H1. Движок не запускал.")
            return
        }
        val order = runCatching { FalconOrder(saved) }.getOrNull()
        if (order == null) {
            write("Александр", "Не могу проверить этот файл. Выбери локальный GGUF Falcon-H1 заново.")
            return
        }
        val plan = "Файл — ${saved.path}\nSHA-256 — ${saved.sha256}\n\n" +
            "Сверю файл и проверю один запрос «Once upon a time» в Песочнице.\n" +
            "Только RTX 3060, до 8 токенов и двух минут вместе с проверкой.\n" +
            "Показания температуры могут быть недоступны. При аварийном сигнале остановлюсь.\n" +
            "Без сети и повтора. Переписку модели не передам. Запишу длительность и число токенов или причину остановки."
        val options = arrayOf("Запустить один раз", "Отмена")
        val details = JTextArea(plan, 10, 52).apply {
            isEditable = false
            lineWrap = true
            wrapStyleWord = true
            caretPosition = 0
        }
        if (JOptionPane.showOptionDialog(this, JScrollPane(details), "Проба Falcon-H1 на RTX 3060",
                JOptionPane.DEFAULT_OPTION, JOptionPane.QUESTION_MESSAGE, null, options, options[1]) != 0) {
            write("Александр", "Проба отменена. Движок не запускал.")
            return
        }
        val trial = order.confirm()
        work("Проверяю файл, Песочницу и генерацию на RTX 3060…", trial::run, trial.permit) { n ->
            "Falcon-H1 выполнил пробу на RTX 3060. Получено токенов — $n. " +
                "Проверил генерацию. Диалог и быстрый суд ещё не проверял."
        }
    }

    private fun startOver() {
        if (!cancel()) return
        reset.text = "Новая задача"
        updateModelButton()
        send.isEnabled = true
        field.isEnabled = true
        log.text = ""
        field.text = ""
        status.text = "Опиши задачу"
        write("Александр", "Могу собрать калькулятор, обсудить проект или проверить расчёт.\n\n" +
            "«Сделай мне калькулятор стоимости заказа»\n" +
            "«Исправь калькулятор»\n" +
            "«Исследуй себя»\n" +
            "«Создай приложение для заметок на компьютере»\n" +
            "«Умножь число на три, затем прибавь пять»\n\n" +
            "Перед расчётом покажу план и спрошу разрешение. " +
            "Чтобы узнать итог без повтора, напиши «Последний заказ» или «Квитанция» с номером.")
        field.requestFocusInWindow()
    }

    private fun <T> work(
        title: String, run: (ChainProcess) -> T,
        approval: ConfirmedOrder<*>? = null, continuation: OrderJournal.Ticket? = null,
        protectedFolder: Path? = null, modelCheck: Boolean = false,
        success: (T) -> String
    ) {
        val alternativeFolder = alternative
        val worker = ChainProcess(continuation = continuation)
        active = worker
        updateModelButton()
        field.isEnabled = false
        send.isEnabled = false
        reset.text = "Остановить"
        save.isEnabled = false
        status.text = title
        object : SwingWorker<T, Unit>() {
            override fun doInBackground(): T {
                if (approval == null) return run(worker)
                val book = try {
                    alternativeFolder?.let { OrderJournal.selected(it, protectedFolder) } ?: journal()
                } catch (e: Exception) { throw JournalFailure(e) }
                return worker.recorded(book, approval) { run(worker) }
            }
            override fun done() {
                if (active !== worker) return
                active = null
                val message = try {
                    val result = get()
                    if (approval?.kind?.delivery == true)
                        pendingTicket = checkNotNull(worker.ticket)
                    success(result)
                } catch (e: java.util.concurrent.ExecutionException) {
                    if (e.cause is LocalWeights.AdapterSelected)
                        "Это накладка LoRA. Выбери основной файл модели. Предыдущий выбор сохранён."
                    else if (modelCheck)
                        "Не смог сверить модель. Проверь, что GGUF доступен локально, файл цел и профиль доступен. " +
                            "Если менял модель, выбери её заново. Движок не запускал."
                    else if (e.cause is JournalFailure && approval != null && worker.ticket == null) {
                        // Only before the first admission. Reuse the same permit and its original deadline.
                        val fallback = chooseJournal(saveReceipt = true)
                        if (fallback != null) {
                            alternative = fallback
                            work(title, run, approval, protectedFolder = protectedFolder, success = success)
                            return
                        }
                        "Квитанция не создана. Расчёт не запускал. План снят."
                    } else if (e.cause is FalconStop)
                        (e.cause as FalconStop).explanation + " Повтора не будет."
                    else if (e.cause is ControlMismatch)
                        "Программу не выдал. " + OrderJournal.StopCause.CONTROL.advice
                    else if (e.cause is OriginalMismatch && ready != null) {
                        "Проверенную копию оставил в этом окне. Восстанови исходную версию в прежней папке " +
                            "и снова нажми «Сохранить программу…». Перед выдачей сверю оригинал. Расчёт повторять не буду."
                    } else if (e.cause is OriginalMismatch) OrderJournal.StopCause.SOURCE.advice
                    else if (e.cause is SeriesTimeout) OrderJournal.StopCause.LIMIT.advice
                    else if (title == "Сверяю квитанцию и исходники")
                        "Не смог подтвердить версию. Укажи целую папку Calculator-… с исходниками и квитанцией."
                    else if (worker.saving) {
                        pendingTicket = null
                        ready = null
                        original = null
                        save.isVisible = false
                        "Итог записи неизвестен. Проверь папку по квитанции. Повтора не будет."
                    } else if (ready != null)
                        "Не удалось сохранить папку. Выбери другое место. Повторять расчёт не нужно."
                    else if (e.cause is ImageMismatch)
                        OrderJournal.StopCause.IMAGE.advice
                    else "Не удалось подтвердить защиту или результат. Расчёт остановлен. Повтора не будет."
                } catch (e: InterruptedException) {
                    Thread.currentThread().interrupt()
                    "Расчёт прерван."
                }
                val number = worker.ticket?.let { "\nНомер заказа — ${it.id}" }.orEmpty()
                val warning = if (worker.journalWarning)
                    "\nНе смог дописать квитанцию. Проверь папку вручную." else ""
                write("Александр", message + number + warning)
                updateModelButton()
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
        val idle = !planning.waiting && !chain.active && !calculator.active
        val query = text.lowercase().trimEnd('.', '?', '!')
        if (idle && query in setOf("проба на rtx", "попробуй модель на rtx", "проверь генерацию на rtx")) {
            offerFalcon()
            return
        }
        if (idle && query in setOf("проверь модель", "какая у тебя модель", "какая модель выбрана", "проверь gguf")) {
            study.leaveTopic()
            work("Сверяю файл модели с сохранённой суммой…", {
                ModelProfile.local().verify(it)
            }, modelCheck = true) { weights ->
                weights?.let { "Файл совпадает с выбранным. " + it.report() }
                    ?: "Скачай GGUF на этот ПК и нажми «Выбрать GGUF…». Для расчётов файл не требуется."
            }
            return
        }
        val fromFolder = query == "квитанции из папки" || query.startsWith("квитанция из папки ")
        val byNumber = query.startsWith("квитанция ") || query.startsWith("покажи квитанцию ")
        if (idle && (query in setOf("последний заказ", "покажи последний заказ", "последняя квитанция") ||
                byNumber || fromFolder)) {
            study.leaveTopic()
            val folder = if (fromFolder) chooseJournal(saveReceipt = false) ?: return else alternative
            work("Читаю квитанцию", {
                try {
                    val book = folder?.let { OrderJournal.selected(it) } ?: journal()
                    if (byNumber)
                        book.describe(query.substringAfterLast(' ')) else book.last()
                } catch (_: Exception) {
                    "Не смог прочитать квитанцию. Проверь номер и доступ к журналу. Ничего не запускал."
                }
            }) { it }
            return
        }
        if (idle && direction(text) == "review") {
            study.leaveTopic()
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
            study.leaveTopic()
            updateModelButton()
            write("Александр", build.text)
            status.text = if (calculator.active) "Продолжи или напиши «Отмена»" else "Опиши задачу"
            if (build.permit != null) {
                val series = build.run()
                work("Проверяю калькулятор", { series.execute(it) }, build.permit,
                    protectedFolder = build.original?.folder) { result ->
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
        if (idle && next == null && !ChatTaskPlan.applicationRequest(text) && ChatTaskPlan.projectDiscussion(text) == null) {
            when (val turn = study.turn(text)) {
                is WindowStudy.Turn.Say -> {
                    write("Александр", turn.message)
                    return
                }
                is WindowStudy.Turn.Read -> {
                    val folder = alternative
                    work("Местная проверка · ${turn.tool.title}", {
                        study.inspect(turn.tool) { folder?.let { OrderJournal.selected(it) } ?: journal() }
                    }) { result -> study.finish(turn, result) }
                    return
                }
                null -> Unit
            }
        } else study.leaveTopic()
        write("Александр", next?.text ?: planning.turn(text))
        updateModelButton()
        next?.confirmed?.let {
            val permit = it
            work("Песочница проверяет расчёт", { it.execute(permit) }, permit) { result ->
                "Получилось $result. Моя проверка и Песочница дали одинаковый ответ."
            }
            return
        }
        status.text = if (planning.waiting || chain.active) "Уточни условие или напиши «Отмена»" else "Опиши задачу"
        field.requestFocusInWindow()
    }
}

private fun smokeTest() {
    checkWindowCycle()
    checkOrderSteps()
    checkJournal()
    checkModelProfile()
    checkFalconOrder()
    checkWindowStudy()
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
    val panel = Window { error("No live journal during a preview") }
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
    for (line in listOf("Сделай калькулятор", "цена количество доставка", "0 0 0 = 0", "",
            "0", "0", "Исправить 2", "11", "7 4 1 = 29", "")) {
        panel.field.text = line
        panel.field.postActionEvent()
    }
    check("Вернулся к вопросу" in panel.log.text && "План калькулятора" in panel.log.text)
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
}

/** Exercise the real asynchronous window without reading or writing the owner's profile. */
private fun checkStudyWindow() {
    val directory = java.nio.file.Files.createTempDirectory("study-window-").toRealPath()
    try {
        val book = OrderJournal(directory)
        val ticket = book.begin(OrderJournal.Kind.REPAIR)
        ticket.append("RUN")
        ticket.append("REPRODUCED")
        ticket.append("RUN")
        ticket.append("STOP", cause = OrderJournal.StopCause.CONTROL)
        val reads = java.util.concurrent.atomic.AtomicInteger()
        lateinit var panel: Window
        SwingUtilities.invokeAndWait { panel = Window { reads.incrementAndGet(); book } }
        fun turn(text: String): String {
            val returned = java.util.concurrent.CountDownLatch(1)
            var offset = 0
            SwingUtilities.invokeAndWait {
                offset = panel.log.document.length
                panel.field.text = text
                panel.field.postActionEvent()
                if (panel.send.isEnabled) returned.countDown()
                else panel.send.addPropertyChangeListener("enabled") {
                    if (it.newValue == true) returned.countDown()
                }
            }
            check(returned.await(10, java.util.concurrent.TimeUnit.SECONDS))
            var result = ""
            SwingUtilities.invokeAndWait { result = panel.log.text.substring(offset) }
            return result
        }
        check("292" in turn("Исследуй себя"))
        check("на связи" in turn("Ты на связи?"))
        check(reads.get() == 0)
        val initiative = turn("Кузница снова зависла.")
        check("своей инициативе" in initiative && "Контроль не сошёлся" in initiative)
        check("расхождение воспроизведено" in initiative)
        check("Учту" in turn("Полезно"))
        turn("Кузница опять зависла.")
        check(reads.get() == 1)
        val last = turn("Последний заказ")
        check(ticket.id in last && "Контроль не сошёлся" in last)
        check(reads.get() == 2 && java.nio.file.Files.list(directory).use { it.count() } == 1L)
    } finally {
        java.nio.file.Files.list(directory).use { files -> files.forEach { java.nio.file.Files.delete(it) } }
        java.nio.file.Files.delete(directory)
    }
}

fun main(args: Array<String>) {
    if (args.contentEquals(arrayOf("--check"))) {
        System.setProperty("java.awt.headless", "true")
        SwingUtilities.invokeAndWait { smokeTest() }
        checkStudyWindow()
        println("ALEXANDER-PLAN-OK")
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
            val temp = java.nio.file.Files.createTempDirectory("check-chain-").toRealPath()
            try {
                val worker = ChainProcess()
                val book = OrderJournal(temp)
                check(worker.recorded(book, plan) { worker.execute(plan) } == 26)
                check("проверен" in book.describe(plan.id))
            } finally {
                java.nio.file.Files.deleteIfExists(temp.resolve("${plan.id}.jsonl"))
                java.nio.file.Files.deleteIfExists(temp)
            }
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
            val parent = java.nio.file.Path.of(args[1])
            val book = OrderJournal(parent.resolve("journal"))
            val approval = sampleCalculator(twoRows = true)
            val result = worker.recorded(book, approval) { worker.execute(approval) }
            val key = checkNotNull(worker.ticket).id
            val folder = Delivery.save(result, parent, ChainProcess(continuation = worker.ticket))
            check("выдана" in book.describe(key) && folder.toString() in book.describe(key))
            checkRepair(folder, parent, book)
        } catch (e: Exception) {
            kotlin.system.exitProcess(4)
        }
        return
    }
    require(args.isEmpty())
    SwingUtilities.invokeLater {
        val revision = System.getProperty("alexander.core")?.takeIf { it.matches(Regex("[a-f0-9]{40}")) }
        val version = revision?.let { " · ядро " + it.take(8) }.orEmpty()
        val window = JFrame("Александр · Кузница$version")
        val content = Window { OrderJournal.profile() }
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
