"""R08. Сначала все очереди и бюджеты, затем вскрытие и расчёт потолков."""
import argparse
from collections import Counter
from dataclasses import dataclass
from fractions import Fraction
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from construction.research import r06, r07, shared_readings as pool
from construction.research.comparison_library import leader


@dataclass(frozen=True)
class Forecast:
    job: pool.Job
    positions: tuple
    signs: tuple


def forecast(library, sites, costs):
    blanks, hints = [], []
    for i, site in enumerate(sites):
        counts = library.evidence(site, "cascade", costs)
        sign = leader(counts)
        if sign is None:
            blanks.append(i)
        else:
            hints.append((Fraction(counts[sign], counts.total()), i, sign))
    hints.sort()
    job = pool.Job(len(blanks), tuple(p for p, _, _ in hints))
    return Forecast(job, tuple(blanks) + tuple(i for _, i, _ in hints),
                    tuple(sign for _, _, sign in hints))


def calibrate(groups):
    counts, hits = [0] * 5, [0] * 5
    costs = Counter()
    held_shapes = set()
    for fold in range(r07.FOLDS):
        library = r07.learn(groups, fold).positive
        held = [u for stage in groups for i, batch in stage if i == fold for u in batch]
        shapes = {u.shape for u in held}
        if shapes & (library.shapes | held_shapes):
            raise ValueError("Повтор формы между частями обучения")
        held_shapes.update(shapes)
        plans = [forecast(library, u.sites, costs) for u in held]
        for plan, unit in zip(plans, held, strict=True):
            for i, vote, sign in zip(plan.positions[plan.job.blanks:], plan.job.support,
                                     plan.signs, strict=True):
                group = pool.bucket(vote)
                counts[group] += 1
                hits[group] += sign == unit.answers[i]
    return tuple(zip(hits, counts)), costs


def rates(table):
    return tuple(Fraction(h + 1, n + 2) for h, n in table)


FROZEN = ((65, 205), (157, 330), (114, 156), (71, 95), (357, 426))


def freeze(library, units, *, novel=False):
    """Формы видны заранее. Совпадение ответов копий проверяется только после выбора."""
    first, duplicates = {}, []
    costs = Counter()
    for unit in units:
        if unit.shape in first:
            duplicates.append((first[unit.shape], unit))
        else:
            first[unit.shape] = unit
    batch, forecasts = [], []
    for unit in first.values():
        chosen = tuple(i for i, site in enumerate(unit.sites)
                       if not novel or site.keys()[0] not in library.examples)
        if novel:
            costs["filter_lookups"] += len(unit.sites)
        if chosen:
            batch.append((unit, chosen))
            forecasts.append(forecast(library, [unit.sites[i] for i in chosen], costs))
    if not batch:
        raise ValueError("Нет независимых функций")
    plans = pool.allocate([f.job for f in forecasts], rates(FROZEN))
    return batch, duplicates, forecasts, plans, costs


def controls(root, forge, sandbox, library):
    import forge_setup
    import windows_package
    forge_setup.verify_sources(forge)
    forge_setup.verify_sources(sandbox, windows_package.BOUNDARY_FILES)
    project = sorted((forge / forge_setup.DESKTOP).glob("*.py"))
    ordinary = [p for p in project if not p.name.startswith(("test_", "accept_"))]
    sources = {
        "forge": ordinary,
        "sandbox": sorted((sandbox / "prostranstvo" / "portable").glob("*.py")),
        "reserved": [p for p in project if p not in ordinary],
        "local_tests": sorted(p for p in (root / "tests").glob("*.py")
                              if p.name.startswith(("test_", "accept_"))
                              and not p.name.startswith("test_research_")),
    }
    seen = set(library.shapes)
    prepared = []
    for name, files in sources.items():
        excluded = library.shapes if name in ("forge", "sandbox") else seen
        units = tuple(u for u in r06.corpus(files) if u.shape not in excluded)
        seen.update(u.shape for u in units)
        for novel in (False, True):
            prepared.append((name, novel, freeze(library, units, novel=novel)))
    return prepared


