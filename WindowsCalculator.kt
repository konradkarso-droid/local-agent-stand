package com.uroboros.will.tasks

import com.uroboros.calculator.Discount
import java.util.concurrent.TimeUnit

/** Leave the third input constant. All four neighbours must be new to the search. */
private fun Discount.corners(open: List<Example>): List<List<Int>> {
    val free = 3 - first.index - second.index
    val fixed = (0..100).first { n -> open.none { it.inputs[free] == n } }
    return (0..3).map { bits ->
        MutableList(3) { fixed }.also { row ->
            row[first.index] = if (bits < 2) first.outside else first.limit
            row[second.index] = if (bits % 2 == 0) second.outside else second.limit
        }.toList()
    }
}

/** Hidden answers never go to the rule search, the worker, or the receipt. */
internal class ControlMismatch(val offer: OpenExamples? = null) : Exception()

// Одноразовое предложение для следующей реплики в этом окне.
// Здесь нет прежнего заказа, разрешения, выбранного правила или ответов контроля.
internal class OpenExamples(
    val labels: List<String>, val rows: List<Example>, val retired: Set<List<Int>>
)

internal class CalculatorOrder(
    labels: List<String>, val formula: Formula, examples: List<Example>,
    controls: List<Example>, val parent: String? = null,
    private val retired: Set<List<Int>> = emptySet()
) : WindowOrder<VerifiedCalculation> {
    // Снимок согласованного плана нельзя менять между проверкой и сохранением.
    private fun snapshot(items: List<Example>) = java.util.List.copyOf(
        items.map { it.copy(inputs = java.util.List.copyOf(it.inputs)) }
    )
    val labels: List<String> = java.util.List.copyOf(labels)
    val examples: List<Example> = snapshot(examples)
    private val controls: List<Example> = snapshot(controls)
    override val component = "WindowsCalculator"
    val count get() = controls.size
    private val rows = this.examples + this.controls

    init {
        require(labels.size in 3..4 && labels.distinct().size == labels.size)
        require(labels.all { namePattern.matches(it) })
        require(Formula.all(labels.size, formula.repeated).any { it.root === formula.root && it.id == formula.id })
        require(examples.isNotEmpty() && controls.isNotEmpty() && rows.size <= 16)
        require(rows.all { it.inputs.size == labels.size && it.inputs.all { n -> n in -100..100 } })
        require(rows.none { it.inputs in retired })
        require(rows.distinctBy { it.inputs }.size == rows.size)
        formula.discount?.let { require(this.controls.map { it.inputs } == it.corners(this.examples)) }
    }

    fun experiment(original: Formula?) = FormulaExperiment.run(formula, labels, examples, original) { candidate ->
        candidate in retired || rows.any { it.inputs == candidate }
    }

    override fun wire(): String {
        val batch = rows.joinToString(",") { formula.plan.inputs(it.inputs).joinToString(",", "[", "]") }
        return """["${formula.protocol}","${formula.plan.rule}",[$batch]]"""
    }

    override fun checked(reply: String): VerifiedCalculation {
        val predictions = rows.map {
            val compiled = formula.plan.run(it.inputs)
            check(compiled == formula.value(it.inputs))
            compiled
        }
        check(reply == predictions.joinToString(" ", "${formula.protocol} "))
        if (examples.any { !formula.agrees(it) }) throw ControlMismatch()
        if (controls.any { !formula.agrees(it) }) {
            val canExpand = parent == null && retired.isEmpty() && formula.discount == null &&
                !formula.repeated && examples.size < 15 && Formula.all(labels.size, true).any { rule ->
                    rule.repeated && examples.all(rule::agrees)
                }
            val offer = if (canExpand) OpenExamples(labels, examples,
                java.util.Set.copyOf(controls.map { it.inputs })) else null
            throw ControlMismatch(offer)
        }
        return VerifiedCalculation(labels, formula, examples, count, parent)
    }
}

internal data class VerifiedCalculation(
    val labels: List<String>, val formula: Formula, val examples: List<Example>, val controlCount: Int, val parent: String? = null
) : VerifiedProduct

internal val namePattern = Regex("""[\p{L}][\p{L}0-9_]{0,23}""")

