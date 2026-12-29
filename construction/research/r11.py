"""R11. Оценка ошибок оставшихся подсказок и обмен оплаченными чтениями."""
import argparse
from collections import Counter, defaultdict
from fractions import Fraction
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from construction.research import error_exchange as ex, r07, r08, r10, shared_readings as pool


def feature(boards, site, sign, support, costs):
    keys = site.keys()
    costs.update(known_lookups=1, warning_lookups=len(keys))
    warned = any([sign in boards.warnings.get(key, ()) for key in keys])
    familiar = keys[0] in boards.positive.examples
    return pool.bucket(support), sign, warned, familiar


def calibrate(groups):
    counts = defaultdict(Counter)
    cost = Counter()
    seen = set()
    for held in range(r07.FOLDS):
        boards = r07.learn(groups, held)
        units = [u for stage in groups for fold, batch in stage if fold == held for u in batch]
        shapes = {u.shape for u in units}
        if shapes & (boards.positive.shapes | seen):
            raise ValueError("Повтор между частями обучения")
        seen.update(shapes)
        for u in units:
            f = r08.forecast(boards.positive, u.sites, cost)
            for pos, sign, support in zip(f.positions[f.job.blanks:], f.signs, f.job.support, strict=True):
                key = feature(boards, u.sites[pos], sign, support, cost)
                for n in range(1, len(key) + 1):
                    counts[key[:n]].update(total=1, hits=int(sign == u.answers[pos]))
                    cost["updates"] += 1
    buckets = tuple((counts[i,]["hits"], counts[i,]["total"]) for i in range(5))
    if buckets != r08.FROZEN:
        raise RuntimeError("Нарушена калибровка R08")
    return dict(counts), dict(buckets=buckets, cells=len(counts), costs=cost)


def reliability(key, table):
    """Восемь условных наблюдений от более общей группы на каждом шаге."""
    p = r08.rates(r08.FROZEN)[key[0]]
    for size in range(2, 5):
        row = table.get(key[:size])
        if row:
            p = (row["hits"] + 8 * p) / (row["total"] + 8)
    return p


def features(prepared, boards, table):
    batch, _, forecasts, _, _ = prepared
    result, costs = [], Counter()
    rates = r08.rates(r08.FROZEN)
    for (unit, chosen), f in zip(batch, forecasts, strict=True):
        empty = (Fraction(0),) * f.job.blanks
        ordinary = empty + tuple(rates[pool.bucket(v)] for v in f.job.support)
        tags = tuple(feature(boards, unit.sites[chosen[p]], sign, v, costs)
                     for p, sign, v in zip(f.positions[f.job.blanks:], f.signs,
                                           f.job.support, strict=True))
        fitted = empty + tuple(reliability(tag, table) for tag in tags)
        costs["table_lookups"] += 3 * len(tags)
        result.append((ordinary, fitted, tags))
    return result, costs


def schedule(prepared, boards, table):
    """Фиксируем все решения до чтений. Вход планировщика не содержит знаков ответа."""
    _, _, forecasts, plans, _ = prepared
    profiles, costs = features(prepared, boards, table)
    decisions = {}
    for cap, schedules in plans.items():
        decisions[cap] = {}
        for queue in ("pooled", "protected"):
            jobs = []
            for n, f, (ordinary, fitted, _) in zip(schedules[queue][0], forecasts, profiles, strict=True):
                b = f.job.blanks
                floor = min(cap, f.job.size) if queue == "protected" and b <= cap else 0
                jobs.append(ex.Job(b, n, floor, ordinary, fitted))
            trials = {mode: ex.plan(jobs, mode) for mode in ex.MODES}
            trials["old_order"] = ex.original_order(jobs, trials["exchange"])
            if trials["blind"].added or len(trials["probe"].added) != len(trials["force"].added):
                raise RuntimeError("Нарушена контрольная пара")
            decisions[cap][queue] = jobs, trials
    return decisions, profiles, costs


