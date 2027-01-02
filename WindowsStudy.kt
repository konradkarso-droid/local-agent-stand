package com.uroboros.will.tasks

import com.uroboros.initiative.LocalTools
import com.uroboros.initiative.LocalTools.Choice
import com.uroboros.initiative.LocalTools.Tool
import com.uroboros.will.forge.ForgeLayout
import com.uroboros.will.forge.LessonBook
import com.uroboros.will.forge.SequenceReview
import java.nio.file.Files
import java.nio.file.Path

/** One window, no durable owner history. Suggestions cannot call the model or create an order. */
internal class WindowStudy {
    data class Reading(val message: String, val observed: Boolean)
    sealed interface Turn {
        data class Say(val message: String) : Turn
        data class Read(val tool: Tool, val proposed: Boolean = false) : Turn
    }

    private val feedback = mutableMapOf<Tool, Int>()
    private val missed = mutableSetOf<Tool>()
    private val recent = ArrayDeque<String>()
    private var question: List<Tool> = emptyList()
    private var rating: Tool? = null
    private var offered = false
    private var previous: String? = null

    fun leaveTopic() {
        question = emptyList()
        rating = null
        recent.clear()
        previous = null
        offered = false
    }

    @Synchronized fun turn(text: String): Turn? {
        val options = question
        val last = rating
        question = emptyList()
        rating = null
        if ((options.isNotEmpty() || last != null) && LocalTools.declines(text)) {
            offered = true
            return Turn.Say("Остановился. Больше не буду предлагать проверку в этой задаче.")
        }
        if (last != null) {
            val score = when (text.lowercase().trimEnd('.', '!')) {
                "полезно", "это помогло", "помогло" -> 1
                "бесполезно", "не помогло", "не пригодилось" -> -1
                else -> null
            }
            if (score != null) {
                feedback[last] = score
                return Turn.Say("Учту оценку проверки «${last.title}» до закрытия окна.")
            }
        }
        val direct = if (options.isNotEmpty()) LocalTools.resolve(text, options) ?: LocalTools.request(text)
                     else LocalTools.request(text)
        val choice = direct ?: if (offered) null else LocalTools.initiative(
            text, previous, recent.toList(), { feedback[it] ?: 0 }, { it in missed }
        )
        if (recent.size == 4) recent.removeFirst()
        if (text.length <= LocalTools.SCAN_LIMIT) recent.addLast(text)
        previous = null
        if (choice == null) return null
        if (direct == null) offered = true
        return when (choice) {
            is Choice.Ask -> {
                question = choice.options
                previous = choice.question
                Turn.Say(choice.question)
            }
            is Choice.Read -> Turn.Read(choice.tool, direct == null)
        }
    }

    /** Receipt lookups share the same feedback channel. Never follow a path in a receipt. */
    fun receipt(id: String?, journal: () -> OrderJournal): Reading = try {
        val book = journal()
        val row = if (id == null) book.lastReading() else book.reading(id)
        Reading(row.message, row.known)
    } catch (_: Exception) {
        Reading("Не смог прочитать квитанцию. Проверь номер и журнал. " +
            "Если выбирал другую папку, напиши «Квитанции из папки». Ничего не запускал.", false)
    }

    fun finishReceipt(result: Reading) = finish(Turn.Read(Tool.FORGE), result)

    /** Fixed probes only. The catalogue and compiled rules have a common origin. */
    private fun catalogue(): Reading = try {
        var count = 0
        var checks = 0
        for (size in 3..4) {
            val rows = listOf(List(size) { 0 }, listOf(-7, 3, 5, -2).take(size))
            val rules = Formula.all(size)
            check(rules.isNotEmpty())
            for (formula in rules) {
                count++
                for (inputs in rows) {
                    val answer = formula.plan.run(inputs)
                    check(formula.agrees(Example(inputs, answer)))
                    check(!formula.agrees(Example(inputs, answer xor 1)))
                    checks++
                }
            }
        }
        Reading("Сверил каталог и Kotlin на учебных входах. Формул — $count, совпадений — $checks. " +
            "Эта сверка не проверяет заказ или изоляцию Песочницы.", true)
    } catch (_: Exception) {
        Reading("Не смог сверить каталог формул и Kotlin. Проверь комплект программы.", false)
    }

    fun inspect(tool: Tool, journal: () -> OrderJournal): Reading = when (tool) {
        Tool.FORGE -> {
            val last = receipt(null, journal)
            // A successful internal check must not turn a missing order outcome into a known one.
            if (last.observed) last else Reading(last.message + "\n" + catalogue().message, false)
        }
        Tool.BODY -> {
            val mb = Runtime.getRuntime().maxMemory() / (1024 * 1024)
            Reading("Я на связи. Лимит памяти этого окна — $mb МБ. " +
                "Температуру и заряд компьютера из этого окна не вижу.", false)
        }
        Tool.SELF -> {
            val result = catalogue()
            val packaged = WindowStudy::class.java.getResource("/sandbox.sha256") != null
            val state = if (packaged) "В сборке есть перечень файлов Песочницы. Изоляцию проверяю только при заказе."
                else "Не нашёл перечень файлов Песочницы. Запуск не подтверждён."
            Reading(result.message + "\n" + SequenceReview.research() +
                "\nМогу составить план, проверить расчёт, " +
                "собрать калькулятор или изменить его копию. $state " +
                "Могу сверить выбранный файл модели по просьбе «Проверь модель». " +
                "Для Falcon-H1 есть «Проба на RTX» с отдельным подтверждением. Граф всего проекта пока недоступен.", result.observed)
        }
        Tool.INTEREST -> priorities()
        Tool.MIRROR -> Reading("Зеркало с телефона пока не подключено к этому окну.", false)
    }

