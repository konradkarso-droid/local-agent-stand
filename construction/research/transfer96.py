"""R96. Все расходящиеся тройки нового набора, до дополнительных вопросов."""
import argparse
from pathlib import Path

from construction.research.inside95 import summarize
from construction.research.panel82 import source


def transfer():
    template = source(seed=96)
    marker = '                    println("case $id '
    if template.count(marker) != 1:
        raise ValueError("Изменился формат R82")
    # Данные с отложенных входов нужны только для отбора задач с
    # доказанным расхождением. Сами внутренние точки доступны на xs.
    audit = """
                    if (first == 0 && options.size > 1 && options.first().size == 3 &&
                        held.any { t -> t !in xs && options.any { run(it, t) != run(options.first(), t) } }) {
                        val traces = options.map { p ->
                            xs.flatMap { x ->
                                val a = p[0].apply(x)
                                val b = p[1].apply(a)
                                val c = (p[2].a.toLong() * b + p[2].b).toInt()
                                listOf(a, b, c, p[2].apply(b))
                            }
                        }
                        System.err.println("inside $id different " + traces.joinToString(" ") { it.joinToString(",") })
                    }
"""
    return template.replace(marker, audit + marker)


def score(entries):
    ids = [row.split()[1] for row in entries]
    if len(ids) != len(set(ids)) or any(len(key.split("/")) != 4 or key.split("/")[2] != "0" for key in ids):
        raise ValueError("Повтор задания или другая начальная строка")
    # Зафиксировано после первого полного переноса с seed=96.
    return len({key.split("/")[0] for key in ids}), summarize(entries, 113)["different"]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", nargs="?", type=Path)
    args = parser.parse_args()
    if args.log is None:
        print(transfer(), end="")
    else:
        entries = [s for s in args.log.read_text(encoding="utf-8").splitlines() if s.startswith("inside ")]
        books, counts = score(entries)
        print(books, counts)
