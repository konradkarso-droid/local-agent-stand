package com.uroboros.will.tasks

import java.awt.*
import java.awt.geom.Path2D
import javax.swing.*
import javax.swing.border.EmptyBorder
import kotlin.math.ceil

internal fun face(size: Int, bold: Boolean = false) =
    Font(if (System.getProperty("os.name").startsWith("Windows")) "Segoe UI" else "Dialog",
        if (bold) Font.BOLD else Font.PLAIN, size)

internal class Skin {
    var dark = false
    var english = false
    fun t(ru: String, en: String) = if (english) en else ru
    private fun tone(day: Int, night: Int) = Color(if (dark) night else day)
    var transparency = 16
        set(value) { field = value.coerceIn(0, 28) }
    val ground get() = tone(0xBCEFF8, 0x082432)
    val panel get() = tone(0xEFFCFF, 0x062233)
    val ink get() = tone(0x10394A, 0xFFFFFF)
    val muted get() = tone(0x285667, 0xC0E4EB)
    val line get() = tone(0x559CAE, 0x467988)
    val mint = Color(0x88FEF1)
    val accent get() = tone(0x006674, 0x70F4E6)
    val bright get() = tone(0x005965, 0xA8FFF3)
    val sun = Color(0xFFDE68)
    val amber = Color(0xFFAC50)
    val coral = Color(0xFF8272)
    val active get() = if (dark) amber else Color(0x913C00)
    val waiting get() = if (dark) sun else Color(0x795200)
    val stopped get() = if (dark) coral else Color(0xA92B27)

    fun surface(kind: Surface) = when (kind) {
        Surface.CHAT -> tone(0x004C61, 0x062738) to tone(0x073853, 0x03182D)
        Surface.CODE -> tone(0x082B40, 0x041725) to tone(0x041F36, 0x031121)
        Surface.PANEL -> tone(0xF5FFFF, 0x093346) to tone(0xDBF8FC, 0x071F33)
        Surface.ENTRY -> tone(0xFFFFFF, 0x072539) to tone(0xEAFFFF, 0x061C2E)
    }

    // The light backdrop needs a denser tint underneath white text.
    fun opacity(kind: Surface): Int {
        val percent = when {
            kind == Surface.CODE -> transparency * 8 / 28
            !dark && kind == Surface.CHAT -> transparency * 17 / 28
            else -> transparency
        }
        return 255 - percent * 255 / 100
    }

    fun clearPane(pane: JScrollPane) {
        pane.isOpaque = false
        pane.viewport.isOpaque = false
        (pane.viewport.view as JComponent).isOpaque = false
        pane.viewport.scrollMode = JViewport.SIMPLE_SCROLL_MODE
        pane.border = null
        scrollbar(pane)
    }

    fun scrollbar(pane: JScrollPane) {
        pane.verticalScrollBar.apply {
            isOpaque = false
            preferredSize = Dimension(9, 0)
            setUI(object : javax.swing.plaf.basic.BasicScrollBarUI() {
                override fun createDecreaseButton(orientation: Int) = JButton().apply { preferredSize = Dimension() }
                override fun createIncreaseButton(orientation: Int) = createDecreaseButton(orientation)
                override fun configureScrollBarColors() {
                    thumbColor = line
                    trackColor = panel
                }
                override fun paintTrack(g: Graphics, c: JComponent, r: Rectangle) = Unit
                override fun paintThumb(g: Graphics, c: JComponent, r: Rectangle) {
                    g.color = if (isThumbRollover) Color(0x3CCAC4) else Color(0x52B9C1)
                    g.fillRoundRect(r.x + 1, r.y + 1, 6, r.height - 2, 6, 6)
                }
            })
        }
    }
    fun text(c: javax.swing.text.JTextComponent, onDeep: Boolean = false) {
        c.foreground = if (onDeep) Color.WHITE else ink
        c.background = panel
        c.caretColor = accent
        c.selectionColor = if (onDeep) mint else accent
        c.selectedTextColor = if (onDeep) Color(0x062535) else panel
    }
    fun button(b: JButton, title: String, primary: Boolean = false) {
        b.setUI(FacetButton(this, primary))
        b.text = title
        b.font = face(13, primary)
        b.isContentAreaFilled = false
        b.isOpaque = false
        b.isRolloverEnabled = true
        b.foreground = if (primary) panel else ink
        b.background = if (primary) accent else panel
        b.border = EmptyBorder(8, 13, 8, 13)
        b.cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR)
    }
}

