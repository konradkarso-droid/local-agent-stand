package com.uroboros.will.tasks

import java.awt.*
import javax.swing.*
import javax.swing.plaf.basic.BasicButtonUI
import javax.swing.plaf.basic.BasicPopupMenuUI
import javax.swing.plaf.basic.BasicRadioButtonMenuItemUI
import javax.swing.text.SimpleAttributeSet
import javax.swing.text.StyleConstants

internal fun Color.alpha(value: Int) = Color(red, green, blue, value)

private inline fun Graphics.draw(block: Graphics2D.() -> Unit) {
    val pen = create() as Graphics2D
    try {
        pen.setRenderingHint(RenderingHints.KEY_ANTIALIASING, RenderingHints.VALUE_ANTIALIAS_ON)
        pen.block()
    } finally { pen.dispose() }
}

private fun facet(width: Int, height: Int, d: Int): Shape = Polygon(
    intArrayOf(0, width - d, width, width, d, 0), intArrayOf(0, 0, d, height, height, height - d), 6
)

/** One vector drawing for the corner, menu and backdrop. The caller supplies the centre. */
private fun Graphics2D.emblem(radius: Double, main: Color, ticks: Color, weight: Float) = draw {
    val factor = radius / 18.0
    scale(factor, factor)
    color = main
    stroke = BasicStroke((weight / factor).toFloat())
    repeat(3) { drawArc(-18, -18, 36, 36, 90 + 120 * it, 105) }
    drawOval(-13, -13, 26, 26)
    fillPolygon(intArrayOf(0, 8, 0, -8), intArrayOf(-10, 5, 1, 5), 4)
    color = ticks
    repeat(3) {
        drawLine(0, 9, 0, 19)
        rotate(Math.PI * 2 / 3)
    }
}

internal class Mark(private val skin: Skin) : JComponent() {
    init { preferredSize = Dimension(47, 42) }
    override fun paintComponent(g: Graphics) = g.draw {
        translate(21, height / 2)
        emblem(18.0, skin.accent, skin.waiting, 1.6f)
    }
}

/** All translucency is composited inside the window. No capture of the desktop. */
internal fun Skin.backdrop(g: Graphics, width: Int, height: Int, menu: Boolean = false) = g.draw {
    if (width <= 0 || height <= 0) return@draw
    paint = LinearGradientPaint(0f, 0f, width.toFloat(), height.toFloat(),
        floatArrayOf(0f, .52f, 1f),
        if (dark) arrayOf(Color(0x062335), Color(0x073C50), Color(0x07192F))
        else arrayOf(Color(0xE2FCFF), Color(0x76D9ED), Color(0xB7F2F1)))
    fillRect(0, 0, width, height)
    val gleam = if (dark) Color(0x0F95A8) else Color.WHITE
    paint = RadialGradientPaint(width * .86f, height * .32f, width * .54f,
        floatArrayOf(0f, 1f), arrayOf(gleam.alpha(154), gleam.alpha(0)))
    fillRect(0, 0, width, height)

    // Interlocking outlines cross the gutters and continue behind the panes.
    val trace = if (dark) Color(0x6EFFFF) else Color.WHITE
    color = trace.alpha(if (dark) 29 else 124)
    stroke = BasicStroke(1.4f)
    for (x in -height..width + height step 252) {
        drawLine(x, 0, x + height, height)
        drawLine(x + 38, height, x + height + 38, 0)
    }
    fun stair(x: Int, y: Int, size: Int) {
        for (i in 0 until size / 2 step 5) {
            color = trace.alpha(if (dark) 42 else 120)
            drawPolyline(intArrayOf(x+i, x+i, x+size-i), intArrayOf(y+size-i, y+i, y+i), 3)
            color = (if (dark) Color(0x022539) else Color(0x0297A5)).alpha(50)
            drawPolyline(intArrayOf(x+i, x+size-i, x+size-i), intArrayOf(y+size-i, y+size-i, y+i), 3)
        }
    }
    if (menu) {
        // Keep the entire row clickable, including the space behind the emblem.
        color = panel.alpha(134)
        fillRect(0, 0, width, height)
        translate(width - 76.0, height / 2.0)
        val r = minOf(45.0, height * .37)
        color = accent.alpha(60)
        drawOval(-r.toInt(), -r.toInt(), r.toInt()*2, r.toInt()*2)
        emblem(r * .83, accent.alpha(133), waiting.alpha(200), 1.5f)
        return@draw
    }
    stair(-20, height - 122, 76)
    stair(56, height - 122, 38)
    stair(56, height - 84, 38)
    stair(width - 72, height / 2, 94)
    stair(width - 119, height / 2 - 47, 47)
    stair(width / 3, -26, 64)
    stair(width / 3 + 64, -26, 32)
    stair(width / 3 + 64, 6, 32)

    translate(width * .71, height * .53)
    val r = minOf(width, height) * .46
    color = trace.alpha(if (dark) 52 else 154)
    for (radius in listOf(r, r-7, r-23)) {
        val n = radius.toInt()
        drawArc(-n, -n, n*2, n*2, 12, 326)
    }
    // The inner ring is part of the mark. The fine outer scale remains visible.
    emblem(r * .73, trace.alpha(if (dark) 83 else 178), waiting.alpha(167), 2f)
    repeat(120) {
        val len = if (it % 10 == 0) 17 else if (it % 5 == 0) 11 else 5
        drawLine(0, r.toInt()-7, 0, r.toInt()-7-len)
        rotate(Math.PI / 60)
    }
}

