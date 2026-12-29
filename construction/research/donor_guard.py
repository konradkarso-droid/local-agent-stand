"""R12. Получатель закрывается целиком. Снятые проверки выбираются до ответов."""
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction

from construction.research.error_exchange import Change


@dataclass(frozen=True)
class Guard:
    single: bool = False
    threshold: Fraction = Fraction(0)
    cap: Fraction | None = None
    unanimous: bool = False


LIMIT = Fraction(1, 4)
RELIABLE = Fraction(19, 20)
RULES = {
    "whole": Guard(),
    "single": Guard(single=True),
    "threshold": Guard(single=True, threshold=RELIABLE),
    "cap": Guard(single=True, cap=LIMIT),
    "cautious": Guard(single=True, threshold=RELIABLE, cap=LIMIT),
    "unanimous": Guard(single=True, unanimous=True),
}


def offers(jobs, profiles, rule, costs):
    """Риск снятия — оценка вероятности ошибки оставленной подсказки."""
    accepted = []
    for i, (job, (_, _, tags)) in enumerate(zip(jobs, profiles, strict=True)):
        if job.unfinished:
            continue
        options = []
        # Пропуски и защищённые позиции R07 неприкосновенны.
        for j in range(max(job.floor, job.blanks), job.start):
            costs["considered"] += 1
            if job.fitted[j] < rule.threshold:
                continue
            if rule.unanimous:
                group, _, warned, known = tags[j - job.blanks]
                if group != 4 or warned or not known:
                    continue
            options.append((1 - job.fitted[j], i, j))
        if rule.single and options:
            accepted.append(min(options))
        else:
            accepted.extend(options)
    costs["eligible"] = len(accepted)
    return sorted(accepted)


def plan(jobs, profiles, rule):
    costs = Counter(transitions=0, sort_items=0, values=0, considered=0)
    candidates = offers(jobs, profiles, rule, costs)
    limit = sum(job.start for job in jobs) // 10
    allowed = []
    risk = Fraction(0)
    for charge, i, j in candidates:
        if len(allowed) == limit or (rule.cap is not None and risk + charge > rule.cap):
            break
        allowed.append((charge, i, j))
        risk += charge

    needs = sorted((job.size - job.start, i) for i, job in enumerate(jobs) if job.unfinished)
    costs.update(sort_items=len(candidates) + len(needs), allowed=len(allowed),
                 smallest=needs[0][0] if needs else 0)
    added = set()
    for n, i in needs:
        if len(added) + n > len(allowed):
            break
        added.update((i, j) for j in range(jobs[i].start, jobs[i].size))
    # Неиспользуемый хвост остаётся на прежних местах.
    used = allowed[:len(added)]
    costs["risk_millionths"] = round(sum((p for p, _, _ in used), Fraction(0)) * 10**6)
    return Change(frozenset((i, j) for _, i, j in used), frozenset(added), costs)


def same_volume(jobs, supports, cautious):
    """Диагностика после прогона. Меняем только доноров, сохраняя объём и получателей."""
    offered = []
    considered = 0
    for i, (job, votes) in enumerate(zip(jobs, supports, strict=True)):
        if job.unfinished:
            continue
        slots = range(max(job.floor, job.blanks), job.start)
        considered += len(slots)
        if slots:
            offered.append(min((-votes[j-job.blanks], i, j) for j in slots))
    n = len(cautious.removed)
    if n > len(offered):
        raise ValueError("Недостаточно доноров")
    removed = frozenset((i, j) for _, i, j in sorted(offered)[:n])
    costs = Counter(transitions=0, sort_items=len(offered), values=0, considered=considered)
    return Change(removed, cautious.added, costs)
