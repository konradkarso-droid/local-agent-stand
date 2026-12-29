"""R29. Ограничение работы до запроса к контролю и раздельный замер затрат."""
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r21, r24, r28


class Interrupted(Exception):
    pass


@dataclass(frozen=True)
class Attempt:
    status: str
    used: int
    plan: ap.Proposal | None = None


def attempt(candidate, budget, cancel=None):
    if type(budget) is not int or budget < 0:
        raise ValueError("Неверный бюджет")
    used = 0

    def tick():
        nonlocal used
        if cancel is not None and cancel(used):
            raise Interrupted("cancelled")
        if used == budget:
            raise Interrupted("limit")
        used += 1

    try:
        plan = ap.propose(candidate, tick=tick)
    except Interrupted as error:
        return Attempt(str(error), used)
    if cancel is not None and cancel(used):
        return Attempt("cancelled", used)
    if plan.unresolved:
        return Attempt("unresolved", used)
    return Attempt("ready", used, plan)


def sweep(candidates):
    results = Counter()
    table = Counter()
    for chosen in candidates:
        plan = ap.propose(chosen)
        total = plan.predictions
        for n in range(total):
            stopped = attempt(chosen, n)
            r21.check(stopped == Attempt("limit", n), "Неполный план вышел за предел")
            results["limited"] += 1
        for n in range(total+1):
            stopped = attempt(chosen, total, lambda k: k == n)
            r21.check(stopped == Attempt("cancelled", n), "Продолжение после отмены")
            results["cancelled"] += 1
        for n in (total, total+1):
            r21.check(attempt(chosen, n) == Attempt("ready", total, plan), "Неверная граница")
            results["ready"] += 1
        for budget in (16, 24, 27, 28, 29, 30, 32, 40, 64):
            table[budget] += int(attempt(chosen, budget).status == "ready")
        results["four" if len(plan.probes) == 4 else "three"] += 1
        results["predictions"] += total
        results["questions"] += len(plan.probes)
    return dict(sweep=results, ready_by_budget=table)


def window(candidate):
    return tuple((x, cd.bill(candidate.code, candidate.pair, candidate.axes,
                             candidate.amount, x)) for x in ap.window_points(candidate))


def strict(case, optimize):
    _, _, data, _ = cd.prepare(case)
    rules, old, mark, _ = data
    if optimize:
        args = cd.limits((rules, old, mark, max(old.values())+2), 0)
        plans, _ = r24.complete(*args)
        return next(iter(plans.values()))[0][0]
    return sum(old.values())


def clocks(cases, candidates, repeats):
    proposals = tuple(ap.propose(c) for c in candidates)
    rows = tuple(r28.evidence(p, c) for p, c in zip(proposals, candidates, strict=True))
    methods = {
        "window": lambda: tuple(map(window, candidates)),
        "new": lambda: tuple(map(ap.propose, candidates)),
        "metered": lambda: tuple(attempt(c, 64).plan for c in candidates),
        "check": lambda: tuple(ap.verdict(p, c, data, independent=True, answer_revision=c.revision)
                               for p, c, data in zip(proposals, candidates, rows, strict=True)),
        "baseline": lambda: tuple(strict(case, False) for case in cases),
        "replan": lambda: tuple(strict(case, True) for case in cases),
    }
    reference = {}

    def checked(key, value):
        r21.check(reference.setdefault(key, value) == value, "Плавающий результат замера")
        if key == "check":
            r21.check(set(value) == {"confirmed"}, "Неполная проверка")
        if key in ("new", "metered"):
            r21.check(value == proposals, "Счётчик изменил план")

    times = r21.measure(methods, repeats, checked)
    r21.check(reference["baseline"] == reference["replan"], "Нарушена защита")
    return r21.summarize([times])


def run(repeats):
    cases = tuple(cd.corpus())
    candidates = tuple(r28.candidate(case, goal) for case, goal in cases)
    extra = ap.Candidate(1, "ab*c+", (0, 0), (0, 1), 17, ((7, 8, 9),))
    return dict(primary=sweep(candidates), boundary=sweep((extra,)),
                timing=clocks([case for case, _ in cases], candidates, repeats))


if __name__ == "__main__":
    r21.cli(run)
