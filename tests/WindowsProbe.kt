package com.uroboros.will.tasks

import com.uroboros.calculator.Calculation
import com.uroboros.calculator.Discount
import com.uroboros.calculator.calculate
import com.uroboros.initiative.LocalTools.Tool
import java.awt.Container
import java.nio.file.Files
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import javax.swing.JButton
import javax.swing.SwingUtilities

/** Только испытание. Источник подсказывает форму расчёта, но не даёт
 * ответа за новый заказ. Контроль не участвует в выборе вопроса. */
private data class Hint(val revision: String, val rule: String)
private enum class Mode { OFF, EARLY, GUARD }

private class Trial(
    private val revision: String, private val n: Int, private val limit: Int,
    hint: Hint?, private val mode: Mode,
    private var boards: CalculatorBoards = CalculatorBoards.start(n, listOf(Example(List(n) { 0 }, 0)))
) {
    private var hint = hint?.takeIf { it.revision == revision && mode != Mode.OFF &&
        boards.rules.any { rule -> rule.id == it.rule } }
    private var pending: List<Int>? = null
    private var stopped = false
    var spent = 0
        private set
    var warned = false
        private set
    var refuted = false
        private set
    val result get() = if (stopped) null else boards.rules.singleOrNull()

    fun stop() { stopped = true; pending = null }

    fun next(): List<Int>? {
        if (stopped || spent >= limit || boards.rules.size < 2) return null
        pending?.let { return it }
        val rules = boards.rules
        val tied = Formula.tiedQuestions(rules, n)
        val usual = tied.first()
        val prior = hint?.takeIf { spent == 0 }
        val target = rules.singleOrNull { it.id == prior?.rule }
        fun isolated(x: List<Int>): Set<String> = rules.groupBy { it.value(x) }.values
            .mapNotNull { it.singleOrNull()?.id }.toSet()
        val suggested = target?.let { rule -> tied.firstOrNull { rule.id in isolated(it) } } ?: usual
        // На последнем ходу видно, какие формулы перестанут различаться.
        // Это предупреждение о риске, ещё не доказательство потери.
        warned = mode == Mode.GUARD && spent + 1 == limit && suggested != usual &&
            (isolated(usual) - isolated(suggested)).isNotEmpty()
        return (if (warned) usual else suggested).also { pending = it }
    }

    fun answer(value: Int) {
        check(!stopped)
        val x = checkNotNull(pending)
        pending = null
        spent++
        boards = boards.answer(Example(x, value))
        val prior = hint
        if (prior != null &&
            boards.rules.none { it.id == prior.rule }) {
            hint = null
            refuted = true
        }
    }
}

