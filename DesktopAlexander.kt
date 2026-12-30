package com.uroboros.will.tasks

import com.uroboros.memory.*
import com.uroboros.memory.dream.CuriosityFollowUp
import com.uroboros.safety.SafetyZone
import com.uroboros.safety.SafetyZoneSource
import com.uroboros.search.SearchIntent
import com.uroboros.util.TextFold
import com.uroboros.will.*
import com.uroboros.will.forge.StockReview
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.runBlocking
import org.json.JSONObject

// Единственный собеседник процесса — стенд. Текст реплики не разбирается как сообщение протокола.
private val input = System.`in`.bufferedReader(Charsets.UTF_8)
private fun receive(op: String): JSONObject {
    val data = JSONObject(checkNotNull(input.readLine()))
    require(data.getString("op") == op)
    return data
}

private fun send(op: String, vararg fields: Pair<String, Any>) {
    val row = JSONObject().put("op", op)
    for ((key, value) in fields) row.put(key, value)
    println(row)
    System.out.flush()
}

private val token = Regex("""[\p{L}]+""")
private val veto = Regex("""[?;:.«»"“”<>\n`]|(?<!\p{L})(?:не|нет|если|стоп|отмен\p{L}*|нельзя|или|объясни|скачай|удали|запусти|отправь|передумал)(?!\p{L})""")

/** Отбираем только виды работ из D01. Это выбор следующего вопроса, без права на запуск. */
internal fun direction(text: String): String {
    val line = TextFold.fold(text.trim()).trimEnd('!', '.')
    if (text.length !in 1..1600 || SearchIntent.hasLink(text) ||
        !CuriosityFollowUp.ownSpeech(text)) return "stop"
    // В описании журнала «не допускай ухода в минус» относится к списанию.
    // Исключение ведёт только в обсуждение проекта. Любой другой запрет сохраняется.
    if (ChatTaskPlan.applicationRequest(line)) {
        return if (veto.containsMatchIn(StockReview.withoutStockRule(line))) "stop" else "project"
    }
    if (veto.containsMatchIn(line)) return "stop"
    val words = token.findAll(line).map { it.value }.toList().dropWhile { it in SentenceKind.LEAD_INS }
    val verb = words.firstOrNull() ?: return "ask"
    val subject = words.drop(1).dropWhile { it in setOf("мне", "пожалуйста", "простой", "простую") }
    val fix = verb in setOf("исправь", "отремонтируй", "почини")
    if (!fix && verb !in setOf("создай", "сделай", "напиши", "построй", "собери")) return "ask"
    if ("и" in subject || "без" in subject || "пример" in subject) return "ask"
    val name = subject.firstOrNull()
    if (name == "калькулятор") return if (fix) "review" else "program"
    if ((name == "функцию" && subject.drop(1).any { it.startsWith("строк") }) ||
        (name == "строковую" && subject.getOrNull(1) == "функцию")) return if (fix) "repair" else "build"
    return "ask"
}

private fun route(): Boolean {
    val dialogue = ForgeDialogue()
    repeat(5) {
        val text = receive("turn").getString("text")
        if (dialogue.active || direction(text) == "project") {
            val reply = ChatTaskPlan.receiveForge(dialogue, text, ChatTaskPlan.forgeBuildRequest(text))
            if (reply == null || reply.task != null || reply.project != null) {
                send("stop")
                return false
            }
            send(if (dialogue.active) "question" else "plan", "message" to reply.message)
            if (!dialogue.active) return false
        } else {
            when (val mode = direction(text)) {
                "ask" -> if (it == 0) send("question", "message" to
                    "Что поручить? Могу составить план приложения, собрать калькулятор или проверить строковую функцию. Опиши действие.")
                else { send("stop"); return false }
                "stop" -> { send("stop"); return false }
                else -> { send("mode", "mode" to mode); return mode != "review" }
            }
        }
    }
    send("stop")
    return false
}

private fun complete(report: JSONObject, name: String, count: Int): Boolean {
    val section = report.optJSONObject(name) ?: return false
    return listOf("total", "kotlin", "python").all { section.opt(it) == count } &&
        listOf("different", "both_wrong").all { !section.has(it) || section.opt(it) == 0 }
}

private data class Attempt(val status: String, val passed: Boolean)

