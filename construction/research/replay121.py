"""Два сохранённых символа или внешние показания. Никакого чтения цели после потери."""
from collections import Counter, defaultdict
from pathlib import Path

from construction.research.catalog119 import forecasts, report, tasks
from construction.research.double116 import confirm
from construction.research.guard113 import origins
from construction.research.observe108 import BATCH, observe
from construction.research.rebuild109 import neighbours
from construction.research.record120 import (Helper, Mark, assign, external, legacy, predict,
                                               prefer_external, records)
from construction.research.recovery97 import varying


def prefix(path, mark):
    end = mark.pos % 4
    if end == 2:
        return path[:2] + (path[2][:2] + (0,),)
    if end in (0, 1):
        return path[:end+1] + ((1, 0, 0),) * (2-end)
    raise ValueError("Это уже конечный выход")


def design(folder, sample, stream, summary):
    for seed, case, paths, groups in tasks(folder, sample):
        stats = summary[seed]["scope"]
        stats.update(tasks=1, worlds=len(varying(case.rows)) * len(paths))
        if not groups:
            continue
        reports = {g: report(stream, seed, case, paths, *g) for g in groups}
        stats.update(hard=sum(len(ids) for _, ids in groups), groups=len(groups), affected=1)
        equal = set()
        for (pos, ids), r in reports.items():
            stats.update(region_queries=len(r.regions), region_forecasts=len(r.regions) * len(ids),
                         extra_values=len(set(r.regions) - set(case.tests)) * len(paths))
            for i, j, verdict, cost in r.pairs:
                stats.update(pairs=1, segments=cost)
                if verdict == "equal":
                    equal.update(((pos, i), (pos, j)))
                stats[str(verdict) if isinstance(verdict, str) else "different"] += 1
        stats.update(equal_worlds=len(equal), equal_tasks=int(bool(equal)))
        plans = {style: external(case, paths, groups, reports, style)
                 for style in ("held", "fixed", "regions", "union")}
        base = plans["held"]
        plans["r117"] = legacy(case, base)
        for style in ("fixed", "binary", "rank"):
            plans["save." + style] = assign(case, reports, base, plans["r117"], style)
        labels = next(iter(reports.values())).labels
        plans["lean"] = prefer_external(case, paths, labels, plans["save.rank"], plans["regions"])
        yield seed, case, paths, labels, plans, equal
    if next(stream, None) is not None:
        raise ValueError("Лишний прогноз")


def jobs(designs):
    for _, case, paths, _, plans, _ in designs:
        for plan in plans.values():
            for q in records(plan):
                if isinstance(q, Mark):
                    for path in paths:
                        yield prefix(path, q), case.inputs[q.pos // 4]
            for (_, ids), pair in plan.items():
                for x in pair:
                    if type(x) is int:
                        for i in ids:
                            yield paths[i], x


def store(case, paths, labels, plan, measured):
    saved = {}
    for q in records(plan):
        if isinstance(q, Helper):
            saved[q] = tuple(map(q.read, labels))
        else:
            x = case.inputs[q.pos // 4]
            saved[q] = tuple(q.read(measured[prefix(p, q), x]) for p in paths)
        if saved[q] != tuple(row[0] for row in predict(case, labels, (q,))):
            raise ValueError("Разошлись программы и наблюдения")
    return saved


def trial(rows, ids, pos, table, i, readings, stats):
    def check(received):
        return confirm(rows, table, ids, pos, (0, 1), received, True)
    truth = rows[i][pos]
    state, value = check(readings)
    if state == "conflict" or value is not None and value != truth:
        raise ValueError("Неверное восстановление")
    stats[state] += 1
    for slot in (0, 1):
        alphabet = {row[slot] for row in table}
        for change in (alphabet - {readings[slot]}) | {max(alphabet) + 1}:
            bad = list(readings)
            bad[slot] = change
            status, value = check(tuple(bad))
            if value is not None and value != truth:
                raise ValueError("Ложное принятие после одной подмены")
            stats["changed." + status] += 1
        missing = list(readings)
        missing[slot] = None
        if check(tuple(missing)) != ("open", None):
            raise ValueError("Показание пропало")
        stats["missing"] += 1
    # Для каждой цели достаточно одного контрпримера общей ошибки.
    for j in ids:
        if all(a != b for a, b in zip(readings, table[j])):
            status, value = check(table[j])
            if status == "one" and value != truth:
                stats["joint_wrong_possible"] += 1
                break
    return state == "one"


def replay(case, paths, labels, plan, measured, stats):
    saved = store(case, paths, labels, plan, measured)
    bits = sum(q.bits for q in saved)
    stats.update(bits=bits, stored=int(bits > 0))
    stats[f"cost{bits}"] += 1
    solved = set()
    for (pos, ids), pair in plan.items():
        if len(set(pair)) != 2:
            raise ValueError("Повтор одного вопроса")
        table = (forecasts(paths, pair) if all(type(q) is int for q in pair)
                 else predict(case, labels, pair))
        for i in ids:
            masked = case.rows[i][:pos] + (None,) + case.rows[i][pos+1:]
            if neighbours(case.rows, pos, masked) != ids:
                raise ValueError("Нарушена группа")
            values = tuple(saved[q][i] if q in saved else measured[paths[i], q] for q in pair)
            if table[i] != values:
                raise ValueError("Расхождение с Песочницей")
            stats["external"] += sum(type(q) is int for q in pair)
            if trial(case.rows, ids, pos, table, i, values, stats):
                solved.add((pos, i))
    return solved


def main(folder, sample, probes):
    summary = defaultdict(lambda: defaultdict(Counter))
    with Path(probes).open(encoding="utf-8") as stream:
        designs = list(design(folder, sample, stream, summary))
    measured = observe(jobs(designs))
    print("wasm", len(measured), "batches", (len(measured) + BATCH - 1) // BATCH)
    for seed, case, paths, labels, plans, equal in designs:
        counters = summary[seed]
        protected = {}
        for name, plan in plans.items():
            counts = counters[name]
            got = replay(case, paths, labels, plan, measured, counts)
            counts["equal_solved"] += len(got & equal)
            protected[name] = got
            if name.startswith("save.") and not protected["r117"] <= got:
                raise ValueError("Потерян прежний результат")
            if name == "lean":
                if not protected["save.rank"] <= got:
                    raise ValueError("Экономия потеряла защищённое значение")
                for pos, i in sorted(got):
                    origins((seed, case.key, i, pos), case.rows[i][pos], counters["origin"])
        if not protected["held"] <= protected["r117"]:
            raise ValueError("Не воспроизведено R117")
    total = defaultdict(Counter)
    names = tuple(designs[0][4]) if designs else ()
    print("seed hard", *names)
    for seed, panel in summary.items():
        for name, counts in panel.items():
            total[name].update(counts)
        print(seed, panel["scope"]["hard"], *(panel[k]["one"] for k in names))
    for name, counts in total.items():
        print(name, dict(sorted(counts.items())))
    # Пять отдельных контролей R100. Только штатная проверка clean имеет
    # независимый источник, заданный условиями контрольного опыта.
    origin = total["origin"]
    for verdict, count in (("blocked", origin["shared.blocked"]), ("match", origin["clean.same"]),
                           ("invalid", origin["transit.changed"]), ("open", total["lean"]["missing"]),
                           ("conflict", origin["separate.conflict"])):
        print("gate", verdict, count)


if __name__ == "__main__":
    import sys
    main(*sys.argv[1:])
