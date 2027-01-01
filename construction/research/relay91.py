"""R91. Повторить все ветви новых вопросов и отдельно сменить библиотеки."""
import argparse
from pathlib import Path

from construction.research.compare79 import details, verify
from construction.research.census87 import instrument
from construction.research.panel82 import source
from construction.research.transfer88 import fresh as wide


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


def follow(old, new, expected=258):
    # В Follow82 меняются обе цены. Защищаем порядок ветвей, ответы,
    # следующий вопрос и счётчики завершений, а также цену каждого шага.
    old, new = list(old), list(new)
    if len(old) != expected + 1 or len(new) != len(old) or old[-1] != new[-1]:
        raise ValueError("Разные итоги Follow82 или неполный повтор")
    cheaper = 0
    for a, b in zip(old[:-1], new[:-1]):
        left, right = a.split(), b.split()
        if len(left) != 9 or len(right) != 9 or left[0] != "reply":
            raise ValueError("Нарушена запись Follow82")
        if left[:5] + left[6::2] != right[:5] + right[6::2]:
            raise ValueError("Изменилась ветвь Follow82")
        for i in (5, 7):
            if not 0 < int(right[i]) <= int(left[i]) <= 43:
                raise ValueError("Изменилась цена за пределами допуска")
        cheaper += any(left[i] != right[i] for i in (5, 7))
    return cheaper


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
                            val steps = p.flatMap { IntChain.compose(it.a, it.b, it.bounded).steps }
                            Option91({ x -> run(p, x) }, { x ->
                                IntRegions.Line(x).also { line -> steps.forEach(line::apply) }
                            }, { x ->
                                check(p.size == 3)
                                val a = p[0].apply(x)
                                val b = p[1].apply(a)
                                val c = (p[2].a.toLong() * b + p[2].b).toInt()
                                listOf(a, b, c, p[2].apply(b))
                            }) {
                                // Первая отсечка гарантирует целый вход хвоста от 0 до 100.
                                val i = p.indexOfFirst { it.bounded }
                                if (i < 0) null else {
                                    val tail = p.drop(i + 1)
                                    val outputs = (0..100).map { run(tail, it) }
                                    shape91(p.take(i + 1).map { it.a to it.b }, outputs)
                                }
                            }
                        }, held)
                    }
"""
    text = template.replace(main, start).replace(marker, call + marker)
    return text[:text.rindex("}")] + "    audit.finish()\n}\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--fresh", action="store_true")
    group.add_argument("--wide", action="store_true")
    group.add_argument("--follow", action="store_true")
    group.add_argument("--extra", action="store_true")
    parser.add_argument("--count", type=int)
    parser.add_argument("logs", nargs="*", type=Path)
    args = parser.parse_args()
    if args.follow:
        if len(args.logs) != 2 or args.count:
            parser.error("Нужны два журнала Follow82")
        with args.logs[0].open(encoding="utf-8") as old, args.logs[1].open(encoding="utf-8") as new:
            print("cheaper", follow(old, new))
    elif not args.logs and not args.count:
        builder = fresh if args.fresh else wide if args.wide else instrument
        print(panel(source(seed=92) if args.extra else builder()), end="")
    elif len(args.logs) == 2 and args.count:
        with args.logs[0].open(encoding="utf-8") as old, args.logs[1].open(encoding="utf-8") as new:
            for key in sorted(recovered(old, new, args.count)):
                print(key)
    else:
        parser.error("Нужны два журнала и число заданий либо запуск без параметров")
