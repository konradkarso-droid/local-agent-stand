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

private fun ambiguity() {
    val chat = CalculatorDialogue()
    fun say(s: String) = checkNotNull(chat.receive(s)).also { check(it.permit == null) }.text
    fun start() {
        say("Сделай калькулятор")
        say("длина ширина цена")
        say("4 3 7 = 19")
        val message = say("")
        check("Проверь повтор" in message && "Для различения" in message)
    }
    fun inputs(text: String) = text.substringAfter("на входах ").substringBefore('?').split(' ').map(String::toInt)

    // a*b+c и a*c-b*b дают 19 одновременно, а в нуле обе дают 0.
    start()
    val weak = say("0 0 0 = 0")
    check("остаются совпадения" in weak && "Контроль уже начат" in say("Проверь повтор"))
    check("Контроль не отличает" in say(""))
    say("Отмена")
    start()
    check(say("0 0 0 = 90") == weak)
    say("Отмена")
    start()
    val probe = say("Проверь повтор")
    val (a, b, c) = inputs(probe)
    check("контрольный пример" in say((a*c-b*b).toString()))
    say("2 3 8 = 7")
    val plan = say("")
    check("дважды" in plan && "Контроль не отличает" !in plan)
    val order = checkNotNull(chat.receive("Подтверждаю")?.permit).order
    check(order.checked("CALC2 19 ${a*c-b*b} 7").formula.id == "ac*bb*-")

    // Отклонённый ответ не входит в новый поиск и не занимает место контроля.
    say("Сделай калькулятор")
    say("сторона цена доставка")
    say("0 0 0 = 0")
    val x = inputs(say(""))
    val guess = Formula.all(3, true).first { t ->
        t.repeated && Formula.all(3).none { it.value(x) == t.value(x) }
    }
    check("Спорный ответ пока не принят" in say(guess.value(x).toString()))
    var reply = say("С повтором")
    var questions = 0
    while ("Какой ответ" in reply) {
        check(++questions <= 2)
        reply = say(guess.value(inputs(reply)).toString())
    }
    check("контрольный пример" in reply)
    say("7 9 11 = " + guess.value(listOf(7, 9, 11)))
    say("")
    val raw = checkNotNull(chat.receive("Подтверждаю")?.permit).order.wire()
    check(x.joinToString(",", "[", "]") !in raw)
}

private fun distinctControl() {
    val chat = CalculatorDialogue()
    fun say(s: String) = checkNotNull(chat.receive(s)).also { check(it.permit == null) }.text
    fun start(names: String, row: String): String {
        say("Сделай калькулятор")
        say(names)
        say(row)
        return say("")
    }

    // Каждая из двух строк F29 по отдельности оставляла соперника.
    // (b-d)*c+a и (a-c)*(d-b)-a дают -12 и затем -17 на старой подсказке.
    val hint = start("цена длина вес срок", "8 9 10 11 = -12")
    check("входы 5 16 11 19." in hint)
    check("остаются совпадения" !in say("5 16 11 19 = -28"))
    check("Контроль не отличает" !in say(""))
    say("Отмена")

    fun last(row: String): String {
        start("цена длина вес", "4 3 7 = 19")
        for (i in 1..14) check("остаются совпадения" in say("$i 0 0 = 0"))
        return say(row).also { check("контрольных — 15" in it) }
    }
    check("Контроль не отличает" in last("15 0 0 = 0"))
    say("Отмена")
    val clear = last("2 3 8 = 14")
    check("Контроль не отличает" !in clear)
    say("Отмена")
    check(last("2 3 8 = 7") == clear)
    val bad = checkNotNull(chat.receive("Подтверждаю")?.permit).order
    check(runCatching { bad.checked("CALC1 19 " + "0 ".repeat(14) + "14") }.exceptionOrNull() is ControlMismatch)

    // У прежнего вопроса не теряем ни одной цели, различимой сразу.
    val row = listOf(1, 1, 1)
    val live = Formula.all(3, true).filter { it.value(row) == 0 }
    val old = Formula.question(live.filterNot { it.repeated }, 3)
    val singletons = live.groupBy { it.value(old) }.values.mapNotNull { it.singleOrNull() }
    val probe = listOf(15, 9, 14)
    check("на входах 15 9 14?" in start("цена длина вес", "1 1 1 = 0"))
    for (f in live.filterNot { it.repeated } + singletons)
        check(live.single { it.value(probe) == f.value(probe) } == f)
    say("Отмена")

    // На втором вопросе по отдельности не хватало даже соседей F29.
    val first = listOf(2, 3, 5, 7)
    val second = listOf(90, 47, 51, 69)
    check("на входах 2 3 5 7?" in start("цена длина вес срок", "0 0 0 0 = 0"))
    check("на входах 90 47 51 69?" in say("3"))
    val remaining = Formula.all(4, true).filter { it.plan.run(first) == 3 }
    check(remaining.size == 64 && remaining.map { it.plan.run(second) }.distinct().size == 64)
    val target = remaining.first { it.repeated }
    check("Верно, с повтором" in say(target.plan.run(second).toString()))
    check("контрольный пример" in say("Верно, с повтором"))
    val held = listOf(-7, 11, 13, -17)
    say(Example(held, target.plan.run(held)).line())
    say("")
    val order = checkNotNull(chat.receive("Подтверждаю")?.permit).order
    check(order.checked("CALC2 0 3 ${target.plan.run(second)} ${target.plan.run(held)}").formula == target)

    // a*(a+b+c) делит ответ 6 с простыми правилами и совпадает на 1 0 0.
    fun dispute() {
        check("на входах 16 9 14?" in start("цена длина вес", "1 2 3 = 6"))
        val rejected = say("624")
        check("16 9 14 = 624" in rejected && "Верно, с повтором" in rejected)
    }
    dispute()
    check("624" !in say("Примеры"))
    check("на входах 16 9 14?" in say("Верно, с повтором"))
    check("Верно, с повтором" !in say("2147483647"))
    say("Отмена")
    dispute()
    check("контрольный пример" in say("Верно, с повтором"))
    check("Такие входы" in say("16 9 14 = 624"))
    say("2 3 8 = 26")
    check("Открытых примеров — 2" in say(""))
    val good = checkNotNull(chat.receive("Подтверждаю")?.permit).order
    check(good.wire().endsWith("[[1,2,3],[16,9,14],[2,3,8]]]"))
    check(good.checked("CALC2 6 624 26").formula.id == "aab+c+*")
}

fun main(args: Array<String>) {
    distinctControl()
    ambiguity()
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
