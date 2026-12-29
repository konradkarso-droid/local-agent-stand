"""R30. Отложенные числовые заказы и проверка только согласующихся соперников."""
from collections import Counter
from dataclasses import replace
from itertools import permutations, product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import acceptance_probes as ap, catalogue_dialogue as cd
from construction.research import r21, r26, r28, r29


def competing(case, goal):
    chosen = r28.candidate(case, goal)
    # Выбор вопросов полностью заканчивается до получения новой строки.
    old, plan = ap.propose(chosen, window=True), ap.propose(chosen)
    live = cd.possible(case)
    r21.check(goal[0] in live and goal[1] in live[goal[0]], "Потерян кандидат")
    totals = Counter(tasks=1, pairs=len(live), programmes=sum(map(len, live.values())))
    for rival in r28.alternatives(chosen):
        miss = old.probes == r28.evidence(old, rival)
        totals["mutations"] += 1
        totals["window_raw_miss"] += miss
        if rival.code in live.get(rival.pair, ()):
            totals["mutations_fit"] += 1
            totals["window_fit_miss"] += miss
    for pair, codes in live.items():
        for code in codes:
            if (pair, code) == goal:
                continue
            other = replace(chosen, code=code, pair=pair)
            for x, y in case.rows:
                r21.check(cd.control(code, pair, case.axes, case.amount, x) == y,
                          "Соперник противоречит открытому примеру")
            totals["all_fit"] += 1
            totals["both_changed"] += (pair != chosen.pair and code != chosen.code)
            totals["window_live_miss"] += int(old.probes == r28.evidence(old, other))
            totals["new_live_miss"] += int(plan.probes == r28.evidence(plan, other))
    return totals


def failures(chosen):
    plan = ap.propose(chosen)
    rows = r28.evidence(plan, chosen)
    outcomes = Counter()
    for evidence, revision in ((None, 1), ((), 1), (42, 1), (((), *rows[1:]), 1),
                               ((True, *rows[1:]), 1), (rows, 0), (rows, True),
                               (rows, "1"), (rows, 2)):
        result = ap.verdict(plan, chosen, evidence, independent=True, answer_revision=revision)
        r21.check(result in {"missing", "invalid", "stale"}, "Принят неподходящий контроль")
        outcomes[result] += 1
    return outcomes


def hard_cases():
    corners = ((-99, -99), (100, 100), (-99, 100), (100, -99), (0, 0))
    for code, axes, pair, amount in product(cd.BASE, permutations(range(3), 2), corners, (1, 100)):
        yield ap.Candidate(1, code, pair, axes, amount, ((7, 8, 9),))


def boundary(chosen):
    plan = ap.propose(chosen)
    limited = r29.attempt(chosen, 30)
    larger = r29.attempt(chosen, 64)
    totals = Counter(tasks=1, ready30=int(limited.plan is not None),
                     ready64=int(larger.plan is not None), max_cost=plan.predictions)
    if plan.unresolved:
        totals["unresolved"] = 1
        return totals
    totals["four" if len(plan.probes) == 4 else "three"] += 1
    evidence = r28.evidence(plan, chosen)
    result = ap.verdict(plan, chosen, evidence, answer_revision=1, independent=True)
    r21.check(result == "confirmed", "Верный граничный случай не подтверждён")
    for rival in r28.alternatives(chosen):
        totals["rivals"] += 1
        r21.check(plan.probes != r28.evidence(plan, rival), "Пропущен граничный соперник")
    return totals


def no_witness():
    # c+ab и c−ab совпадают на каждом доступном входе с нулевым произведением.
    points = ((37, -67, 83), (-59, 71, 23), (79, 2, -11), *cd.QUESTIONS)
    used = tuple(x for x in points if x[0]*x[1] != 0)
    chosen = ap.Candidate(1, "ab*c+", (0, 0), (0, 1), 17, used)
    stopped = r29.attempt(chosen, 256)
    r21.check(stopped.status == "unresolved" and stopped.plan is None, "Ложная уверенность")
    return dict(occupied=len(used), forecasts=stopped.used, status=stopped.status)


def run():
    primary, controls, errors = Counter(), Counter(), Counter()
    delays = {k: Counter() for k in ("locked", "one", "free")}
    seen = set()
    for index, (case, goal) in enumerate(cd.corpus(holdout=True)):
        chosen = r28.candidate(case, goal)
        live = cd.possible(case)
        r21.check(tuple(live) not in seen and all(min(p) > 0 for p in live), "Повтор области")
        seen.add(tuple(live))
        if index < len(cd.BASE):
            r21.check(live == cd.brute(case), "Неверная область отложенной задачи")
        primary.update(competing(case, goal))
        controls.update(r28.trial(chosen))
        errors.update(failures(chosen))
        primary["ready30"] += int(r29.attempt(chosen, 30).plan is not None)
        primary["ready64"] += int(r29.attempt(chosen, 64).plan is not None)
        if max(len({p[j] for p in live}) for j in (0, 1)) > len(cd.df.AXIS):
            primary["unsupported"] += 1
            continue
        row = r26.compare(case)
        for key in delays:
            delays[key].update(row[key])
    hard = Counter()
    for chosen in hard_cases():
        row = boundary(chosen)
        hard["max_cost"] = max(hard["max_cost"], row.pop("max_cost"))
        hard.update(row)
    calibration = sum((competing(case, goal) for case, goal in cd.corpus()), Counter())
    return dict(primary=primary, control=controls, bad_answers=errors, delays=delays,
                hard=hard, calibration=calibration, blocked=no_witness())


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