private fun verify(n: Int, previous: String) {
    val rules = Formula.all(n)
    val version = "copy-$n"
    val hint = Hint(version, previous)
    val usual = Formula.question(rules, n)
    val held = listOf(-7, 11, 13, -17).take(n)
    // Отложенный ответ задан независимой формулой по входам.
    val controls = rules.associate { it.id to it.value(held) }
    fun trial(limit: Int, mode: Mode = Mode.EARLY, memory: Hint? = hint) =
        Trial(version, n, limit, memory, mode)

    check(trial(0).next() == null)
    check(trial(1, memory = null).next() == usual)
    check(trial(1, memory = hint.copy(revision = "changed")).next() == usual)
    check(trial(1, memory = hint.copy(rule = "?")).next() == usual)
    val cancelled = trial(2)
    val early = checkNotNull(cancelled.next())
    check(early != usual && early == cancelled.next() && cancelled.spent == 0)
    cancelled.stop()
    check(cancelled.next() == null && cancelled.result == null && !cancelled.refuted)
    check(runCatching { cancelled.answer(0) }.isFailure)

    for (limit in 1..2) {
        var gains = 0
        var losses = 0
        var alerts = 0
        var prevented = 0
        var sacrificed = 0
        var continued = 0
        val totals = IntArray(3)
        val probes = IntArray(3)
        for (truth in rules) {
            fun run(mode: Mode): Boolean {
                val t = trial(limit, mode)
                while (true) {
                    val x = t.next() ?: break
                    if (t.warned) alerts++
                    t.answer(calculate(truth.id, x))
                    if (t.spent == 1 && mode == Mode.EARLY) {
                        check(t.refuted == (truth.id != previous))
                        if (limit == 2 && t.result == null) {
                            val remaining = rules.filter { it.value(x) == calculate(truth.id, x) }
                            check(t.next() == Formula.question(remaining, n))
                            continued++
                        }
                    }
                }
                check(t.spent in 1..limit)
                probes[mode.ordinal] += t.spent
                val result = t.result ?: return false
                val expected = controls.getValue(truth.id)
                check(result.id == truth.id && result.agrees(Example(held, expected)))
                check(calculate(result.id, held) == expected)
                totals[mode.ordinal]++
                return true
            }
            val base = run(Mode.OFF)
            val suggested = run(Mode.EARLY)
            val guarded = run(Mode.GUARD)
            if (suggested && !base) gains++
            if (base && !suggested) losses++
            if (base && !suggested && guarded) prevented++
            if (!base && suggested && !guarded) sacrificed++
        }
        if (limit == 1) {
            check(gains == (if (n == 3) 6 else 16) && losses == gains)
            check(prevented == losses && sacrificed == gains && alerts == rules.size)
        } else {
            check(continued > 0 && alerts == 0 && totals.all { it == rules.size })
        }
        check(probes.distinct().size == 1 && totals.distinct().size == 1)
        println("Входов $n, лимит $limit, задач ${rules.size}, решено ${totals.toList()}, " +
            "проб ${probes.toList()}, выигрыш $gains, потери $losses, предупреждений $alerts, " +
            "сохранено $prevented, упущено $sacrificed, продолжено $continued")
    }
}

private fun checkDiscountRules() {
    val base = Formula.all(3)
    for (first in 0..2) for (second in 0..2) {
        if (first == second) continue
        val d = Discount(first, -99, second, 100, 100)
        val rules = CalculatorBoards.start(3, emptyList(), d).rules
        check(rules.size == 26)
        for ((plain, rule) in base.zip(rules)) {
            val saved = Calculation.read(rule.plan.descriptor, 3)
            for (a in -100..-99) for (b in 99..100) {
                val x = mutableListOf(7, 7, 7)
                x[first] = a
                x[second] = b
                val expected = plain.value(x) - (if (a == -99 && b == 100) 100 else 0)
                check(saved.run(x) == expected && rule.agrees(Example(x, expected)))
                check(!rule.agrees(Example(x, Int.MAX_VALUE)))
            }
        }
    }
    for (bad in listOf("0,1,0,2,4", "0,1,3,2,4", "0,1,2,-100,4", "0,1,2,3,101", "0,1,2,3,4|5")) {
        check(runCatching { Calculation.read("ab*c+|$bad", 3) }.isFailure)
    }
    check(runCatching { Calculation.read("ab*c+d-|0,1,2,3,4", 4) }.isFailure)
}

