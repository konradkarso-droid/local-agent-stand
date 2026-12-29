"""R16. Одни и те же доски R14 с перестановками функций до оплаты чтений."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys
import sysconfig

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import module_confidence as mc, next_evidence as e, r07, r08, r11, r13, r14
from construction.research import rollback_exchange as board


MODES = ("base", "audit", "stable", *board.MODES)


def orders(n):
    ids = list(range(n))
    yield ids
    yield ids[::-1]
    for seed in range(13, 17):
        yield Random(seed).sample(ids, n)


def simulate(jobs, profiles, visible, weights, order):
    """Переставляем уже рассчитанную доску R08, сохраняя исходные места покупок."""
    batch = [jobs[i] for i in order]
    details = [profiles[i] for i in order]
    front = [visible[i] for i in order]
    changes = {"base": e.Change(frozenset(), frozenset(), Counter())}
    for mode in ("audit", "stable"):
        changes[mode] = mc.plan(batch, details, [weights[mode][i] for i in order])
    for mode in board.MODES:
        changes[mode] = board.plan(batch, front, mode)

    def back(slots):
        return frozenset((order[i], j) for i, j in slots)

    return {m: e.Change(back(c.removed), back(c.added), c.costs) for m, c in changes.items()}


def schedule(prepared, boards, table, cells, negatives, sources, *, stress=False):
    profiles, price = r11.features(prepared, boards, table)
    weights, extra = mc.weights(prepared, profiles, cells, negatives)
    visible, work = board.visible(prepared, weights, sources, negatives)
    experiments, probes = {}, []
    for cap, schedules in prepared[3].items():
        for queue in ("pooled", "protected"):
            jobs = []
            for n, f, (ordinary, fitted, _) in zip(schedules[queue][0], prepared[2], profiles, strict=True):
                b = f.job.blanks
                floor = min(cap, f.job.size) if queue == "protected" and b <= cap else 0
                jobs.append(r11.ex.Job(b, n, floor, ordinary, fitted))
            experiments[cap, queue] = jobs, [
                simulate(jobs, profiles, visible, weights, order) for order in orders(len(jobs))]
            if stress and (cap, queue) == (2, "pooled"):
                # После первого опыта отдельно переставляем каждого доступного донора.
                ids = list(range(len(jobs)))
                for _, i in board.donors(jobs, visible, "guard", Counter()):
                    order = [i] + ids[:i] + ids[i+1:]
                    probes.append((i, simulate(jobs, profiles, visible, weights, order)))
    return profiles, experiments, dict(r11=price, r14=extra, extra=work), probes


def compare(prepared, jobs, change, truth, scores, baseline, profiles):
    stats, exact, correct, wrong = scores
    _, previous, matched, false = baseline
    stats.update(gained=len(exact-previous), lost=len(previous-exact), new_false=len(wrong-false),
                 moved=len(change.added), plus=len(correct-matched), minus=len(matched-correct))
    if (previous-exact != wrong-false or not correct-matched <= change.added
            or not matched-correct <= change.removed):
        raise RuntimeError("Нарушена защита или оплата")
    for event, ids in (("loss", previous-exact), ("gain", exact-previous)):
        if ids:
            stats[event] = r13.example(min(ids), prepared, profiles, jobs, change, truth)
    return stats


def evaluate(prepared, frozen):
    profiles, experiments, costs, probes = frozen
    # В каждом прогоне оплачиваем весь окончательный план до сверки с истиной.
    outputs = {}
    for key, (jobs, runs) in experiments.items():
        budget = sum(j.start for j in jobs)
        extras = [r for _, r in probes] if key == (2, "pooled") else []
        for order, run in enumerate(runs + extras):
            for mode, change in run.items():
                paid = e.mask(jobs, change)
                if len(paid) != budget:
                    raise RuntimeError("Расхождение бюджета")
                outputs[key, order, mode] = r11.apply(prepared, paid)
    reference = r08.inspect(*prepared)
    truth = [tuple(u.answers[chosen[j]] for j in f.positions)
             for (u, chosen), f in zip(prepared[0], prepared[2], strict=True)]
    results = []
    for (cap, queue), (jobs, runs) in experiments.items():
        ref = reference["budgets"][cap]
        modes = {}
        key = cap, queue
        if sum(j.start for j in jobs) != ref["reads"]:
            raise RuntimeError("Не воспроизведён бюджет R08")
        baseline = r11.score(outputs[key, 0, "base"], truth)
        if any(baseline[0][k] != ref[queue][k] for k in ("exact", "matched", "wrong", "open")):
            raise RuntimeError("Исходная очередь не воспроизведена")
        for mode in MODES:
            rows, choices = [], set()
            for order, run in enumerate(runs):
                change = run[mode]
                scores = r11.score(outputs[key, order, mode], truth)
                rows.append(compare(prepared, jobs, change, truth, scores, baseline, profiles))
                choices.add((change.removed, change.added))
            if mode in board.MODES and len(choices) > 1:
                raise RuntimeError("Зависимость обмена от порядка")
            modes[mode] = dict(rows[0], cost=runs[0][mode].costs, allocations=len(choices),
                               exact_range=[min(r["exact"] for r in rows), max(r["exact"] for r in rows)],
                               losing_orders=sum(r["lost"] > 0 for r in rows),
                               losses=[r.get("loss") for r in rows if r["lost"]])
        actual = runs[0]["robust"]
        delta = {}
        for mode in ("guard", "direct", "stable"):
            old = runs[0][mode]
            delta[mode] = len(e.mask(jobs, actual) - e.mask(jobs, old))
        results.append(dict(cap=cap, queue=queue, reads=ref["reads"], modes=modes,
                            robust_replaced=delta))
    stress = []
    for index, (first, run) in enumerate(probes):
        key = 2, "pooled"
        jobs, runs = experiments[key]
        order = len(runs) + index
        baseline = r11.score(outputs[key, order, "base"], truth)
        records = {}
        for mode, change in run.items():
            scores = r11.score(outputs[key, order, mode], truth)
            record = compare(prepared, jobs, change, truth, scores, baseline, profiles)
            original = runs[0][mode]
            record["same"] = (change.removed, change.added) == (original.removed, original.added)
            records[mode] = record
        stress.append(dict(first=first+1, modes=records))
    return dict(functions=len(truth), sites=reference["sites"], costs=costs, results=results,
                stress=stress)


def summary(rows):
    counts = {mode: Counter() for mode in MODES}
    verdict = {}
    for row in rows:
        for record in row["results"]:
            for mode, item in record["modes"].items():
                counts[mode].update(moving=int(item["moved"] > 0), gained=item["gained"],
                                    lost=item["lost"], new_false=item["new_false"],
                                    clean=int(item["gained"] > 0 and not item["lost"]),
                                    losses=int(item["lost"] > 0),
                                    unstable=int(item["allocations"] > 1),
                                    unsafe=int(item["losing_orders"] > 0))
            if (row["control"] in ("forge", "fresh", "formats", "tools") and not row["novel"]
                    and record["cap"] == 2 and record["queue"] == "pooled"):
                candidate, base = (record["modes"][m] for m in ("robust", "base"))
                ok = (candidate["gained"] and not candidate["lost"] and not candidate["new_false"]
                      and candidate["matched"] >= base["matched"])
                verdict[row["control"]] = ("passed" if ok else "failed" if candidate["moved"]
                                            else "abstain")
    return dict(counts=counts, verdict=verdict)


def run(root, forge, sandbox, external, stdlib):
    groups = r07.training(root)
    table, cells, negatives, audit = r14.calibration(root, groups)
    sources, price = board.witnesses(groups)
    boards = r07.learn(groups)
    controls, _ = r13.controls(root, forge, sandbox, external, stdlib, boards.positive)
    _, selection = r14.holdout(controls, boards.positive, external, stdlib)
    frozen = [schedule(p, boards, table, cells, negatives, sources,
                       stress=name == "forge" and not novel) for name, novel, p in controls]
    # Первое раскрытие контрольных ответов только после выбора во всех перестановках.
    rows = [dict(control=name, novel=novel, **evaluate(prepared, plans))
            for (name, novel, prepared), plans in zip(controls, frozen, strict=True)]
    return dict(summary=summary(rows), calibration=audit, witnesses=price, inputs=selection, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--sandbox", type=Path, required=True)
    parser.add_argument("--external", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, default=Path(sysconfig.get_path("stdlib")))
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.forge, args.sandbox, args.external, args.stdlib), sort_keys=True))
