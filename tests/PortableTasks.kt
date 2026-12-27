package checks

import com.dark.gguf_lib.models.GenerationEvent
import com.uroboros.audio.WhisperAsr
import com.uroboros.llm.GenerationEnd
import com.uroboros.safety.HomeEvents.Work
import com.uroboros.safety.SafetyZone
import com.uroboros.safety.SafetyZoneSource
import com.uroboros.util.StructuralBoundary.ShrinkResult
import com.uroboros.util.StructuralBoundary.ShrinkVerdict
import com.uroboros.will.*
import com.uroboros.will.tasks.KotlinCodingTask
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.flowOf
import kotlinx.coroutines.runBlocking
import org.jetbrains.kotlin.cli.common.ExitCode
import org.jetbrains.kotlin.cli.jvm.K2JVMCompiler
import java.io.ByteArrayOutputStream
import java.io.PrintStream
import java.nio.file.Files
import java.nio.file.Path

/** Только для сборки. Разрешены три фиксированных текста. Готовые классы не запускаются. */
private class Fixture(val home: String, val dir: Path) : FragmentCompiler {
    val broken = """
        fun sumPositive(numbers: List<Int>): Int {
            var total = 0
            for (n in numbers) {
                if (n > 0) {
                    total += n
                }
            }
            return tota
        }
    """.trimIndent()
    val fixed = broken.replace("return tota", "return total")
    val compact = fixed.lines().joinToString("\n") { it.trim() }
    val calls = mutableListOf<String>()
    private val source = dir.resolve("Example.kt")
    private val jar = dir.resolve("Example.jar")

    override suspend fun compile(fragment: String): CompileResult {
        check(fragment in listOf(broken, fixed, compact))
        calls += fragment
        Files.deleteIfExists(jar)
        Files.writeString(source, fragment)
        val output = ByteArrayOutputStream()
        val status = PrintStream(output, true, Charsets.UTF_8).use {
            K2JVMCompiler().exec(it, "-kotlin-home", home, "-d", jar.toString(), source.toString())
        }
        val text = output.toString(Charsets.UTF_8)
        return when (status) {
            ExitCode.OK -> CompileResult.Success("")
            ExitCode.COMPILATION_ERROR -> CompileResult.CompileFailure("", text, 1)
            else -> error("Сбой компилятора $status")
        }
    }

    override suspend fun measureBytecodeSize(fragment: String): BytecodeMeasurement {
        check(compile(fragment) is CompileResult.Success)
        return BytecodeMeasurement.Success(Files.size(jar))
    }
}

fun main(args: Array<String>) = runBlocking {
    val fixture = Fixture(args[0], Files.createDirectory(Path.of(args[1], "sample")))
    val guard = object : SafetyZoneSource { override val zone = MutableStateFlow(SafetyZone.COMFORT) }
    val saved = mutableListOf<String>()
    var calls = 0
    var reports = 0
    val task = KotlinCodingTask(
        fixture,
        KotlinCodingTask.Model({ prompt, limit, work ->
            check(work == Work.CODE && limit == 512 && ++calls == 1)
            check("tota" in prompt.substringAfter("Ошибка компиляции:", ""))
            flowOf(GenerationEvent.Token(fixture.fixed), GenerationEvent.Done)
        }, { GenerationEnd.COMPLETED }, { "готово" }, { "проверка" }),
        KotlinCodingTask.Memory({ saved += it }, { false }, { _, _, _ -> reports++ }),
        guard,
    )
    val result = task.run() as ToteResult.Success
    check(result.iterations == 2 && result.finalState.code == fixture.fixed && reports == 1)
    check(fixture.calls == listOf(fixture.broken, fixture.fixed) && saved.single() == fixture.fixed)

    val gray = ShrinkResult("sumPositive", 9, 9, 0.5, ShrinkVerdict.NEEDS_CONFIRMATION, fixture.fixed, fixture.compact)
    check(BytecodeShrinkEscalator(fixture).refine(gray).verdict == ShrinkVerdict.CLEAN)
    check(fixture.calls.takeLast(2) == listOf(fixture.fixed, fixture.compact))

    // Проверяем трактовку показаний без микрофона, весов и загрузки JNI.
    check(WhisperAsr().transcribe(doubleArrayOf()).reason != null)
    val quiet = WhisperAsr { WhisperAsr.Words("тест", "", 0, 2, 45, 0) }.transcribe(doubleArrayOf())
    check(quiet.text == null && "2" in checkNotNull(quiet.reason) && quiet.vadMs == 0L)
    val speech = WhisperAsr { WhisperAsr.Words("тест", "слова", 1, 0, 45, 30) }.transcribe(doubleArrayOf())
    check(speech.text == "слова" && speech.spentMs == 45L)
    println("D01 · Kotlin обнаружил ошибку и проверил правку, размеры JAR и показания речи проверены")
}
