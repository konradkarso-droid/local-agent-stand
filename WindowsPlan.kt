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
internal class Planning(private val clock: () -> Long = System::nanoTime) {
    private var stock: StockOrder? = null
    private var shown = 0L
    private val session = ForgeDialogue()
    private var detail = false

    fun clear() {
        session.clear()
        stock = null
        detail = false
    }

    fun turn(text: String, launch: (ConfirmedOrder<VerifiedStock>) -> Unit): String {
        stock?.let { order ->
            clear()
            if (text.equals("Подтверждаю", ignoreCase = true)) {
                if (clock() - shown !in 0L until java.util.concurrent.TimeUnit.MINUTES.toNanos(5))
                    return "Время подтверждения истекло. Запуск отменён."
                launch(ConfirmedOrder.fromDialog(order))
                return "Проверяю журнал на отдельной копии."
            }
            if (!ChatTaskPlan.applicationRequest(text) && ChatTaskPlan.projectDiscussion(text) == null)
                return "Снял план журнала. Проверку не запускал."
        }
        if (text.lowercase().trimEnd('.', '!') in setOf("стоп", "отмени", "отмена", "не надо", "нет")) {
            clear()
            return "Остановился. Можно начать новую задачу."
        }
        if (text.length > 1600 || text.any { it.isISOControl() }) {
            return "Пришли одну реплику до 1600 знаков. Уточнения можно добавить следующим сообщением."
        }
        ChatTaskPlan.projectDiscussion(text)?.let {
            clear()
            return ApplicationPlan.design(it, lexicon = ProjectWords()).describe()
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
        reply.stockExample?.let { example ->
            val order = try { StockOrder(example) } catch (_: IllegalArgumentException) {
                return reply.message + "\nДля выдачи нужны 1–9 ненулевых движений в пределах целых чисел " +
                    "до 2 147 483 647 и итог меньше этого предела. Оставил план без запуска."
            }
            stock = order
            shown = clock()
            return reply.message + "\n\n" + order.prompt
        }
        return reply.message
    }

    val waiting get() = detail || stock != null
}

internal class Window(private val journal: () -> OrderJournal) : JPanel(BorderLayout(0, 12)) {
    val skin = Skin()
    private val brand = JLabel()
    private val subtitle = JLabel()
    private val footer = JLabel()
    val language = JButton()
    val theme = JButton()
    val tools = JButton()
    private val memory = MemoryWizard()
    private val history = mutableListOf<Pair<String, String>>()
    private fun t(ru: String, en: String) = skin.t(ru, en)
    val log = JTextPane()
    val workspace = Workspace(skin, log)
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
    private var offer: OpenExamples? = null
    private val save = JButton("Сохранить…").apply { isVisible = false }
    private var ready: VerifiedProduct? = null
    private var original: Original? = null
    @Volatile private var generation = 0L
    private var active: ChainProcess? = null
    private var pendingTicket: OrderJournal.Ticket? = null
    private var alternative: Path? = null

    internal fun settingsMenu(): JPopupMenu {
        val menu = JPopupMenu()
        fun item(name: String, enabled: Boolean, action: () -> Unit) {
            menu.add(JMenuItem(name).apply {
                isEnabled = enabled
                addActionListener { action() }
            })
        }
        item(t("Память телефона…", "Phone memory…"), active == null) { memory.open(this, skin) }
        item(model.text, model.isEnabled) { model.doClick() }
        item(probe.text, probe.isEnabled) { probe.doClick() }
        val opacity = JMenu(t("Прозрачность панелей", "Panel transparency"))
        val group = ButtonGroup()
        for ((amount, name) in listOf(0 to t("Без прозрачности", "Opaque"),
                16 to t("Умеренная", "Medium"), 28 to t("Повышенная", "High"))) {
            val option = JRadioButtonMenuItem(name, skin.transparency == amount)
            option.addActionListener {
                skin.transparency = amount
                repaint()
            }
            group.add(option)
            opacity.add(option)
        }
        menu.add(opacity)
        skin.styleMenu(opacity.popupMenu)
        skin.styleMenu(menu)
        return menu
    }

    override fun paintComponent(g: Graphics) {
        super.paintComponent(g)
        skin.backdrop(g, width, height)
    }

