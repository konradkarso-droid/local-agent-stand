"""Каталог до выбора исполняемого варианта и места потери."""
from dataclasses import dataclass, replace
from itertools import combinations
from pathlib import Path

from construction.research.rebuild109 import cases, evaluate, ints, neighbours, rebuild
from construction.research.recovery97 import varying
from construction.research.score110 import SEEDS, COUNTS
from construction.research.transfer119 import CHECK, NEW


def groups(rows):
    for pos in varying(rows):
        for ids in sorted({neighbours(rows, pos, r) for r in rows}):
            if len({rows[i][pos] for i in ids}) > 1:
                yield pos, ids


def tasks(folder, sample):
    check = CHECK, (111, 119, 90, 94, 164, 96)
    panels = {"old": (SEEDS, COUNTS), "new": (NEW, (117, 102, 146)),
              "check": check, "reverse": check}
    for n, count in zip(*panels[sample], strict=True):
        for case in cases(Path(folder) / f"{n}.log", count):
            paths, rows = rebuild(case.pool, case.inputs, case.outputs)
            if rows != case.rows or case.forecast != forecasts(paths, case.tests):
                raise ValueError("Исходный перебор не воспроизведён")
            if sample == "reverse":
                case = replace(case, pool=case.pool[::-1], inputs=case.inputs[::-1],
                               outputs=case.outputs[::-1], tests=case.tests[::-1])
                original = paths
                paths, rows = rebuild(case.pool, case.inputs, case.outputs)
                if paths != original[::-1]:
                    raise ValueError("Разные маршруты")
                case = replace(case, rows=rows, forecast=forecasts(paths, case.tests))
            yield n, case, paths, tuple(groups(rows))


def forecasts(paths, xs):
    return tuple(tuple(evaluate(p, x)[-1] for x in xs) for p in paths)


def request(n, case, paths, pos, ids):
    def csv(items):
        return ",".join(map(str, items))

    routes = csv("".join(str(case.pool.index(t)) for t in path) for path in paths)
    key = f"{n}/{case.key}/{pos}/{csv(ids)}"
    return " ".join((key, ";".join(map(csv, case.pool)), csv(case.inputs),
                     csv(case.outputs), csv(case.tests), routes, csv(ids),
                     csv(row[pos] for row in case.rows)))


@dataclass(frozen=True)
class Report:
    labels: tuple
    slots: tuple
    fixed: tuple
    regions: tuple
    pairs: tuple


def report(stream, n, case, paths, pos, ids):
    def numbers(text):
        return () if text == "-" else ints(text)

    key, labels, slots, fixed, regions, pairs = next(stream, "").split()
    if key != request(n, case, paths, pos, ids).split()[0]:
        raise ValueError("Смешаны группы")
    labels = tuple(tuple(map(int, row)) for row in labels.split(","))
    if len(labels) != len(paths) or any(len(row) != 3 for row in labels):
        raise ValueError("Неполный план")
    expected = {(i, j) for i, j in combinations(ids, 2)
                if case.rows[i][pos] != case.rows[j][pos] and case.forecast[i] == case.forecast[j]}
    results = []
    for item in pairs.split(";") if pairs != "-" else ():
        a, b, verdict, cost = item.split(",")
        i, j = int(a), int(b)
        expected.remove((i, j))
        if not 1 <= int(cost) <= 4096:
            raise ValueError("Неверное число участков")
        if verdict not in ("unknown", "equal"):
            verdict = int(verdict)
            if evaluate(paths[i], verdict)[-1] == evaluate(paths[j], verdict)[-1]:
                raise ValueError("Неверная граница")
        results.append((i, j, verdict, int(cost)))
    if expected:
        raise ValueError("Пропущена пара")
    return Report(labels, numbers(slots), numbers(fixed), numbers(regions), tuple(results))


if __name__ == "__main__":
    import sys
    for seed, task, routes, hard in tasks(*sys.argv[1:]):
        for group in hard:
            print(request(seed, task, routes, *group))
