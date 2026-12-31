package com.uroboros.will.tasks

import com.uroboros.safety.SafetyZone
import com.uroboros.safety.SafetyZoneSource
import com.uroboros.will.StepOperate
import com.uroboros.will.StepOutcome
import com.uroboros.will.StepTest
import com.uroboros.will.ToteEngine
import com.uroboros.will.ToteResult
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.runBlocking

/** Without a hardware reading, keep WARNING for bounded orders. The Falcon broker also monitors NVML. */
internal class WindowCycle(
    private val monitor: SafetyZoneSource = object : SafetyZoneSource {
        override val zone = MutableStateFlow(SafetyZone.WARNING)
    }
) {
    fun checkActive() = check(monitor.zone.value != SafetyZone.CRITICAL)

    /** Operate can run once only. Success requires the independent check of that response. */
    fun <T : Any> once(operation: () -> String, verify: (String) -> T): T = runBlocking {
        var verified: T? = null
        val loop = ToteEngine<String?>(
            test = StepTest { reply ->
                checkActive()
                if (reply == null) StepOutcome(false, false, "pending", awaitingFirstAttempt = true)
                else {
                    verified = verify(reply)
                    StepOutcome(true, true, "checked")
                }
            },
            operate = StepOperate { _, _ ->
                checkActive()
                operation()
            },
            watchdog = monitor, maxIterations = 1, verifyLastOperation = true
        )
        check(loop.run(null) is ToteResult.Success)
        checkActive()
        checkNotNull(verified)
    }
}

/** Одно подтверждение задаёт точный порядок шагов. В квитанцию уходят только
 * события. Образцы и ответы контроля остаются у проверяющей стороны. */
internal class OrderSteps(private val approved: ConfirmedOrder<*>, private val ticket: OrderJournal.Ticket) {
    init {
        require(approved.order !is Reproduce && ticket.id == approved.id && ticket.kind == approved.kind)
    }

    private var next: ConfirmedOrder<*>? = approved.before ?: approved
    private var running: ConfirmedOrder<*>? = null
    private var result: Any? = null
    private var experiment: FormulaExperiment? = null

    @Synchronized fun expect(step: ConfirmedOrder<*>) {
        check(step === next && step.id == ticket.id && step.kind == ticket.kind)
    }

    @Synchronized fun start(step: ConfirmedOrder<*>): String {
        expect(step)
        next = null
        val wire = step.consume()
        ticket.append("RUN")
        running = step
        return wire
    }

    @Synchronized fun <T : Any> verify(step: ConfirmedOrder<T>, reply: String): T {
        check(step === running)
        running = null
        val checked = step.order.checked(reply)
        if (step === approved.before) {
            check(checked == true)
            ticket.append("REPRODUCED")
            next = approved
        } else {
            check(step === approved)
            // Только после успешной сверки CALC1 и независимого контроля.
            if (checked is VerifiedCalculation) {
                val original = (approved.before?.order as? Reproduce)?.original
                experiment = (step.order as CalculatorOrder).experiment(original?.state?.formula)
            }
            result = checked
        }
        return checked
    }

    @Synchronized fun complete(value: Any?) {
        val checked = checkNotNull(result)
        result = null
        if (ticket.kind == OrderJournal.Kind.STOCK) {
            check(checked is VerifiedStock && checked === value)
            ticket.verified(checked)
        } else if (ticket.kind.delivery) {
            check(checked is VerifiedCalculation && checked === value)
            ticket.verified(checked, (approved.before?.order as? Reproduce)?.original, checkNotNull(experiment))
        } else {
            check(checked is Int && checked == value)
            ticket.append("DONE", tokens = checked.takeIf { ticket.kind == OrderJournal.Kind.FALCON })
        }
    }
}