    @Synchronized private fun priorities(): Reading {
        val rating = when (feedback[Tool.FORGE]) {
            1 -> "полезно (+1)"
            -1 -> "не помогло (−1)"
            else -> "без оценки"
        }
        val gap = if (Tool.FORGE in missed) "нет подтверждённого итога (−1)" else "штрафа за пропуск нет"
        return Reading("При повторной жалобе могу сам прочитать квитанцию или сверить приборы. " +
            "Если варианты равны, уточняю выбор. Оценок в окне — ${feedback.size}, " +
            "проверок без подтверждённых данных — ${missed.size}.\n" +
            "Кузница — $rating, $gap. Прямая просьба важнее оценки.", true)
    }

    @Synchronized fun finish(turn: Turn.Read, result: Reading): String {
        if (result.observed) missed.remove(turn.tool) else missed.add(turn.tool)
        rating = turn.tool
        val front = if (turn.proposed) "Проверил по своей инициативе. " else ""
        return front + result.message + "\nМожно оценить проверку «${turn.tool.title}» словами «Полезно» или «Не помогло»."
    }
}

/** До создания окна. Папка для выдачи заказа и выбранный журнал
 * не участвуют в выборе каталога учебных наблюдений. */
internal fun loadResearch(revision: String?, home: () -> Path) {
    val result = try {
        revision?.let { LessonBook.research(home().resolve(ForgeLayout.ROOT).toFile(), it) { true } }
    } catch (_: Exception) { null }
    SequenceReview.install(result ?: SequenceReview.Library(note =
        " Долговременная библиотека недоступна. Опыт только в этом окне."))
}

private fun checkResearch() {
    val home = Files.createTempDirectory("alexander-lessons-").toRealPath()
    try {
        loadResearch("b".repeat(40)) { home }
        check("опыт сохранён" in SequenceReview.research())
        loadResearch("b".repeat(40)) { home }
        check("опыт восстановлен" in SequenceReview.research() && "Из памяти" in SequenceReview.research())
        check(!Files.exists(home.resolve("Orders")))
        loadResearch(null) { error("Нет редакции") }
        check("только в этом окне" in SequenceReview.research())
    } finally {
        SequenceReview.install(SequenceReview.Library())
        home.toFile().deleteRecursively()
    }
}

internal fun checkWindowStudy() {
    checkResearch()
    val desk = WindowStudy()
    val both = "Кузница снова зависла и компьютер нагрелся."
    check(desk.turn("Кузница зависла.") == null)
    val read = desk.turn("Кузница зависла.") as WindowStudy.Turn.Read
    check(read.proposed && read.tool == Tool.FORGE)
    desk.finish(read, WindowStudy.Reading("нет данных", false))
    check(desk.turn("Кузница снова зависла.") == null)
    desk.leaveTopic()
    check(desk.turn("Кузница снова зависла.") == null)
    val asked = desk.turn("Проверь Кузницу") as WindowStudy.Turn.Read
    check(!asked.proposed)
    desk.finish(asked, WindowStudy.Reading("есть квитанция", true))
    check(desk.turn(both) is WindowStudy.Turn.Say)
    check(desk.turn("Не проверяй") is WindowStudy.Turn.Say)
    check(desk.turn(both) == null)
    desk.leaveTopic()
    check(desk.turn(both) is WindowStudy.Turn.Say)
    val chosen = desk.turn("Кузницу") as WindowStudy.Turn.Read
    check(chosen.tool == Tool.FORGE)
    desk.finish(chosen, WindowStudy.Reading("есть квитанция", true))
    check(desk.turn("Полезно") is WindowStudy.Turn.Say)
    desk.leaveTopic()
    check((desk.turn(both) as WindowStudy.Turn.Read).tool == Tool.FORGE)
    desk.leaveTopic()
    check(desk.turn("Он сказал «Кузница снова зависла»") == null)
    check(desk.turn("Не проверяй Кузницу") == null)
    check(desk.turn("Исправь калькулятор") == null)
    check(desk.turn("Подтверждаю") == null)
    check((desk.turn("Ты на связи?") as WindowStudy.Turn.Read).tool == Tool.BODY)
    check((desk.turn("Исследуй себя") as WindowStudy.Turn.Read).tool == Tool.SELF)
    check("292" in desk.inspect(Tool.SELF) { error("must not access journal") }.message)
}