/** Preserve keyboard navigation and radio group behaviour on both backgrounds. */
private class LevelUI(private val skin: Skin) : BasicRadioButtonMenuItemUI() {
    override fun installDefaults() {
        super.installDefaults()
        selectionBackground = skin.accent
        selectionForeground = skin.panel
        checkIcon = object : Icon {
            override fun getIconWidth() = 19
            override fun getIconHeight() = 16
            override fun paintIcon(c: Component, g: Graphics, x: Int, y: Int) = g.draw {
                val item = c as JRadioButtonMenuItem
                color = if (item.isArmed) skin.panel else skin.accent
                stroke = BasicStroke(1.5f)
                drawOval(x + 1, y + 1, 13, 13)
                if (item.isSelected) fillOval(x + 4, y + 4, 7, 7)
            }
        }
    }
}

internal fun Skin.styleMenu(menu: JPopupMenu) {
    menu.setUI(object : BasicPopupMenuUI() {
        override fun paint(g: Graphics, c: JComponent) = backdrop(g, c.width, c.height, menu = true)
    })
    menu.border = BorderFactory.createCompoundBorder(BorderFactory.createLineBorder(line),
        BorderFactory.createEmptyBorder(5, 4, 5, 4))
    menu.components.filterIsInstance<JMenuItem>().forEach { item ->
        if (item is JRadioButtonMenuItem) item.setUI(LevelUI(this))
        item.isOpaque = false
        item.foreground = ink
        item.font = face(14)
        item.border = BorderFactory.createEmptyBorder(9, 12, 9, 12)
        val size = item.preferredSize
        item.preferredSize = Dimension(size.width + 116, size.height)
    }
}

internal enum class Surface { PANEL, CHAT, CODE, ENTRY }

internal class Glass(private val skin: Skin, layout: LayoutManager, private val kind: Surface = Surface.PANEL) :
    JPanel(layout) {
    init { isOpaque = false }
    override fun paintComponent(g: Graphics) = g.draw {
        if (width <= 1 || height <= 1) return@draw
        val edge = if (kind == Surface.CODE || kind == Surface.ENTRY) 7 else 14
        val pane = facet(width-1, height-1, edge)
        val (a, b) = skin.surface(kind)
        val opacity = skin.opacity(kind)
        paint = GradientPaint(0f, 0f, a.alpha(opacity), width.toFloat(), height.toFloat(), b.alpha(opacity))
        fill(pane)
        color = if (skin.dark) skin.accent.alpha(108) else Color.WHITE.alpha(210)
        draw(pane)
        if (kind != Surface.CODE && kind != Surface.ENTRY) {
            color = if (skin.dark || kind == Surface.CHAT) skin.mint else skin.accent
            stroke = BasicStroke(2f)
            drawLine(1, 1, 36, 1)
            drawLine(1, 1, 1, 10)
            repeat(3) { drawLine(width-10-it*5, height-6, width-6-it*5, height-10) }
        }
    }
}

internal class FacetButton(private val skin: Skin, private val primary: Boolean) : BasicButtonUI() {
    override fun update(g: Graphics, c: JComponent) {
        val button = c as AbstractButton
        val model = button.model
        val active = model.isRollover || button.hasFocus()
        g.draw {
            val shape = facet(c.width-1, c.height-1, 6)
            color = when {
                !button.isEnabled -> skin.line.alpha(95)
                model.isPressed -> if (primary) skin.bright else skin.accent.alpha(75)
                primary -> if (active) skin.bright else skin.accent
                active -> skin.accent.alpha(45)
                else -> skin.panel.alpha(132)
            }
            fill(shape)
            color = if (active || primary) skin.accent else skin.line
            draw(shape)
            if (button.hasFocus()) {
                color = if (primary) skin.panel else skin.accent
                drawLine(6, c.height-5, c.width-7, c.height-5)
            }
        }
        paint(g, c)
    }
}

/** Only colours the catalogue source already shown. Never parses or executes user text. */
internal class SourcePane : JTextPane() {
    private val syntax = Regex("""(?m)(//[^\n]*|#[^\n]*)|("(?:[^"\\]|\\.)*")|\b(fun|def|from|import|return|val|if|else|in|not|Int|String|int)\b|(\b\w+(?=\())""")

    fun showCode(value: String, skin: Skin) {
        // The source colours are common to both themes. Repainting an unchanged
        // file must keep the selection and scroll position intact.
        if (value == text) return
        text = value
        val doc = styledDocument
        fun tint(offset: Int, length: Int, tone: Color) {
            val attrs = SimpleAttributeSet()
            StyleConstants.setForeground(attrs, tone)
            doc.setCharacterAttributes(offset, length, attrs, true)
        }
        tint(0, doc.length, Color.WHITE)
        for (m in syntax.findAll(value)) {
            val tone = when {
                m.groups[1] != null -> skin.mint
                m.groups[2] != null -> skin.sun
                m.groups[3] != null -> skin.coral
                else -> skin.amber
            }
            tint(m.range.first, m.value.length, tone)
        }
        caretPosition = 0
    }
}
