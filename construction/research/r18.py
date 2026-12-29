"""R18. Ограничение истории на задачу и выбор масштаба до следующего ответа."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
from struct import pack
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import process, process_study as lab, study
from construction.research import checkpoint_scale as scale, r01, r15


SEED = 180628
LIMITS = (64, 128, 256)
MODES = ("replay", *scale.FIXED, *scale.AUTO)


def holdout(seed=SEED, per_formula=16, blocked=()):
    seen = {r01.key(*case) for name in ("fresh", "edges", "varied", "demo", "mixed", "unseen")
            for case in lab.cases(name, False)}
    seen.update(r01.key(*case) for case in r01.holdout())
    seen.update(r01.key(*case) for case in blocked)
    rng = Random(seed)
    for i in range(1, len(lab.samples.TASKS) + 1):
        for _ in range(per_formula):
            while True:
                case = i, rng.randint(1, 100), rng.randint(1, 100), False
                key = r01.key(*case)
                if key not in seen:
                    seen.add(key)
                    yield case
                    break


def measure(mode, limit, n, events, states, p06):
    tape = scale.Recorder(mode, limit, n, states[0], p06)
    stream = iter(events)
    for expected in states[1:]:
        if tape.step(stream.__next__) != expected or tape.size > limit:
            raise RuntimeError("Нарушена точность или лимит при записи")
    if len(tape.base.events) != len(events):
        raise RuntimeError("Не все записи использованы")
    archive = tape.cost
    archive["retained"] = tape.size
    work = Counter(splits=0, repeats=0, decodes=0)
    short = None
    for target in reversed(range(len(events))):
        if tape.undo(work) != states[target]:
            raise RuntimeError(f"Расхождение на шаге {target}")
        work["verified"] += 1
        if short is None:
            short = work.copy()
    if tape.data or tape.base.events or any(tape.prefix) or archive["peak"] > limit:
        raise RuntimeError("Не восстановлено начало или превышен лимит")
    return dict(plan=archive, short=short, full=work)


def measure_table(limit, n, events, states, scores, p06):
    selected, cost = scale.select(states[0], n, limit, scores, p06)
    code = bytes([scale.FIXED.index(selected)])
    result = measure(scale.FIXED[code[0]], limit-len(code), n, events, states, p06)
    plan = result["plan"]
    plan.update(cost)
    plan.update(peak=len(code), retained=len(code))
    plan["selected_" + selected] += 1
    if plan["peak"] > limit:
        raise RuntimeError("Выбранный интервал превысил лимит")
    return result


def summarize(rows, limit):
    totals = {}
    for mode in rows[0][1]:
        layers = {key: Counter() for key in ("plan", "short", "full")}
        for _, task in rows:
            for key, values in task[mode].items():
                layers[key].update(values)
        layers["peak_max"] = max(task[mode]["plan"]["peak"] for _, task in rows)
        layers["scratch_max"] = max(task[mode]["plan"]["scratch"] for _, task in rows)
        totals[mode] = layers
    # Выбор лучшего постоянного интервала только для итоговой сверки.
    comparisons = {}
    for key in ("short", "full"):
        best = min(scale.FIXED, key=lambda mode: (totals[mode][key]["splits"],
                                                 totals[mode]["plan"]["encodes"]))
        comparison = {"fixed": best}
        for mode in sorted(totals.keys() - set(scale.FIXED) - {"replay"}):
            changes = Counter(win=0, loss=0, tie=0)
            worst = None
            for case, task in rows:
                old, new = (task[m][key]["splits"] for m in (best, mode))
                changes["win" if new < old else "loss" if old < new else "tie"] += 1
                if new > old and (not worst or new - old > worst["increase"]):
                    worst = dict(case=case[:3], fixed=old, auto=new, increase=new-old)
            comparison[mode] = dict(changes, worst=worst)
        comparisons[key] = comparison
    return dict(limit=limit, totals=totals, comparisons=comparisons)


def train(samples, key, task, price):
    row = samples.setdefault(key, Counter())
    for mode in scale.FIXED:
        result = task[mode]
        row[mode] += result["full"]["splits"]
        price.update(additions=1, splits=result["full"]["splits"], encodes=result["plan"]["encodes"],
                     decodes=result["full"]["decodes"])


def benchmark(ws, refs, p06, series, cases, channel, *, training=None, scores=None):
    if training is not None and scores is not None:
        raise ValueError("Нельзя дополнять таблицу при проверке")
    rows = {b: [] for b in LIMITS}
    costs = Counter()
    for case in cases:
        i, k, m, reverse = case
        result, verdict, held = lab.attempt(ws, refs, i, k, m, 0, channel, swapped=reverse)
        if verdict != "right":
            raise RuntimeError(f"Не воспроизведено решение {case}, {verdict}")
        history = result["history"]
        n = len(history[0][0])
        events, states = r15.trace(ws[n], history)
        if (len(states[-1]) != 1 or process.distinct(states[-1]) != 1
                or states[-1][0].plan(result["plan"].root, 0) != result["plan"]):
            raise RuntimeError("Нет исходного плана")
        base = r15.measure("replay", n, events, states)
        costs.update(result["costs"])
        costs.update(tasks=1, questions=len(history)-1, controls=len(held), steps=len(events),
                     splits=base["forward_splits"], replay=base["repeat_splits"],
                     common=base["catalog"] + base["events"] + base["current"])
        for limit in LIMITS:
            task = {mode: measure(mode, limit, n, events, states, p06) for mode in MODES}
            if task["replay"]["full"]["splits"] != base["repeat_splits"]:
                raise RuntimeError("Нарушена база R15")
            if training is not None:
                samples, price = training
                train(samples, scale.signature(states[0], n, limit), task, price)
                price["features"] += len(states[0])
            if scores is not None:
                task["table"] = measure_table(limit, n, events, states, scores, p06)
            rows[limit].append((case, task))
    return dict(series=series, channel=channel, costs=costs,
                budgets=[summarize(tasks, b) for b, tasks in rows.items()])


def run(folder):
    forge = study.load_forge(folder)
    import level_choice  # Проверенный P06 Кузницы.
    ws = lab.lab.workshop_set(forge)
    refs = lab.lab.references(ws)
    control = tuple(holdout())
    samples, price = {}, Counter()
    series = [benchmark(ws, refs, level_choice, "fresh", lab.cases("fresh", False), "paired",
                        training=(samples, price))]
    for mode in ("paired", "result"):
        series.append(benchmark(ws, refs, level_choice, "holdout", control, mode))
    # Отдельная серия для гипотезы, предложенной после первого контроля.
    scores = {key: pack(">8I", *(row[m] for m in scale.FIXED)) for key, row in samples.items()}
    price.update(rows=len(scores), table_bytes=sum(len(k)+len(v) for k, v in scores.items()))
    final = tuple(holdout(SEED+1, 8, control))
    for mode in ("paired", "result"):
        series.append(benchmark(ws, refs, level_choice, "final", final, mode, scores=scores))
    return dict(seed=SEED, final_seed=SEED+1, zlib=zlib.ZLIB_RUNTIME_VERSION,
                calibration=price, series=series)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(run(args.forge), ensure_ascii=False))
