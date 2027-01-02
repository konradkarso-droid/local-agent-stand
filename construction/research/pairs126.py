"""Полный повтор по парам потерь, включая подмены показаний."""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import product
from pathlib import Path

from construction.research.catalog119 import groups, report
from construction.research.joint125 import (Symbol, conflicts, cost, encode, extend, inner,
                                               options, protected, recover, symbols)
from construction.research.loss124 import catalog
from construction.research.observe108 import observe
from construction.research.origin128 import audit
from construction.research.rebuild109 import evaluate
from construction.research.record120 import Mark, assign, external, legacy, prefer_external, records
from construction.research.recovery97 import columns, varying
from construction.research.replay121 import prefix, trial


def prior(case, paths, info):
    if not info:
        return ()
    base = external(case, paths, info, info, "held")
    chosen = assign(case, info, base, legacy(case, base), "rank")
    labels = next(iter(info.values())).labels
    probes = external(case, paths, info, info, "regions")
    return tuple(sorted(records(prefer_external(case, paths, labels, chosen, probes)), key=repr))


def policies(case, paths, packed, info, saved, labels):
    @lru_cache(None)
    def column(q):
        if type(q) is int:
            return tuple(evaluate(path, q)[-1] for path in paths)
        return tuple(encode(q, tag, row) for tag, row in zip(labels, case.rows, strict=True))

    rows = packed.rows
    held = external(packed, paths, info, info, "held")
    more = external(packed, paths, info, info, "regions")
    base = held.copy()
    # Меняем внешнюю пару лишь в группах со строгим улучшением.
    for g in base:
        if protected(rows, {g: held[g]}, column) < protected(rows, {g: more[g]}, column):
            base[g] = more[g]
    plans = {"held": held, "regions": base}
    if len(saved) == 1:
        old = ((saved[0], x) for x in case.tests)
    else:
        old = (saved,) if saved else ()
    plans["prior"] = extend(rows, base, column, base, old)
    prev = plans["prior"]
    for mode, width, limit in (("single", 1, 4), ("joint", 2, 4)):
        pairs = product(symbols("plan", labels, range(3), width, limit),
                          symbols("trace", case.rows, varying(case.rows), width, limit))
        prev = extend(rows, base, column, prev, pairs)
        plans[mode] = prev
    edges = conflicts(rows, base, column)
    compact = product(options("plan", labels, range(3), edges),
                      options("trace", case.rows, varying(case.rows), edges))
    prev = extend(rows, base, column, prev, compact)
    plans["compact"] = prev
    # Дорогой контроль доступности. Номер целого класса в каталоге
    # можно хранить лишь при неизменном наборе кандидатов и порядке.
    def full(name, table, positions):
        alphabet = tuple(dict.fromkeys(tuple(r[p] for p in positions) for r in table))
        return Symbol(name, positions, alphabet)
    entire = (full("plan", labels, (0, 1, 2)), full("trace", case.rows, varying(case.rows)))
    plans["dense"] = extend(rows, base, column, plans["joint"], (entire,))
    return plans, column


def prepare(folder, sample, stream, stats):
    for seed, case, paths, masks, packed, hard in catalog(folder, sample):
        stats.update(tasks=1, total=len(paths)*len(masks))
        if not hard:
            continue
        singles = {g: report(stream, seed, case, paths, *g) for g in groups(case.rows)}
        info = {g: report(stream, seed, packed, paths, *g) for g in hard}
        labels = next(iter(info.values())).labels
        if any(r.labels != labels for r in (*info.values(), *singles.values())):
            raise ValueError("Разные планы у одной задачи")
        saved = prior(case, paths, singles)
        plans, column = policies(case, paths, packed, info, saved, labels)
        ambiguous, tied = set(), set()
        for (k, ids), r in info.items():
            if all(len({case.rows[i][p] for i in ids}) > 1 for p in masks[k]):
                ambiguous.update((k, i) for i in ids)
            for i, j, result, _ in r.pairs:
                if result == "equal":
                    tied.update(((k, i), (k, j)))
                if result == "unknown":
                    stats["unresolved_pairs"] += 1
        stats.update(affected=1, groups=len(hard), hard=sum(len(ids) for k, ids in hard),
                     both=len(ambiguous), identical=len(tied), previous_bits=sum(q.bits for q in saved))
        yield seed, case, paths, masks, packed.rows, labels, plans, column, ambiguous, tied
    if next(stream, None) is not None:
        raise ValueError("Лишняя группа")