/** Проверяем границы заказа на ответах с известными значениями, без запуска Песочницы. */
internal fun checkOrderSteps() {
    val directory = java.nio.file.Files.createTempDirectory("check-orders-").toRealPath()
    try {
        val book = OrderJournal(directory.resolve("journal"))
        checkCorrection(directory, book)
        checkDiscount(directory, book)
        val order = sampleCalculator(twoRows = true)
        val ticket = book.begin(order.kind, order.id)
        val steps = OrderSteps(order, ticket)
        check(runCatching { OrderSteps(order, book.begin(OrderJournal.Kind.REPAIR)) }.isFailure)
        check(runCatching { steps.verify(order, "CALC1 39 19 84") }.isFailure)
        steps.start(order)
        val value = steps.verify(order, "CALC1 39 19 84")
        check(runCatching { ticket.requireDelivery(value) }.isFailure)
        steps.complete(value)
        check(runCatching { steps.complete(value) }.isFailure)
        check(runCatching { Delivery.save(value, directory, ChainProcess()) }.isFailure)
        val writer = ChainProcess(continuation = ticket)
        val other = sampleCalculator(twoRows = true).order.checked("CALC1 39 19 84")
        check(runCatching { Delivery.save(other, directory, writer) }.isFailure)
        check(runCatching { Delivery.save(value.copy(), directory, writer) }.isFailure)
        val original = Original.read(Delivery.save(value, directory, writer))
        check("выдана" in book.describe(order.id))
        check(runCatching { ticket.requireDelivery(value) }.isFailure)

        val attempt = repairSample(original)
        val repair = checkNotNull(attempt.permit)
        val before = checkNotNull(attempt.before)
        check(before.id == repair.id && before.kind == repair.kind)
        val repairTicket = book.begin(repair.kind, repair.id)
        val sequence = OrderSteps(repair, repairTicket)
        check(runCatching { sequence.start(repair) }.isFailure)
        check(runCatching { sequence.start(checkNotNull(repairSample(original).before)) }.isFailure)
        sequence.start(before)
        check(runCatching { sequence.start(repair) }.isFailure)
        check(sequence.verify(before, "CALC1 19"))
        check(runCatching { sequence.start(before) }.isFailure)
        sequence.start(repair)
        val corrected = sequence.verify(repair, "CALC1 39 22 21")
        sequence.complete(corrected)
        val file = original.folder.resolve("receipt.json")
        val backup = java.nio.file.Files.readAllBytes(file)
        val destination = directory.resolve("Calculator-" + repair.id.take(8))
        val holder = ChainProcess(continuation = repairTicket)
        try {
            java.nio.file.Files.writeString(file, "{}")
            repeat(2) {
                val stale = runCatching { Delivery.save(corrected, directory, holder, original) }
                check(stale.exceptionOrNull() is OriginalMismatch && !holder.saving)
                check(java.nio.file.Files.notExists(destination))
            }
            check("Выдачи не было" in book.describe(repair.id))
            check(runCatching { repairTicket.append("RUN") }.isFailure)
            check(runCatching { repairTicket.requireDelivery(corrected.copy(), original) }.isFailure)
        } finally {
            java.nio.file.Files.write(file, backup)
        }
        check(runCatching { repairTicket.requireDelivery(corrected, Original.read(original.folder)) }.isFailure)
        repairTicket.requireDelivery(corrected, original)

        // Оригинал изменился уже после подготовки файлов, до самого переноса.
        var moved = false
        try {
            java.nio.file.Files.delete(file)
            val changed = runCatching { holder.publish(destination) { moved = true } }
            check(changed.exceptionOrNull() is OriginalMismatch && !moved && !holder.saving)
        } finally {
            java.nio.file.Files.write(file, backup)
        }
        check("Выдачи не было" in book.describe(repair.id))
        val folder = Delivery.save(corrected, directory, ChainProcess(continuation = repairTicket), original)
        check(Original.read(folder).state.parent == original.revision)
        check("Допущено проб — 2" in book.describe(repair.id))
        check("Программа выдана" in book.describe(repair.id))
        check(runCatching { repairTicket.requireDelivery(corrected, original) }.isFailure)
        original.unchanged()

        val failed = repairSample(original)
        val denied = checkNotNull(failed.permit)
        val first = checkNotNull(failed.before)
        val blocked = OrderSteps(denied, book.begin(denied.kind, denied.id))
        blocked.start(first)
        check(runCatching { blocked.verify(first, "CALC1 22") }.isFailure)
        check(runCatching { blocked.start(denied) }.isFailure)
        check(runCatching { blocked.complete(corrected) }.isFailure)
    } finally {
        java.nio.file.Files.walk(directory).use { paths ->
            paths.sorted(Comparator.reverseOrder()).forEach { java.nio.file.Files.delete(it) }
        }
    }
}

private fun checkDiscount(directory: java.nio.file.Path, book: OrderJournal) {
    val order = sampleDiscount()
    val expected = "CALC1 37 20 18 27 20 26"
    val ticket = book.begin(order.kind, order.id)
    val steps = OrderSteps(order, ticket)
    val payload = steps.start(order)
    check(payload == """["CALC1","ab*c+d-",[[12,3,5,4],[6,2,8,0],[9,2,0,0],[9,3,0,0],[10,2,0,0],[10,3,0,4]]]""")
    check(runCatching { order.consume() }.isFailure)
    for (i in 0..3) {
        val wrong = sampleDiscount(i)
        check(wrong.order.wire() == payload)
        check(runCatching { wrong.order.checked(expected) }.exceptionOrNull() is ControlMismatch)
    }
    check(runCatching { order.order.checked("CALC1 37 20 18 27 20 30") }.isFailure)
    val value = steps.verify(order, expected)
    steps.complete(value)
    val source = Original.read(Delivery.save(value, directory, ChainProcess(continuation = ticket)))
    check(source.state.examples.size == 2 && source.state.controlCount == 4)
    check(source.state.formula.plan.descriptor == "ab*c+|0,10,1,3,4")
    val replay = Reproduce(source, Example(listOf(10, 3, 5), 35))
    check(replay.wire() == """["CALC1","ab*c+d-",[[10,3,5,4]]]""")
    check(replay.checked("CALC1 31"))
}

