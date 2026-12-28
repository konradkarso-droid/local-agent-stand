"""Сравнение наблюдений по одному биту на запуск с проверкой на новых порогах."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys
from time import perf_counter_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import nested_study, observations, process_study as lab, study


def run(ws, refs, cases, mode, observer):
    tally = Counter()
    logs = []
    start = perf_counter_ns()
    for i, k, m, reverse in cases:
        result, verdict, held = lab.attempt(ws, refs, i, k, m, 0, mode, swapped=reverse,
                                            observer=observer)
        history = result["history"]
        logs.append((history, held, result.get("plan"), verdict))
        tally.update(result["costs"])
        tally.update(channel for _, channel, *_ in history[1:])
        calls = len(history) - 1 + len(held)
        tally.update(calls=calls, controls=len(held), by15=int(verdict == "right" and calls <= 15))
        tally[verdict] += 1
    elapsed = perf_counter_ns() - start
    tally["splits"] = tally["groups"] + tally["check_groups"]
    tally["flags"] = tally["both"] + tally["order"]
    tally["hits"] = tally.get("lookups", tally["groups"]) - tally["groups"]
    return tally, logs, elapsed


def compare(ws, refs, p06, series, repeat):
    cases = list(lab.cases(series, False))
    policies = [
        ("result", "result", None),
        ("previous", "either_order", None),
        ("reuse", "either_order", observations.Observer(p06)),
        ("auto", "either_order", observations.Observer(p06, allow_order=True)),
        ("paid", "either_order", observations.Observer(p06, allow_order=True, price=12)),
    ]
    first = {}
    timings = {name: [] for name, *_ in policies}
    # Общие каталоги и первый вызов каждого режима вне замера.
    for _, mode, observer in policies:
        run(ws, refs, cases[:1], mode, observer)
    for r in range(repeat):
        offset = r % len(policies)
        for name, mode, observer in policies[offset:] + policies[:offset]:
            counts, log, elapsed = run(ws, refs, cases, mode, observer)
            if first.setdefault(name, (counts, log)) != (counts, log):
                raise RuntimeError(f"Изменились результаты при повторе {name}")
            timings[name].append(elapsed)
    if first["previous"][1] != first["reuse"][1]:
        raise RuntimeError("При объединении прогнозов изменился журнал или результат")
    for name, *_ in policies:
        counts, log = first[name]
        changes = Counter()
        for old, new in zip(first["previous"][1], log, strict=True):
            before, after = (len(h) - 1 + len(t) for h, t, _, _ in (old, new))
            if old[3] == new[3] == "right":
                changes["fewer" if after < before else "more" if after > before else "equal"] += 1
                changes["gained15"] += int(after <= 15 < before)
                changes["lost15"] += int(before <= 15 < after)
        print(json.dumps(dict(series=series, tasks=len(cases), mode=name, repeat=repeat,
                              median_ms=round(median(timings[name]) / 1e6, 2),
                              **counts, **changes)), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--repeat", type=int, choices=range(1, 11), default=1)
    parser.add_argument("--series", choices=("mixed", "unseen", "edges"), default="unseen")
    args = parser.parse_args()
    forge = study.load_forge(args.forge)
    import level_choice  # Только из проверенного комплекта Кузницы.
    ws = nested_study.workshop_set(forge)
    refs = nested_study.references(ws)
    if args.out:
        lab.demo(ws, refs, args.out, observer=observations.Observer(level_choice, allow_order=True))
    else:
        compare(ws, refs, level_choice, args.series, args.repeat)
