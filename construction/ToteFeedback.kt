import com.uroboros.safety.SafetyZone
import com.uroboros.safety.SafetyZoneSource
import com.uroboros.will.StepOperate
import com.uroboros.will.StepOutcome
import com.uroboros.will.StepTest
import com.uroboros.will.StepUnavailable
import com.uroboros.will.ToteEngine
import com.uroboros.will.ToteResult
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.runBlocking

/** Только для опыта JVM. Вход — доска итогов и правила, без модели и файлов. */
private suspend fun solve(board: Feedback, monitor: SafetyZoneSource): String {
    val loop = ToteEngine<List<Int>>(
        test = StepTest { state ->
            check(state == board.current)
            if (board.status == "cycle") throw StepUnavailable("cycle")
            StepOutcome(board.status == "stable", true, state.joinToString(","),
                awaitingFirstAttempt = board.steps == 0)
        },
        operate = StepOperate { _, _ ->
            board.step()
            board.current
        },
        watchdog = monitor, maxIterations = 32, verifyLastOperation = true
    )
    when (val outcome = loop.run(board.current)) {
        is ToteResult.Success -> check(board.status == "stable")
        is ToteResult.HardStopped -> check(board.status == "limit")
        is ToteResult.Evacuated -> {
            if (monitor.zone.value == SafetyZone.CRITICAL) return "stopped"
            check(outcome.reason == "cycle" && board.status == "cycle")
        }
    }
    return board.report()
}

fun main() = runBlocking {
    val monitor = object : SafetyZoneSource {
        override val zone = MutableStateFlow(SafetyZone.CRITICAL)
    }
    val blocked = Feedback(listOf(50, 50), listOf(Arc(0, 1, 50, 50, -3, 0)))
    check(solve(blocked, monitor) == "stopped" && blocked.steps == 0)
    monitor.zone.value = SafetyZone.WARNING
    generateSequence(::readLine).forEach { line ->
        val (values, rules) = line.split('|')
        val arcs = rules.split(';').map { text ->
            val x = text.split(',').map(String::toInt)
            Arc(x[0], x[1], x[2], x[3], x[4], x[5])
        }
        println(solve(Feedback(values.split(',').map(String::toInt), arcs), monitor))
    }
}