def mask(jobs, change):
    base = {(i, j) for i, job in enumerate(jobs) for j in range(job.start)}
    if len(change.added) != len(change.removed) or len(change.added) > len(base) // 10:
        raise ValueError("Нарушен бюджет")
    for take, positions in ((True, change.added), (False, change.removed)):
        for i, j in positions:
            if not 0 <= i < len(jobs):
                raise ValueError("Нет функции")
            job = jobs[i]
            if (not job.floor <= j < job.size or take != job.unfinished
                    or take != (j >= job.start)):
                raise ValueError("Неверное направление или повтор чтения")
    return (base - change.removed) | change.added


def apply(prepared, selected):
    batch, _, forecasts, _, _ = prepared
    output = []
    used = 0
    for i, ((unit, chosen), f) in enumerate(zip(batch, forecasts, strict=True)):
        signs = list((None,) * f.job.blanks + f.signs)
        for j, p in enumerate(f.positions):
            if (i, j) in selected:
                signs[j] = unit.answers[chosen[p]]
                used += 1
        output.append(tuple(signs))
    if used != len(selected):
        raise RuntimeError("Неполная оплата")
    return tuple(output)


def diagnostic(jobs, profiles, mistakes):
    """Ошибки прогнозов только в функциях с пропусками исходного распределения."""
    stats = Counter(open=0, faulty=0, no_hints=0, candidates=0, errors=0, first=0, warned=0,
                    fitted=0, tp=0, fp=0, fn=0, tn=0, flagged_functions=0, true_flags=0)
    repairs = []
    for i, (job, (_, _, tags)) in enumerate(zip(jobs, profiles, strict=True)):
        if not job.unfinished:
            continue
        indices = range(job.blanks, job.size)
        errors = {j for j in indices if (i, j) in mistakes}
        flags = {j for j in indices if job.fitted[j] < Fraction(1, 2)}
        repairs.append(job.blanks - job.start + len(errors))
        stats.update(open=1, faulty=bool(errors), no_hints=not indices, candidates=len(indices),
                     errors=len(errors), tp=len(flags & errors), fp=len(flags - errors),
                     fn=len(errors - flags), tn=len(indices)-len(errors | flags),
                     flagged_functions=bool(flags), true_flags=bool(flags and errors))
        if indices:
            danger = min(indices, key=lambda j: not tags[j-job.blanks][2])
            stats.update(first=job.blanks in errors, warned=danger in errors,
                         fitted=min(indices, key=job.fitted.__getitem__) in errors)
    return stats, repairs


def score(outputs, truth):
    exact, correct, mistaken = set(), set(), set()
    missing = 0
    for i, (row, labels) in enumerate(zip(outputs, truth, strict=True)):
        if row == labels:
            exact.add(i)
        elif None not in row:
            mistaken.add(i)
        for j, (sign, actual) in enumerate(zip(row, labels, strict=True)):
            if sign == actual:
                correct.add((i, j))
            missing += sign is None
    stats = dict(exact=len(exact), matched=len(correct), open=missing, filled_wrong=len(mistaken),
                 wrong=sum(map(len, truth))-len(correct)-missing)
    return stats, exact, correct, mistaken


