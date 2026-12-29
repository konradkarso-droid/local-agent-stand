"""R10. Фиксированные чтения R08, отдельная проверка заполнения остатка."""
import argparse
from collections import Counter
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from construction.research import r06, r07, r08, residual_votes as rv


EXTERNAL = "ae8ebae79ccec29f7a901539eae28ffc642aa23f91a25ef83ba98084c9fa1b2a"


def split(groups, held=None):
    boards = r07.learn(groups, held)
    train = (u for stage in groups for fold, batch in stage if fold != held for u in batch)
    return boards.positive, rv.Votes(boards, train)


def calibrate(groups):
    counts = {cut: Counter(right=0, wrong=0, refused=0) for cut in rv.GRID}
    cost = Counter()
    seen = set()
    for held in range(r07.FOLDS):
        lib, votes = split(groups, held)
        units = [u for stage in groups for fold, batch in stage if fold == held for u in batch]
        shapes = {u.shape for u in units}
        if shapes & (lib.shapes | seen):
            raise ValueError("Повтор между частями калибровки")
        seen.update(shapes)
        cost.update(votes.build)
        for u in units:
            forecast = r08.forecast(lib, u.sites, cost)
            for p in forecast.positions[:forecast.job.blanks]:
                guesses = {c: votes.suggest(u.sites[p], {}, "warning", c, cost) for c in counts}
                for cut, sign in guesses.items():
                    result = "refused" if sign is None else "right" if sign == u.answers[p] else "wrong"
                    counts[cut][result] += 1
    # Цена отказа 1, ошибки 3. При равной цене выбираем меньше ошибок, затем первый.
    for row in counts.values():
        row["loss"] = row["refused"] + 3 * row["wrong"]
    best = min(counts, key=lambda c: (counts[c]["loss"], counts[c]["wrong"]))
    rows = [dict(forms=c.forms, share=str(c.share), selected=c == best, **v)
            for c, v in counts.items()]
    return best, dict(grid=rows, costs=cost)


FROZEN = rv.Cut(4, Fraction(3, 4))
PRIMARY = "blend"


def fresh_units(units, trained, previous):
    """Фильтр по форме до проверки знаков. Удаляем все неодиночные формы нового набора."""
    count = Counter(u.shape for u in units)
    audit = Counter(raw=len(units), training=0, previous=0, repeated=0, unique=0)
    fresh = []
    for u in units:
        if u.shape in trained:
            audit["training"] += 1
        elif u.shape in previous:
            audit["previous"] += 1
        elif count[u.shape] > 1:
            audit["repeated"] += 1
        else:
            fresh.append(u)
            audit["unique"] += 1
    return tuple(fresh), audit


def holdout(root, library, old):
    paths = sorted([*root.glob("construction/research/*.py"), *root.glob("tests/test_research_*.py")])
    digest = sha256()
    for path in paths:
        digest.update(path.relative_to(root).as_posix().encode() + b"\0" + sha256(path.read_bytes()).digest())
    if digest.hexdigest() != EXTERNAL:
        raise ValueError("Нужны 21 файл снимка ad58216")
    previous = {u.shape for _, novel, plan in old if not novel for u, _ in plan[0]}
    units, stats = fresh_units(tuple(r06.corpus(paths)), library.shapes, previous)
    stats.update(files=len(paths), previous_shapes=len(previous), training_shapes=len(library.shapes))
    return units, stats


def purchase(unit, chosen, plan, n):
    """Запросы строго в порядке оплаченного префикса R08."""
    if not 0 <= n <= plan.job.size or sorted(plan.positions) != list(range(len(chosen))):
        raise ValueError("Неверная очередь")
    positions = tuple(chosen[j] for j in plan.positions)
    if len(set(positions)) != len(positions) or any(not 0 <= j < len(unit.sites) for j in positions):
        raise ValueError("Повтор или выход за пределы функции")
    guesses = (None,) * plan.job.blanks + plan.signs
    paid = tuple(unit.answers[p] for p in positions[:n])
    return rv.Row(tuple(unit.sites[p] for p in positions), paid + guesses[n:], n)


def decide(prepared, votes):
    batch, _, forecasts, plans, _ = prepared
    decisions = {}
    for cap, schedules in plans.items():
        budget = sum(schedules["weak"][0])
        decisions[cap] = {}
        for queue, (counts, _) in schedules.items():
            if sum(counts) != budget:
                raise RuntimeError("Разные расходы")
            rows = tuple(purchase(u, chosen, f, n)
                         for (u, chosen), f, n in zip(batch, forecasts, counts, strict=True))
            variants = {}
            for mode in rv.MODES:
                costs = Counter()
                results = tuple(rv.propose(votes, row, mode, FROZEN, costs) for row in rows)
                variants[mode] = (results, costs)
            decisions[cap][queue] = rows, variants
    return decisions


