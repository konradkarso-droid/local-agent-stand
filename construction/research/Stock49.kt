package com.uroboros.will.forge

import com.uroboros.will.forge.ExampleFields.Role
import com.uroboros.will.tasks.ProjectWords

/** Сравнение на одной фразе. Новый путь не создаёт план и не выдаёт разрешений. */
private val words = ProjectWords()
private val stock = Calculation.STOCK
private data class Outcome(val value: Long, val states: List<String>, val units: Set<String>)

private fun movement(text: String): ExampleFields.Field? {
    val part = text.removePrefix("на склад ").removePrefix("со склада ")
    val field = ExampleFields.field(part, stock.labels, words) ?: return null
    if (text.startsWith("на склад ") && field.role != Role.IN) return null
    if (text.startsWith("со склада ") && field.role != Role.OUT) return null
    return field
}

// Граница каждого действия определяется до чтения ответа. Повтор однотипной
// операции без явного перехода может быть поправкой или дублем.
private fun evaluate(parts: List<String>): Outcome? {
    val fields = mutableListOf<ExampleFields.Field>()
    val seen = mutableSetOf<Role>()
    for (part in parts) {
        val next = part.startsWith("затем ") || part.startsWith("потом ")
        val field = movement(if (next) part.substringAfter(' ') else part) ?: return null
        val key = when (field.role) {
            Role.BALANCE -> return null
            Role.REFUSAL, Role.REQUEST -> Role.OUT
            else -> field.role
        }
        if (next && (key == Role.START || seen.none { it != Role.START })) return null
        if (!seen.add(key) && !next) return null
        fields.add(field)
    }
    val start = fields.singleOrNull { it.role == Role.START } ?: return null
    if (Role.IN !in seen || Role.OUT !in seen) return null
    val units = fields.mapNotNull { it.unit }.toSet()
    if (units.size > 1) return null
    var value = start.value
    val states = mutableListOf("START:$value")
    for (field in fields) {
        val n = field.value
        val refused = field.role != Role.IN && n > value
        when (field.role) {
            Role.START -> continue
            Role.IN -> {
                if (n > Long.MAX_VALUE - value) return null
                value += n
            }
            Role.OUT -> if (refused) return null else value -= n
            Role.REQUEST -> if (!refused) value -= n
            Role.REFUSAL -> if (!refused) return null
            else -> return null
        }
        val state = if (refused) "refused" else "ok"
        states.add("${field.role}:$n:$value:$state")
    }
    return Outcome(value, states, units)
}

private fun candidate(text: String): String? {
    val body = ExampleFields.body(text)
    val formula = ExampleFields.formula(body, true)
    val parts = formula?.mapIndexed { i, number -> stock.roles[i].title + " " + number }
        ?: ExampleFields.parts(body)
    val computed = evaluate(parts.dropLast(1)) ?: return null
    val last = ExampleFields.field(parts.last(), listOf(Role.BALANCE), words) ?: return null
    if (computed.units.isNotEmpty() && last.unit != null && last.unit !in computed.units) return null
    val verdict = if (last.value == computed.value) "accept" else "conflict"
    return "$verdict ${computed.value} ${computed.states.joinToString("/")}"
}

fun main() {
    val goal = "Создай приложение для учёта материалов на компьютере, приход и списание, запрет ухода в минус"
    val result = Regex("""(?: = |После отказа должно остаться )([0-9]+)""")
    for (sample in generateSequence(::readLine)) {
        val plan = ApplicationPlan.design(goal, sample, words)
        val review = checkNotNull(plan.review)
        check(review.kind == stock && review.forbidDebt)
        check(plan.graph.items.none { it.closed || it.evidence != null })
        val question = review.question.orEmpty()
        val exact = result.find(question)?.groupValues?.get(1)
        val original = when {
            plan.example == sample -> "accept"
            exact != null -> "conflict $exact"
            else -> "clarify"
        }
        println(original + "\t" + (candidate(sample) ?: "clarify"))
    }
}
