"""R117. Один бит на задачу, совместная защита до потери и до ответов."""
from collections import defaultdict

from construction.research.double116 import choose, confirm
from construction.research.recovery97 import columns, questions, varying


def safe(ids, rows, pos, readings):
    return frozenset(i for i in ids if all(
        rows[i][pos] == rows[j][pos] or
        (readings[i][0] != readings[j][0] and readings[i][1] != readings[j][1])
        for j in ids))


def prepare(rows, forecast):
    # Индекс группы задают только уцелевшие точки.
    base = {}
    best = {}
    chosen = None
    gain = 0
    for pos in varying(rows):
        groups = defaultdict(list)
        for i, row in enumerate(rows):
            groups[tuple(row[j] for j in columns(rows) if j != pos)].append(i)
        for group in groups.values():
            ids = tuple(group)
            inputs = choose(rows, forecast, ids, pos, True)
            if inputs:
                readings = tuple(tuple(profile[j] for j in inputs) for profile in forecast)
                base[pos, ids] = safe(ids, rows, pos, readings)
        # При другом пропуске этот столбец доступен и постоянен внутри группы.
        for bit in questions(rows, (pos,)):
            changes = {}
            added = 0
            for (p, ids), previous in base.items():
                if p != pos or len(previous) == len(ids):
                    continue
                group_gain = 0
                for k in range(len(forecast[0])):
                    readings = tuple((int(bit.read(r)), profile[k]) for r, profile in zip(rows, forecast))
                    covered = safe(ids, rows, pos, readings)
                    extra = len(covered) - len(previous)
                    if previous < covered and extra > group_gain:
                        changes[pos, ids] = k
                        group_gain = extra
                added += group_gain
            if added > gain:
                gain, chosen, best = added, bit, changes
    return chosen, best, gain


def replay(rows, forecast, ids, pos, bit, codes, index, i, measured, truth, stats):
    if len({rows[j][pos] for j in ids}) == 1:
        return
    nearest = min(sum(a != b for a, b in zip(forecast[i], forecast[j]))
                  for j in ids if rows[j][pos] != truth)
    stats["near" + str(min(2, nearest))] += 1
    if index is None:
        inputs = choose(rows, forecast, ids, pos, True)
        table = forecast
        readings = tuple(measured[k] for k in inputs)
        changes = [(s, v) for s, k in enumerate(inputs)
                   for v in {p[k] for p in table} - {readings[s]}]
    else:
        stats["mixed"] += 1
        inputs = (0, 1)
        table = tuple((int(bit.read(r)), profile[index]) for r, profile in zip(rows, forecast))
        readings = (codes[i], measured[index])
        changes = [(0, 1-codes[i])] + [(1, v) for v in {p[1] for p in table} - {readings[1]}]
    state, value = confirm(rows, table, ids, pos, inputs, readings, True)
    if state == "conflict" or value is not None and value != truth:
        raise ValueError("Нарушена точность при исправных данных")
    stats[state] += 1
    for slot, replacement in changes:
        bad = readings[:slot] + (replacement,) + readings[slot+1:]
        state, value = confirm(rows, table, ids, pos, inputs, bad, True)
        if value is not None and value != truth:
            raise ValueError("Ложное подтверждение при одной подмене")
        stats["bit_errors" if index is not None and slot == 0 else "external_errors"] += 1
        stats["changed." + state] += 1