/** Concentric arcs and radial ticks, drawn at the current display scale. */
internal class Mark(private val skin: Skin) : JComponent() {
    init { preferredSize = Dimension(47, 42) }
    override fun paintComponent(g: Graphics) {
        val pen = g.create() as Graphics2D
        pen.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
        pen.translate(21, height / 2)
        pen.color = skin.accent
        pen.stroke = BasicStroke(1.6f)
        repeat(3) { pen.drawArc(-18,-18,36,36, 90 + 120 * it, 105) }
        pen.drawOval(-13, -13, 26, 26)
        pen.fillPolygon(intArrayOf(0, 8, 0, -8), intArrayOf(-10, 5, 1, 5), 4)
        pen.color = skin.waiting
        repeat(3) {
            pen.drawLine(0, 9, 0, 19)
            pen.rotate(Math.PI * 2 / 3)
        }
        pen.dispose()
    }
}

internal fun flat(layout: LayoutManager) = JPanel(layout).apply { isOpaque = false }

internal class Workspace(val skin: Skin, val log: JTextPane) : JPanel(BorderLayout(0, 10)) {
    val pace = Pace()
    var view: BuildView? = null
        private set
    private val map = Glass(skin, BorderLayout(0, 7))
    private val summary = JLabel()
    private val hint = JLabel()
    private val track = flat(GridLayout(1, 0, 4, 0))
    private val cards = flat(GridLayout(1, 0, 10, 0))
    private val scroll = JScrollPane(log)
    private val detail = Glass(skin, BorderLayout(0, 7))
    private val heading = JLabel()
    private val note = JTextArea()
    private val description = JScrollPane(note).apply { border = null }
    internal val source = SourcePane()
    private val code = JScrollPane(source)
    private val explain = JButton()
    private val close = JButton()
    private val lang = JButton()
    private val files = flat(GridLayout(1, 3, 5, 0))
    private val sections = listOf("Main", "Calculation", "Parts")
    private var file = 1
    private var python = false
    private var expanded = false
    private var chosen: Stage? = null
    private var sources = emptyMap<String, String>()
    private var focusTerm: String? = null
    private val graph = FormulaMap(skin) { section, term ->
        file = section
        focusTerm = term
        expanded = true
        describe()
    }
    private val clock = Timer(250) { tick() }

    init {
        isOpaque = false
        scroll.verticalScrollBar.unitIncrement = 18
        cards.add(Glass(skin, BorderLayout(), Surface.CHAT).apply {
            border = EmptyBorder(3, 5, 6, 6)
            add(scroll)
        })
        add(cards)
        map.border = EmptyBorder(12, 16, 12, 16)
        map.add(flat(BorderLayout()).apply {
            add(summary)
            add(hint, BorderLayout.EAST)
        }, BorderLayout.NORTH)
        map.add(track)
        map.isVisible = false
        add(map, BorderLayout.NORTH)
        heading.font = face(15, true)
        detail.border = EmptyBorder(10, 12, 10, 12)
        detail.add(flat(BorderLayout(0, 8)).apply {
            add(flat(BorderLayout()).apply {
                add(heading)
                add(flat(FlowLayout(FlowLayout.RIGHT, 5, 0)).apply { add(lang); add(close) }, BorderLayout.EAST)
            }, BorderLayout.NORTH)
            add(files)
        }, BorderLayout.NORTH)
        source.font = Font(Font.MONOSPACED, Font.PLAIN, 14)
        source.isEditable = false
        source.margin = Insets(12, 12, 12, 12)
        detail.add(object : JPanel(BorderLayout(0, 5)) {
            init {
                isOpaque = false
                add(graph, BorderLayout.NORTH)
                add(Glass(skin, BorderLayout(), Surface.CODE).apply {
                    border = EmptyBorder(3, 3, 4, 5)
                    add(code)
                })
            }

            override fun doLayout() {
                graph.isVisible = view?.rule != null && height >= graph.preferredSize.height + 70
                super.doLayout()
            }
        })
        note.apply {
            isEditable = false
            font = face(14)
            lineWrap = true
            wrapStyleWord = true
            rows = 2
        }
        description.preferredSize = Dimension(50, 57)
        detail.add(flat(BorderLayout(8, 0)).apply {
            add(description)
            add(flat(FlowLayout(FlowLayout.RIGHT, 0, 0)).apply { add(explain) }, BorderLayout.EAST)
        }, BorderLayout.SOUTH)
        explain.addActionListener { expanded = !expanded; describe() }
        close.addActionListener { select(null) }
        lang.addActionListener { python = !python; describe() }
        for (i in sections.indices) files.add(JButton().apply {
            addActionListener { file = i; focusTerm = null; expanded = false; describe() }
        })
    }