private fun checkRanges() {
    val names = listOf("цена", "количество", "расстояние")
    fun terms(x: String, y: String) = DiscountTerms.parse(
        "скидка 4 если количество $x и расстояние $y", names)
    check(terms(">= -100", "<= 10") == null && terms(">= 3", "≤ 100") == null)
    check(terms("> 0", "≤ 99") == null && terms("≤ 0", "< ?") == null)
    check(terms("≥ 3", "<= 10")!!.fixed!!.encode() == "1,3,2,10,4,>=,<=")
    check(terms("≥ 3", "≥ 10")!!.fixed!!.encode() == "1,3,2,10,4")
    for (bad in listOf(">=,>=", "<=,==", "<=,>", "<=,<=,0", "<=", "1,0")) {
        check(runCatching { Discount.decode("1,3,2,10,4,$bad") }.isFailure)
    }
    fun upper(value: Int, maximum: Boolean) = if (maximum) -value else value
    for (x in listOf(false, true)) for (y in listOf(false, true)) {
        val left = if (x) "≤" else ">="
        val right = if (y) "<=" else "≥"
        val unknown = terms("$left ?", "$right ?")!!
        for (a in listOf(-99, 0, 100)) for (b in listOf(-99, 0, 100)) {
            val actualA = upper(a, x)
            val actualB = upper(b, y)
            val d = terms("$left $actualA", "$right $actualB")!!.fixed!!
            val restored = Discount.decode(d.encode())
            check(restored == d)
            val rules = CalculatorBoards.start(3, emptyList(), restored).rules
            val rows = mutableListOf<Example>()
            for (i in a - 1..a) for (j in b - 1..b) {
                val input = listOf(7, upper(i, x), upper(j, y))
                val cut = if (i == a && j == b) 4 else 0
                val expected = 7 * input[1] + input[2] - cut
                rows.add(Example(input, expected))
                for ((plain, rule) in Formula.all(3).zip(rules)) {
                    val want = plain.value(input) - cut
                    check(rule.agrees(Example(input, want)) && rule.plan.run(input) == want)
                }
            }
            // Multiple formulae can agree on the same corners. The requested pair must survive.
            var options = unknown.possible(rows)
            while (options.size > 1) {
                options = options.answer(a <= options.question.x && b <= options.question.y)
            }
            check(options.single() == d)
        }
    }
    val order = sampleDeliveryRange()
    check(order.consume() == """["CALC1","ab*c+d-",[[5,3,8,4],[6,2,8,0],[7,3,11,0],[0,3,8,4],[1,2,11,0],[1,2,10,0],[1,3,11,0],[1,3,10,4]]]""")
    check(runCatching { order.order.checked("CALC1 19 20 32 4 13 12 10 9") }.isFailure)
    val result = order.order.checked("CALC1 19 20 32 4 13 12 14 9")
    check(result.formula.plan.descriptor == "ab*c+|1,3,2,10,4,>=,<=")
    val files = result.formula.files()
    check("b >= 3 && c <= 10" in files.getValue("kotlin/Calculation.kt"))
    check("b >= 3 and c <= 10" in files.getValue("python/calculation.py"))
}

private fun checkThresholdQuestions() {
    val names = listOf("цена", "количество", "доставка")
    fun bounds(a: String, b: String) = checkNotNull(DiscountTerms.parse(
        "скидка 4 если цена ≥ $a и количество >= $b", names))
    val both = bounds("?", "?")
    fun row(n: Int) = Example(listOf(n, n, 5), n * n + 5 - 4)
    check(both.possible(listOf(Example(listOf(-100, -100, -100), -300))).size == 40000)
    check(both.possible(listOf(Example(listOf(0, 0, 0), 0))).size == 30000)
    check(both.possible(listOf(row(1).copy(expected = Int.MAX_VALUE))).size == 0)
    check(both.possible(listOf(row(-99))).single() == Discount(0, -99, 1, -99, 4))
    val choices = both.possible(listOf(row(-97)))
    check(choices.size == 9 && choices.question == DiscountChoices.Question(-98, -98))
    check(choices.answer(true).size == 4 && choices.answer(false).size == 5)
    check(bounds("-98", "?").possible(listOf(row(-97))).size == 3)
    check(bounds("?", "-96").possible(listOf(row(-97))).size == 0)
    val reversed = checkNotNull(DiscountTerms.parse("скидка 4 если доставка >= ? и цена >= 10", names))
    check(reversed.possible(listOf(Example(listOf(12, 3, 100), 132),
        Example(listOf(12, 3, 99), 135))).single() == Discount(2, 100, 0, 10, 4))
    val chat = CalculatorDialogue()
    fun say(line: String) = checkNotNull(chat.receive(line)).also { check(it.permit == null) }.text
    say("Сделай калькулятор")
    say("цена количество доставка; скидка 4 если цена >= ? и количество >= 3")
    say("0 0 0 = 0")
    check("пар порогов" in say(""))
    say("отмена")
    check(!chat.active)

    // Исправленный пример снимает прежний выбор. В первом примере скидка
    // при нулевой цене невозможна. Во втором она уже действует.
    say("Сделай калькулятор")
    say("цена количество доставка; скидка 4 если цена >= ? и количество >= 0")
    say("0 0 0 = 0")
    check("пар порогов — 100" in say(""))
    var reply = say("да")
    while ("пар порогов" in reply) reply = say("да")
    check("Осталось формул" in reply)
    say("Исправить 1")
    check("исключает все варианты" in say("42"))
    check("пар порогов — 100" in say("-4"))
    say("отмена")

    val order = sampleInferredDiscount()
    val payload = order.consume()
    check(payload == """["CALC1","ab*c+d-",[[12,3,5,4],[9,3,7,0],[12,2,6,0],[9,2,0,0],[9,3,0,0],[10,2,0,0],[10,3,0,4]]]""")
    check(runCatching { order.consume() }.isFailure)
    val answer = "CALC1 37 34 30 18 27 20 26"
    check(order.order.checked(answer).controlCount == 4)
    for (i in 0..3) {
        val wrong = sampleInferredDiscount(i)
        check(wrong.order.wire() == payload)
        check(runCatching { wrong.order.checked(answer) }.exceptionOrNull() is ControlMismatch)
    }
}

