
"""Отдельный прогон по задачам #42. Скрытый контроль только после остановки."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedback_examples as examples
from construction import cycle_repair as repair
from construction.feedback_runtime import run, retry


def trials():
    for label, seed in (("range", 581), ("close", 873)):
        for n in (4, 8, 16):
            for index, spec in enumerate(examples.cases(n, seed+n, 16, close=label == "close")):
                jobs, groups, rules = spec
                ports, _ = examples.model(spec)
                order = list(dict.fromkeys(ports[i] for i in range(len(ports))))
                rng = Random(4839+100*n+index)
                for _ in range(32*len(ports)):
                    rng.randint(-100, 100)
                boards = []
                for _ in range(128):
                    values = {i: rng.randint(48, 52) for i in order}
                    boards.append(tuple(values[i] for i in range(len(groups))))
                arcs = tuple((i, j, *rule, t) for i, j, rule, t in rules)
                yield f"{label}-{n}-{index}", arcs, boards


def control(boards, seed, count=256, radius=4):
    if not boards or count+len(set(boards)) > (2*radius+1)**len(boards[0]):
        raise ValueError("Недостаточно разных контрольных досок")
    rng = Random(seed)
    used = set(boards)
    fresh = []
    while len(fresh) < count:
        row = tuple(rng.randint(50-radius, 50+radius) for _ in boards[0])
        if row not in used:
            used.add(row)
            fresh.append(row)
    return fresh


def replay(base, arcs, snapshot):
    """Проверяющий каждый раз заново складывает вклады в модуль."""
    states = [base]
    for _ in range(32):
        row = list(base)
        for e, (i, j, k, m, d, t) in enumerate(arcs):
            values = base if e in snapshot else states[-1]
            if values[i] >= k and values[j] >= m:
                row[t] += d
        states.append(tuple(row))
        if states[-1] in states[:-1]:
            break
    return tuple(states)


def audit(arcs, patch, boards):
    counts = Counter()
    for base in boards:
        old = replay(base, arcs, ())
        new = replay(base, arcs, patch)
        if old[1] != new[1] or run(base, arcs, snapshot=patch).states != new:
            raise ValueError("Разошлись первый шаг или траектории")
        if new[-1] != new[-2]:
            counts["unstable"] += 1
        elif old[-1] == old[-2]:
            counts["kept" if new[-1] == old[-1] else "changed"] += 1
        elif old[-1] in old[:-1]:
            counts["settled"] += 1
        else:
            counts["was_limit"] += 1
    return counts


def audit_retry(arcs, patch, boards):
    counts = Counter()
    bound = repair.convergence_bound(len(boards[0]), arcs, patch)
    for base in boards:
        first, second = retry(base, arcs, patch)
        if first.states != replay(base, arcs, ()):
            raise AssertionError("Расхождение на исходной доске")
        counts["initial_rules"] += first.evaluations
        if second is None:
            counts[first.status] += 1
            continue
        if (first.status != "cycle" or first.states[1] != second.states[1]
                or second.states != replay(base, arcs, patch)):
            raise AssertionError("Ошибка повторного расчёта")
        if bound is not None and bound <= 32 and (second.steps > bound or second.status != "stable"):
            raise AssertionError("Нарушена оценка сходимости")
        counts["retry_rules"] += second.evaluations
        counts["retry_steps"] += second.steps
        counts["proposal" if second.status == "stable" else "failed"] += 1
    return counts


def guarded(stream):
    totals = Counter()
    for serial, (name, arcs, boards) in enumerate(trials()):
        size = len(boards[0])
        original = repair.requirements(arcs, boards)
        probes = list(repair.isolate(size, arcs))
        combined = repair.requirements(arcs, boards+probes)
        first = original["cycle"]
        details = dict(name=name, probes=len(probes))
        totals["probes"] += len(probes)
        totals["probe_cycles"] += len(repair.requirements(arcs, probes)["cycle"])
        plans = {}
        if first:
            for label, depth in (("guided4", 4), ("guided8", 8)):
                plans[label] = repair.search(arcs, first, depth=depth, mode="guided")
        if combined["cycle"]:
            plans["isolated"] = repair.search(arcs, combined["cycle"], depth=len(arcs), mode="guided")
            totals["previously_quiet"] += int(not first)
        else:
            totals["no_cycle"] += 1
        # Отдельная серия исключает и входы разведочного сравнения.
        used = boards + probes + control(boards, 90000+serial)
        fresh = control(used, 20261228+serial, count=512, radius=6)
        if not plans:
            for split, rows in (("known", boards), ("fresh", fresh)):
                untouched = audit_retry(arcs, (), rows)
                details[split] = untouched
                totals.update({"untouched_"+split+"_"+k: v for k, v in untouched.items()})
        for label, plan in plans.items():
            totals[label+"_"+plan.status] += 1
            totals.update({label+"_"+k: v for k, v in plan.costs.items()})
            details[label] = vars(plan).copy()
            if plan.status != "candidate":
                continue
            bound = repair.convergence_bound(size, arcs, plan.patch)
            known = audit_retry(arcs, plan.patch, boards)
            new = audit_retry(arcs, plan.patch, fresh)
            details[label].update(bound=bound, known=known, fresh=new)
            totals[label+"_bounded"] += int(bound is not None and bound <= 32)
            totals[label+"_pass"] += int(not (known["failed"] or new["failed"] or new["cycle"]))
            for split, result in (("known", known), ("fresh", new)):
                totals.update({label+"_"+split+"_"+k: v for k, v in result.items()})
        if stream is not None:
            print(json.dumps(details), file=stream)
    print(json.dumps(totals, sort_keys=True))


def experiment(stream):
    totals = Counter()
    for serial, (name, arcs, boards) in enumerate(trials()):
        totals["graphs"] += 1
        counts = Counter(run(b, arcs).status for b in boards)
        totals.update(counts)
        if not counts["cycle"]:
            continue
        groups = repair.requirements(arcs, boards)
        cycles = groups["cycle"]
        tasks = cycles + groups["stable"]
        attempts = {}
        for mode, cases, method in (("cycles", cycles, "memory"), ("all", tasks, "all"),
                                    ("trace", tasks, "trace"), ("memory", tasks, "memory")):
            plan = repair.search(arcs, cases, mode=method)
            if mode == "trace":
                reference = plan
            if mode == "memory":
                if (reference.alternatives != plan.alternatives or reference.status != plan.status):
                    raise AssertionError("Память изменила решение")
                exhaustive = attempts["all"]
                if exhaustive["status"] != "budget" and exhaustive["alternatives"] != plan.alternatives:
                    raise AssertionError("Потеряны минимальные варианты")
            attempts[mode] = vars(plan)
            totals[mode+"_"+plan.status] += 1
            totals.update({mode+"_"+k: v for k, v in plan.costs.items()})
        # Фиксируем план до чтения отложенных входов. Вето окончательное.
        info = dict(name=name, original=counts, unique=len(tasks), attempts=attempts)
        if attempts["cycles"]["status"] == "candidate":
            regression = audit(arcs, attempts["cycles"]["alternatives"][0], boards)
            info["unguarded"] = regression
            totals["lost_graphs"] += bool(regression["changed"])
            totals["lost_answers"] += regression["changed"]
        if plan.status == "candidate":
            known = audit(arcs, plan.patch, boards)
            fresh = audit(arcs, plan.patch, control(boards, 90000+serial))
            info.update(known=known, fresh=fresh)
            if known["changed"] or known["settled"] != counts["cycle"]:
                raise AssertionError("Нарушены требования")
            totals["found_cycles"] += known["settled"]
            totals["edits_"+str(len(plan.patch))] += 1
            if counts["limit"] or fresh["was_limit"] or fresh["changed"] or fresh["unstable"]:
                totals["veto"] += 1
            else:
                totals["passed"] += 1
                totals["passed_cycles"] += known["settled"]
        if stream is not None:
            print(json.dumps(info), file=stream, flush=True)
    print(json.dumps(totals, sort_keys=True))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path)
    parser.add_argument("--guarded", action="store_true", help="Повтор только при доказанном цикле")
    args = parser.parse_args()
    study = guarded if args.guarded else experiment
    if args.log:
        with args.log.open("x", encoding="utf-8") as output:
            study(output)
    else:
        study(None)