    override fun removeNotify() { clock.stop(); super.removeNotify() }

    fun showBuild(next: BuildView?) {
        val changed = view?.rule != next?.rule
        if (changed) {
            focusTerm = null
            sources = next?.rule?.files().orEmpty()
        }
        if (next == null || (next.stage == Stage.INPUT && view?.stage != Stage.INPUT) || (changed && next.rule == null)) {
            chosen = null
            cards.remove(detail)
            python = false
            expanded = false
        }
        view = next
        map.isVisible = next != null
        if (next?.state == BuildView.State.ACTIVE) clock.start() else clock.stop()
        refresh()
    }

    private fun tick() {
        val reading = pace.read() ?: return
        val current = view ?: return
        if (current.state != BuildView.State.ACTIVE) return
        if (reading.step != current.stage) {
            view = current.copy(stage = reading.step)
            refresh()
        } else caption()
    }

    fun select(stage: Stage?) {
        focusTerm = null
        chosen = stage
        expanded = false
        if (stage == null) {
            cards.remove(detail)
            log.requestFocusInWindow()
        } else {
            file = when (stage) { Stage.INPUT -> 0; Stage.RUN -> 2; else -> 1 }
            if (detail.parent == null) cards.add(detail)
        }
        refresh()
    }

    private fun caption() = with(skin) {
        val v = view ?: return
        val name = t(v.stage.ru, v.stage.en)
        val label = when (v.state) {
            BuildView.State.DONE -> t("Программа сохранена", "Program saved")
            BuildView.State.STOP -> t("Остановка · $name", "Stopped · $name")
            BuildView.State.ACTIVE -> {
                val r = pace.read()
                val seconds = (r?.elapsed ?: 0) / 1_000_000_000
                val eta = r?.remaining?.let { ceil(it / 1e9).toLong() }
                val end = if (v.stage == Stage.SAVE) t("до выдачи", "to delivery") else t("до сверки", "to verification")
                if (eta != null) "$name   ·   ≈ $eta " + t("с", "s") + " $end"
                else if (r?.overdue == true) "$name   ·   $seconds " + t("с · дольше обычного", "s · longer than usual")
                else "$name   ·   $seconds " + t("с · пока без прогноза", "s · no estimate yet")
            }
            BuildView.State.WAIT -> when {
                v.stage == Stage.SAVE -> t("Проверено · выберите папку", "Verified · choose a folder")
                v.reason == "CONTROL" -> t("Жду контрольный пример", "Waiting for a test case")
                v.reason == "CONFIRM" -> t("Жду подтверждения", "Awaiting confirmation")
                v.reason == "CONFLICT" -> t("Нужно уточнить условие", "Clarify the changed condition")
                else -> t("Жду данные · $name", "Waiting for input · $name")
            }
        }
        summary.text = t("Калькулятор", "Calculator") + "   /   " + label
        summary.toolTipText = label
    }

