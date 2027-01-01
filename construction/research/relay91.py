"""R91. Повторить все ветви новых вопросов и отдельно сменить библиотеки."""
import argparse
from pathlib import Path

from construction.research.compare79 import details, verify
from construction.research.census87 import instrument
from construction.research.panel82 import source


def fresh():
    template = source(seed=91)
    start = template.index("    val samples = ")
    end = template.index("    val held = ", start)
    return template[:start] + """    val samples = listOf(listOf(0, -17), listOf(hi - 17, 7), listOf(-7, 57),
        listOf(lo + 9, hi - 19, 3), listOf(-49, 102, 4),
        listOf(2003, -2003, 89), listOf(1, 1 shl 27, -67, lo))
""" + template[end:]


def recovered(previous, current, count):
    before, after = (details(rows, count) for rows in (previous, current))
    verify(before, after)
    return {key for key, (kind, _) in after[1].items()
            if kind == "ask" and before[0][key][0] == "BUDGET"}


def panel(template):
    # Проверка ветвей запускается уже после выбора вопроса и сверки с перебором.
    marker = '                    println("case $id '
    main = "fun main() {"
    if template.count(marker) != 1 or template.count(main) != 1:
        raise ValueError("Изменился формат R82")
    start = """fun main(args: Array<String>) {
    val audit = Answers91(args)"""
    call = """                    if (audit.wants(id)) {
                        audit.walk(id, spec, first, fragments, result, options.map { p ->
                            { x: Int -> run(p, x) }
                        }, held)
                    }
"""
    text = template.replace(main, start).replace(marker, call + marker)
    return text[:text.rindex("}")] + "    audit.finish()\n}\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fresh", action="store_true")
    parser.add_argument("--count", type=int)
    parser.add_argument("logs", nargs="*", type=Path)
    args = parser.parse_args()
    if not args.logs and not args.count:
        print(panel(fresh() if args.fresh else instrument()), end="")
    elif len(args.logs) == 2 and args.count:
        with args.logs[0].open(encoding="utf-8") as old, args.logs[1].open(encoding="utf-8") as new:
            for key in sorted(recovered(old, new, args.count)):
                print(key)
    else:
        parser.error("Нужны два журнала и число заданий либо запуск без параметров")
