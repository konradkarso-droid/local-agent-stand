"""R130. Две независимые регистрации одной задачи. Данные прежней записи сюда не входят."""
from dataclasses import dataclass, replace
from itertools import combinations
from pathlib import Path

from construction.research.catalog119 import forecasts, groups, report, request
from construction.research.loss124 import project, samples
from construction.research.pairs126 import policies, prior
from construction.research.rebuild109 import Case, rebuild
from construction.research.recovery97 import varying


@dataclass(frozen=True)
class Book:
    name: tuple
    case: Case
    paths: tuple
    masks: tuple
    plan: dict
    labels: tuple
    column: object


def reverse(case):
    moved = replace(case, pool=case.pool[::-1], inputs=case.inputs[::-1],
                    outputs=case.outputs[::-1], tests=case.tests[::-1])
    paths, rows = rebuild(moved.pool, moved.inputs, moved.outputs)
    return replace(moved, rows=rows, forecast=forecasts(paths, moved.tests)), paths


def batch(folder, sample, moved):
    for seed, case, paths in samples(folder, sample):
        if moved:
            case, paths = reverse(case)
        masks = tuple(combinations(varying(case.rows), 2))
        targets, hard = project(case.rows, masks)
        if hard:
            packed = replace(case, key=case.key + "/double", rows=targets)
            yield seed, case, paths, masks, packed, hard


def books(folder, sample, verified, revision, moved):
    with Path(verified).open(encoding="utf-8") as stream:
        for seed, case, paths, masks, packed, hard in batch(folder, sample, moved):
            singles = {g: report(stream, seed, case, paths, *g) for g in groups(case.rows)}
            info = {g: report(stream, seed, packed, paths, *g) for g in hard}
            labels = next(iter(info.values())).labels
            if any(r.labels != labels for r in (*info.values(), *singles.values())):
                raise ValueError("Разные планы у одной задачи")
            plans, column = policies(case, paths, packed, info, prior(case, paths, singles), labels)
            yield Book((revision, seed, case.key), case, paths, masks, plans["compact"], labels, column)
        if next(stream, None) is not None:
            raise ValueError("Лишняя группа")


if __name__ == "__main__":
    import sys
    for n, original, routes, _, double, missing in batch(*sys.argv[1:], True):
        for row, keys in ((original, groups(original.rows)), (double, missing)):
            for group in keys:
                print(request(n, row, routes, *group))
