"""Повтор панели R96. Вторая таблица составлена по программам ядра."""
import argparse

from construction.research.panel82 import source
from construction.research.transfer96 import transfer

SEEDS = (101, 102, 103, 104, 105, 110, 111, 113, 114, 115, 116, 117)


def panel(seed):
    if seed not in SEEDS:
        raise ValueError("Панель не заявлена")
    old, marker, tail = source(96).partition("    val lo = Int.MIN_VALUE")
    new, _, end = source(seed).partition(marker)
    template = transfer()
    anchor = '                        System.err.println("inside $id '
    if not marker or tail != end or not template.startswith(old + marker) or template.count(anchor) != 1:
        raise ValueError("Изменился формат панели")
    # Сначала выполняется исходный поиск. Новые показания не влияют на него.
    block = """
                        val library = pool.joinToString(";") {
                            "${it.a},${it.b},${if (it.bounded) 1 else 0}"
                        }
                        val tests = held.filterNot { it in xs }
                        val profiles = options.map { p ->
                            val chains = p.map { IntChain.compose(it.a, it.b, it.bounded) }
                            val stages = StagePlan.fromFragments(chains.map { it.program() })
                            val profile = tests.map { x -> chains.fold(x) { v, c -> c.apply(v) } }
                            val controls = tests.zip(profile).map { (x, y) -> IntExamples.Case(x, y) }
                            for (batch in controls.chunked(12)) {
                                val task = IntExamples.Spec("Проверка", "", rows, batch)
                                check(stages.check(stages.code, task, false)?.matched == rows.size)
                                check(stages.check(stages.code, task, true)?.matched == batch.size)
                            }
                            profile.joinToString(",")
                        }
                        System.err.println("table $id $library " + xs.joinToString(",") + " " +
                            tests.joinToString(",") + " " + profiles.joinToString(" "))
"""
    return (new + template[len(old):]).replace(anchor, block + anchor).replace(
        "PanelPart82", f"BridgePart{seed}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed", type=int, choices=SEEDS)
    print(panel(parser.parse_args().seed), end="")
