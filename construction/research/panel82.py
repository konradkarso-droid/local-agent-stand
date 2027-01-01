"""Новые входы для того же независимого перебора и сверки R79."""
from pathlib import Path
from collections import Counter
import argparse
import random

from construction.research.compare79 import details, verify


def source(seed=82):
    template = Path(__file__).with_name("Reserve79.kt").read_text(encoding="utf-8")
    begin = template.index("    val books = ")
    end = template.index("    val held = ", begin)
    rng = random.Random(seed)
    books = []
    factors = [-999, -511, -87, -32, -19, -11, -7, -3, -1, 0, 1, 2, 5, 6, 12, 73, 255, 512, 997]
    for i in range(24):
        width = 2 if i % 4 == 0 else 3
        parts = []
        for j in range(width):
            a = rng.choice(factors)
            b = rng.randint(-120, 120)
            clip = str(j == 0 or rng.randrange(3) == 0).lower()
            parts.append(f"Part79({a}, {b}, {clip})")
        books.append("        listOf(" + ", ".join(parts) + ")")
    inputs = """    val lo = Int.MIN_VALUE
    val hi = Int.MAX_VALUE
    val samples = listOf(listOf(0, -23), listOf(hi - 3, 5), listOf(-45, 99),
        listOf(lo + 3, hi - 3, 1), listOf(-101, 27, -2),
        listOf(1234, -1234, 101), listOf(0, 1 shl 28, -78, hi))
"""
    # Сначала выполняются все прежние проверки. Причину остановки пишем
    # отдельно, чтобы основной журнал оставался в формате compare79.
    marker = '                    println("case $id '
    report = """                    if (result.decision == ForgeCore.Decision.BUDGET ||
                        result.decision == ForgeCore.Decision.AMBIGUOUS && question == null) {
                        val trial = result.composition
                        val phase = when {
                            result.decision == ForgeCore.Decision.AMBIGUOUS -> "noQuestion"
                            trial == null && result.meeting.trial.probes > 0 -> "simpleQuestion"
                            trial == null -> "simple"
                            trial.review?.tooMany == true -> "endings"
                            trial.selection.nodes < 1 + pool.size + pool.size * pool.size -> "pairs"
                            trial.probes > 0 -> "question"
                            else -> "continuation"
                        }
                        val observed = held.filterNot { it in xs }.any { t ->
                            options.map { run(it, t) }.distinct().size > 1
                        }
                        System.err.println("phase $id $phase $observed")
                    }
"""
    if template.count(marker) != 1:
        raise ValueError("Изменился формат R79")
    panel = (template[:begin] + "    val books = listOf(\n" + ",\n".join(books) +
            "\n    )\n" + inputs + template[end:].replace(marker, report + marker))
    # В одном модуле компилируется также исходная серия Reserve79.
    return panel.replace("Part79", "PanelPart82")


def compare(old, new):
    # Генератор не зависит от версии поиска. Ещё до сверки требуем полный
    # старый набор и не допускаем одинакового обрыва обоих журналов.
    count = sum(row.startswith("case ") for row in old)
    if count != 87828:
        raise ValueError("Неполная панель")
    before = details(old, count)
    after = details(new, count)
    changes, evidence = verify(before, after)
    print(count, changes, dict(evidence))
    print("previous", dict(Counter(kind for kind, _ in before[1].values())))
    print("stops", dict(Counter((after[0][key][0], key in after[1])
                                for key, (outcome, _) in before[0].items() if outcome == "BUDGET")))
    print("cost", sum(n for _, n in before[0].values()), sum(n for _, n in after[0].values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="*", type=Path)
    args = parser.parse_args()
    if not args.logs:
        print(source(), end="")
    elif len(args.logs) == 2:
        compare(*(path.read_text(encoding="utf-8").splitlines() for path in args.logs))
    else:
        parser.error("Нужны два журнала либо ни одного")
