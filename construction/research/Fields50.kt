package com.uroboros.will.forge

import com.uroboros.will.tasks.ProjectWords

// Не передаём ожидаемые значения. Порядок сомножителей достаём из ответа
// и из отдельной проверки на одну и две единицы в готовом черновике.
fun main() {
    val words = ProjectWords()
    val rate = Regex("""При (?:цене|скорости) ([0-9]+) """)
    val conflict = Regex("""([0-9]+) × ([0-9]+) = ([0-9]+)""")
    for (row in generateSequence(::readLine)) {
        val (goal, sample) = row.split('\t')
        val plan = ApplicationPlan.design(goal, sample, words)
        check(plan.graph.items.none { it.closed || it.evidence != null })
        val review = checkNotNull(plan.review)
        val calculation = conflict.find(review.question.orEmpty())
        when {
            plan.example == sample -> {
                val value = checkNotNull(rate.find(checkNotNull(review.challenge))).groupValues[1]
                println("accept $value")
            }
            calculation != null -> println("conflict " + calculation.groupValues.drop(1).joinToString(" "))
            else -> println("clarify")
        }
    }
}