def assess(prepared, scheduled):
    decisions, profiles, price = scheduled
    batch, _, forecasts, _, _ = prepared
    # В каждом опыте читаются только выбранные позиции. Исходная очередь не оплачивается дважды.
    reports = {}
    for cap, queues in decisions.items():
        for queue, (jobs, trials) in queues.items():
            reports[cap, queue] = {m: apply(prepared, mask(jobs, change))
                                   for m, change in trials.items()}

    reference = r08.inspect(*prepared)
    truth = [tuple(u.answers[chosen[j]] for j in f.positions)
             for (u, chosen), f in zip(batch, forecasts, strict=True)]
    mistakes = {(i, j) for i, (f, answers) in enumerate(zip(forecasts, truth, strict=True))
                for j, sign in enumerate(f.signs, f.job.blanks) if sign != answers[j]}
    results = {}
    for cap, queues in decisions.items():
        baseline = reference["budgets"][cap]
        data = {}
        for queue, (jobs, trials) in queues.items():
            detection, repairs = diagnostic(jobs, profiles, mistakes)
            metrics = {m: score(outputs, truth) for m, outputs in reports[cap, queue].items()}
            original, old_exact, old_correct, old_mistaken = metrics["base"]
            if any(original[k] != baseline[queue][k] for k in ("exact", "matched", "wrong", "open")):
                raise RuntimeError("Расхождение с R08")
            comparisons = {}
            for mode, change in trials.items():
                stats, exact, correct, mistaken = metrics[mode]
                gains, losses = exact - old_exact, old_exact - exact
                holes = sum(j < jobs[i].blanks for i, j in change.added)
                removed_holes = sum(j < jobs[i].blanks for i, j in change.removed)
                ceiling = r08.ceiling(repairs, len(change.added))
                stats.update(gained=len(gains), lost=len(losses), plus=len(correct-old_correct),
                             minus=len(old_correct-correct), moved=len(change.added),
                             blanks_read=holes, errors_found=len(change.added & mistakes),
                             blanks_returned=removed_holes, errors_returned=len(change.removed & mistakes),
                             new_false=len(mistaken-old_mistaken), gain_ceiling=ceiling, costs=change.costs)
                if (stats["plus"] != holes + stats["errors_found"]
                        or stats["minus"] != removed_holes + stats["errors_returned"]
                        or len(gains) > ceiling):
                    raise RuntimeError("Не сходятся парные результаты")
                for name, ids in (("loss", losses), ("gain", gains)):
                    if ids:
                        i = min(ids)
                        job = jobs[i]
                        stats[name] = dict(ordinal=i+1, shape=batch[i][0].shape[:12],
                                           size=job.size, blanks=job.blanks, paid=job.start,
                                           added=sum(k == i for k, _ in change.added),
                                           removed=sum(k == i for k, _ in change.removed))
                comparisons[mode] = stats
            data[queue] = dict(detector=detection, modes=comparisons,
                               base_transitions=baseline[queue]["transitions"])
        results[cap] = dict(reads=baseline["reads"], queues=data)
    return dict(functions=len(batch), sites=reference["sites"], costs=reference["costs"],
                extra_cost=price, budgets=results)


def success(rows):
    checks = {}
    for name in ("forge", "external"):
        row = next(r for r in rows if r["control"] == name and not r["novel"])
        modes = row["budgets"][2]["queues"]["pooled"]["modes"]
        after, before = modes["exchange"], modes["base"]
        checks[name] = (after["exact"] > before["exact"] and not after["lost"]
                        and after["matched"] >= before["matched"]
                        and after["filled_wrong"] <= before["filled_wrong"])
    return checks


def run(groups, root, forge, sandbox, external):
    table, audit = calibrate(groups)
    boards = r07.learn(groups)
    controls = r08.controls(root, forge, sandbox, boards.positive)
    fresh, metadata = r10.holdout(external, boards.positive, controls)
    for novel in (False, True):
        controls.append(("external", novel, r08.freeze(boards.positive, fresh, novel=novel)))
    plans = [schedule(plan, boards, table) for _, _, plan in controls]
    rows = [dict(control=name, novel=novel, **assess(prepared, frozen))
            for (name, novel, prepared), frozen in zip(controls, plans, strict=True)]
    return dict(criteria=success(rows), calibration=audit, external=metadata, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--forge", type=Path)
    parser.add_argument("--sandbox", type=Path)
    parser.add_argument("--external", type=Path)
    args = parser.parse_args()
    groups = r07.training(args.source)
    if args.calibrate:
        _, report = calibrate(groups)
    else:
        if not (args.forge and args.sandbox and args.external):
            parser.error("Нужны --forge, --sandbox и --external")
        report = run(groups, args.source, args.forge, args.sandbox, args.external)
    print(json.dumps(report, sort_keys=True))
