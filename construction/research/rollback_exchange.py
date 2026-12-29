"""R16. Временный обмен только назначениями. Доступа к чтениям у доски нет."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import prod

from construction.research import donor_guard as guard, module_confidence as mc
from construction.research.error_exchange import Change, SCALE


MODES = ("ranked", "guard", "direct", "robust", "both")


def witnesses(groups):
    """Число учебных файлов с точным контекстом. Противоречие отменяет единогласие."""
    observations = defaultdict(set)
    costs = Counter()
    for stage in groups:
        for _, units in stage:
            costs["files"] += 1
            for unit in units:
                for site, answer in zip(unit.sites, unit.answers, strict=True):
                    observations[site].add((costs["files"], answer))
                    costs["updates"] += 1
    counts = {}
    for site, pairs in observations.items():
        labels = {label for _, label in pairs}
        if len(labels) == 1:
            counts[site, next(iter(labels))] = len(pairs)
    return counts, costs


@dataclass(frozen=True)
class Evidence:
    layout: tuple
    files: tuple
    audit: tuple
    stable: tuple
    direct: tuple


def visible(prepared, weights, sources, negatives):
    results, cost = [], Counter()
    for i, ((unit, chosen), plan) in enumerate(zip(prepared[0], prepared[2], strict=True)):
        sites = tuple(unit.sites[chosen[p]] for p in plan.positions)
        files = [0] * plan.job.blanks
        direct = list(weights["stable"][i])
        for j, sign in enumerate(plan.signs, plan.job.blanks):
            pair = sites[j], sign
            count = sources.get(pair, 0)
            files.append(count)
            cost.update(lookups=1, exclusions=1)
            if count >= mc.MIN_FILES and pair not in negatives:
                direct[j] = max(direct[j], weights["distinct"][i][j])
        layout = tuple(s.keys()[0] for s in sites)
        results.append(Evidence(layout, tuple(files), weights["audit"][i],
                                weights["stable"][i], tuple(direct)))
    return results, cost


def donors(jobs, profiles, mode, cost):
    rows = []
    for i, (job, evidence) in enumerate(zip(jobs, profiles, strict=True)):
        if job.unfinished:
            continue
        scores = {"ranked": evidence.audit, "guard": evidence.stable}.get(mode, evidence.direct)
        best = []
        for j in range(max(job.floor, job.blanks), job.start):
            cost["considered"] += 1
            if scores[j] >= guard.RELIABLE:
                best.append((1 - scores[j], -evidence.files[j], j))
        if best:
            risk, support, j = min(best)
            # У равных записей не используем номер функции для разрешения ничьей.
            key = risk, support, job.blanks, job.start, evidence.layout, j
            rows.append((key, i))
    cost["candidates"] = len(rows)
    return sorted(rows, key=lambda row: row[0])


def receiver_groups(jobs, profiles, reserved, budget, cost):
    """Совпавшие видимые очереди образуют один неделимый пакет."""
    groups = defaultdict(list)
    for i, job in enumerate(jobs):
        cost["visited"] += 1
        if i not in reserved and 0 < job.size - job.start <= budget:
            groups[job.blanks, job.start, profiles[i].layout].append(i)
    cost["sorted_groups"] += len(groups)
    for key, ids in sorted(groups.items()):
        job = jobs[ids[0]]
        price = (job.size - job.start) * len(ids)
        if price <= budget:
            chance = 1 - prod(job.fitted[job.start:], start=Fraction(1))
            cost["factors"] += job.size - job.start
            yield tuple(ids), price, len(ids) * round(chance * SCALE)


def package(items, budget, cost):
    """Лучшая полная покупка по оценкам R11 ровно за budget чтений."""
    table = {0: (0, ())}
    for ids, price, value in items:
        for used, (score, selected) in tuple(table.items()):
            cost["transitions"] += 1
            total = used + price
            if total <= budget and (total not in table or table[total][0] < score + value):
                table[total] = score + value, selected + ids
    return table.get(budget)


def plan(jobs, profiles, mode):
    if mode not in MODES:
        raise ValueError(mode)
    cost = Counter()
    candidates = donors(jobs, profiles, mode, cost)
    slots = {(i, j) for i, job in enumerate(jobs) for j in range(job.start)}
    base = slots.copy()
    removed = set()
    risk = Fraction(0)
    winner = Change(frozenset(), frozenset(), cost)
    best = 0
    for n, (key, i) in enumerate(candidates, 1):
        p, *_, j = key
        if n > len(base) // 10 or risk + p > guard.LIMIT:
            cost["limited"] += 1
            break
        risk += p
        removed.add((i, j))
        if n < len(candidates) and key == candidates[n][0]:
            cost["tied"] += 1
            continue
        items = receiver_groups(jobs, profiles, {a for a, _ in removed}, n, cost)
        choice = package(items, n, cost)
        if choice is None:
            cost["unaffordable"] += 1
            continue
        value, selected = choice
        added = frozenset((a, b) for a in selected for b in range(jobs[a].start, jobs[a].size))
        # Применяем временный план, включая все чтения каждой принимающей функции.
        slots.difference_update(removed)
        slots.update(added)
        if len(slots) != len(base):
            raise RuntimeError("Разрыв бюджета")
        cost.update(trials=1, edits=2*n)
        margin = value - round(risk * SCALE)
        if mode in ("robust", "both"):
            gains = Fraction(0)
            for a in selected:
                job = jobs[a]
                # Независимый пересчёт по фактической временной доске.
                old = prod(job.ordinary[job.start:], start=Fraction(1))
                new = prod((p for b, p in enumerate(job.ordinary) if (a, b) not in slots),
                           start=Fraction(1))
                cost["slot_checks"] += job.size
                if new != 1:
                    raise RuntimeError("Неполная проверка получателя")
                gains += new - old
            cost["checks"] += n
            other = gains - risk
            if mode == "both":
                other = gains - sum(1 - jobs[a].ordinary[b] for a, b in removed)
                cost["checks"] += n
            if margin > 0 and other <= 0:
                cost["veto"] += 1
            margin = min(margin, round(other * SCALE))
        if margin > best:
            best = margin
            winner = Change(frozenset(removed), added, cost)
        slots.difference_update(added)
        slots.update(removed)
        cost.update(undos=1, inverse_edits=2*n)
    if slots != base:
        raise RuntimeError("Черновое назначение изменило исходную доску")
    cost["margin_billionths"] = best
    return winner
