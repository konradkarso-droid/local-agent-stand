"""Две известные позиции, одна совместная цель. План не видит выбранный путь."""
from dataclasses import replace
from itertools import combinations
from pathlib import Path

from construction.research.catalog119 import forecasts, groups, request, tasks
from construction.research.panel82 import source
from construction.research.rebuild109 import cases, rebuild
from construction.research.recovery97 import columns, varying
from construction.research.transfer119 import generate

FRESH = (128, 129, 130)
MORE = tuple(range(131, 137))
FRESH_COUNTS = (109, 156, 139)
MORE_COUNTS = (97, 192, 127, 141, 94, 130)


def panel(seed):
    if seed not in FRESH + MORE:
        raise ValueError("Незаявленная панель")
    old, marker, end = source(127).partition("    val lo = Int.MIN_VALUE")
    start, _, tail = source(seed).partition(marker)
    old = old.replace("PanelPart82", "BridgePart127")
    template = generate(127)
    if not marker or end != tail or not template.startswith(old + marker):
        raise ValueError("Изменился генератор")
    start = start.replace("PanelPart82", f"BridgePart{seed}")
    return start + template[len(old):].replace("BridgePart127", f"BridgePart{seed}")


def samples(folder, sample):
    if sample == "repeat":
        for name in ("old", "new", "check"):
            for seed, case, paths, _ in tasks(folder, name):
                yield seed, case, paths
    elif sample in ("fresh", "more"):
        panels = (FRESH, FRESH_COUNTS) if sample == "fresh" else (MORE, MORE_COUNTS)
        for seed, count in zip(*panels, strict=True):
            for case in cases(Path(folder) / f"{seed}.log", count):
                paths, rows = rebuild(case.pool, case.inputs, case.outputs)
                if rows != case.rows or forecasts(paths, case.tests) != case.forecast:
                    raise ValueError("Контрольный перебор не совпал")
                yield seed, case, paths
    else:
        raise ValueError(sample)


def project(rows, masks):
    # Ранг пары сохраняет ровно её разбиение, без арифметики над метками.
    targets, groups = [], []
    for k, mask in enumerate(masks):
        values = [tuple(row[p] for p in mask) for row in rows]
        ranks = {t: j for j, t in enumerate(sorted(set(values)))}
        targets.append(tuple(ranks[t] for t in values))
        visible = tuple(p for p in columns(rows) if p not in mask)
        classes = {}
        for i, row in enumerate(rows):
            classes.setdefault(tuple(row[p] for p in visible), []).append(i)
        for ids in classes.values():
            if len({values[i] for i in ids}) > 1:
                groups.append((k, tuple(ids)))
    return tuple(zip(*targets)), tuple(groups)


def catalog(folder, sample):
    for seed, case, paths in samples(folder, sample):
        masks = tuple(combinations(varying(case.rows), 2))
        targets, groups = project(case.rows, masks)
        yield seed, case, paths, masks, replace(case, key=case.key + "/double", rows=targets), groups


if __name__ == "__main__":
    import sys
    if len(sys.argv) == 2:
        print(panel(int(sys.argv[1])), end="")
    else:
        for n, original, routes, _, packed, hard in catalog(*sys.argv[1:]):
            if hard:
                for group in groups(original.rows):
                    print(request(n, original, routes, *group))
            for group in hard:
                print(request(n, packed, routes, *group))
