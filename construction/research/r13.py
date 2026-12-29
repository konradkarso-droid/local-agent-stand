"""R13. Причины воздержания и перенос к уже заполненным функциям."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import sysconfig

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from construction.research import donor_guard, next_evidence as evidence, r06, r07, r08, r10, r11, r12


MODULES = ("bisect", "colorsys", "datetime", "graphlib", "heapq", "numbers", "queue", "sched",
           "string", "wave")
DIGEST = "abef3754b49d89992e2af3950c0738e86e9c9c84d8978310b9bc5292edc63b67"


def read_sources(folder):
    digest = sha256()
    sources = []
    for name in MODULES:
        path = folder / (name + ".py")
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Нет обычного файла {path.name}")
        raw = path.read_bytes()
        digest.update(path.name.encode() + b"\0" + sha256(raw).digest())
        sources.append(raw)
    if digest.hexdigest() != DIGEST:
        raise ValueError("Нужен снимок десяти модулей CPython 3.12.16")
    return sources


def controls(root, forge, sandbox, external, stdlib, lib):
    previous = r08.controls(root, forge, sandbox, lib)
    external_units, _ = r10.holdout(external, lib, previous)
    for novel in (False, True):
        previous.append(("external", novel, r08.freeze(lib, external_units, novel=novel)))
    old, _ = r12.holdout(stdlib, previous, lib.shapes)
    for novel in (False, True):
        previous.append(("stdlib", novel, r08.freeze(lib, old, novel=novel)))
    # Исключаем и формы, убранные из прежних серий как внутренние повторы.
    seen = {u.shape for _, novel, plan in previous if not novel for u, _ in plan[0]}
    paths = sorted([*external.glob("construction/research/*.py"), *external.glob("tests/test_research_*.py")])
    seen.update(u.shape for u in r06.corpus(paths))
    seen.update(u.shape for raw in r12.read_sources(stdlib) for u in r06.units(raw))
    raw = tuple(u for source in read_sources(stdlib) for u in r06.units(source))
    clean, audit = r10.fresh_units(raw, lib.shapes, seen)
    audit.update(files=len(MODULES), previous_shapes=len(seen), training_shapes=len(lib.shapes))
    for novel in (False, True):
        previous.append(("fresh", novel, r08.freeze(lib, clean, novel=novel)))
    return previous, audit


def schedule(prepared, boards, table):
    """Планировщик видит только оценки и длины. Все ответы открываются позднее."""
    _, _, forecasts, plans, _ = prepared
    profiles, price = r11.features(prepared, boards, table)
    decisions = {}
    for cap, schedules in plans.items():
        decisions[cap] = {}
        for queue in ("pooled", "protected"):
            jobs = []
            for n, f, (ordinary, fitted, _) in zip(schedules[queue][0], forecasts, profiles, strict=True):
                b = f.job.blanks
                floor = min(cap, f.job.size) if queue == "protected" and b <= cap else 0
                jobs.append(r11.ex.Job(b, n, floor, ordinary, fitted))
            trials = {"base": r11.ex.plan(jobs, "base"),
                      "r12": donor_guard.plan(jobs, profiles, donor_guard.RULES["cautious"])}
            for mode, rule in evidence.RULES.items():
                trials[mode] = evidence.plan(jobs, profiles, rule)
            if trials["r12"].added != trials["open_only"].added or (
                    trials["r12"].removed != trials["open_only"].removed):
                raise RuntimeError("Выбор получателей с пропусками не воспроизвёл R12")
            decisions[cap][queue] = jobs, trials
    return decisions, profiles, price


def example(i, prepared, profiles, jobs, change, truth):
    (unit, chosen), plan = prepared[0][i], prepared[2][i]
    b = plan.job.blanks
    tags = profiles[i][2]
    selected = change.added | change.removed
    places = []
    for _, j in sorted(pos for pos in selected if pos[0] == i):
        hint = None if j < b else plan.signs[j-b]
        if hint != truth[i][j]:
            places.append(dict(index=chosen[plan.positions[j]], guess=hint, answer=truth[i][j],
                               estimate=round(float(jobs[i].fitted[j]), 5),
                               tag=tags[j-b] if j >= b else None))
    return dict(ordinal=i+1, shape=unit.shape[:12], size=jobs[i].size,
                paid=jobs[i].start, blanks=b, changed=places)


def evaluate(prepared, scheduled):
    decisions, profiles, price = scheduled
    # Пока не собраны результаты всех независимых покупок, оценка не вызывается.
    outputs = {}
    for cap, queues in decisions.items():
        for queue, (jobs, trials) in queues.items():
            outputs[cap, queue] = {m: r11.apply(prepared, evidence.mask(jobs, change))
                                   for m, change in trials.items()}
    reference = r08.inspect(*prepared)
    truth = [tuple(u.answers[chosen[j]] for j in f.positions)
             for (u, chosen), f in zip(prepared[0], prepared[2], strict=True)]
    budgets = {}
    for cap, queues in decisions.items():
        baseline = reference["budgets"][cap]
        records = {}
        for queue, (jobs, trials) in queues.items():
            scores = {m: r11.score(out, truth) for m, out in outputs[cap, queue].items()}
            original, exact0, correct0, wrong0 = scores["base"]
            if any(original[k] != baseline[queue][k] for k in ("exact", "matched", "wrong", "open")):
                raise RuntimeError("Расхождение с R08")
            comparisons = {}
            for mode, change in trials.items():
                stats, exact, correct, wrong = scores[mode]
                gains, losses = exact - exact0, exact0 - exact
                repaired, failed = wrong0 - wrong, wrong - wrong0
                targets = {i for i, _ in change.added}
                filled = {i for i in targets if not jobs[i].unfinished}
                stats.update(gained=len(gains), lost=len(losses), plus=len(correct-correct0),
                             minus=len(correct0-correct), moved=len(change.added), new_false=len(failed),
                             fixed_false=len(repaired), from_open=len(gains-repaired),
                             no_change=len(filled-gains), targets=len(targets),
                             reason="base" if mode == "base" else evidence.blocked(change, jobs),
                             costs=change.costs)
                if (losses != failed or gains != repaired | (targets-filled)
                        or not repaired <= filled or not correct0-correct <= change.removed
                        or not correct-correct0 <= change.added):
                    raise RuntimeError("Нарушена оплата или защита получателя")
                _, prev_exact, _, prev_wrong = scores["r12"]
                stats["vs_r12"] = dict(gained=len(exact-prev_exact), lost=len(prev_exact-exact),
                                       new_false=len(wrong-prev_wrong), fixed_false=len(prev_wrong-wrong))
                for event, ids in (("loss", losses), ("gain", gains), ("unchanged", filled-gains)):
                    if ids:
                        stats[event] = example(min(ids), prepared, profiles, jobs, change, truth)
                comparisons[mode] = stats
            records[queue] = dict(modes=comparisons, transitions=baseline[queue]["transitions"],
                                  unverified=sum(j.start < j.size and not j.unfinished for j in jobs),
                                  open_functions=sum(j.unfinished for j in jobs))
        budgets[cap] = dict(reads=baseline["reads"], queues=records)
    return dict(functions=len(truth), sites=reference["sites"], costs=reference["costs"],
                extra_cost=price, budgets=budgets)


def verdict(rows):
    results = {}
    for name in ("forge", "fresh"):
        row = next(r for r in rows if r["control"] == name and not r["novel"])
        modes = row["budgets"][2]["queues"]["pooled"]["modes"]
        after = modes["audit"]
        if not after["moved"]:
            results[name] = "abstain"
        elif (after["gained"] and not after["lost"] and not after["new_false"]
              and after["matched"] >= modes["base"]["matched"]):
            results[name] = "passed"
        else:
            results[name] = "failed"
    return results


def run(root, forge, sandbox, external, stdlib):
    groups = r07.training(root)
    table, audit = r11.calibrate(groups)
    boards = r07.learn(groups)
    series, fresh = controls(root, forge, sandbox, external, stdlib, boards.positive)
    plans = [schedule(plan, boards, table) for _, _, plan in series]
    rows = [dict(control=name, novel=novel, **evaluate(prepared, plan))
            for (name, novel, prepared), plan in zip(series, plans, strict=True)]
    reasons = {m: Counter(b["queues"][q]["modes"][m]["reason"]
                          for r in rows for b in r["budgets"].values() for q in b["queues"])
               for m in ("r12", *evidence.RULES)}
    return dict(criteria=verdict(rows), calibration=audit, fresh=fresh, reasons=reasons, rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--sandbox", type=Path, required=True)
    parser.add_argument("--external", type=Path, required=True)
    parser.add_argument("--stdlib", type=Path, default=Path(sysconfig.get_path("stdlib")))
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.forge, args.sandbox, args.external, args.stdlib), sort_keys=True))