internal class CalculatorDialogue(private val clock: () -> Long = System::nanoTime) {
    private enum class Phase { IDLE, NAMES, OPEN, TERMS, QUESTION, EDIT, CONTROL, BOUNDARY, CONFIRM, ERROR, CONFLICT }
    private var phase = Phase.IDLE
    private var names = emptyList<String>()
    private var discount: Discount? = null
    private var expanded = false
    private var retired = emptySet<List<Int>>()
    private var alternatives = emptyList<Formula>()
    private var missing: DiscountTerms? = null
    private var thresholdChoices: DiscountChoices? = null
    private val openLimit get() = if (discount == null && missing == null) 15 else 12
    private var corners = emptyList<List<Int>>()
    private val examples = mutableListOf<Example>()
    private val controls = mutableListOf<Example>()
    private var question = emptyList<Int>()
    private var disputed: Example? = null
    private var boards: CalculatorBoards? = null
    private var editing = -1
    private var selected: Formula? = null
    private var planned = 0L
    private var source: Original? = null
    private var failure: Example? = null
    val active get() = phase != Phase.IDLE
    fun view(): BuildView? {
        val step = when (phase) {
            Phase.IDLE -> return null
            Phase.NAMES -> Stage.INPUT
            Phase.CONFIRM -> Stage.PLAN
            Phase.CONTROL, Phase.BOUNDARY -> Stage.PLAN
            else -> Stage.RULE
        }
        return BuildView(step, names.toList(), selected, source != null, reason = phase.name)
    }
    val awaitingRows get() = phase == Phase.OPEN || phase == Phase.CONTROL
    data class Reply(val text: String, val permit: ConfirmedOrder<VerifiedCalculation>? = null,
                     val before: ConfirmedOrder<Boolean>? = null, val original: Original? = null) {
        fun run() = CalculatorRun(checkNotNull(permit), before, original)
    }

    fun repair(snapshot: Original): Reply {
        clear()
        source = snapshot
        names = snapshot.state.labels
        discount = snapshot.state.formula.discount
        expanded = snapshot.state.formula.repeated
        examples.addAll(snapshot.state.examples)
        phase = Phase.ERROR
        return Reply("Сверил программу ${snapshot.revision.take(12)}. По сохранённой формуле " +
            "${snapshot.state.formula.format(names)}. На каких входах она ошибается? " +
            "Введи ${names.joinToString(" ")} и ожидаемый ответ через =. " +
            "Если в калькуляторе есть история, выбери расчёт и нажми «Для ремонта». " +
            "Укажи нужный итог и скопируй сюда получившуюся строку.")
    }

    fun clear() {
        phase = Phase.IDLE
        names = emptyList()
        expanded = false
        retired = emptySet()
        alternatives = emptyList()
        discount = null
        missing = null
        thresholdChoices = null
        corners = emptyList()
        source = null
        failure = null
        examples.clear()
        controls.clear()
        boards = null
        editing = -1
        selected = null
        question = emptyList()
        disputed = null
    }

    private fun stop(message: String): Reply {
        clear()
        return Reply(message)
    }

