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
