package checks

import com.uroboros.stock.StockJournal
import java.nio.file.Files
import java.nio.file.Path

/** Первый столбец — начало, дальше приходы и попытки списания. Файлы временные. */
fun main(args: Array<String>) {
    val root = Path.of(args.single())
    for (line in System.`in`.bufferedReader().lineSequence()) {
        val values = line.split(' ').map { it.toInt() }
        val dir = Files.createTempDirectory(root, "row-")
        val book = StockJournal(dir, "шт")
        book.initialize()
        if (values.first() > 0) book.apply(book.read(), values.first())
        val history = mutableListOf<Int>()
        if (values.first() > 0) history.add(values.first())
        println(values.drop(1).joinToString(" ") { n ->
            val saved = book.apply(book.read(), n)
            val state = StockJournal.open(dir).read()
            val status = when (saved.result) {
                StockJournal.Result.SAVED -> { history.add(n); "ok" }
                StockJournal.Result.REFUSED -> "refused"
                else -> error("Неожиданный итог")
            }
            check(state.rows.map { it.change } == history)
            "${state.balance}/$status"
        })
        Files.list(dir).use { paths -> paths.forEach { Files.delete(it) } }
        Files.delete(dir)
    }
}
