package com.uroboros.will.tasks

import com.uroboros.stock.StockJournal
import com.uroboros.stock.StockJournal.Result
import com.uroboros.stock.StockWindow
import com.uroboros.will.forge.SequenceReview
import com.uroboros.will.forge.StockExample
import java.nio.file.Files
import java.nio.file.Path
import java.util.UUID
import java.util.concurrent.TimeUnit
import java.util.zip.ZipFile
import javax.swing.SwingUtilities

private const val request = "Создай приложение для учёта материалов на компьютере без сети, " +
    "приход и списание, остаток, запрет ухода в минус, сохранение после перезапуска"
private const val example = "Например, было 9 кг, попытались списать 11 кг, пришло 8 кг, осталось 6 кг"
private const val answer = "STOCK1 -1 17 -1 0 -1 7 -1 0"

private fun checkStockDialogue(): ConfirmedOrder<VerifiedStock> {
    var now = 0L
    val plan = Planning { now }
    var order: ConfirmedOrder<VerifiedStock>? = null
    fun say(text: String) = plan.turn(text) { check(order == null); order = it }
    fun offer() {
        check("Подтверждаю" !in say(request))
        check("Подтверждаю" !in say(example))
        check("Подтверждаю" in say("Осталось 17 кг") && plan.waiting && order == null)
    }
    for (cancel in listOf("Да", "Отмена", "Подтверждаю и ещё раз", "Создай приложение для заметок")) {
        offer()
        say(cancel)
        say("Подтверждаю")
        check(order == null)
        plan.clear()
    }
    offer()
    now = TimeUnit.MINUTES.toNanos(5)
    say("Подтверждаю")
    check(order == null && !plan.waiting)
    offer()
    say("Подтверждаю")
    say("Подтверждаю")
    return checkNotNull(order)
}

internal fun checkStock(root: Path) {
    val parent = Files.createDirectory(root.resolve("stock-probe")).toRealPath()
    val book = OrderJournal(parent.resolve("journal"))
    SwingUtilities.invokeAndWait {
        val window = Window { error("Для просмотра и отмены квитанция не нужна") }
        fun say(text: String): String {
            window.field.text = text
            window.send.doClick(0)
            return window.log.text.substringAfterLast("Александр")
        }
        val review = say("""Разбери код: fun f(s: String) = s.replace("ab", "aa")""")
        check("Повтор шага" in review && "Подтверждаю" !in review)
        say(request)
        check("Сколько было" in say("Например, пришло 12, списали 5, осталось 7"))
        val plan = say("0")
        check("Подтверждаю" in plan && "остаток меняется с 7 на 12" in plan)
        check("не запускал" in say("Отмена"))
        check(window.send.isEnabled && !Files.exists(parent.resolve("journal")))
    }
    val permit = checkStockDialogue()
    val ticket = book.begin(permit.kind, permit.id)
    val steps = OrderSteps(permit, ticket)
    check(steps.start(permit) == """["STOCK1",9,[-11,8,-18,-17,-1,7,-8,-7]]""")
    check(runCatching { permit.consume() }.isFailure)
    for (bad in listOf("", "INT1 0", "STOCK1 -1 17", answer + " 1", answer.replace("17", "6"),
            answer.replaceFirst("-1", "9"))) {
        check(runCatching { permit.order.checked(bad) }.exceptionOrNull() is ControlMismatch)
    }
    val good = steps.verify(permit, answer)
    steps.complete(good)
    check(good.unit == "кг" && good.moves == 2 && good.controls == 6)
    check(runCatching { ticket.requireDelivery(VerifiedStock("кг", 2, 6)) }.isFailure)
    val blocked = ChainProcess(continuation = ticket)
    check(blocked.cancel())
    check(runCatching { Delivery.save(good, parent, blocked) }.isFailure)
    check(!Files.exists(parent.resolve("StockJournal-" + ticket.id.take(8))))
    val another = checkStockDialogue()
    val fresh = book.begin(another.kind, another.id)
    val verified = OrderSteps(another, fresh).run {
        start(another)
        verify(another, answer).also { complete(it) }
    }
    val saved = Delivery.save(verified, parent, ChainProcess(continuation = fresh))
    check(fresh.audit()?.status == OrderJournal.Status.PUBLISHED)
    check(runCatching { Delivery.save(verified, parent, ChainProcess(continuation = fresh)) }.isFailure)
    ZipFile(saved.resolve("sources.zip").toFile()).use {
        check(it.getEntry("StockJournal.kt") != null && it.getEntry("StockWindow.kt") != null)
        check(it.getEntry("stock.tsv") == null && it.getEntry("examples.txt") == null)
    }
    check(!Files.readString(saved.resolve("receipt.json")).contains(example))
    val target = Files.move(saved, parent.resolve("Moved stock"))
    val app = if (Files.isDirectory(target.resolve("app"))) target.resolve("app") else target.resolve("lib/app")
    val ledger = StockJournal.open(app)
    check(ledger.unit == "кг" && ledger.read().rows.isEmpty())
    checkRevisions(Files.createDirectory(parent.resolve("revisions")))
    checkPredictions(Files.createDirectory(parent.resolve("predictions")))
}

