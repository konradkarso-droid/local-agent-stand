package com.uroboros.will.tasks

import com.uroboros.calculator.Calculation
import com.uroboros.calculator.Joined
import java.nio.file.Files
import java.nio.file.Path
import java.util.zip.ZipFile

/** Здесь выполняются утверждения на известном ответе обработчика.
 * Упакованное окно отдельно получает этот ответ через AppContainer. */
private fun issue(root: Path, four: Boolean) {
    val permit = sampleRepeat(four)
    val raw = permit.order.wire()
    val reply = if (four) "CALC2 50 75 12" else "CALC2 55 19"
    check(raw.startsWith("""["CALC2","""))
    check(raw.endsWith(if (four) "[[4,3,7,5],[6,2,4,1],[3,2,1,7]]]" else "[[4,3,7],[3,2,1]]]"))
    val wrong = sampleRepeat(four, wrong = true)
    check(wrong.order.wire() == raw)
    check(runCatching { wrong.order.checked(reply) }.exceptionOrNull() is ControlMismatch)
    for (bad in listOf(reply.replace("CALC2", "CALC1"), reply.substringBeforeLast(" "), reply + " 0"))
        check(runCatching { permit.order.checked(bad) }.isFailure)
    val ticket = OrderJournal(root.resolve("journal")).begin(permit.kind, permit.id)
    val run = OrderSteps(permit, ticket)
    check(run.start(permit) == raw)
    val checked = run.verify(permit, reply)
    run.complete(checked)
    val folder = Delivery.save(checked, root, ChainProcess(continuation = ticket))
    val original = Original.read(folder)
    check(original.state == checked)
    val row = if (four) Example(listOf(-3, 2, 6, 9), 14) else Example(listOf(-4, 3, 7), 54)
    val replay = Reproduce(original, row)
    check(replay.wire().startsWith("""["CALC2","""))
    check(replay.checked(if (four) "CALC2 15" else "CALC2 55"))
    ZipFile(folder.resolve("sources.zip").toFile()).use { archive ->
        val examples = archive.getInputStream(archive.getEntry("examples.txt")).bufferedReader().readLines()
        check(examples == checked.examples.map { it.line() })
        check(archive.getEntry("CompiledRule.kt") != null)
    }
    if (!four) {
        val chat = CalculatorDialogue()
        chat.repair(original)
        check("Изменилось условие" in checkNotNull(chat.receive("4 3 7 = 19")).text)
        val changed = checkNotNull(chat.receive("Условие изменилось"))
        check(changed.permit == null && chat.active)
        chat.receive("Отмена")
        original.unchanged()
    }
}

private fun questions(n: Int) {
    val chat = CalculatorDialogue()
    fun say(line: String) = checkNotNull(chat.receive(line)).also { check(it.permit == null) }.text
    say("Сделай калькулятор с повтором входа")
    check("Скидка и повтор" in say("цена длина вес; скидка 5 если цена >= 8 и длина >= 6"))
    check("Разрешил повтор" in say(if (n == 3) "сторона цена доставка" else "сторона цена доставка скидка"))
    say(List(n) { 0 }.joinToString(" ") + " = 0")
    var reply = say("")
    val used = mutableSetOf<List<Int>>()
    while ("Какой ответ" in reply) {
        val x = reply.substringAfter("на входах ").substringBefore('?').split(' ').map(String::toInt)
        check(x in Joined.questions(n) && used.add(x) && used.size <= 2)
        if (used.size == 1) {
            val back = say("2147483647")
            check("исключает все" in back && x.joinToString(" ") in back)
        }
        reply = say((x[0] * x[0] * x[1] + x[2] - x.getOrElse(3) { 0 }).toString())
    }
    check(used.isNotEmpty() && "контрольный пример" in reply)
    check("Такие входы" in say(used.first().joinToString(" ") + " = 0"))
    say("Отмена")
    check(!chat.active)
}

fun main(args: Array<String>) {
    val root = Files.createDirectory(Path.of(args.single()).resolve("repeat-probe")).toRealPath()
    for (n in 3..4) {
        val all = Formula.all(n, expanded = true)
        val simple = Formula.all(n)
        check(simple.size == if (n == 3) 26 else 266)
        check(all.size == if (n == 3) 423 else 7421)
        check(all.take(simple.size) == simple)
        val probes = Joined.questions(n)
        check(probes.size == 2 && all.map { f -> probes.map(f::value) }.distinct().size == all.size)
        val rows = listOf(List(n) { 0 }, List(n) { 100 }, List(n) { -100 }, listOf(-7, 11, 13, -17).take(n),
            listOf(91, -37, 83, -12).take(n), listOf(-100, 0, 100, -1).take(n))
        for (f in all.drop(simple.size)) {
            val read = Calculation.read(f.plan.descriptor, n)
            check(f.repeated && f.discount == null)
            for (row in rows) {
                val value = read.run(row)
                check(f.agrees(Example(row, value)) && !f.agrees(Example(row, value xor 1)))
            }
        }
        questions(n)
        issue(root, four = n == 4)
    }
    check(runCatching { Calculation.read("aa*b*c+|0,1,1,2,4", 3) }.isFailure)
    check(runCatching { Calculation.read("aa*b*c*d*", 4).run(listOf(1,2,3,4)) }.isFailure)
    println("F29 · проверены все 7 552 новые формулы, контроль и две выдачи")
}