    fun refresh() = with(skin) {
        listOf(scroll, code, description).forEach { clearPane(it) }
        text(log, onDeep = true)
        text(source, onDeep = true)
        text(note)
        note.foreground = muted
        summary.foreground = ink
        summary.font = face(15, true)
        hint.foreground = muted
        hint.font = face(13)
        hint.text = t("Выберите этап для разбора", "Select a stage to inspect")
        track.removeAll()
        val v = view
        if (v != null) {
            caption()
            for (step in v.route) {
                val completed = step < v.stage || v.state == BuildView.State.DONE
                val title = t(step.ru, step.en)
                val state = when {
                    completed -> t("готово", "done")
                    step > v.stage -> t("в очереди", "queued")
                    v.state == BuildView.State.STOP -> t("остановлено", "stopped")
                    v.state == BuildView.State.WAIT -> t("ожидание", "waiting")
                    else -> t("в работе", "active")
                }
                val (tint, band) = when {
                    completed -> accent to if (dark) accent else Color(0x00A7AF)
                    step > v.stage -> muted to line.alpha(125)
                    v.state == BuildView.State.STOP -> stopped to Color(0xFF685A)
                    v.state == BuildView.State.WAIT -> waiting to Color(0xFFCB35)
                    else -> active to Color(0xFF902C)
                }
                val slot = object : JButton(title) {
                    override fun paintComponent(g: Graphics) {
                        val pen = g.create() as Graphics2D
                        pen.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
                        val w = width.toDouble()
                        val h = height.toDouble()
                        val selected = chosen == step || model.isRollover || hasFocus()
                        if (selected) {
                            pen.color = accent.alpha(28)
                            pen.fillRect(0, 0, width, height)
                            pen.color = accent
                            pen.drawLine(1, 0, width-1, 0)
                        }
                        val strip = Path2D.Double().apply {
                            moveTo(0.0, h); lineTo(5.0, h-9); lineTo(w, h-9); lineTo(w-5, h); closePath()
                        }
                        pen.color = band
                        pen.fill(strip)
                        pen.clip(strip)
                        pen.color = Color(0x083041)
                        if (completed) {
                            pen.stroke = BasicStroke(1.5f)
                            pen.drawLine(10, height-5, 12, height-3)
                            pen.drawLine(12, height-3, 16, height-7)
                        } else if (step == v.stage) {
                            for (i in 8 until width-3 step 10) pen.drawLine(i, height, i+5, height-9)
                        }
                        pen.dispose()
                        super.paintComponent(g)
                    }
                }
                slot.isContentAreaFilled = false
                slot.isOpaque = false
                slot.isRolloverEnabled = true
                slot.foreground = tint
                slot.font = face(13, step == v.stage || step == chosen)
                slot.border = EmptyBorder(7, 0, 16, 0)
                slot.toolTipText = "$title · $state"
                slot.accessibleContext.accessibleName = slot.toolTipText
                slot.cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR)
                slot.addActionListener { select(if (chosen == step) null else step) }
                track.add(slot)
            }
            if (chosen != null) {
                graph.bind(v)
                describe()
            }
        }
        revalidate()
        repaint()
    }

    private fun describe() = with(skin) {
        val v = view ?: return
        val step = chosen ?: return
        heading.text = t(step.ru, step.en)
        heading.foreground = accent
        button(close, "×")
        close.toolTipText = t("Закрыть", "Close inspector")
        close.accessibleContext.accessibleName = close.toolTipText
        button(lang, if (python) "Kotlin" else "Python")
        button(explain, if (expanded) t("Свернуть", "Hide") else t("Объяснить", "Explain"))
        for (i in sections.indices) {
            val b = files.getComponent(i) as JButton
            button(b, sections[i], i == file)
            b.border = EmptyBorder(7, 1, 7, 1)
        }
        val available = v.rule != null
        files.isVisible = available
        lang.isVisible = available
        val path = if (python) "python/${sections[file].lowercase()}.py" else "kotlin/${sections[file]}.kt"
        val formula = v.rule?.format(v.labels).orEmpty()
        val shown = if (available) (if (python) "# " else "// ") + path + "\n" + sources.getValue(path)
            else t("Исходники появятся после выбора формулы.", "Source appears once a formula has been selected.")
        source.showCode(shown, skin)
        val purpose = when (step) {
            Stage.INPUT -> t("Порядок входов", "Input order") + " · " + v.labels.joinToString()
            Stage.RULE -> t("Формула из открытых примеров", "Rule from open examples")
            Stage.PLAN -> t("Контроль отделён от подбора. Запуск требует согласия.", "Tests are held out. Running requires approval.")
            Stage.REPLAY -> t("Сначала проверяем ошибку старой версии.", "Reproduce the original failure first.")
            Stage.GATE -> t("Проверяем файлы Песочницы перед запуском.", "Verify the Sandbox files before running.")
            Stage.RUN -> t("Песочница получает входы без ожидаемых ответов.", "The Sandbox receives inputs without expected answers.")
            Stage.CHECK -> t("Сверяем ответы Песочницы, Kotlin и контроль.", "Compare Sandbox, Kotlin and held-out results.")
            Stage.SAVE -> t("В папку войдут программа, исходники и квитанция.", "Delivery includes the program, source and receipt.")
        }
        val selected = focusTerm
        note.text = when {
            expanded && selected != null -> when (file) {
                0 -> t("Вход №", "Input #") + (v.labels.indexOf(selected) + 1) + " · " + selected +
                    t(". Целое число от −100 до 100.", ". Integer from −100 to 100.")
                1 -> t("Результат расчёта · ", "Result · ") + selected
                else -> t("Промежуточное значение · ", "Intermediate value · ") + selected +
                    t(". Передаётся в следующую операцию.", ". Passed to the next operation.")
            }
            v.state == BuildView.State.STOP && step == v.stage && !expanded -> v.reason
            expanded && available -> when (file) {
                0 -> t("Main проверяет целые числа от −100 до 100 и передаёт их в calculate в порядке ", "Main checks integers from −100 to 100 and calls calculate in order ") + v.labels.joinToString()
                1 -> t("Calculation связывает входы ", "Calculation maps inputs ") + v.labels.joinToString() +
                    t(" с операциями из Parts. Сначала вычисляются внутренние скобки.", " to operations in Parts. Inner parentheses are evaluated first.")
                else -> t("Parts содержит только нужные для этой формулы арифметические операции.", "Parts contains the arithmetic used by this formula.")
            } + "\n" + formula
            expanded -> t("Две доски сверяют открытые примеры и запрашивают уточнение, если решений несколько.", "Two boards compare open cases and ask for details if several rules fit.")
            else -> listOf(purpose, formula, if (python) t("Python — исходник для чтения, без запуска.", "Python source only, not executed.") else "").filter { it.isNotBlank() }.joinToString("\n")
        }
        note.caretPosition = 0
    }
}