def job(case, path, p):
    return prefix(path, Mark(p, ())), case.inputs[p // 4]


def requests(designs):
    for _, case, paths, _, _, _, plans, *_ in designs:
        for plan in plans.values():
            for q in records(plan):
                for p in inner(q):
                    for path in paths:
                        yield job(case, path, p)
            for (_, ids), pair in plan.items():
                for x in pair:
                    if type(x) is int:
                        for i in ids:
                            yield paths[i], x


def replay(design, measured, counters):
    seed, case, paths, masks, rows, labels, plans, column, both, tied = design
    keep = set()
    before_compact = set()
    for name, plan in plans.items():
        stats = counters[name]
        # Снимаем только назначенные показания до выбора пропуска.
        stored = {}
        for q in records(plan):
            codes = []
            for i, path in enumerate(paths):
                sampled = {p: measured[job(case, path, p)] for p in inner(q)}
                codes.append(encode(q, labels[i], sampled))
            stored[q] = tuple(codes)
        bits, points = cost(plan)
        stats.update(bits=bits, points=points, stored=int(bits > 0))
        stats[f"cost{bits}"] += 1
        got = set()
        for (k, ids), pair in plan.items():
            if len(set(pair)) != 2:
                raise ValueError("Один вопрос повторён")
            table = tuple(zip(*map(column, pair), strict=True))
            for i in ids:
                visible = tuple(p for p in columns(case.rows) if p not in masks[k])
                actual = tuple(j for j, r in enumerate(case.rows)
                               if all(r[p] == case.rows[i][p] for p in visible))
                if actual != ids:
                    raise ValueError("Группа зависит от пропавших данных")
                readings = tuple(stored[q][i] if q in stored else measured[paths[i], q] for q in pair)
                if readings != table[i]:
                    raise ValueError("Расхождение с Песочницей")
                stats["external"] += sum(type(q) is int for q in pair)
                if trial(rows, ids, k, table, i, readings, stats):
                    got.add((k, i))
                if name == "compact":
                    actual_row = case.rows[i]
                    masked = tuple(None if p in masks[k] else v for p, v in enumerate(actual_row))
                    observed = dict(zip(pair, readings, strict=True))
                    args = case.rows, masked, masks, plan, column
                    if recover(*args, {}.__getitem__) != ("open", None):
                        raise ValueError("Нет ограничения на общую ошибку")
                    state, pair_value = recover(*args, observed.get, max_errors=1)
                    if state == "one":
                        if pair_value != tuple(actual_row[p] for p in masks[k]):
                            raise ValueError("Ошибка восстановления самой пары")
                        stats["decoded"] += 1
                    if (state == "one") != ((k, i) in got):
                        raise ValueError("Разные ответы при восстановлении с маской и по рангам")
                    audit((seed, case.key, k, i), rows, ids, k, table, i, counters["origin"])
        if name == "joint":
            before_compact = got
        if name == "dense":
            keep = before_compact
        if not keep <= got or got != protected(rows, plan, column):
            raise ValueError("Не воспроизведено покрытие")
        stats.update(both=len(both & got), identical=len(tied & got))
        keep = got
    counters["summary"].update(hard=sum(len(ids) for k, ids in plans["held"]), dense=len(keep))


def main(folder, sample, probes):
    stats = Counter()
    with Path(probes).open(encoding="utf-8") as stream:
        designs = list(prepare(folder, sample, stream, stats))
    print("scope", dict(stats), flush=True)
    measured = observe(requests(designs))
    print("wasm", len(measured))
    summary = defaultdict(lambda: defaultdict(Counter))
    for design in designs:
        replay(design, measured, summary[design[0]])
    total = defaultdict(Counter)
    names = tuple(designs[0][6]) if designs else ()
    print("seed hard", *names)
    for seed, panel in summary.items():
        for name, counts in panel.items():
            total[name].update(counts)
        print(seed, panel["summary"]["hard"], *(panel[k]["one"] for k in names))
    for name, counts in total.items():
        print(name, dict(sorted(counts.items())))


if __name__ == "__main__":
    import sys
    main(*sys.argv[1:])
