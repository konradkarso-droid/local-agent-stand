"""Все порядки библиотек и открытых строк на задачах с записью. Контроли фиксированы."""
from collections import Counter
from dataclasses import replace
from functools import lru_cache
from itertools import combinations, permutations
from pathlib import Path

from construction.research.joint125 import encode, recover
from construction.research.loss124 import project
from construction.research.measure134 import SAMPLES
from construction.research.moved130 import Book, books
from construction.research.observe108 import observe
from construction.research.port135 import port
from construction.research.rebuild109 import evaluate, rebuild
from construction.research.record120 import records
from construction.research.recovery97 import varying
from construction.research.replay132 import capture, requests
from construction.research.translate131 import stored


def reorder(old, pool, order):
    def permute(values):
        return tuple(values[i] for i in order)
    c = old.case
    xs, ys = permute(c.inputs), permute(c.outputs)
    paths, rows = rebuild(pool, xs, ys)
    indices = tuple(old.paths.index(path) for path in paths)
    case = replace(c, pool=pool, inputs=xs, outputs=ys, rows=rows,
                   forecast=tuple(c.forecast[i] for i in indices))
    names = [{} for _ in range(3)]
    labels = tuple(tuple(d.setdefault(v, len(d)) for d, v in zip(names, old.labels[i], strict=True))
                   for i in indices)
    masks = tuple(combinations(varying(rows), 2))
    keys = project(rows, masks)[1]

    @lru_cache(None)
    def column(q):
        if type(q) is int:
            return tuple(evaluate(path, q)[-1] for path in paths)
        return tuple(encode(q, tag, row) for tag, row in zip(labels, rows, strict=True))
    # Пока известны только группы. Ни вопросов, ни показаний новой схемы нет.
    name = ((pool, order), *old.name[1:])
    return Book(name, case, paths, masks, dict.fromkeys(keys), labels, column), indices


def exercise(old, saved, stats):
    source, = {pair for pair in old.plan.values() if stored(pair)}
    for pool in permutations(old.case.pool):
        for order in permutations(range(len(old.case.inputs))):
            new, indices = reorder(old, pool, order)
            plan = port(old, new, (old.name, new.name))
            stats["orders"] += 1
            for (k, ids), pair in plan.items():
                if not stored(pair):
                    continue
                mask = new.masks[k]
                for i in ids:
                    row = new.case.rows[i]
                    masked = tuple(None if p in mask else v for p, v in enumerate(row))
                    values = {q: saved[r][indices[i]] for q, r in zip(pair, source, strict=True)}
                    result = recover(new.case.rows, masked, new.masks, plan,
                                     new.column, values.get, max_errors=1)
                    if result != ("one", tuple(row[p] for p in mask)):
                        raise ValueError("Нарушена работа эталона после перестановки")
                    stats["restored"] += 1


def run(folder):
    total = Counter()
    for sample in SAMPLES:
        items = [b for b in books(folder, sample, Path(folder) / (sample + ".verified"), "A", False)
                 if records(b.plan)]
        measured = observe(q for b in items for q in requests(b))
        stats = Counter(tasks=len(items))
        for book in items:
            exercise(book, capture(book, measured), stats)
        total.update(stats)
        print(sample, dict(stats), flush=True)
    print("total", dict(total))


if __name__ == "__main__":
    import sys
    run(*sys.argv[1:])