/** Сверяем модель перестановки с двумя раздельными журналами на диске.
 * Запрос сохраняет идентификатор при смене места. */
private fun checkPredictions(root: Path) {
    val cases = listOf(0 to listOf(12, -5), 9 to listOf(-11, 8), 5 to listOf(-5, -5),
        10 to listOf(12, -5), 7 to listOf(-5, -4, 2))
    for ((id, case) in cases.withIndex()) {
        val (initial, moves) = case
        var left = initial
        val example = StockExample(initial.toLong(), "шт", moves.map { change ->
            val refused = left + change < 0
            if (!refused) left += change
            StockExample.Step(change > 0, kotlin.math.abs(change.toLong()), refused, left.toLong())
        })
        val hit = SequenceReview.stock(example).found.single()
        fun run(suffix: String, order: List<Int>): SequenceReview.Effect {
            val path = Files.createDirectory(root.resolve("$id-$suffix"))
            val journal = StockJournal(path, "шт")
            journal.initialize()
            if (hit.input > 0) check(journal.apply(journal.read(), hit.input.toInt()).result == Result.SAVED)
            val refused = mutableSetOf<Int>()
            for (index in order) {
                val reply = journal.apply(journal.read(), moves[index], UUID(0, index.toLong()))
                when (reply.result) {
                    Result.REFUSED -> refused += index
                    Result.SAVED -> Unit
                    else -> error("Неожиданный ответ журнала")
                }
            }
            return SequenceReview.Effect(StockJournal.open(path).read().balance.toLong(), refused)
        }
        val order = moves.indices.toMutableList()
        check(run("before", order) == hit.before)
        java.util.Collections.swap(order, hit.edit.index, hit.edit.index + 1)
        check(run("after", order) == hit.after)
    }
}

private fun checkRevisions(dir: Path) {
    val book = StockJournal(dir, "шт")
    book.initialize()
    val empty = book.read()
    val id = UUID.randomUUID()
    book.apply(empty, 9, id) // ответ потерялся
    val other = StockJournal.open(dir)
    check(other.apply(empty, 9, id).result == Result.DUPLICATE)
    check(runCatching { other.apply(empty, 8, id) }.isFailure)
    check(other.apply(empty, 8).result == Result.STALE)
    val old = other.read()
    check(old.balance == 9 && old.rows.size == 1)
    check(book.apply(old, -9).result == Result.SAVED)
    check(other.apply(old, -9).result == Result.STALE)
    val zero = book.read()
    check(zero.balance == 0 && book.apply(zero, -1).result == Result.REFUSED)
    check(runCatching { book.apply(zero, 0) }.isFailure)
    val max = book.apply(zero, Int.MAX_VALUE).state
    check(book.apply(max, 1).result == Result.OVERFLOW && book.read().revision == max.revision)
    val file = dir.resolve(StockJournal.FILE)
    val broken = Files.readString(file).dropLast(2)
    Files.writeString(file, broken)
    check(runCatching { book.apply(max, -1) }.isFailure && Files.readString(file) == broken)
    Files.delete(file)
    check(runCatching { book.read() }.isFailure && !Files.exists(file))
}

/** Два отдельных процесса с выданным product.jar. В рабочий образ тест не входит. */
fun main(args: Array<String>) {
    val app = Path.of(StockJournal::class.java.protectionDomain.codeSource.location.toURI()).parent
    val book = StockJournal.open(app)
    lateinit var ui: StockWindow
    SwingUtilities.invokeAndWait { ui = StockWindow(book) }
    fun move(delta: Int, expected: Int) {
        SwingUtilities.invokeAndWait {
            ui.amount.text = kotlin.math.abs(delta).toString()
            (if (delta < 0) ui.issue else ui.receive).doClick()
        }
        val end = System.nanoTime() + TimeUnit.SECONDS.toNanos(10)
        var done = false
        while (!done) {
            check(System.nanoTime() < end)
            Thread.sleep(20)
            SwingUtilities.invokeAndWait {
                done = ui.reload.isEnabled
                if (done) check(ui.total.text == "Остаток   $expected ${book.unit}")
            }
        }
        check(book.read().balance == expected)
    }
    when (args.single()) {
        "write" -> {
            check(book.read().rows.isEmpty())
            move(12, 12)
            move(-5, 7)
            move(-8, 7)
        }
        "reopen" -> {
            check(book.read().rows.map { it.change } == listOf(12, -5))
            move(-7, 0)
            move(-1, 0)
            move(3, 3)
            check(book.read().rows.map { it.balance } == listOf(12, 7, 0, 3))
        }
        else -> error("unknown test")
    }
}