/** Synthetic receipts only. Reading them must not grant a retry or inspect a destination. */
private fun checkDesktopInitiative(root: java.nio.file.Path) {
    val directory = Files.createTempDirectory(root, "initiative-")
    val book = OrderJournal(directory)
    val study = WindowStudy()
    val missing = study.inspect(Tool.FORGE) { book }
    check(!missing.observed && "584" in missing.message && "ещё нет" in missing.message)
    check(Files.list(directory).use { it.count() } == 0L)
    study.finishReceipt(missing)
    study.leaveTopic()
    check(study.turn("Кузница снова зависла.") == null)
    val first = book.begin(OrderJournal.Kind.REPAIR)
    first.append("RUN")
    first.append("REPRODUCED")
    first.append("RUN")
    check(first.audit() == null)
    first.append("STOP", cause = OrderJournal.StopCause.CONTROL)
    val published = book.begin(OrderJournal.Kind.CREATE)
    published.append("RUN")
    published.append("VERIFIED")
    check(published.audit() == null)
    val destination = directory.resolve("never-open")
    published.append("SAVING", destination)
    check(published.audit() == null)
    published.append("PUBLISHED")
    val delivery = checkNotNull(published.audit())
    check(delivery.status == OrderJournal.Status.PUBLISHED && "never-open" !in delivery.message)
    check(Files.notExists(destination))
    val stopped = checkNotNull(first.audit())
    check(stopped.status == OrderJournal.Status.STOP && "расхождение воспроизведено" in stopped.message)
    check("Допущено проб — 2" in stopped.message)
    study.finishReceipt(WindowStudy.Reading(stopped.message, stopped.known))
    study.leaveTopic()
    check((study.turn("Кузница снова зависла.") as WindowStudy.Turn.Read).proposed)
    val chain = book.begin(OrderJournal.Kind.CHAIN)
    chain.append("RUN")
    chain.append("DONE")
    check(chain.audit()?.status == OrderJournal.Status.DONE)
    val cancelled = book.begin(OrderJournal.Kind.CHAIN)
    cancelled.append("CANCEL")
    check(cancelled.audit() == null)
    val model = book.begin(OrderJournal.Kind.FALCON)
    model.append("STOP")
    check(model.audit() == null)
    // Still structurally valid with the same id and status. It is not the original receipt.
    val file = directory.resolve("${first.id}.jsonl")
    val changed = Files.readString(file).replace("CONTROL", "EXPERIMENT")
    Files.writeString(file, changed)
    check(book.status(first.id) == OrderJournal.Status.STOP)
    check(first.audit()?.status == OrderJournal.Status.UNKNOWN && Files.readString(file) == changed)
    Files.delete(file)
    check(first.audit()?.status == OrderJournal.Status.UNKNOWN && Files.notExists(file))
    check(!study.receipt(first.id) { book }.observed)
    check(!study.receipt("../other") { book }.observed)
}