    private fun chooseJournal(saveReceipt: Boolean): Path? {
        val chooser = JFileChooser().apply {
            fileSelectionMode = JFileChooser.DIRECTORIES_ONLY
            dialogTitle = if (saveReceipt) t("Журнал недоступен. Где сохранить квитанции до закрытия окна?", "Journal unavailable. Where should receipts go during this session?")
                else t("Выбери папку с квитанциями Alexander-orders", "Select the Alexander-orders receipt folder")
        }
        val confirm = if (saveReceipt) t("Сохранять здесь", "Save here") else t("Читать здесь", "Read here")
        return if (chooser.showDialog(this, confirm) == JFileChooser.APPROVE_OPTION)
            chooser.selectedFile.toPath() else null
    }

    init {
        border = EmptyBorder(15, 20, 13, 20)
        preferredSize = Dimension(1080, 720)
        val top = flat(BorderLayout(8, 0))
        top.add(Mark(skin), BorderLayout.WEST)
        top.add(flat(GridLayout(2, 1)).apply { add(brand); add(subtitle) })
        top.add(flat(FlowLayout(FlowLayout.RIGHT, 6, 4)).apply {
            add(save); add(tools); add(language); add(theme); add(reset)
        }, BorderLayout.EAST)
        tools.addActionListener { settingsMenu().show(tools, 0, tools.height) }
        language.addActionListener { skin.english = !skin.english; restyle() }
        theme.addActionListener { skin.dark = !skin.dark; restyle() }
        probe.addActionListener { offerFalcon() }
        model.addActionListener {
            if (active != null || ready != null || chain.active || calculator.active || planning.waiting) return@addActionListener
            val chooser = JFileChooser().apply {
                fileSelectionMode = JFileChooser.FILES_ONLY
                dialogTitle = t("Выбери скачанный GGUF для Александра и суда", "Select the local GGUF for Alexander and the Court")
                fileFilter = javax.swing.filechooser.FileNameExtensionFilter(t("Модель GGUF", "GGUF model"), "gguf")
                isAcceptAllFileFilterUsed = false
            }
            if (chooser.showDialog(this, t("Выбрать и запомнить", "Select and remember")) == JFileChooser.APPROVE_OPTION) {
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
                dialogTitle = t("Где создать новую папку с программой?", "Where should I create the program folder?")
            }
            if (chooser.showDialog(this, t("Создать здесь", "Create here")) == JFileChooser.APPROVE_OPTION) {
                val path = chooser.selectedFile.toPath()
                val source = original
                work("Готовлю папку программы", { Delivery.save(result, path, it, source) },
                    continuation = checkNotNull(pendingTicket)) { directory ->
                    pendingTicket = null
                    ready = null
                    original = null
                    save.isVisible = false
                    if (result is VerifiedStock) t(
                        "Журнал готов. В папке $directory открой StockJournal.exe. История пустая. " +
                            "Введи начальный остаток через «Приход». При переносе копируй всю папку.",
                        "Open StockJournal.exe in $directory. The journal is empty. Enter your opening balance " +
                            "with «Приход». Move the entire folder to keep your history.")
                    else "Проверил описание в папке. Дополнительный пример сошёлся.\n" +
                    "Калькулятор готов. Открой Calculator.exe в папке $directory. " +
                        "Рядом находятся исходники в sources.zip и квитанция receipt.json. " +
                        "Кнопка «Сохранить расчёт» добавляет запись в историю этой программы." +
                        if (source != null) " У копии своя пустая история. Записи оригинала остались на месте." else ""
                }
            }
        }
        add(top, BorderLayout.NORTH)
        log.isEditable = false
        log.border = EmptyBorder(16, 20, 16, 20)
        add(workspace)
        val bottom = flat(BorderLayout(0, 7))
        status.labelFor = field
        bottom.add(status, BorderLayout.NORTH)
        val row = flat(BorderLayout(8, 0))
        row.add(Glass(skin, BorderLayout(), Surface.ENTRY).apply {
            border = EmptyBorder(1, 2, 1, 2)
            add(field)
        })
        row.add(send, BorderLayout.EAST)
        bottom.add(row)
        bottom.add(footer, BorderLayout.SOUTH)
        add(bottom, BorderLayout.SOUTH)
        field.addActionListener { submit() }
        send.addActionListener { submit() }
        reset.addActionListener { startOver() }
        startOver()
    }

    private fun prompt() = when {
        ready != null -> t("Выбери папку или начни новую задачу", "Choose a folder or start a new task")
        calculator.active || chain.active || planning.waiting ->
            t("Продолжи или напиши «Отмена»", "Continue in Russian or type «Отмена» to cancel")
        else -> t("Опиши задачу", "Describe the task in Russian")
    }