/** The same term tree used by the forward and reverse checks, without test cases. */
internal class FormulaMap(private val skin: Skin, private val inspect: (Int, String) -> Unit) : JPanel(null) {
    private data class Point(val level: Int, val row: Double, val button: JButton)
    private val points = mutableListOf<Point>()
    private val edges = mutableListOf<Pair<Point, Point>>()
    private var count = 0

    fun bind(v: BuildView) {
        removeAll()
        points.clear()
        edges.clear()
        count = 0
        val root = v.rule?.root ?: return
        fun place(node: Formula.Term): Point {
            val children = listOfNotNull(node.left, node.right).map(::place)
            val level = if (children.isEmpty()) 0 else children.maxOf { it.level } + 1
            val row = if (children.isEmpty()) count++.toDouble() else children.map { it.row }.average()
            val label = when (node.symbol) {
                '*' -> "×"
                '-' -> "−"
                '+' -> "+"
                else -> v.labels[node.symbol - 'a']
            }
            val part = node.format(v.labels)
            val button = JButton(label).apply {
                toolTipText = part
                accessibleContext.accessibleName = part
                cursor = Cursor.getPredefinedCursor(Cursor.HAND_CURSOR)
                skin.button(this, label, node == root)
                border = EmptyBorder(0, 2, 0, 2)
                font = face(if (level == 0) 12 else 15, level > 0)
                addActionListener {
                    inspect(if (level == 0) 0 else if (node == root) 1 else 2, part)
                }
            }
            add(button)
            val point = Point(level, row, button)
            points.add(point)
            children.forEach { edges.add(it to point) }
            return point
        }
        place(root)
        preferredSize = Dimension(0, 25 * count + 6)
        isOpaque = false
    }

    override fun doLayout() {
        val depth = points.lastOrNull()?.level ?: return
        val label = (width / 3).coerceIn(56, 150)
        for ((level, row, button) in points) {
            val left = if (level == 0) 0 else label + (width - label) * level / depth - 32
            button.setBounds(left, ((row + 0.5) * height / count).toInt() - 11,
                if (level == 0) label else 32, 22)
        }
    }

    override fun paintComponent(g: Graphics) {
        super.paintComponent(g)
        val pen = g.create() as Graphics2D
        pen.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
        pen.stroke = BasicStroke(1.4f)
        for ((from, to) in edges) {
            val a = from.button
            val b = to.button
            val x = a.x + a.width
            val y = a.y + a.height / 2
            val end = b.y + b.height / 2
            val mid = (x + b.x) / 2
            pen.color = skin.accent
            pen.drawPolyline(intArrayOf(x, mid - 10, mid + 10, b.x), intArrayOf(y, y, end, end), 4)
            pen.color = skin.accent
            pen.fillOval(x + 4, y - 2, 4, 4)
        }
        pen.dispose()
    }
}