def measure(rows, proposals, labels, shapes):
    metrics = Counter(exact=0, matched=0, wrong=0, left=0, added_right=0, added_wrong=0,
                      gained=0, filled_wrong=0, false_fills=0, old_only=0, partial=0)
    examples = {}
    for i, (row, predicted, truth) in enumerate(zip(rows, proposals, labels, strict=True)):
        good = bad = old = 0
        for before, after, actual in zip(row.before, predicted, truth, strict=True):
            if before is not None:
                if after != before:
                    raise RuntimeError("Изменён прежний знак")
                old += before != actual
            elif after is not None:
                good += after == actual
                bad += after != actual
        was_open = None in row.before
        partial = None in predicted
        new_false = was_open and not partial and bool(old or bad)
        gained = was_open and predicted == truth
        left = predicted.count(None)
        metrics.update(exact=int(predicted == truth), matched=len(predicted) - left - old - bad,
                       wrong=old+bad, left=left,
                       added_right=good, added_wrong=bad, gained=int(gained), partial=int(partial),
                       filled_wrong=int(not partial and bool(old or bad)), false_fills=int(new_false),
                       old_only=int(new_false and bad == 0))
        if new_false or bad or gained:
            key = "false_fill" if new_false else "wrong" if bad else "gain"
            examples.setdefault(key, dict(ordinal=i+1, shape=shapes[i][:12], paid=row.paid,
                                          old_errors=old, correct=good, errors=bad))
    # Неизменные старые ошибки исключаем из цены работы с остатком.
    metrics["loss"] = metrics["left"] + 3 * metrics["added_wrong"]
    metrics["saving"] = metrics["added_right"] - 2 * metrics["added_wrong"]
    return dict(metrics, examples=examples)


def assess(prepared, decisions):
    baseline = r08.inspect(*prepared)
    batch, _, forecasts, _, _ = prepared
    truth = [tuple(u.answers[chosen[j]] for j in f.positions)
             for (u, chosen), f in zip(batch, forecasts, strict=True)]
    shapes = [u.shape for u, _ in batch]
    budgets = {}
    for cap, schedules in decisions.items():
        controls = baseline["budgets"][cap]
        queues = {}
        for queue, (rows, variants) in schedules.items():
            ref = controls[queue]
            results = {}
            for mode, (proposals, costs) in variants.items():
                stats = measure(rows, proposals, truth, shapes)
                if (stats["exact"] != ref["exact"] + stats["gained"]
                        or stats["matched"] != ref["matched"] + stats["added_right"]
                        or stats["wrong"] != ref["wrong"] + stats["added_wrong"]
                        or stats["loss"] + stats["saving"] != ref["open"]
                        or stats["filled_wrong"] != ref["mistaken"] + stats["false_fills"]):
                    raise RuntimeError("Баланс результатов не совпал с R08")
                results[mode] = dict(stats, costs=costs)
            # Диагностика после раскрытия. Старая ошибка делает заполнение недостаточным.
            residual = [(row, labels) for row, labels in zip(rows, truth, strict=True)
                        if None in row.before]
            repairable = sum(all(sign is None or sign == actual
                                 for sign, actual in zip(row.before, labels, strict=True))
                             for row, labels in residual)
            queues[queue] = dict(transitions=ref["transitions"], modes=results,
                                 open_functions=len(residual), repairable=repairable,
                                 open_with_reads=sum(row.paid > 0 for row, _ in residual))
        budgets[cap] = dict(reads=controls["reads"], queues=queues)
    return dict(functions=len(batch), sites=baseline["sites"], costs=baseline["costs"], budgets=budgets)


def verdict(rows):
    test = next(r for r in rows if r["control"] == "external" and not r["novel"])
    modes = test["budgets"][2]["queues"]["pooled"]["modes"]
    trial = modes[PRIMARY]
    if not modes["none"]["left"]:
        return "no_residual"
    if trial["saving"] > 0 and trial["gained"] > 0 and trial["false_fills"] == 0:
        return "confirmed"
    return "failed"


def run(groups, root, forge, sandbox, external):
    library, votes = split(groups)
    controls = r08.controls(root, forge, sandbox, library)
    fresh, audit = holdout(external, library, controls)
    for novel in (False, True):
        controls.append(("external", novel, r08.freeze(library, fresh, novel=novel)))
    # Ни одна полная оценка не доступна до выбора всех предложений.
    decisions = [decide(plan, votes) for _, _, plan in controls]
    rows = [dict(control=name, novel=novel, **assess(plan, d))
            for (name, novel, plan), d in zip(controls, decisions, strict=True)]
    return dict(primary=PRIMARY, audit=audit, build=votes.build, verdict=verdict(rows), rows=rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--forge", type=Path)
    parser.add_argument("--sandbox", type=Path)
    parser.add_argument("--external", type=Path)
    parser.add_argument("--calibrate", action="store_true")
    args = parser.parse_args()
    groups = r07.training(args.source)
    if args.calibrate:
        cut, report = calibrate(groups)
        if cut != FROZEN:
            raise RuntimeError("Порог изменился")
    else:
        if not (args.forge and args.sandbox and args.external):
            parser.error("Нужны --forge, --sandbox и --external")
        report = run(groups, args.source, args.forge, args.sandbox, args.external)
    print(json.dumps(report, sort_keys=True))