    private fun restyle() = with(skin) {
        background = ground
        brand.text = t("Александр", "Alexander")
        brand.foreground = ink
        brand.font = face(19, true)
        subtitle.text = t("К У З Н И Ц А", "F O R G E")
        subtitle.font = face(11, true)
        subtitle.foreground = accent
        button(language, t("EN", "RU"))
        button(theme, t(if (dark) "Светлая" else "Тёмная", if (dark) "Light" else "Dark"))
        button(tools, t("Меню", "Menu"))
        button(save, t("Сохранить…", "Save…"), true)
        button(reset, if (this@Window.active == null) t("Новая задача", "New task") else t("Остановить", "Stop"))
        button(send, t("Отправить", "Send"), true)
        model.text = t("Выбрать GGUF…", "Choose GGUF…")
        probe.text = t("Проба на RTX", "Test on RTX")
        footer.text = t("Диалог остаётся в этом окне. Запуск модели только с разрешения.",
            "The conversation stays in this window. Project dialogue and reports are in Russian.")
        footer.font = face(12)
        footer.foreground = muted
        status.font = face(14, true)
        status.foreground = accent
        if (this@Window.active == null) status.text = prompt()
        text(field)
        field.font = face(16)
        field.isOpaque = false
        field.border = EmptyBorder(9, 12, 9, 12)
        log.accessibleContext.accessibleName = t("Диалог о проекте", "Project conversation")
        workspace.refresh()
        val pos = log.caretPosition
        log.text = ""
        introduction()
        history.forEach { (who, message) -> render(who, message) }
        log.caretPosition = pos.coerceAtMost(log.document.length)
        val frame = SwingUtilities.getWindowAncestor(this@Window) as? JFrame
        val version = System.getProperty("alexander.core")?.takeIf { it.matches(Regex("[a-f0-9]{40}")) }
        frame?.title = brand.text + t(" · Кузница", " · Forge") + (version?.let { " · " + it.take(8) } ?: "")
        revalidate()
        repaint()
    }

    private fun write(label: String, text: String) {
        history.add(label to text)
        render(label, text)
    }

    private fun render(label: String, text: String) {
        fun append(value: String, heading: Boolean) {
            val attributes = SimpleAttributeSet()
            StyleConstants.setFontFamily(attributes, face(16).family)
            StyleConstants.setFontSize(attributes, if (heading) 14 else 16)
            StyleConstants.setBold(attributes, heading)
            StyleConstants.setForeground(attributes, when {
                !heading -> Color.WHITE
                label == "Вы" -> skin.sun
                else -> skin.mint
            })
            log.styledDocument.insertString(log.document.length, value, attributes)
        }
        val offset = log.document.length
        append((if (label == "Вы") t("Вы", "You") else t("Александр", "Alexander")) + "\n", true)
        append("$text\n\n", false)
        log.caretPosition = offset
    }

