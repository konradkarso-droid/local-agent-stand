package com.uroboros.will.tasks

/** The UI can observe a series, never authorise, resume or complete it. */
internal enum class Stage(val ru: String, val en: String) {
    INPUT("Входы", "Inputs"), RULE("Формула", "Formula"), PLAN("План", "Plan"),
    REPLAY("Повтор", "Replay"), GATE("Защита", "Safety"), RUN("Расчёт", "Run"),
    CHECK("Сверка", "Check"), SAVE("Выдача", "Delivery")
}

internal data class BuildView(
    val stage: Stage, val labels: List<String>, val rule: Formula?, val repair: Boolean,
    val state: State = State.WAIT, val reason: String = ""
) {
    enum class State { WAIT, ACTIVE, STOP, DONE }
    val route get() = Stage.entries.filter { repair || it != Stage.REPLAY }
}

/** Successful active intervals only. Timings are local to the current window.
 * Creation, repair and manual delivery have separate baselines. */
internal class Pace(private val now: () -> Long = System::nanoTime) {
    private val samples = mutableMapOf<Pair<Boolean,Stage>, ArrayDeque<Long>>()
    private var start = 0L
    private var current: Stage? = null
    private var repair = false

    @Synchronized fun begin(fixing: Boolean, saving: Boolean = false) {
        repair = fixing
        current = when {
            saving -> Stage.SAVE
            fixing -> Stage.REPLAY
            else -> Stage.GATE
        }
        start = now()
    }

    @Synchronized fun advance(next: Stage?) {
        val step = current ?: return
        val at = now()
        if (next != null && next.ordinal <= step.ordinal) return
        val durations = samples.getOrPut(repair to step) { ArrayDeque() }
        durations.addLast((at - start).coerceAtLeast(1L))
        if (durations.size > 9) durations.removeFirst()
        current = next
        start = at
    }

    @Synchronized fun abort() { current = null }

    data class Reading(val step: Stage, val elapsed: Long, val remaining: Long?, val overdue: Boolean = false)
    @Synchronized fun read(): Reading? {
        val step = current ?: return null
        val elapsed = (now() - start).coerceAtLeast(0)
        val last = if (step == Stage.SAVE) Stage.SAVE else Stage.CHECK
        var total = 0L
        for (index in step.ordinal..last.ordinal) {
            val values = samples[repair to Stage.entries[index]]
            if (values == null || values.size < 2) return Reading(step, elapsed, null)
            val median = values.sorted()[values.size / 2]
            // Once the current stage overruns, stop promising a completion time.
            if (index == step.ordinal && elapsed >= median) return Reading(step, elapsed, null, overdue = true)
            total += median
        }
        return Reading(step, elapsed, total - elapsed)
    }
}

internal fun checkPace() {
    var time = 0L
    val p = Pace { time }
    repeat(2) {
        p.begin(false)
        check(p.read()!!.remaining == null)
        time += 5
        p.advance(Stage.RUN)
        time += 7
        p.advance(Stage.CHECK)
        time += 2
        p.advance(null)
        time += 200_000
        check(p.read() == null)
    }
    p.begin(false)
    check(p.read()!!.remaining == 14L)
    time += 2
    check(p.read()!!.remaining == 12L)
    p.advance(Stage.RUN)
    check(p.read()!!.remaining == 9L)
    time += 8
    check(p.read()!!.remaining == null && p.read()!!.overdue)
    p.abort()
    check(p.read() == null)
    p.begin(true)
    check(p.read()!!.step == Stage.REPLAY && p.read()!!.remaining == null)
    p.abort()
    p.begin(false, saving = true)
    check(p.read()!!.remaining == null && p.read()!!.step == Stage.SAVE)
    p.abort()
}