    fun receive(text: String, offer: OpenExamples? = null): Reply? {
        if (!active) {
            if (offer != null && text.equals("Новый заказ с повтором", ignoreCase = true)) {
                clear()
                names = offer.labels
                examples.addAll(offer.rows)
                retired = offer.retired
                expanded = true
                return search()
            }
            if (direction(text) != "program") return null
            phase = Phase.NAMES
            expanded = Regex("""(?iu)\b(?:с повтором|используй дважды|одну величину дважды)\b""").containsMatchIn(text)
            return Reply("Какие величины участвуют? Назови три или четыре через пробел. Например, цена количество доставка скидка. " +
                "Если одна величина может использоваться дважды, добавь после названий «; повтор». " +
                "Если скидку нужно вычислять, напиши, например, «цена количество доставка; скидка 4 если цена >= 10 и количество >= 3». Можно также задать максимум через <=. Вместо неизвестного порога поставь знак вопроса.")
        }
        // Согласие относится к единственной только что показанной строке.
        val pending = disputed
        disputed = null
        val word = text.lowercase().trimEnd('.', '!')
        if (word in setOf("отмена", "отмени", "стоп", "не надо") || (word == "нет" && phase != Phase.TERMS))
            return stop("Заказ отменён. Ничего не запускал.")
        if (text.length > 1600 || text.any { it.isISOControl() }) return stop("План снят. Нужна одна реплика.")
        if (phase == Phase.TERMS) {
            val current = checkNotNull(thresholdChoices)
            return clarify(when (word) {
                "да", "нет" -> current.answer(word == "да")
                "назад" -> current.previous ?: current
                else -> current
            })
        }
        if (phase == Phase.ERROR) {
            val row = Example.parse(text, names.size) ?: return Reply("Дай пример с целыми входами и ожидаемым ответом через =.")
            val actual = checkNotNull(source).state.formula.value(row.inputs)
            if (actual == row.expected) return Reply("Получаю $actual. Ошибка не проявилась. Дай другой пример или отмени заказ.")
            failure = row
            if (examples.any { it.inputs == row.inputs }) {
                phase = Phase.CONFLICT
                return Reply("На этих входах раньше было $actual, теперь ожидается ${row.expected}. " +
                    "Изменилось условие? Напиши «Условие изменилось», чтобы заменить этот пример только в копии, " +
                    "«Ошибка в примере», чтобы ввести заново, или «Отмена».")
            }
            if (examples.size >= openLimit) return stop("Вместе с новым примером не осталось места для контроля. Оригинал цел.")
            examples.add(row)
            return search()
        }
        if (phase == Phase.CONFLICT) {
            when (text.lowercase().trimEnd('.', '!')) {
                "ошибка в примере" -> {
                    failure = null
                    phase = Phase.ERROR
                    return Reply("Прежний пример сохранил. Введи исправленный пример.")
                }
                "условие изменилось" -> {
                    val row = checkNotNull(failure)
                    examples[examples.indexOfFirst { it.inputs == row.inputs }] = row
                    return search()
                }
                else -> return Reply("Сначала уточни, изменилось ли условие. Разрешение на запуск пока не требуется.")
            }
        }
        if (phase == Phase.NAMES) {
            val labels = text.substringBefore(';').trim().split(Regex("""[ ,]+"""))
            if (labels.size !in 3..4 || labels.any { !namePattern.matches(it) } ||
                labels.distinctBy { it.lowercase() }.size != labels.size)
                return Reply("Нужны три или четыре разных коротких названия без пробелов.")
            if (text.substringAfter(';', "").trim().lowercase() == "повтор") expanded = true
            else if (';' in text) {
                if (expanded) return Reply("Скидка и повтор в одном заказе пока недоступны. Укажи только названия или отмени заказ.")
                if (labels.size != 3) return Reply("Для вычисляемой скидки нужны три величины до знака «;».")
                val terms = DiscountTerms.parse(text.substringAfter(';'), labels)
                    ?: return Reply("Повтори названия и условие. Например, «цена количество доставка; скидка 4 если цена >= 10 и количество >= 3». " +
                        "Нужны две разные величины и скидка от 1 до 100. Минимум (>=) от −99 до 100, максимум (<=) от −100 до 99. Неизвестный порог обозначь знаком ?.")
                discount = terms.fixed
                if (discount == null) missing = terms
            }
            names = labels
            phase = Phase.OPEN
            if (discount != null || missing != null) return Reply("Дай примеры в порядке ${names.joinToString(", ")}. " +
                "Целые входы от −100 до 100. После знака = укажи итог с учётом скидки. " +
                "По одному на строку, затем пустая строка. Четыре места оставлю для контроля порогов.")
            if (expanded) return Reply("Разрешил повтор одной величины. Какую использовать дважды и нужен ли " +
                "повтор, проверю по результатам. Вводи каждое значение один раз в порядке ${names.joinToString(", ")}. " +
                "Целые числа от −100 до 100, затем = и итог. После примеров нажми Enter на пустой строке.")
            val example = if (labels.size == 3) "12 3 5 = 41" else "12 3 5 2 = 39"
            return Reply("Дай примеры в порядке ${names.joinToString(", ")}. Входы от −100 до 100, целые. " +
                "По одному на строку, например $example. В конце нажми Enter на пустой строке.")
        }
        if (phase == Phase.BOUNDARY) {
            val answer = text.toIntOrNull() ?: return boundaryQuestion()
            controls.add(Example(corners[controls.size], answer))
            return if (controls.size == corners.size) plan() else boundaryQuestion()
        }
        if (phase == Phase.CONFIRM) {
            if (text.lowercase() != "подтверждаю" || clock() - planned >= TimeUnit.MINUTES.toNanos(5))
                return stop("План снят. Расчёт не запускал.")
            val original = source
            val order = CalculatorOrder(names, checkNotNull(selected), examples.toList(), controls.toList(), original?.revision, retired)
            val before = original?.let { ConfirmedOrder.fromDialog(Reproduce(it, checkNotNull(failure))) }
            clear()
            return Reply(if (before == null) "Проверяю формулу и контроль в Песочнице…"
                else "Проверяю исходное расхождение и новую версию в Песочнице…",
                ConfirmedOrder.fromDialog(order, before), before, original)
        }
        val confirmed = pending?.takeIf { phase == Phase.QUESTION && word == "верно, с повтором" }
        if (!expanded && discount == null && (phase == Phase.QUESTION || phase == Phase.CONTROL) &&
            (confirmed != null || word in setOf("с повтором", "проверь повтор", "проверить повтор", "разрешить повтор"))) {
            if (controls.isNotEmpty()) return Reply("Контроль уже начат. Для смены поиска отмени заказ. " +
                "Контрольные ответы не переношу в открытые примеры.")
            if (examples.size >= openLimit) return Reply("Нет места для новых уточнений. Оставил прежний план.")
            // Повторяем только принятые открытые строки с исходной границей правки.
            val start = checkNotNull(boards).initialSize
            var next = CalculatorBoards.start(names.size, examples.take(start), expanded = true)
            for (row in examples.drop(start)) next = next.answer(row)
            if (confirmed != null) {
                check(confirmed.inputs == question)
                next = next.answer(confirmed)
                check(next.rules.isNotEmpty())
                examples.add(confirmed)
            }
            expanded = true
            selected = null
            alternatives = emptyList()
            return search(next, accepted = confirmed != null)
        }
        if (phase == Phase.EDIT) return edit(text)
        if (phase == Phase.QUESTION) {
            val current = checkNotNull(boards)
            val index = correction.matchEntire(text.lowercase())?.groupValues?.get(1)
            if (index != null) {
                val number = index.toIntOrNull()
                if (number == null || number !in 1..examples.size || !editable(number - 1, current))
                    return Reply("Выбери номер доступного примера. " + choices(current))
                editing = number - 1
                phase = Phase.EDIT
                val prompt = when {
                    source != null && editing < current.initialSize ->
                        "Напиши «Ввести заново», чтобы заново указать ошибку в исходной версии."
                    editing < current.initialSize -> "Введи исправленный ответ или всю строку с ответом через =."
                    else -> "Введи исправленный ответ для этих входов."
                }
                return Reply("Строка №$number была такой — ${examples[editing].line()}. $prompt " +
                    "Последующие уточнения пересмотрим. «Назад» вернёт к вопросу без изменений.")
            }
            if (text.lowercase() in setOf("примеры", "покажи примеры")) return Reply(choices(current))
            val expected = text.toIntOrNull() ?: return Reply(questionText(current))
            val answer = Example(question, expected)
            val next = current.answer(answer)
            if (next.rules.isEmpty()) {
                // Возвращаемся к последнему согласованному снимку. Прежние
                // ответы не удаляем, даже если нашлась единственная спорная строка.
                val suspect = examples.indices.reversed().firstOrNull { i ->
                    editable(i, current) && CalculatorBoards.start(
                        names.size, examples.filterIndexed { k, _ -> k != i } + answer, discount, expanded
                    ).rules.isNotEmpty()
                }
                val suggestion = suspect?.let { i ->
                    " Можно перепроверить №${i + 1} (${examples[i].line()}). Для этого напиши «Исправить ${i + 1}»."
                } ?: " Чтобы изменить прежнюю строку, напиши «Примеры»."
                val matches = alternatives.filter { it.agrees(answer) }
                val wider = if (matches.isEmpty()) "" else {
                    val accept = if (examples.size + 1 < openLimit || matches.size == 1) {
                        disputed = answer
                        " Если ${answer.line()} верно, напиши «Верно, с повтором», и я учту эту строку."
                    } else ""
                    " С повтором величины есть решение. Спорный ответ пока не принят." + accept +
                        " Чтобы проверить повтор без этой строки, напиши «Проверь повтор»."
                }
                return Reply("Этот ответ исключает все варианты текущего поиска. Вернулся к вопросу. " +
                    questionText(current) + wider + suggestion)
            }
            examples.add(answer)
            return search(next)
        }
        val open = phase == Phase.OPEN
        val rows = if (open) examples else controls
        if (text.isEmpty() || text.lowercase() == "готово") {
            if (rows.isEmpty()) return Reply("Нужен хотя бы один пример в этой группе.")
            return if (open) finishOpen() else plan()
        }
        val row = Example.parse(text, names.size)
            ?: return Reply("Нужны ${names.size} целых входа от −100 до 100, знак = и целый ответ.")
        if (row.inputs in retired) return Reply("Эти входы были в прошлом контроле. Дай новые входы.")
        if ((examples + controls).any { it.inputs == row.inputs })
            return Reply("Такие входы уже были. Дай другой пример или отмени заказ.")
        rows.add(row)
        if (open && examples.size == openLimit) return finishOpen()
        if (!open && alternatives.isNotEmpty()) {
            val formula = checkNotNull(selected)
            // Здесь важны только координаты. Ожидаемые ответы контроля остаются закрытыми.
            val predicted = formula.value(row.inputs)
            alternatives = alternatives.filter { it.value(row.inputs) == predicted }
        }
        if (!open && examples.size + controls.size == 16) return plan()
        if (!open && alternatives.isNotEmpty()) return Reply("Принял. На этих входах остаются совпадения. " +
            contrast(checkNotNull(selected)) + " Ещё пример или пустая строка для продолжения.")
        return Reply("Принял. Ещё пример или пустая строка для продолжения.")
    }

