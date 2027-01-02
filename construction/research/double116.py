"""Два различных входа. Пропущен один внутренний результат, возможна одна внешняя ошибка."""
from itertools import combinations

from construction.research.rebuild109 import answer


def choose(rows, forecast, ids, pos, robust):
    from code_gap_map import split

    slots = tuple(range(len(forecast[0])))
    pairs = {(a, b) for a, b in combinations(ids, 2) if rows[a][pos] != rows[b][pos]}
    if not pairs or len(slots) < 2:
        return ()
    profiles, _, _ = split(ids, forecast, slots)

    def score(inputs):
        a, b = inputs
        covered = len(pairs & (profiles[a] | profiles[b]))
        if not robust:
            return (covered,)
        twice = pairs & profiles[a] & profiles[b]
        exposed = {i for p in pairs - twice for i in p}
        return len(ids) - len(exposed), len(twice), covered

    return max(combinations(slots, 2), key=score)


def confirm(rows, forecast, ids, pos, inputs, received, cautious):
    if (len(inputs) != 2 or len(set(inputs)) != 2 or len(received) != 2 or
            not all(type(v) is int for v in received)):
        return "open", None
    distances = {i: sum(forecast[i][j] != v for j, v in zip(inputs, received))
                 for i in ids}
    if 0 not in distances.values():
        return "conflict", None
    allowed = 1 if cautious else 0
    return answer(rows, tuple(i for i in ids if distances[i] <= allowed), pos)


def experiment(rows, forecast, ids, pos, observed, truth, stats):
    for style in ("coverage", "double"):
        inputs = choose(rows, forecast, ids, pos, style == "double")
        if not inputs:
            stats["pairs"]["internal"] += 1
            return
        actual = tuple(observed[j] for j in inputs)
        changes = []
        for slot, j in enumerate(inputs):
            for wrong in {row[j] for row in forecast} - {actual[slot]}:
                changes.append(actual[:slot] + (wrong,) + actual[slot+1:])
        for cautious in (False, True):
            counter = stats[style + (".guard" if cautious else ".raw")]
            status, value = confirm(rows, forecast, ids, pos, inputs, actual, cautious)
            if status == "conflict" or (value is not None and value != truth):
                raise ValueError("Ложное решение на исправных показаниях")
            counter[status] += 1
            counter["changes"] += len(changes)
            for pair in changes:
                state, claimed = confirm(rows, forecast, ids, pos, inputs, pair, cautious)
                if state == "one":
                    state = "correct" if claimed == truth else "wrong"
                if cautious and state == "wrong":
                    raise ValueError("Принята неверная точка после одной подмены")
                counter["changed." + state] += 1