private fun checkCorrection(directory: java.nio.file.Path, book: OrderJournal) {
    val chat = CalculatorDialogue()
    fun say(input: String): String {
        val reply = checkNotNull(chat.receive(input))
        check(reply.permit == null && reply.before == null)
        return reply.text
    }
    // На 2 3 5 оба правила a+b-c и c-a-b дают ноль. Проверяем
    // различимость и сохранение заданного вопроса, без привязки к
    // старой подсказке 1 0 0 или к конкретной версии выбора входов.
    fun inputs(reply: String): List<Int> {
        check("Осталось формул — 2." in reply && "на входах " in reply)
        val x = reply.substringAfter("на входах ").substringBefore('?').split(' ').map(String::toInt)
        check(x.size == 3 && x.all { it in -100..100 } && x[0] + x[1] != x[2])
        return x
    }
    fun begin(): List<Int> {
        say("Сделай калькулятор")
        say("ширина длина высота")
        say("0 0 0 = 0")
        check("2 3 5?" in say(""))
        return inputs(say("0"))
    }
    val x = begin()
    // Подставляем ответ третьего правила, согласного с первой строкой.
    // Это сохраняет проверку подсказки исправить именно вторую строку.
    val expected = x[0] + x[1] - x[2]
    val other = listOf(x[0] * x[1] * x[2], x.sum(), x[0] - x[1] + x[2], x[1] + x[2] - x[0])
        .first { it != expected && it != -expected }
    check("№2" in say(other.toString()))
    check(inputs(say("Подтверждаю")) == x)
    check(inputs(say("Исправить 400")) == x)
    check("2 3 5 = 0" in say("Исправить 2"))
    check("исключает" in say("999"))
    check(inputs(say("Назад")) == x)
    check("контрольный" in say(expected.toString()))
    say("Отмена")
    check(!chat.active)

    begin()
    say("0")
    check("№1" in say("Примеры"))
    say("Исправь строку №1")
    check("сохранил" in say("0 0 0 = 10"))
    say("Назад")
    say("Исправить 2")
    check("контрольный" in say("30"))
    check("уже были" in say("2 3 5 = 30"))
    say("3 2 4 = 24")
    check("Открытых примеров — 2" in say(""))
    val created = checkNotNull(chat.receive("Подтверждаю")?.permit)
    check(chat.receive("Подтверждаю") == null)
    val ticket = book.begin(created.kind, created.id)
    val flow = OrderSteps(created, ticket)
    flow.start(created)
    val product = flow.verify(created, "CALC1 0 30 24")
    flow.complete(product)
    val source = Original.read(Delivery.save(product, directory, ChainProcess(continuation = ticket)))
    check(source.state.examples.map { it.expected } == listOf(0, 30))

    chat.repair(source)
    say("2 3 5 = 0")
    inputs(say("Условие изменилось"))
    say("0")
    check("доступного" in say("Исправить 1"))
    say("Исправить 2")
    check("Ввести заново" in say("Подтверждаю"))
    say("Ввести заново")
    check("раньше было 30" in say("2 3 5 = 11"))
    check("контрольный" in say("Условие изменилось"))
    say("3 2 4 = 10")
    check("Ремонт копии" in say(""))
    val repair = checkNotNull(chat.receive("Подтверждаю"))
    val permit = checkNotNull(repair.permit)
    check(permit.id != created.id && permit.before?.id == permit.id)
    check((permit.before?.order as Reproduce).failure.expected == 11)
    check(permit.order.checked("CALC1 0 11 10").parent == source.revision)
    source.unchanged()
}

internal fun checkWindowCycle() {
    val monitor = object : SafetyZoneSource { override val zone = MutableStateFlow(SafetyZone.WARNING) }
    val cycle = WindowCycle(monitor)
    var calls = 0
    check(cycle.once({ calls++; "26" }, String::toInt) == 26 && calls == 1)
    check(runCatching { cycle.once({ calls++; "wrong" }, String::toInt) }.isFailure && calls == 2)
    check(runCatching { cycle.once({ calls++; error("lost") }, String::toInt) }.isFailure && calls == 3)
    check(runCatching { cycle.once({
        calls++
        monitor.zone.value = SafetyZone.CRITICAL
        "26"
    }, String::toInt) }.isFailure && calls == 4)
    check(runCatching { cycle.once({ calls++; "26" }, String::toInt) }.isFailure && calls == 4)
}