/** This probe runs before packaging the Sandbox. No process may start. */
private fun checkWindowStop(root: java.nio.file.Path) {
    check(Window::class.java.getResource("/sandbox.sha256") == null)
    val directory = Files.createTempDirectory(root, "window-stop-")
    val journal = OrderJournal(directory)
    lateinit var window: Window
    val returned = CountDownLatch(1)
    SwingUtilities.invokeAndWait {
        window = Window { journal }
        for (text in listOf("Умножь число на три, затем прибавь пять", "7")) {
            window.field.text = text
            window.send.doClick(0)
        }
        check("План для числа 7" in window.log.text && Files.list(directory).use { it.count() } == 0L)
        window.send.addPropertyChangeListener("enabled") { if (it.newValue == true) returned.countDown() }
        window.field.text = "Подтверждаю"
        window.send.doClick(0)
    }
    check(returned.await(15, TimeUnit.SECONDS))
    SwingUtilities.invokeAndWait {
        val log = window.log.text
        check("Сверил квитанцию этого заказа" in log && "остановка записана" in log)
        check("Допущено проб — 0" in log && "Полезно" in log)
        window.field.text = "Не помогло"
        window.send.doClick(0)
        check("Учту оценку проверки «Кузница»" in window.log.text)
        window.reset.doClick(0)
        window.field.text = "Кузница снова зависла."
        window.send.doClick(0)
        check(window.send.isEnabled && "своей инициативе" !in window.log.text)
    }
    check(journal.lastReading().status == OrderJournal.Status.STOP)
    check(Files.list(directory).use { it.count() } == 1L)
}

private fun checkStageButtons() = SwingUtilities.invokeAndWait {
    val window = Window { error("Просмотр не читает журнал") }
    val workspace = window.workspace
    val rule = Formula.all(3).single { it.id == "ab*c+" }.withDiscount(Discount(0, 10, 1, 3, 4))
    val view = BuildView(Stage.CHECK, listOf("цена", "штук", "доставка"), rule, repair = true)
    workspace.showBuild(view)
    fun buttons(root: Container): List<JButton> = root.components.flatMap {
        when (it) {
            is JButton -> listOf(it)
            is Container -> buttons(it)
            else -> emptyList()
        }
    }
    fun click(text: String) = buttons(workspace).single { it.text == text }.doClick(0)
    for (stage in Stage.entries) {
        click(stage.ru)
        check(buttons(workspace).any { it.text == "Объяснить" })
        click(stage.ru)
        check(buttons(workspace).none { it.text == "Объяснить" })
    }
    click("Формула")
    click("Объяснить")
    click("Свернуть")
    for (section in listOf("Main", "Calculation", "Parts")) {
        click(section)
        check(workspace.source.text.startsWith("// kotlin/$section.kt"))
        click("Python")
        check(workspace.source.text.startsWith("# python/${section.lowercase()}.py"))
        click("Kotlin")
    }
    for ((label, file) in listOf("цена" to "Main", "+" to "Parts", "−" to "Calculation", "Скидка" to "Calculation")) {
        click(label)
        check(workspace.source.text.startsWith("// kotlin/$file.kt"))
    }
    buttons(workspace).single { it.toolTipText == "Закрыть" }.doClick(0)
    check(buttons(workspace).none { it.text == "Объяснить" } && workspace.view == view)
}