def ceiling(required, budget):
    """Возможен только после раскрытия. Сначала берём самые дешёвые полные исправления."""
    count = 0
    for need in sorted(required):
        if budget < need:
            break
        budget -= need
        count += 1
    return count


def inspect(batch, duplicates, forecasts, plans, costs):
    if any((u.sites, u.answers) != (v.sites, v.answers) for u, v in duplicates):
        raise ValueError("Одна форма с различными ответами требует другого протокола")
    failures = []
    for (unit, chosen), plan in zip(batch, forecasts, strict=True):
        guesses = (None,) * plan.job.blanks + plan.signs
        failures.append(tuple(i for i, (pos, sign) in enumerate(zip(plan.positions, guesses, strict=True))
                              if sign != unit.answers[chosen[pos]]))
    # Число нужных знаков и длина достаточного префикса — разные ограничения.
    needs = [len(f) for f in failures]
    prefixes = [bad[-1] + 1 if bad else 0 for bad in failures]
    blanks = [f.job.blanks for f in forecasts]
    sizes = [f.job.size for f in forecasts]
    summary = dict(functions=len(batch), sites=sum(sizes), blanks=sum(blanks),
                   wrong=sum(needs) - sum(blanks), exact0=needs.count(0), costs=costs)
    budgets = {}
    for cap, schedules in plans.items():
        initial = schedules["weak"][0]
        budget = sum(initial)
        row = dict(reads=budget, blanks_over=sum(b > cap for b in blanks),
                   errors_over=sum(b <= cap < need for b, need in zip(blanks, needs, strict=True)),
                   missed=sum(need <= cap < p for need, p in zip(needs, prefixes, strict=True)),
                   fixed_ceiling=sum(need <= cap for need in needs),
                   pooled_ceiling=ceiling(needs, budget), prefix_ceiling=ceiling(prefixes, budget))
        for mode, (counts, transitions) in schedules.items():
            if sum(counts) != budget:
                raise RuntimeError("Разные расходы")
            c = Counter(transitions=transitions, maximum=max(counts))
            examples = {}
            for i, (n, b, base, k, p, bad) in enumerate(zip(
                    sizes, blanks, initial, counts, prefixes, failures, strict=True)):
                if not 0 <= k <= n:
                    raise RuntimeError("Лишнее чтение")
                left = sum(j >= k for j in bad)
                before = p <= base
                exact = p <= k
                c.update(exact=int(exact), gained=int(exact and not before), lost=int(before and not exact),
                         matched=n-left, open=max(0, b-k), wrong=left-max(0, b-k),
                         gained_signs=sum(base <= j < k for j in bad),
                         lost_signs=sum(k <= j < base for j in bad),
                         incomplete=int(k < b), mistaken=int(b <= k < p), read_all=int(k == n),
                         shifted=max(0, k-base), untouched=int(k == 0), over_cap=int(k > cap),
                         spent_unfinished=0 if exact else k)
                if before != exact:
                    examples.setdefault("gain" if exact else "loss", dict(
                        ordinal=i+1, shape=batch[i][0].shape[:12], sites=n, blanks=b,
                        need=len(bad), prefix=p, before=base, after=k))
            if mode == "protected" and c["lost"]:
                raise RuntimeError("Потеря защищённой функции")
            row[mode] = dict(**c, examples=examples)
        budgets[cap] = row
    return dict(**summary, budgets=budgets)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--calibrate", action="store_true")
    parser.add_argument("--forge", type=Path)
    parser.add_argument("--sandbox", type=Path)
    args = parser.parse_args()
    groups = r07.training(args.source)
    if args.calibrate:
        table, cost = calibrate(groups)
        if table != FROZEN:
            raise RuntimeError("Другая калибровка")
        print(json.dumps(dict(table=table, costs=cost)))
    else:
        if not args.forge or not args.sandbox:
            parser.error("Нужны --forge и --sandbox")
        trained = r07.learn(groups).positive
        frozen = controls(args.source, args.forge, args.sandbox, trained)
        for name, novel, plan in frozen:
            print(json.dumps(dict(control=name, novel=novel, **inspect(*plan))))
