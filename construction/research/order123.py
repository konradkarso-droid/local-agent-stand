"""Два порядка одного каталога. Сопоставляем решения в исходных координатах."""
from collections import Counter, defaultdict
from pathlib import Path

from construction.research.record120 import Helper, Mark, records
from construction.research.observe108 import observe
from construction.research.replay121 import design, jobs, replay


def unpack(designs, measured, reverse):
    out = {}
    for seed, case, paths, labels, plans, _ in designs:
        plan = plans["lean"]
        solved = replay(case, paths, labels, plan, measured, Counter())
        def coordinate(pos):
            idx, stage = divmod(pos, 4)
            return (case.inputs[idx], stage)

        def fingerprint(q):
            if isinstance(q, Mark):
                return ("mark", coordinate(q.pos), q.cuts)
            if isinstance(q, Helper):
                # Сравниваем разбиения программ, с точностью до перенумерации меток.
                vals = tuple(q.read(row) for row in labels)
                if reverse:
                    vals = vals[::-1]
                return ("part", q.question // 4, tuple(vals.index(v) for v in vals))
            return ("external", q)
        cost = sum(q.bits for q in records(plan))
        for (pos, ids), pair in plan.items():
            signature = frozenset(map(fingerprint, pair))
            for i in ids:
                j = len(paths) - i - 1 if reverse else i
                key = seed, case.key, paths[i], j, coordinate(pos)
                if key in out:
                    raise ValueError("Повтор исхода")
                out[key] = (case.rows[i][pos], (pos, i) in solved, signature, cost)
    return out


def compare(folder, first, second):
    def load(name, file):
        with Path(file).open(encoding="utf-8") as stream:
            return list(design(folder, name, stream, defaultdict(lambda: defaultdict(Counter))))
    a = load("check", first)
    b = load("reverse", second)
    measured = observe([*jobs(a), *jobs(b)])
    x, y = unpack(a, measured, False), unpack(b, measured, True)
    if x.keys() != y.keys() or any(x[k][0] != y[k][0] for k in x):
        raise ValueError("Наборы различны")
    return dict(worlds=len(x), lost=sum(x[k][1] and not y[k][1] for k in x),
                gained=sum(y[k][1] and not x[k][1] for k in x),
                different=sum(x[k][2] != y[k][2] for k in x),
                cost_changed=sum(x[k][3] != y[k][3] for k in x))


def boundaries(folder, file):
    """Только диагностика R94. Замеры заведомо за пределами бюджета выбора."""
    from construction.research.catalog119 import forecasts, report, tasks
    from construction.research.double116 import choose
    from construction.research.paired117 import safe

    with Path(file).open(encoding="utf-8") as stream:
        for seed, case, paths, groups in tasks(folder, "check"):
            for pos, ids in groups:
                info = report(stream, seed, case, paths, pos, ids)
                xs = sorted({x + shift for _, _, x, _ in info.pairs if type(x) is int
                             for shift in (-1, 0, 1) if -2**31 <= x + shift < 2**31})
                if not xs:
                    continue
                actual = observe((paths[i], x) for i in ids for x in xs)
                columns = []
                for x in xs:
                    values = tuple(actual[paths[i], x] for i in ids)
                    if values != tuple(forecasts((paths[i],), (x,))[0][0] for i in ids):
                        raise ValueError("Граница не подтверждена")
                    columns.append((x, values))
                probes = tuple(dict.fromkeys((*case.tests, *info.regions, *xs)))
                table = forecasts(paths, probes)
                picks = choose(case.rows, table, ids, pos, True)
                selected = tuple(probes[k] for k in picks)
                readings = observe((paths[i], x) for i in ids for x in selected)
                expected = forecasts(paths, selected)
                for i in ids:
                    if tuple(readings[paths[i], x] for x in selected) != expected[i]:
                        raise ValueError("Различающая пара не подтверждена")
                solved = safe(ids, case.rows, pos, expected)
                print(seed, case.key, ids, columns, selected, sorted(solved))
        if next(stream, None) is not None:
            raise ValueError("Лишний прогноз")


if __name__ == "__main__":
    import sys
    print(compare(*sys.argv[1:]))
    boundaries(*sys.argv[1:3])