/** Каждый вызов соответствует одному подтверждённому снимку. Повтор внутри TOTE запрещён. */
private suspend fun step(row: JSONObject, key: String, turn: String): Boolean {
    val open = row.getInt("open")
    val control = row.getInt("control")
    require(open in 1..18 && control in 1..16 && row.get("confirmed") == true)
    val zoneNow = SafetyZone.valueOf(row.getString("zone"))
    val monitor = object : SafetyZoneSource { override val zone = MutableStateFlow(zoneNow) }
    val session = "$turn/$key"
    val component = "DesktopForge"
    val type = ActionType.EXTERNAL_PROCESS
    val owner = row.getString("owner")
    val grant = TaskAuthorization.grantedByHuman(type, component, session, owner)
    val request = ActionRequest(type, component, provenance = ActionProvenance.CODE,
        crossesDeviceBoundary = true, isReversible = false, taskSessionId = session)
    val decision = ActionGate.evaluate(request, authorization = grant)
    if (zoneNow == SafetyZone.CRITICAL || decision.result != GateResult.ALLOW) {
        send("denied", "turn" to turn, "risk" to decision.riskWeight)
        return false
    }
    val loop = ToteEngine<Attempt?>(
        test = StepTest { result ->
            StepOutcome(result?.passed == true, result?.passed == true, result?.status ?: "pending",
                awaitingFirstAttempt = result == null)
        },
        operate = StepOperate { _, _ ->
            check(grant.covers(type, component, session, System.currentTimeMillis()))
            send("admit", "turn" to turn, "grant" to grant.id, "risk" to decision.riskWeight)
            val actual = receive("result")
            require(actual.getString("turn") == turn)
            val state = actual.getString("status")
            val passed = state == "passed" && complete(actual, "open", open) && complete(actual, "control", control)
            Attempt(state, passed)
        },
        watchdog = monitor, maxIterations = 1, verifyLastOperation = true
    )
    val outcome = loop.run(null)
    val state = when (outcome) {
        is ToteResult.Success -> outcome.finalState
        is ToteResult.HardStopped -> outcome.lastState
        is ToteResult.Evacuated -> null
    }
    val ok = outcome is ToteResult.Success && state?.passed == true
    val write = if (ok) ActionGate.evaluate(ActionRequest(ActionType.FILE_WRITE, component,
        provenance = ActionProvenance.CODE, crossesDeviceBoundary = false, isReversible = true,
        taskSessionId = session)) else null
    val verified = state != null && if (state.status == "passed") {
        ok && write?.result == GateResult.ALLOW && !grant.isExpired(System.currentTimeMillis())
    } else !ok
    send("verified", "turn" to turn, "accepted" to verified, "passed" to ok, "write" to (write?.result?.name ?: "NONE"))
    return verified && state?.status == "stopped"
}

fun main(args: Array<String>) = runBlocking {
    if (args.contentEquals(arrayOf("--check"))) {
        check(direction("Сделай калькулятор стоимости заказа") == "program")
        check(direction("Исправь функцию выбора строки") == "repair")
        check(direction("Исправь калькулятор") == "review")
        check(direction("Не делай калькулятор") == "stop")
        check(direction("Создай приложение для заметок") == "project")
        val stock = "Создай приложение для учёта материалов, не допускай ухода в минус"
        check(direction(stock) == "project")
        check(direction("Не $stock") == "stop")
        check(direction("$stock, не создавай приложение") == "stop")
        check(direction("$stock, стоп") == "stop")
        check(direction("Сделай калькулятор, не допускай ухода в минус") == "stop")
        println("ALEXANDER-1")
        return@runBlocking
    }
    require(args.isEmpty())
    send("ready")
    if (!route()) return@runBlocking
    var order: String? = null
    val seen = mutableSetOf<String>()
    // Тот же предел уточнений, что в run_order.MAX_QUESTIONS.
    for (number in 0..2) {
        val row = receive("step")
        val key = row.getString("key")
        require(key.matches(Regex("alexander-[0-9a-f]{32}")) && (order == null || order == key))
        order = key
        val turn = row.getString("turn")
        require(turn.matches(Regex("[0-9a-f]{64}")) && seen.add(turn) && row.getInt("index") == number)
        if (!step(row, key, turn)) break
    }
}
