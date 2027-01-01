"""Добавить диагностику после решения R82. Выходы не видны поиску."""
from construction.research.panel82 import source


def instrument():
    marker = 'System.err.println("phase $id $phase $observed")'
    extra = """
                        val reason = when (options.size) {
                            0 -> "none"
                            1 -> "one"
                            else -> "several"
                        }
                        val rng = kotlin.random.Random(8711)
                        val more = !observed && options.size > 1 && (0 until 2048).any { i ->
                            val x = if (i < 1024) rng.nextInt(-5000, 5001) else rng.nextInt()
                            x !in xs && x !in held && options.any { run(it, x) != run(options.first(), x) }
                        }
                        val separated = if (observed) "held" else if (more) "extra" else "unseen"
                        val room = 43 - result.spent + (trial?.evaluations ?: 0)
                        System.err.println("remaining $phase $reason $separated $room $id")
"""
    original = source()
    if original.count(marker) != 1:
        raise ValueError("Изменился формат диагностики R82")
    return original.replace(marker, marker + extra.rstrip())


if __name__ == "__main__":
    print(instrument(), end="")
