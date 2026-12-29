"""R13. Можно проверить до конца и функцию, у которой все места заполнены."""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
from math import prod

from construction.research import donor_guard as guard
from construction.research.error_exchange import Change, SCALE


@dataclass(frozen=True)
class Rule:
    kind: str = "all"
    known: bool = False
    threshold: Fraction = guard.RELIABLE
    cap: Fraction | None = guard.LIMIT


RULES = {
    "open_only": Rule(kind="open"),
    "last": Rule(kind="last"),
    "audit": Rule(),
    "known": Rule(known=True),
    "cap_only": Rule(threshold=Fraction(0)),
    "threshold_only": Rule(cap=None),
}


def pool(jobs, profiles, rule, costs):
    """Как в R12. Дополнительный вариант отводит незнакомые контексты до отбора."""
    candidates = []
    limit = sum(j.start for j in jobs) // 10
    for i, (job, (_, _, tags)) in enumerate(zip(jobs, profiles, strict=True)):
        if job.unfinished:
            continue
        choices = []
        for j in range(max(job.floor, job.blanks), job.start):
            costs["considered"] += 1
            if job.fitted[j] < rule.threshold:
                continue
            if rule.known and not tags[j - job.blanks][-1]:
                continue
            choices.append((1 - job.fitted[j], i, j))
        if choices:
            candidates.append(min(choices))
    costs.update(eligible=len(candidates), sort_items=len(candidates), limit=limit)
    charges = [Fraction(0)]
    accepted = []
    for risk, i, j in sorted(candidates):
        if len(accepted) >= limit or rule.cap is not None and charges[-1] + risk > rule.cap:
            break
        accepted.append((i, j))
        charges.append(charges[-1] + risk)
    costs["allowed"] = len(accepted)
    return accepted, charges


def options(jobs, reserved, kind, budget, costs):
    """При полном чтении получателя выигрыш возможен только при прежней ошибке."""
    for i, job in enumerate(jobs):
        n = job.size - job.start
        if not n or i in reserved:
            continue
        if kind == "open" and not job.unfinished:
            continue
        if kind == "last" and (job.unfinished or n != 1):
            continue
        costs["targets"] += 1
        if not costs["smallest"] or n < costs["smallest"]:
            costs["smallest"] = n
        if n > budget:
            continue
        if job.unfinished:
            value = Fraction(1)
        else:
            value = 1 - prod(job.fitted[job.start:], start=Fraction(1))
            costs["factors"] += n
        costs["affordable"] += 1
        yield i, n, round(value * SCALE)


def optimize(items, charges, costs):
    """Точное решение задачи о рюкзаке для округлённых оценок. При равенстве меньше снятий."""
    best = {0: (0, ())}
    for i, n, value in items:
        for used, (score, selected) in tuple(best.items()):
            costs["transitions"] += 1
            total = used + n
            if total < len(charges) and (total not in best or best[total][0] < score + value):
                best[total] = score + value, selected + (i,)
    costs["states"] = len(best)
    size = max(best, key=lambda n: (best[n][0] - round(charges[n] * SCALE), -n))
    return size, best[size][1]


def plan(jobs, profiles, rule):
    costs = Counter(considered=0, transitions=0, factors=0, targets=0, smallest=0, affordable=0)
    donors, charges = pool(jobs, profiles, rule, costs)
    # Даже неиспользованные кандидаты из резерва не соревнуются с получателями.
    items = options(jobs, {i for i, _ in donors}, rule.kind, len(donors), costs)
    n, chosen = optimize(items, charges, costs)
    costs["risk_millionths"] = round(charges[n] * 10**6)
    costs["filled_targets"] = sum(not jobs[i].unfinished for i in chosen)
    costs["open_targets"] = len(chosen) - costs["filled_targets"]
    added = frozenset((i, j) for i in chosen for j in range(jobs[i].start, jobs[i].size))
    return Change(frozenset(donors[:n]), added, costs)


def mask(jobs, change):
    """В R11 перенос в уже заполненную функцию запрещался. Здесь проверяем новый инвариант."""
    base = {(i, j) for i, job in enumerate(jobs) for j in range(job.start)}
    if len(change.added) != len(change.removed) or len(change.added) > len(base) // 10:
        raise ValueError("Нарушен бюджет")
    donors = set()
    for i, j in change.removed:
        if ((i, j) not in base or jobs[i].unfinished or j < max(jobs[i].blanks, jobs[i].floor)
                or i in donors):
            raise ValueError("Недопустимый донор")
        donors.add(i)
    targets = {i for i, _ in change.added}
    if donors & targets or any(not 0 <= i < len(jobs) for i in targets):
        raise ValueError("Недопустимый получатель")
    entire = {(i, j) for i in targets for j in range(jobs[i].start, jobs[i].size)}
    if entire != change.added:
        raise ValueError("Неполная проверка или повтор")
    return (base - change.removed) | change.added


def blocked(change, jobs):
    """Первая достаточная причина остановки. Отдельные счётчики доступны в costs."""
    if change.added:
        return "moved"
    cost = change.costs
    if not any(j.unfinished for j in jobs) and "targets" not in cost:
        return "no_gaps"
    if not cost["considered"]:
        return "no_donor"
    if not cost["eligible"]:
        return "threshold"
    if not cost["smallest"]:
        return "no_target"
    if cost["smallest"] > sum(j.start for j in jobs) // 10:
        return "budget"
    if cost["smallest"] > cost["eligible"]:
        return "too_few"
    if cost["smallest"] > cost["allowed"]:
        return "risk"
    return "no_gain"