    private fun finishOpen(): Reply {
        val terms = missing ?: return search()
        val initial = terms.possible(examples)
        if (initial.size == 0) return stop("Ни одна пара порогов и формула не согласуются с примерами. Проверь исходные данные.")
        return clarify(initial)
    }

    private fun clarify(options: DiscountChoices): Reply {
        if (options.size == 1) {
            val d = options.single()
            discount = d
            thresholdChoices = null
            val next = search()
            if (!active) return next
            return next.copy(text = "По этим данным скидка действует, если " +
                "${d.condition(names)}. " + next.text)
        }
        phase = Phase.TERMS
        thresholdChoices = options
        val prompt = options.prompt(names)
        val back = if (options.previous == null) "" else " «Назад» вернёт к предыдущему вопросу."
        return Reply("Осталось пар порогов — ${options.size}. $prompt Ответь «да» или «нет».$back Для остановки напиши «Отмена».")
    }

    private val correction = Regex("""(?:исправь|исправить|измени|изменить)(?: пример| строку)?\s+№?([0-9]+)""")

    // В ремонте старые строки принадлежат оригиналу. Менять их можно
    // только через существующий вопрос об изменении условия.
    private fun editable(i: Int, state: CalculatorBoards) =
        source == null || i >= state.initialSize || examples[i] == failure