// Изменено для проверки теневого наблюдения при повторном чтении памяти.
private fun checkMemoryWatch() {
    val old = MemoryStamp(4096, java.nio.file.attribute.FileTime.fromMillis(1234))
    val same = MemoryWatch(old, old)
    val touched = MemoryWatch(old, old.copy(modified = java.nio.file.attribute.FileTime.fromMillis(2345)))
    val resized = MemoryWatch(old, old.copy(size = 8192))
    check(same.compare(false).verdict == "MATCH")
    // Сохранённые размер и время ничего не разрешают, изменение видит сверка содержимого.
    check(same.compare(MemoryRefusal("changed", null).observedChange).verdict == "MISS")
    check(touched.compare(false).verdict == "MISS")
    check(resized.compare(true).verdict == "MATCH")
    for (reason in listOf("version", "journal", "snapshot", "integrity", "schema"))
        check(same.compare(MemoryRefusal(reason, null).observedChange).verdict == "UNKNOWN")
    check(MemoryWatch(null, old).compare(true).verdict == "ABSTAIN")
    check(MemoryWatch(old, null).compare(false).verdict == "ABSTAIN")
    check("промах" in same.note(Skin(), true))
    check("forecast missed" in touched.note(Skin().apply { english = true }, false))
}

private fun checkStringAlternatives() {
    val chain = ChainDialog()
    val request = """Разбери код: fun f(x: String) = x.lowercase().replace('А','е').lowercase().replace("аб","ее")""" +
        " Примеры: «а» → «е», «-а» → «-е»"
    fun read(text: String): String {
        val reply = checkNotNull(chain.receive(text))
        check(reply.confirmed == null && !chain.active)
        return reply.text
    }
    check("для «б»" in read(request))
    val held = read("$request Контроль: «б» → «секрет»")
    check("для «б»" !in held && "секрет" !in held && "дают разные ответы" in held)
    check(held == read("$request Контроль: «б» → «другой»"))
    for (answer in listOf("е", "б"))
        check("одна из проверенных" in read("$request, «б» → «$answer»"))
    check(chain.receive("Подтверждаю")?.confirmed == null)
}

fun main(args: Array<String>) {
    checkStringAlternatives()
    checkMemoryWatch()
    checkStock(java.nio.file.Path.of(args.single()))
    checkStageButtons()
    checkWindowStop(java.nio.file.Path.of(args.single()))
    checkDesktopInitiative(java.nio.file.Path.of(args.single()))
    checkThresholdQuestions()
    checkRanges()
    checkDiscountRules()
    checkRevisionChange(java.nio.file.Path.of(args.single()))
    verify(3, "ab+c-")
    verify(4, "ab*c*d+")
    checkExperiments(java.nio.file.Path.of(args.single()))
    for (n in 3..4) transfer(n)
}

/** Метрики по парам «прошлый заказ, новый заказ». Одна цель встречается
 * с разными подсказками. Учитываем потери поштучно даже при равном итоге. */
private class Changes {
    var pairs = 0
    var same = 0
    var gained = 0
    var lost = 0
    var repeatedGain = 0
    var saved = 0
    var extra = 0
    var repeatedSaved = 0
    var baseSolved = 0
    var baseCost = 0
    var cost = 0
    var warnings = 0

    fun record(base: Trial, suggested: Trial, repeated: Boolean) {
        pairs++
        if (repeated) same++
        if (base.result != null) baseSolved++
        if (base.result == null && suggested.result != null) {
            gained++
            if (repeated) repeatedGain++
        }
        if (base.result != null && suggested.result == null) lost++
        if (suggested.spent < base.spent) {
            saved++
            if (repeated) repeatedSaved++
        }
        if (suggested.spent > base.spent) extra++
        if (repeated && base.result != null) check(suggested.result != null && suggested.spent <= base.spent)
        if (suggested.warned) warnings++
        baseCost += base.spent
        cost += suggested.spent
    }

    override fun toString() = "пар $pairs, совпадений $same, исходно $baseSolved, " +
        "выигрыш $gained (при совпадении $repeatedGain), потери $lost, проб $baseCost → $cost, " +
        "быстрее $saved (при совпадении $repeatedSaved), дольше $extra, предупреждений $warnings"
}