    fun cancel(): Boolean {
        if (active?.cancel() == false) return false
        if (active == null) runCatching { pendingTicket?.cancelIfPending() }
        pendingTicket = null
        active = null
        generation++
        workspace.pace.abort()
        workspace.showBuild(null)
        chain.clear()
        calculator.clear()
        offer = null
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
        val plan = if (skin.english) "File — ${saved.path}\nSHA-256 — ${saved.sha256}\n\n" +
            "Verify the file and test «Once upon a time» once in the Sandbox on RTX 3060. " +
            "Up to 8 tokens and two minutes including verification. Temperature may be unavailable. " +
            "Stop on a thermal alarm. No network, retry or chat data. Record duration and token count or stop reason."
        else "Файл — ${saved.path}\nSHA-256 — ${saved.sha256}\n\n" +
            "Сверю файл и проверю один запрос «Once upon a time» в Песочнице.\n" +
            "Только RTX 3060, до 8 токенов и двух минут вместе с проверкой.\n" +
            "Показания температуры могут быть недоступны. При аварийном сигнале остановлюсь.\n" +
            "Без сети и повтора. Переписку модели не передам. Запишу длительность и число токенов или причину остановки."
        val options = arrayOf(t("Запустить один раз", "Run once"), t("Отмена", "Cancel"))
        val details = JTextArea(plan, 10, 52).apply {
            isEditable = false
            lineWrap = true
            wrapStyleWord = true
            caretPosition = 0
        }
        if (JOptionPane.showOptionDialog(this, JScrollPane(details), t("Проба Falcon-H1 на RTX 3060", "Test Falcon-H1 on RTX 3060"),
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
        updateModelButton()
        send.isEnabled = true
        field.isEnabled = true
        history.clear()
        field.text = ""
        restyle()
        log.caretPosition = 0
        field.requestFocusInWindow()
    }

    private fun introduction() {
        render("Александр", t("Могу собрать калькулятор или складской журнал, обсудить проект и проверить расчёт.",
            "I can build a calculator or stock journal, discuss a project or check a calculation. Try a Russian example.") +
            "\n\n«Сделай мне калькулятор стоимости заказа»\n«Исправь калькулятор»\n" +
            "«Исследуй себя»\n«Создай приложение для учёта материалов на компьютере без сети, запрет ухода в минус, сохранение после перезапуска»\n" +
            "«Умножь число на три, затем прибавь пять»\n\n" +
            t("Перед расчётом покажу план и спрошу разрешение. Итог без повтора — «Последний заказ».",
                "I will ask for approval before running. For a receipt without a rerun, type «Последний заказ»."))
    }

    private fun <T> work(
        title: String, run: (ChainProcess) -> T,
        approval: ConfirmedOrder<*>? = null, continuation: OrderJournal.Ticket? = null,
        protectedFolder: Path? = null, modelCheck: Boolean = false,
        success: (T) -> String
    ) {
        offer = null
        val alternativeFolder = alternative
        val order = approval?.order as? CalculatorOrder
        val saving = continuation != null
        val build = order != null || (saving && continuation?.kind != OrderJournal.Kind.STOCK)
        val pace = workspace.pace
        if (build) {
            val v = if (order != null) BuildView(Stage.GATE, order.labels, order.formula, order.parent != null)
                else checkNotNull(workspace.view)
            pace.begin(v.repair, saving)
            workspace.showBuild(v.copy(stage = checkNotNull(pace.read()).step, state = BuildView.State.ACTIVE))
        }
        val observer = ++generation
        fun record(step: Stage?) = synchronized(pace) {
            if (build && generation == observer) pace.advance(step)
        }
        val worker = ChainProcess(continuation = continuation, onStage = ::record)
        active = worker
        updateModelButton()
        field.isEnabled = false
        send.isEnabled = false
        reset.text = t("Остановить", "Stop")
        save.isEnabled = false
        status.text = title
        object : SwingWorker<T, Unit>() {
            private var audit: OrderJournal.Reading? = null

            override fun doInBackground(): T {
                try {
                    if (approval == null) return run(worker).also { record(null) }
                    val book = try {
                        alternativeFolder?.let { OrderJournal.selected(it, protectedFolder) } ?: journal()
                    } catch (e: Exception) { throw JournalFailure(e) }
                    return worker.recorded(book, approval) { run(worker) }.also { record(null) }
                } finally {
                    if (generation == observer) audit = worker.ticket?.audit()
                }
            }

            override fun done() {
                if (active !== worker) return
                active = null
                val message = try {
                    val result = get()
                    if (approval?.kind?.delivery == true)
                        pendingTicket = checkNotNull(worker.ticket)
                    success(result).also {
                        if (build) {
                            workspace.showBuild(checkNotNull(workspace.view).copy(stage = Stage.SAVE,
                                state = if (saving) BuildView.State.DONE else BuildView.State.WAIT))
                        }
                    }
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
                    else if (e.cause is ControlMismatch) {
                        offer = (e.cause as ControlMismatch).offer
                        val hint = if (offer == null) "" else
                            " Чтобы сохранить открытые примеры, ответь сейчас «Новый заказ с повтором». " +
                            "Задам новый вопрос, затем попрошу отдельный контроль и подтверждение плана."
                        "Программу не выдал. " + OrderJournal.StopCause.CONTROL.advice + hint
                    } else if (e.cause is ExperimentMismatch)
                        OrderJournal.StopCause.EXPERIMENT.advice
                    else if (e.cause is OriginalMismatch && ready != null) {
                        "Проверенную копию оставил в этом окне. Восстанови исходную версию в прежней папке " +
                            "и снова нажми «Сохранить…». Перед выдачей сверю оригинал. Расчёт повторять не буду."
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
                if (build && workspace.view?.state == BuildView.State.ACTIVE) {
                    val v = checkNotNull(workspace.view)
                    workspace.showBuild(v.copy(stage = pace.read()?.step ?: v.stage,
                        state = BuildView.State.STOP, reason = message))
                    pace.abort()
                }
                val number = worker.ticket?.let { "\nНомер заказа — ${it.id}" }.orEmpty()
                val warning = if (worker.journalWarning)
                    "\nНе смог дописать квитанцию. Проверь папку вручную." else ""
                val reviewed = audit?.let { row ->
                    "\n" + study.finishReceipt(WindowStudy.Reading(row.message, row.known))
                }.orEmpty()
                write("Александр", message + number + warning + reviewed)
                updateModelButton()
                save.isEnabled = true
                status.text = prompt()
                reset.text = t("Новая задача", "New task")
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
        val previous = offer
        offer = null
        field.text = ""
        if (text.isNotEmpty()) write("Вы", text.take(1600))
        val idle = !planning.waiting && !chain.active && !calculator.active
        val query = text.lowercase().trimEnd('.', '?', '!')
        if (idle && workspace.view != null) workspace.showBuild(null)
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
            val id = if (byNumber) query.substringAfterLast(' ') else null
            work("Читаю квитанцию", {
                study.receipt(id) { folder?.let { OrderJournal.selected(it) } ?: journal() }
            }, success = study::finishReceipt)
            return
        }
        if (idle && direction(text) == "review") {
            study.leaveTopic()
            val chooser = JFileChooser().apply {
                fileSelectionMode = JFileChooser.DIRECTORIES_ONLY
                dialogTitle = t("Укажи папку выданного калькулятора", "Select a delivered calculator folder")
            }
            if (chooser.showOpenDialog(this) != JFileChooser.APPROVE_OPTION) {
                write("Александр", "Проверка отменена.")
                return
            }
            val path = chooser.selectedFile.toPath()
            work("Сверяю квитанцию и исходники", { Original.read(path) }) { snapshot ->
                calculator.repair(snapshot).text.also { workspace.showBuild(calculator.view()) }
            }
            return
        }
        val build = if (planning.waiting || chain.active) null else calculator.receive(text, previous)
        if (build != null) {
            study.leaveTopic()
            updateModelButton()
            write("Александр", build.text)
            status.text = prompt()
            if (build.permit == null) workspace.showBuild(calculator.view())
            if (build.permit != null) {
                val series = build.run()
                work("Проверяю калькулятор", { series.execute(it) }, build.permit,
                    protectedFolder = build.original?.folder) { result ->
                    original = build.original
                    ready = result
                    save.isVisible = true
                    "Совпали все примеры. Открытых — ${result.examples.size}, контрольных — ${result.controlCount}. " +
                        "\n" + checkNotNull(pendingTicket).experimentReport() + "\n" +
                        "Нажми «Сохранить…» и выбери, где создать папку с калькулятором."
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
        var stock: ConfirmedOrder<VerifiedStock>? = null
        write("Александр", next?.text ?: planning.turn(text) { stock = it })
        stock?.let { permit ->
            work(t("Проверяю складской журнал", "Checking the stock journal"), { it.execute(permit) }, permit) { result ->
                ready = result
                save.isVisible = true
                t("Совпали все движения примера (${result.moves}) и контрольные операции (${result.controls}). " +
                    "Проверил отказ и историю после повторного открытия. Нажми «Сохранить…» и выбери папку.",
                    "All sample and control movements passed, including refusal and reopening. Choose Save… and a folder.")
            }
            return
        }
        updateModelButton()
        next?.confirmed?.let {
            val permit = it
            work("Песочница проверяет расчёт", { it.execute(permit) }, permit) { result ->
                "Получилось $result. Моя проверка и Песочница дали одинаковый ответ."
            }
            return
        }
        status.text = prompt()
        field.requestFocusInWindow()
    }
}

private fun smokeTest() {
    checkPace()
    checkWindowCycle()
    checkOrderSteps()
    checkJournal()
    checkModelProfile()
    checkFalconOrder()
    checkWindowStudy()
    checkCalculator()
    var now = 0L
    val trial = ChainDialog { now }
    val task = "Создай функцию, прибавь 36 в два шага"
    val options = ". Варианты: 18+18 или 12+24"
    val history = ". Прежний выбор: 4+8 вместо 5+7, 6+12 вместо 9+9, 8+16 вместо 7+17, 9+18 вместо 16+11"
    check("подсказка" in checkNotNull(trial.receive(task + options + history)).text)
    check(trial.receive("Отмена")?.confirmed == null && !trial.active)
    for (pair in listOf(options, ". Варианты: 12+24 или 18+18")) {
        val learned = checkNotNull(trial.receive(task + pair + history))
        check(learned.confirmed == null && "прежние примеры" in learned.text)
        val plan = checkNotNull(trial.receive("4"))
        check(plan.confirmed == null && "прибавить 12 → прибавить 24" in plan.text)
        val approved = checkNotNull(trial.receive("Подтверждаю")?.confirmed)
        check(approved.consume() == """["INT1",4,[["ADD",12],["ADD",24]]]""")
        check(!trial.active)
        val neutral = checkNotNull(trial.receive(task + pair))
        check(neutral.confirmed == null && "по величине" in neutral.text)
        check(trial.receive("4")?.confirmed == null)
        val next = checkNotNull(trial.receive("Подтверждаю")?.confirmed)
        check(next.consume() == """["INT1",4,[["ADD",18],["ADD",18]]]""")
    }
    val short = "удвой число, затем прибавь 6"
    val long = "прибавь 1, затем умножь на 2, затем прибавь 4"
    val chainTask = "Создай функцию. Варианты: "
    for (pair in listOf("$short или $long", "$long или $short")) {
        val choice = checkNotNull(trial.receive(chainTask + pair))
        check(choice.confirmed == null && "меньше шагов" in choice.text)
        val plan = checkNotNull(trial.receive("4"))
        check(plan.confirmed == null && "умножить на 2 → прибавить 6" in plan.text)
        val approved = checkNotNull(trial.receive("Подтверждаю")?.confirmed)
        check(approved.consume() == """["INT1",4,[["MULTIPLY",2],["ADD",6]]]""")
    }
    val shifted = "прибавь 1, затем ограничь от 0 до 10"
    val bounded = "ограничь от -1 до 9, затем прибавь 1"
    val difference = checkNotNull(trial.receive(chainTask + "$shifted или $bounded"))
    check("2147483647" in difference.text && !trial.active && trial.receive("Подтверждаю") == null)
    val rare = "умножь на 998, затем ограничь от 0 до 1"
    val opposite = "умножь на -998, затем ограничь от -1 до 0, затем умножь на -1"
    check("первый даёт" in checkNotNull(trial.receive(chainTask + "$rare или $opposite")).text)
    check(!trial.active && trial.receive("Подтверждаю") == null)
    val tail = ", затем ограничь от 0 до 10, затем ограничь от 11 до 12"
    val constant = chainTask + "умножь на 998$tail или умножь на 997$tail"
    check("всегда дают 11" in checkNotNull(trial.receive(constant)).text)
    check(trial.receive("123")?.confirmed == null)
    val agreed = checkNotNull(trial.receive("Подтверждаю")?.confirmed)
    check(agreed.consume() == """["INT1",123,[["MULTIPLY",997],["CLAMP",0,10],["CLAMP",11,12]]]""")
    fun scaled(a: Int, b: Int, c: Int) =
        "умножь на $a, затем умножь на $b, затем умножь на $c, затем ограничь от 0 до 1"
    val fork = chainTask + scaled(950, 950, 950) + " или " + scaled(901, 968, 983)
    check("первый даёт" in checkNotNull(trial.receive(fork)).text)
    check(!trial.active && trial.receive("Подтверждаю") == null)
    check("Не разобрал" in checkNotNull(trial.receive("$task, только по пятницам$options")).text)
    check(!trial.active && trial.receive("Подтверждаю") == null)
    check("другое разложение" in checkNotNull(trial.receive("$task, сначала 17$options")).text)
    check(trial.receive("4")?.confirmed == null)
    val revised = checkNotNull(trial.receive("Подтверждаю")?.confirmed)
    check(revised.consume() == """["INT1",4,[["ADD",17],["ADD",19]]]""")
    check(runCatching { revised.consume() }.isFailure)
    check("копия" in checkNotNull(trial.receive("Восстанови исходник функции, прибавить 36 за два шага")).text)
    check(!trial.active && trial.receive("Подтверждаю") == null)
    check("1 → 3" in checkNotNull(trial.receive("Разбери код: fun f(n: Int): Int = n * 2 + 1")).text)
    check(!trial.active && trial.receive("Подтверждаю") == null)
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
    fun projectTurn(line: String): String {
        panel.field.text = line
        panel.field.postActionEvent()
        return panel.log.text.substringAfterLast("Александр")
    }
    val stockProbe = projectTurn("Создай приложение для учёта материалов на компьютере, " +
        "не допускай ухода в минус, например, было 30, пришло 4, списали 15, осталось 19")
    check("с начальным остатком 11" in stockProbe && "прогноз да, факт да" in stockProbe)
    panel.reset.doClick()
    check("Сколько было" in projectTurn("Создай приложение для учёта материалов на компьютере, " +
        "не допускай ухода в минус, например, пришло 12, списали 5, осталось 17"))
    check("0 + 12 − 5 = 7" in projectTurn("0"))
    val corrected = projectTurn("Осталось 7")
    check("При остатке 7 запросить списание 8" in corrected && "17" !in corrected)
    panel.reset.doClick()
    check("Расчёт стоимости" in projectTurn("Создай приложение для расчёта стоимости по цене и количеству"))
    check("31 × 5 = 155" in projectTurn("Например, количество пять, цена 31, итог 156"))
    check("Твой пример" in projectTurn("Итог 155"))
    panel.reset.doClick()
    check("Расчёт расстояния" in projectTurn("Создай приложение для расчёта расстояния по скорости и времени"))
    check("значение у поля" in projectTurn("Например, путь 122 км, скорость 61 км/ч"))
    check("Твой пример" in projectTurn("Два"))
    panel.reset.doClick()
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
    for (line in listOf("Сделай калькулятор", "цена количество доставка; скидка 4 если цена ≥ 10 и количество ≥ 3",
            "12 3 5 = 37", "6 2 8 = 20", "")) {
        panel.field.text = line
        panel.field.postActionEvent()
    }
    check("Контроль 1 из 4" in panel.log.text)
    val discountMap = FormulaMap(panel.skin) { file, part ->
        check(file == 1 && "цена ≥ 10 и количество ≥ 3" in part)
    }
    discountMap.bind(checkNotNull(panel.workspace.view))
    discountMap.components.filterIsInstance<JButton>().single { it.text == "Скидка" }.doClick()
    panel.field.text = "Отмена"
    panel.field.postActionEvent()
    check("Заказ отменён" in panel.log.text && panel.workspace.view == null)
    panel.reset.doClick()
    for (line in listOf("Сделай калькулятор", "цена количество доставка", "12 3 5 = 41", "6 2 8 = 20", "", "7 4 1 = 29", "")) {
        panel.field.text = line
        panel.field.postActionEvent()
    }
    check("План калькулятора" in panel.log.text)
    check(panel.workspace.view?.stage == Stage.PLAN)
    val map = FormulaMap(panel.skin) { file, part ->
        check(file == 2 && part == "(цена * количество)")
    }
    map.bind(checkNotNull(panel.workspace.view))
    check(map.componentCount == 5)
    map.components.filterIsInstance<JButton>().single { it.text == "×" }.doClick()
    panel.workspace.select(Stage.RULE)
    val visible = panel.log.text
    val code = panel.workspace.source
    val kotlin = checkNotNull(panel.workspace.view?.rule).files().getValue("kotlin/Calculation.kt")
    check(code.text == "// kotlin/Calculation.kt\n" + kotlin && !code.isEditable)
    val pos = code.text.indexOf("calculate(")
    check(pos >= 0)
    code.select(pos, pos + "calculate".length)
    check(StyleConstants.getForeground(code.styledDocument.getCharacterElement(pos).attributes) == panel.skin.amber)
    panel.theme.doClick()
    check(code.selectedText == "calculate" && panel.workspace.view?.stage == Stage.PLAN)
    check(panel.skin.surface(Surface.CHAT) == panel.skin.surface(Surface.CODE))
    val settings = panel.settingsMenu().components.filterIsInstance<JMenu>().single()
    val levels = settings.menuComponents.filterIsInstance<JRadioButtonMenuItem>()
    check(levels.size == 3 && levels[1].isSelected)
    for (i in listOf(0, 2, 1)) {
        levels[i].doClick(0)
        check(panel.skin.transparency == listOf(0, 16, 28)[i])
        check(panel.skin.opacity(Surface.CHAT) == panel.skin.opacity(Surface.CODE))
    }
    check(code.foreground == Color.WHITE && panel.log.foreground == Color.WHITE)
    check(panel.log.text == visible && panel.skin.dark)
    panel.language.doClick()
    check(panel.skin.english && panel.reset.text == "New task" && panel.send.text == "Send" && "План калькулятора" in panel.log.text)
    panel.language.doClick()
    panel.theme.doClick()
    check(panel.skin.surface(Surface.CHAT) != panel.skin.surface(Surface.CODE))
    check(code.selectedText == "calculate" && code.text.endsWith(kotlin))
    panel.workspace.select(null)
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
        val self = turn("Исследуй себя")
        check("292" in self && "584" in self)
        check("Нижний регистр и замена" in self && "Два списания" in self &&
            "Приход и списание" in self && "разница величин" in self)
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
        check("Учту" in turn("Не помогло"))
        SwingUtilities.invokeAndWait { panel.reset.doClick(0) }
        check("не помогло (−1)" in turn("Проверь любопытство"))
        turn("Кузница снова зависла.")
        check(reads.get() == 2)
        check(ticket.id in turn("Квитанция ${ticket.id}"))
        check("Учту" in turn("Полезно"))
        SwingUtilities.invokeAndWait { panel.reset.doClick(0) }
        check("своей инициативе" in turn("Кузница зависла."))
        check(reads.get() == 4)
        // Число проб из самоисследования может встретиться и внутри номера
        // квитанции. Проверяем ответ отдельно от обоих упоминаний номера.
        val unfinished = book.begin(OrderJournal.Kind.CHAIN, "00000584-0000-4000-8000-000000000001")
        val pending = turn("Квитанция ${unfinished.id}")
        check(unfinished.id in pending && "неизвестен" in pending && "584" !in pending.replace(unfinished.id, ""))
        check("нет подтверждённого итога" in turn("Проверь любопытство"))
        check("Учту" !in turn("Подтверждаю"))
        val count = reads.get()
        turn("Сделай калькулятор")
        turn("Последний заказ")
        turn("Отмена")
        check(reads.get() == count)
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
    if (args.size == 2 && args[0] == "--check-stock") {
        val parent = Path.of(args[1])
        val book = OrderJournal(parent.resolve("journal"))
        val worker = ChainProcess()
        val plan = Planning()
        var permit: ConfirmedOrder<VerifiedStock>? = null
        fun say(text: String) = plan.turn(text) { check(permit == null); permit = it }
        say("Создай приложение для учёта материалов на компьютере без сети, " +
            "приход и списание, остаток, запрет ухода в минус, сохранение после перезапуска")
        say("Например, было 9, попытались списать 11, пришло 8, осталось 6")
        check("Подтверждаю" in say("Осталось 17") && permit == null)
        say("Подтверждаю")
        val approval = checkNotNull(permit)
        val result = worker.recorded(book, approval) { worker.execute(approval) }
        val folder = Delivery.save(result, parent, ChainProcess(continuation = worker.ticket))
        check(folder.toString() in book.describe(approval.id))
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
            fun checkDelivery(name: String, discount: ConfirmedOrder<VerifiedCalculation>) {
                val runner = ChainProcess()
                val checked = runner.recorded(book, discount) { CalculatorRun(discount).execute(runner) }
                val target = java.nio.file.Files.createDirectory(parent.resolve(name))
                val issued = Delivery.save(checked, target, runner)
                check(Original.read(issued).state.formula.plan.descriptor == checked.formula.plan.descriptor)
            }
            checkDelivery("discount", sampleInferredDiscount())
            checkDelivery("range", sampleDeliveryRange())
            checkDelivery("square", sampleRepeat(false))
            checkDelivery("joined", sampleRepeat(true))
        } catch (e: Exception) {
            kotlin.system.exitProcess(4)
        }
        return
    }
    require(args.isEmpty())
    val revision = System.getProperty("alexander.core")?.takeIf { it.matches(Regex("[a-f0-9]{40}")) }
    loadResearch(revision) { OrderJournal.profileRoot() }
    SwingUtilities.invokeLater {
        val version = revision?.let { " · ядро " + it.take(8) }.orEmpty()
        val window = JFrame("Александр · Кузница$version")
        val content = Window { OrderJournal.profile() }
        window.defaultCloseOperation = JFrame.EXIT_ON_CLOSE
        window.addWindowListener(object : WindowAdapter() {
            override fun windowClosing(event: WindowEvent) { content.cancel() }
        })
        window.contentPane = content
        window.minimumSize = Dimension(740, 590)
        window.pack()
        window.setLocationRelativeTo(null)
        window.isVisible = true
        content.field.requestFocusInWindow()
    }
}