    private fun choices(state: CalculatorBoards): String {
        val indices = examples.indices.filter { editable(it, state) }
        return indices.joinToString("\n") { "№${it + 1} — ${examples[it].line()}" } +
            "\nНапиши «Исправить ${indices.first() + 1}» с нужным номером или ответь на вопрос. " + questionText(state)
    }

    private fun questionText(state: CalculatorBoards) =
        "Осталось формул — ${state.rules.size}. Какой ответ должен быть на входах ${question.joinToString(" ")}? Напиши число."

    private fun edit(text: String): Reply {
        val current = checkNotNull(boards)
        if (text.lowercase() == "назад") {
            phase = Phase.QUESTION
            editing = -1
            return Reply(questionText(current))
        }
        val initial = editing < current.initialSize
        if (initial && source != null) {
            if (text.lowercase() == "ввести заново") return repair(checkNotNull(source))
            return Reply("Чтобы свериться с оригиналом, напиши «Ввести заново» или «Назад».")
        }
        val old = examples[editing]
        val replacement = text.toIntOrNull()?.let { old.copy(expected = it) }
            ?: Example.parse(text, names.size)
            ?: return Reply("Нужен целый ответ или «Назад».")
        if (replacement.inputs in retired)
            return Reply("Эти входы были в прошлом контроле. Дай новые входы или напиши «Назад».")
        if (replacement == old) return Reply("Этот ответ уже записан. Введи другой или напиши «Назад».")
        if (!initial && replacement.inputs != old.inputs)
            return Reply("В этом уточнении можно изменить только ответ. Входы — ${old.inputs.joinToString(" ")}.")
        val keep = if (initial) current.initialSize else editing + 1
        val revised = examples.take(keep).toMutableList().apply { set(editing, replacement) }
        if (revised.distinctBy { it.inputs }.size != revised.size)
            return Reply("Такие входы уже есть. Исправь строку или напиши «Назад».")
        // Если изменилось основание выбора порогов, пересматриваем зависимые вопросы.
        val terms = missing
        if (initial && terms != null) {
            val options = terms.possible(revised)
            if (options.size == 0) return Reply("Эта правка исключает все варианты. Примеры сохранил. Попробуй ещё раз или напиши «Назад».")
            examples.clear()
            examples.addAll(revised)
            editing = -1
            discount = null
            boards = null
            question = emptyList()
            return clarify(options)
        }
        val next = if (initial) CalculatorBoards.start(names.size, revised, discount, expanded)
            else current.before(editing).answer(replacement)
        if (next.rules.isEmpty()) return Reply("Эта правка исключает все варианты. Примеры сохранил. Попробуй ещё раз или напиши «Назад».")
        examples.clear()
        examples.addAll(revised)
        editing = -1
        return search(next)
    }