private fun transfer(n: Int) {
    val rules = Formula.all(n)
    val version = "catalogue-$n"
    // Сначала восстанавливаем все прежние заказы по другим примерам.
    // Библиотека готова до выбора новой задачи. Источник один на пару.
    val previous = listOf(listOf(-3, 5, 11, 2), listOf(6, 2, -5, 9), listOf(31, 12, 23, 17)).map { it.take(n) }
    val library = rules.map { previousRule ->
        val examples = previous.map { Example(it, calculate(previousRule.id, it)) }
        val identified = CalculatorBoards.start(n, examples).rules.single()
        check(identified.id == previousRule.id)
        Hint(version, identified.id)
    }
    val spectrum = RepeatStudy(n, previous, rules)
    val starts = listOf(listOf(1, 1, 1, 1), listOf(1, 2, 0, 1), listOf(4, 2, 3, 1), listOf(2, -1, 2, 0))
    val held = listOf(-7, 11, 13, -17).take(n)
    for (limit in 1..2) {
        val early = Changes()
        val guard = Changes()
        var incompatible = 0
        var immediate = 0
        for (start in starts) {
            val x = start.take(n)
            for ((answer, targets) in rules.groupBy { calculate(it.id, x) }) {
                val initial = CalculatorBoards.start(n, listOf(Example(x, answer)))
                check(initial.rules == targets)
                val choices = library.filter { hint -> targets.any { it.id == hint.rule } }
                val decisions = if (limit == 1) choices.associateWith { spectrum.choose(it.rule, x, answer) } else emptyMap()
                for (truth in targets) {
                    fun run(mode: Mode, hint: Hint?): Trial {
                        val t = Trial(version, n, limit, hint, mode, initial)
                        val asked = mutableSetOf<List<Int>>()
                        while (true) {
                            val q = t.next() ?: break
                            check(q != x && q !in previous && q != held && asked.add(q))
                            t.answer(calculate(truth.id, q))
                        }
                        check(t.spent == asked.size && t.spent <= limit)
                        t.result?.let { result ->
                            check(result.id == truth.id && result.agrees(Example(held, calculate(truth.id, held))))
                        }
                        return t
                    }

                    val base = run(Mode.OFF, null)
                    if (targets.size == 1) {
                        check(base.result == truth && base.spent == 0)
                        immediate++
                        continue
                    }
                    // Конфликт с открытой строкой отсекается до выбора первого вопроса.
                    incompatible += library.size - choices.size
                    library.firstOrNull { it !in choices }?.let {
                        val ignored = run(Mode.EARLY, it)
                        check(ignored.result == base.result && ignored.spent == base.spent && !ignored.refuted)
                    }
                    for (hint in choices) {
                        val repeated = hint.rule == truth.id
                        val suggested = run(Mode.EARLY, hint)
                        val guarded = run(Mode.GUARD, hint)
                        if (base.result != null && limit == 1) check(guarded.result == base.result)
                        early.record(base, suggested, repeated)
                        if (limit == 1) spectrum.score(decisions.getValue(hint), repeated,
                            base.result != null, suggested.result != null)
                        guard.record(base, guarded, repeated)
                    }
                }
            }
        }
        check(early.same + immediate == starts.size * rules.size)
        check(early.pairs + incompatible == early.same * library.size)
        val pairs = if (n == 3) 422 else 36414
        val shift = if (n == 3) 0 else 1472
        val repeat = if (n == 3) 0 else 156
        check(immediate == 16 && early.pairs == pairs && guard.pairs == pairs)
        if (limit == 1) {
            spectrum.report(pairs)
            check(early.gained == shift && early.lost == shift && early.repeatedGain == repeat)
            check(guard.gained == 0 && guard.lost == 0)
        } else {
            check(early.baseSolved == pairs && early.lost == 0 && guard.lost == 0)
            check(early.saved == shift && early.extra == shift && early.repeatedSaved == repeat)
            check(guard.saved == early.saved && guard.extra == early.extra)
        }
        println("Входов $n, лимит $limit, сразу $immediate, несовместимых $incompatible, ранний ход · $early")
        println("Входов $n, лимит $limit, с защитой · $guard")
    }
}
