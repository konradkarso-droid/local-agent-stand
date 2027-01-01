"""R118. Цена разделения всех пар дважды для оставшихся групп."""
from collections import Counter
from itertools import combinations

from construction.research.double116 import choose
from construction.research.paired117 import prepare, safe
from construction.research.rebuild109 import cases, neighbours
from construction.research.recovery97 import varying


def smallest(rows, predictions, ids, pos):
    # Изменения одного показания не должны соединять две разные цели.
    slots = tuple(range(len(predictions[0])))
    differences = {frozenset(k for k in slots if predictions[a][k] != predictions[b][k])
                   for a, b in combinations(ids, 2) if rows[a][pos] != rows[b][pos]}
    if not differences:
        return ()
    if any(len(d) < 2 for d in differences):
        return None
    for size in range(2, len(slots) + 1):
        for selected in combinations(slots, size):
            if all(len(d.intersection(selected)) >= 2 for d in differences):
                return selected
    raise ValueError("Полный набор должен был разделить группы")


def analyse(case, stats):
    rows, forecasts = case.rows, case.forecast
    bit, replacements, _ = prepare(rows, forecasts)
    for pos in varying(rows):
        groups = {neighbours(rows, pos, row) for row in rows}
        for ids in sorted(groups):
            inputs = choose(rows, forecasts, ids, pos, True)
            if not inputs:
                continue
            index = replacements.get((pos, ids))
            if index is None:
                table = tuple(tuple(p[k] for k in inputs) for p in forecasts)
            else:
                table = tuple((bit.read(r), p[index]) for r, p in zip(rows, forecasts))
            missed = set(ids) - safe(ids, rows, pos, table)
            if not missed:
                continue
            selected = smallest(rows, forecasts, ids, pos)
            for i in missed:
                same = any(rows[j][pos] != rows[i][pos] and forecasts[i] == forecasts[j] for j in ids)
                stats["identical" if same else "different"] += 1
            if selected is None:
                stats["no_set"] += len(missed)
                continue
            stats["size" + str(len(selected))] += len(missed)
            stats["group_worlds"] += len(ids)
            stats["reads"] += len(ids) * len(selected)
            # Дополнительная проверка на фактических таблицах для всей группы,
            # включая исходы, которые до расширения уже определялись.
            for i in ids:
                for k in selected:
                    for alt in {p[k] for p in forecasts} - {forecasts[i][k]}:
                        distance = {j: sum(forecasts[j][t] !=
                                    (alt if t == k else forecasts[i][t]) for t in selected) for j in ids}
                        if distance[i] != 1:
                            raise ValueError("Подменено не одно показание")
                        # Как в R116, без точного совпадения останавливаемся.
                        if 0 not in distance.values():
                            stats["conflict"] += 1
                        elif any(rows[j][pos] != rows[i][pos] for j in ids if distance[j] <= 1):
                            stats["open"] += 1
                        else:
                            stats["unchanged"] += 1
                        stats["mutations"] += 1
            print(case.key, pos, len(ids), len(missed), [case.tests[k] for k in selected])


def main():
    import sys
    from pathlib import Path
    from construction.research.score110 import SEEDS, COUNTS

    total = Counter()
    for seed, count in zip(SEEDS, COUNTS, strict=True):
        stats = Counter()
        for case in cases(Path(sys.argv[1]) / f"{seed}.log", count):
            analyse(case, stats)
        print(seed, dict(stats))
        total.update(stats)
    print("total", dict(total))


if __name__ == "__main__":
    main()