    private fun search(
        state: CalculatorBoards = CalculatorBoards.start(names.size, examples, discount, expanded),
        accepted: Boolean = false
    ): Reply {
        check(state.size == examples.size && controls.isEmpty())
        val continued = state.previous != null && state.previous === boards
        boards = state
        val candidates = state.rules
        if (candidates.isEmpty()) {
            if (!expanded && discount == null && missing == null) {
                expanded = true
                val next = search()
                if (active) return next.copy(text = "Без повтора подходящей формулы нет. " +
                    "Проверяю варианты, в которых одна величина встречается дважды. " + next.text)
                return next
            }
            return stop("Нет подходящей формулы. Проверь примеры. Доступны +, − и ×, " +
                if (expanded) "включая один повтор." else "каждая величина один раз.")
        }
        // Только открытые строки. При правке основания или возврате к
        // предыдущему снимку заново проверяем все правила с повтором.
        alternatives = when {
            expanded || discount != null -> emptyList()
            continued -> alternatives.filter { it.agrees(examples.last()) }
            else -> Formula.all(names.size, true).filter { it.repeated && examples.all(it::agrees) }
        }
        if (candidates.size > 1) {
            if (examples.size >= openLimit) return stop("Осталось несколько формул. Не могу выбрать без новой подсказки.")
            question = when {
                retired.isNotEmpty() -> Formula.freshQuestion(candidates, names.size, retired + examples.map { it.inputs })
                    ?: return stop("Не нашёл одного нового вопроса, который различает все формулы. " +
                        "Расчёт не запускал. Начни новый заказ с другими примерами.")
                accepted -> Formula.afterConfirmation(checkNotNull(state.previous).rules, candidates, names.size)
                alternatives.isNotEmpty() -> {
                    val current = Formula.clarify(candidates, names.size, alternatives)
                    if (state.previous == null) current else Formula.resolveAll(current, candidates + alternatives)
                }
                else -> Formula.question(candidates, names.size, expanded)
            }
            phase = Phase.QUESTION
            return Reply(questionText(state))
        }
        selected = candidates.single()
        discount?.let {
            phase = Phase.BOUNDARY
            corners = it.corners(examples)
            return boundaryQuestion()
        }
        phase = Phase.CONTROL
        val hint = if (alternatives.isEmpty()) "" else {
            val option = if (examples.size < openLimit) " До контроля можно написать «Проверь повтор»." else ""
            " С повтором величины подходят ещё варианты." + option + " " + contrast(candidates.single())
        }
        return Reply("Две доски согласовали одну формулу в текущем поиске." + hint +
            " Дай отдельный контрольный пример с новыми входами. Использую его только для проверки. " +
            "Затем отправь пустую строку.")
    }

    private fun contrast(simple: Formula) =
        "Для различения попробуй входы ${simple.contrast(alternatives).joinToString(" ")}."

    private fun boundaryQuestion(): Reply {
        val intro = if (controls.isEmpty()) "Формула выбрана. Сверим границы по исходной задаче. " +
            "Эти ответы не участвуют в подборе. " else ""
        val values = names.zip(corners[controls.size]).joinToString { (name, value) -> "$name $value" }
        return Reply("${intro}Контроль ${controls.size + 1} из 4. Какой итог при таких значениях — $values? Напиши число.")
    }

    private fun plan(): Reply {
        phase = Phase.CONFIRM
        planned = clock()
        val action = if (source == null) "Одна короткая проверка формулы без модели. " else
            "Ремонт копии. Исходная версия даст ${source!!.state.formula.value(failure!!.inputs)}, " +
            "ожидается ${failure!!.expected}. Сначала воспроизведу расхождение, затем проверю новую версию. " +
            "Две пробы без модели, до пяти минут на серию без повтора. Оригинал сохраню. "
        val formula = checkNotNull(selected)
        val reuse = if (formula.repeated) {
            val slot = names.indices.single { i -> formula.id.count { it == 'a' + i } == 2 }
            "Величину «${names[slot]}» использую дважды. Вводить её нужно один раз. "
        } else ""
        val warning = if (alternatives.isEmpty()) "" else
            "Контроль не отличает эту формулу от вариантов с повтором. Подтверждай, только если " +
            "каждая величина используется один раз. Иначе отмени заказ и укажи «с повтором». "
        return Reply("План калькулятора\n${formula.format(names)}\n" + reuse + warning +
            "Открытых примеров — ${examples.size}, контрольных — ${controls.size}. " +
            action + "Температура неизвестна. " +
            "При совпадении сам проверю ещё один пример в памяти окна без нового запуска. " +
            "Предложу сохранить программу и сверю этот пример перед выдачей. " +
            "Напиши «Подтверждаю» в течение пяти минут или «Отмена».")
    }
}

