"""R14. Устойчивость оценок на уровне файлов. Контрольные ответы не используются."""
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from fractions import Fraction

from construction.research import next_evidence as e, r06, r07, r08, r11


MIN_FILES = 5
MODES = ("audit", "distinct", "files", "warning", "negative", "stable", "strict")


def train(root, groups):
    """Фиксированные разбиения R07. В голосах каждого файла только его отложенные знаки."""
    rates = defaultdict(lambda: defaultdict(Counter))
    errors = set()
    costs = Counter()
    seen = set()
    for held in range(r07.FOLDS):
        boards = r07.learn(groups, held)
        current = set()
        for stage, (_, paths) in zip(groups, r06.stages(root), strict=True):
            for (fold, units), path in zip(stage, paths, strict=True):
                if fold != held:
                    continue
                costs["files"] += 1
                source = path.relative_to(root).as_posix()
                for unit in units:
                    if unit.shape in boards.positive.shapes or unit.shape in seen:
                        raise ValueError("Повтор между частями обучения")
                    current.add(unit.shape)
                    plan = r08.forecast(boards.positive, unit.sites, costs)
                    for i, sign, support in zip(plan.positions[plan.job.blanks:], plan.signs,
                                                plan.job.support, strict=True):
                        site = unit.sites[i]
                        key = r11.feature(boards, site, sign, support, costs)
                        hit = sign == unit.answers[i]
                        rates[key][source].update(total=1, hits=int(hit))
                        costs["updates"] += 1
                        if not hit:
                            errors.add((site, sign))
        seen.update(current)
    costs.update(tags=len(rates), cells=sum(len(v) for v in rates.values()), negatives=len(errors))
    return dict(rates), errors, costs


def distinct(key, table):
    """Вложенные группы равного размера содержат ровно те же наблюдения."""
    previous = table[key[:1]]["total"]
    p = r08.rates(r08.FROZEN)[key[0]]
    for size in range(2, 5):
        row = table.get(key[:size])
        if not row:
            break
        if row["total"] < previous:
            p = (row["hits"] + 8 * p) / (row["total"] + 8)
            previous = row["total"]
    return p


def worst_without_one(files):
    """При равном весе файлов худшее среднее получается без самого точного."""
    if len(files) < MIN_FILES:
        return None
    fractions = [Fraction(row["hits"], row["total"]) for row in files.values()]
    return (sum(fractions) - max(fractions)) / (len(fractions) - 1)


@dataclass(frozen=True)
class Estimate:
    original: Fraction
    distinct: Fraction
    worst: Fraction | None
    warned: bool

    def confidence(self, mode, negative):
        if mode not in MODES:
            raise ValueError(mode)
        if self.warned and mode in ("warning", "stable", "strict"):
            return Fraction(0)
        if negative and mode in ("negative", "strict"):
            return Fraction(0)
        p = self.distinct if mode in ("distinct", "stable", "strict") else self.original
        if mode in ("files", "stable", "strict"):
            return Fraction(0) if self.worst is None else min(p, self.worst)
        return p


def estimate(key, table, rates):
    return Estimate(r11.reliability(key, table), distinct(key, table),
                    worst_without_one(rates.get(key, {})), key[2])


def estimates(table, rates):
    """Включаем и узкие группы без наблюдений, в которые можно попасть на контроле."""
    for key, counts in table.items():
        if len(key) == 4:
            files = rates.get(key, {})
            for field in ("hits", "total"):
                if sum(row[field] for row in files.values()) != counts[field]:
                    raise RuntimeError("Опора по файлам не совпала с R11")
    return {(*k, w, f): estimate((*k, w, f), table, rates)
            for k in table if len(k) == 2 for w in (False, True) for f in (False, True)}


def weights(prepared, profiles, cells, errors):
    """Меняются только оценки доноров. Набор и порядок прогнозов R13 неизменны."""
    price = Counter()
    by_mode = {mode: [] for mode in MODES}
    for (unit, chosen), plan, (_, _, keys) in zip(prepared[0], prepared[2], profiles, strict=True):
        labels = []
        for pos, sign, key in zip(plan.positions[plan.job.blanks:], plan.signs, keys, strict=True):
            negative = (unit.sites[chosen[pos]], sign) in errors
            # Незнакомые пары знака и группы не имеют ни одного подтверждения по файлам.
            cell = cells.get(key)
            if cell is None:
                p = r08.rates(r08.FROZEN)[key[0]]
                cell = Estimate(p, p, None, key[2])
            labels.append((cell, negative))
            price.update(cell_lookups=1, negative_lookups=1)
        for mode in MODES:
            p = (Fraction(0),) * plan.job.blanks + tuple(
                cell.confidence(mode, negative) for cell, negative in labels)
            by_mode[mode].append(p)
    return by_mode, price


def plan(jobs, profiles, weights):
    """Повторяем R13. Новые оценки действуют при снятии проверок, только на стороне доноров."""
    rule = e.RULES["audit"]
    donors = [replace(job, fitted=p) for job, p in zip(jobs, weights, strict=True)]
    costs = Counter(considered=0, transitions=0, factors=0, targets=0, smallest=0, affordable=0)
    reserve, charges = e.pool(donors, profiles, rule, costs)
    items = e.options(jobs, {i for i, _ in reserve}, rule.kind, len(reserve), costs)
    n, chosen = e.optimize(items, charges, costs)
    costs["risk_millionths"] = round(charges[n] * 10**6)
    costs["filled_targets"] = sum(not jobs[i].unfinished for i in chosen)
    costs["open_targets"] = len(chosen) - costs["filled_targets"]
    added = frozenset((i, j) for i in chosen for j in range(jobs[i].start, jobs[i].size))
    return e.Change(frozenset(reserve[:n]), added, costs)
