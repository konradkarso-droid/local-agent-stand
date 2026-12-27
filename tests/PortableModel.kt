package checks

import com.uroboros.llm.GenerationEnd
import com.uroboros.llm.ModelGateway
import com.uroboros.llm.ModelReply
import com.uroboros.memory.judge.EngineJudgeLlm
import com.uroboros.memory.judge.JudgeGenerationException
import com.uroboros.memory.judge.MemoryJudge
import com.uroboros.safety.HomeEvents.Work
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.runBlocking

/** Только при сборке. У контрольного исполнителя нет файлов модели, истории или прав на запуск. */
fun main() = runBlocking {
    val first = "Магазин открыт."
    val second = "Магазин закрыт."
    val questions = listOf(MemoryJudge.request(first, second), MemoryJudge.request(second, first))

    suspend fun study(vararg answers: ModelReply): MemoryJudge.Verdict {
        var index = 0
        val gateway = ModelGateway { messages, tokens, layer, work ->
            check(work == Work.JUDGE && layer == null && tokens == 2)
            check(messages == listOf("system" to MemoryJudge.SYSTEM, "user" to questions[index]))
            answers[index++]
        }
        try {
            return MemoryJudge.judge(EngineJudgeLlm(gateway, work = Work.JUDGE), first, second).verdict
        } finally {
            check(index == answers.size)
        }
    }

    val yes = ModelReply.Completed("1")
    check(study(yes, yes) == MemoryJudge.Verdict.DISPUTE)
    check(study(yes, ModelReply.Completed("2")) == MemoryJudge.Verdict.NO_DISPUTE)
    check(study(ModelReply.Completed(""), yes) == MemoryJudge.Verdict.UNREADABLE)
    for (cause in listOf(GenerationEnd.ENGINE_ERROR, GenerationEnd.WATCHDOG_CRITICAL, GenerationEnd.WATCHDOG_TIMEOUT)) {
        val stop = ModelReply.Interrupted(cause, "остановка проверки")
        val early = runCatching { study(stop) }.exceptionOrNull()
        val late = runCatching { study(yes, stop) }.exceptionOrNull()
        check(early is JudgeGenerationException && early.end == cause)
        check(late is JudgeGenerationException && late.end == cause)
    }
    val cancel = CancellationException("отмена")
    val llm = EngineJudgeLlm(ModelGateway { _, _, _, _ -> throw cancel })
    check(runCatching { MemoryJudge.judge(llm, first, second) }.exceptionOrNull() === cancel)
    println("D01 · проверены оба порядка, молчание, ошибка, защита и отмена без модели")
}