/** Примеры для проверки упакованного окна. Сторону вводят один раз. */
internal fun sampleRepeat(four: Boolean, wrong: Boolean = false): ConfirmedOrder<VerifiedCalculation> {
    val chat = CalculatorDialogue()
    fun say(line: String) = checkNotNull(chat.receive(line)).also { check(it.permit == null) }.text
    say("Сделай калькулятор стоимости панели")
    if (four) {
        say("сторона цена доставка скидка; повтор")
        say("4 3 7 5 = 50")
        say("6 2 4 1 = 75")
    } else {
        say("сторона цена доставка")
        say("4 3 7 = 55")
    }
    check("контрольный пример" in say(""))
    val answer = (if (four) 12 else 19) + if (wrong) 1 else 0
    say((if (four) "3 2 1 7" else "3 2 1") + " = $answer")
    check("«сторона» использую дважды" in say(""))
    return checkNotNull(chat.receive("Подтверждаю")?.permit)
}

internal fun sampleDiscount(wrong: Int = -1): ConfirmedOrder<VerifiedCalculation> {
    val chat = CalculatorDialogue()
    fun say(line: String) = checkNotNull(chat.receive(line)).also { check(it.permit == null) }.text
    say("Сделай калькулятор")
    val labels = "цена количество доставка; скидка 4 если цена >= 10 и "
    check("Повтори" in say(labels + "цена >= 3"))
    check("Повтори" in say(labels + "количество >= -100"))
    check("Повтори" in say(labels + "количество >= 3 или другое условие"))
    say(labels + "количество >= 3")
    say("12 3 5 = 37")
    say("6 2 8 = 20")
    check("Контроль 1 из 4" in say(""))
    check("Контроль 1 из 4" in say("Подтверждаю"))
    var reply = ""
    for ((i, answer) in listOf(18, 27, 20, 26).withIndex()) {
        reply = say((if (wrong == i) answer + 1 else answer).toString())
        if (i < 3) check("Контроль ${i + 2} из 4" in reply)
    }
    check("цена ≥ 10 и количество ≥ 3" in reply && "контрольных — 4" in reply)
    return checkNotNull(chat.receive("Подтверждаю")?.permit)
}

internal fun sampleInferredDiscount(wrong: Int = -1): ConfirmedOrder<VerifiedCalculation> {
    val chat = CalculatorDialogue()
    fun say(line: String) = checkNotNull(chat.receive(line)).also { check(it.permit == null && it.before == null) }.text
    say("Сделай калькулятор")
    say("цена количество доставка; скидка 4 если цена >= ? и количество >= ?")
    say("12 3 5 = 37")
    say("9 3 7 = 34")
    say("12 2 6 = 30")
    val first = say("")
    check("пар порогов — 3" in first && "цена = 10" in first)
    check(say("Подтверждаю") == first && say("10") == first)
    check("пар порогов — 2" in say("нет"))
    check(say("назад") == first)
    val terms = say("да")
    check("цена ≥ 10 и количество ≥ 3" in terms && "Контроль 1 из 4" in terms)
    check("Контроль 1 из 4" in say("Подтверждаю"))
    for ((i, answer) in listOf(18, 27, 20, 26).withIndex()) {
        val reply = say((if (i == wrong) answer + 1 else answer).toString())
        check(if (i == 3) "План калькулятора" in reply else "Контроль ${i + 2} из 4" in reply)
    }
    return checkNotNull(chat.receive("Подтверждаю")?.permit)
}

