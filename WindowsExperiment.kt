package com.uroboros.will.tasks

import com.uroboros.calculator.Calculation
import java.nio.file.Files
import java.nio.file.LinkOption.NOFOLLOW_LINKS
import java.nio.file.Path

internal class ExperimentMismatch : Exception()

/** Свидетельство для одной выдачи. Нет доступа к ответам контроля, журналу и разрешениям. */
internal class FormulaExperiment private constructor(
    val trial: Example, val rival: Formula, val rivalAnswer: Int, val report: String
) {
    companion object {
        fun run(
            formula: Formula, labels: List<String>, open: List<Example>, original: Formula?,
            occupied: (List<Int>) -> Boolean
        ): FormulaExperiment {
            val size = labels.size
            // В ремонте важно обнаружить возврат прежнего правила. При создании
            // берём отвергнутую формулу с максимумом совпадений на открытых строках.
            val rival = original ?: Formula.all(size, formula.repeated).asSequence()
                .filter { it.id != formula.id }.map { it.withDiscount(formula.discount) }
                .maxBy { rule -> open.count(rule::agrees) }
            val matches = open.count(rival::agrees)
            if (matches == open.size || rival.id == formula.id || rival.discount != formula.discount)
                throw ExperimentMismatch()

            val nearby = neighbour(formula, rival, open, occupied)
            val inputs = nearby?.second ?: distinguish(formula, rival, size, occupied)
            val trial = Example(java.util.List.copyOf(inputs), formula.plan.run(inputs))
            val other = rival.plan.run(inputs)
            // Два скомпилированных предсказания сверяем с деревьями и обратной
            // доской. Чужой ответ должен быть отвергнут в обоих направлениях.
            val alternate = Example(trial.inputs, other)
            if (trial.expected == other || !formula.agrees(trial) || !rival.agrees(alternate) ||
                formula.agrees(alternate) || rival.agrees(trial)) throw ExperimentMismatch()

            val question = if (original != null) "Чем копия отличается от оригинала?"
                else "Как отличить выбранное правило от другого варианта? Сравнил с формулой " +
                    "${rival.format(labels).trimEnd('.')}. Совпадений на открытых примерах — $matches из ${open.size}."
            val change = nearby?.let { (index, x) ->
                val row = open[index].inputs
                val field = row.indices.single { row[it] != x[it] }
                "Взял строку №${index + 1} и изменил только «${labels[field]}» с ${row[field]} на ${x[field]}. "
            }.orEmpty()
            val contrast = if (original != null) "оригинал" else "другой вариант"
            val report = "$question\n${change}Сам проверил новые входы ${inputs.joinToString(" ")}. " +
                "Выбранная формула дала ${trial.expected}, $contrast — $other. Обе доски и Kotlin согласны. " +
                "Перед выдачей сверю этот пример с описанием программы."
            return FormulaExperiment(trial, rival, other, report)
        }

        // Если правила совпали на строке, меняем ровно одну величину на единицу.
        // Для скидки проверяем также соседей открытых строк с применённой скидкой.
        private fun neighbour(
            selected: Formula, rival: Formula, open: List<Example>, occupied: (List<Int>) -> Boolean
        ): Pair<Int, List<Int>>? {
            val matching = open.indices.filter { rival.agrees(open[it]) }
            val discounted = open.indices.filter { (selected.discount?.apply(open[it].inputs) ?: 0) > 0 }
            for (index in (matching + discounted).distinct()) {
                val row = open[index].inputs
                for (field in row.indices) for (delta in listOf(1, -1)) {
                    val x = row.toMutableList()
                    x[field] += delta
                    if (x[field] in -100..100 && !occupied(x) && selected.value(x) != rival.value(x))
                        return index to x
                }
            }
            return null
        }

        private fun distinguish(
            selected: Formula, rival: Formula, size: Int, occupied: (List<Int>) -> Boolean
        ): List<Int> {
            val probes = Formula.tiedQuestions(listOf(selected, rival), size)
            probes.firstOrNull { it.all { x -> x > 0 } && !occupied(it) }?.let { return it }
            probes.firstOrNull { !occupied(it) }?.let { return it }
            // По каждому входу степень не выше двух. Для простых правил
            // сохраняем прежний двоичный обход, для квадрата нужны три точки.
            val width = if (selected.repeated || rival.repeated) 3 else 2
            val count = (0 until size).fold(1) { n, _ -> n * width }
            for (shift in 1..17) for (index in 0 until count) {
                var digits = index
                val x = List(size) { width * shift + (digits % width).also { digits /= width } }
                if (!occupied(x) && selected.value(x) != rival.value(x)) return x
            }
            throw ExperimentMismatch()
        }
    }

    /** Проверяем реальные данные окна перед переносом. Никакой загрузки кода из папки. */
    fun checkPrepared(file: Path, verified: VerifiedCalculation) {
        if (file.toRealPath() != file || !Files.isRegularFile(file, NOFOLLOW_LINKS)) throw ExperimentMismatch()
        val bytes = Files.newInputStream(file, NOFOLLOW_LINKS).use { it.readNBytes(513) }
        if (bytes.size !in 1..512) throw ExperimentMismatch()
        val lines = bytes.decodeToString().reader().readLines()
        if (lines.drop(1) != verified.labels || lines.first() != verified.formula.plan.descriptor)
            throw ExperimentMismatch()
        val prepared = Calculation.read(lines.first(), verified.labels.size)
        if (prepared.run(trial.inputs) != trial.expected) throw ExperimentMismatch()
    }
}
