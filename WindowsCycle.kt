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
            result = checked
        }
        return checked
    }

    @Synchronized fun complete(value: Any?) {
        val checked = checkNotNull(result)
        result = null
        if (ticket.kind.delivery) {
            check(checked is VerifiedCalculation && checked === value)
            ticket.verified(checked)
        } else {
            check(checked is Int && checked == value)
            ticket.append("DONE")
        }
    }
}

/** Проверяем границы заказа на ответах с известными значениями, без запуска Песочницы. */
internal fun checkOrderSteps() {
    val directory = java.nio.file.Files.createTempDirectory("check-orders-").toRealPath()
    try {
        val book = OrderJournal(directory.resolve("journal"))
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
        val folder = Delivery.save(corrected, directory, ChainProcess(continuation = repairTicket), original)
        check(Original.read(folder).state.parent == original.revision)
        check("Допущено проб — 2" in book.describe(repair.id))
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