internal fun sampleDeliveryRange(): ConfirmedOrder<VerifiedCalculation> {
    val chat = CalculatorDialogue()
    fun say(line: String) = checkNotNull(chat.receive(line)).also { check(it.permit == null) }.text
    say("Сделай калькулятор")
    say("цена количество расстояние; скидка 4 если количество >= ? и расстояние <= ?")
    for (row in listOf("5 3 8 = 19", "6 2 8 = 20", "7 3 11 = 32", "0 3 8 = 4")) say(row)
    val prompt = say("Готово")
    check("пар порогов — 3" in prompt && "расстояние = 10" in prompt)
    check("расстояние = 9" in say("нет"))
    check(say("назад") == prompt)
    val start = say("да")
    check("количество ≥ 3 и расстояние ≤ 10" in start && "Контроль 1 из 4" in start)
    for (answer in listOf("13", "12", "14")) say(answer)
    check("План калькулятора" in say("9"))
    return checkNotNull(chat.receive("Подтверждаю")?.permit)
}

internal fun sampleCalculator(target: Int = 84, twoRows: Boolean = false): ConfirmedOrder<VerifiedCalculation> {
    val chat = CalculatorDialogue()
    check(chat.receive("Не делай калькулятор") == null)
    val lines = listOf("Сделай мне калькулятор стоимости заказа", "цена количество доставка скидка",
        "12 3 5 2 = 39", "6 2 8 1 = 19")
    for (line in lines + (if (twoRows) listOf("") else listOf("7 4 0 3 = 25", ""))) {
        check(checkNotNull(chat.receive(line)).permit == null)
    }
    check("уже были" in chat.receive("12 3 5 2 = 39")!!.text)
    check(chat.receive("17 5 3 4 = $target")!!.permit == null)
    val plan = checkNotNull(chat.receive(""))
    check("План калькулятора" in plan.text && "цена * количество" in plan.text && plan.permit == null)
    val permit = checkNotNull(chat.receive("Подтверждаю")?.permit)
    check(!chat.active && chat.receive("Подтверждаю") == null)
    return permit
}

internal fun checkCalculator() {
    val sample = sampleCalculator()
    check(sample.consume() == """["CALC1","ab*c+d-",[[12,3,5,2],[6,2,8,1],[7,4,0,3],[17,5,3,4]]]""")
    check(runCatching { sample.consume() }.isFailure)
    check(runCatching { sample.order.checked("CALC1 39 19 25") }.isFailure)
    check(runCatching { sample.order.checked("CALC1 39 19 25 85") }.isFailure)
    val expected = "CALC1 39 19 25 84"
    val verified = sample.order.checked(expected)
    check(verified.controlCount == 1)
    val names = verified.labels.toMutableList()
    val first = verified.examples.first().inputs.toMutableList()
    val open = verified.examples.mapIndexed { i, row -> if (i == 0) row.copy(inputs = first) else row }
    val controls = mutableListOf(Example(listOf(17, 5, 3, 4), 84))
    val fixed = CalculatorOrder(names, verified.formula, open, controls)
    first.clear()
    names.clear()
    controls.clear()
    check(fixed.checked(expected) == verified && fixed.wire() == sample.order.wire())
    val wrong = sampleCalculator(85)
    check(wrong.order.wire() == sample.order.wire())
    check(runCatching { wrong.order.checked(expected) }.exceptionOrNull() is ControlMismatch)
    for (n in 3..4) {
        val rules = Formula.all(n)
        check(rules.size == if (n == 3) 26 else 266)
        for (f in rules) {
            for (bits in 0 until (1 shl n)) {
                val x = List(n) { (bits shr it) and 1 }
                check(f.agrees(Example(x, com.uroboros.calculator.calculate(f.id, x))))
                check(!f.agrees(Example(x, Int.MIN_VALUE)))
            }
        }
    }
    var now = 0L
    val chat = CalculatorDialogue { now }
    fun begin() {
        chat.receive("Сделай калькулятор")
        chat.receive("цена количество доставка скидка")
        check("Нужны" in chat.receive("101 1 1 1 = 1")!!.text)
        chat.receive("12 3 5 2 = 39")
        val q = checkNotNull(chat.receive(""))
        check("формул" in q.text)
        val xs = q.text.substringAfter("входах ").substringBefore("?").split(" ").map { it.toInt() }
        val value = xs[0] * xs[1] + xs[2] - xs[3]
        check("контрольный" in chat.receive(value.toString())!!.text)
        chat.receive("17 5 3 4 = 84")
        check("План" in chat.receive("")!!.text)
    }
    begin()
    check(chat.receive("Отмена")!!.permit == null && !chat.active)
    begin()
    now += TimeUnit.MINUTES.toNanos(5)
    check(chat.receive("Подтверждаю")!!.permit == null && !chat.active)
    begin()
    check(chat.receive("да")!!.permit == null && !chat.active)
}
