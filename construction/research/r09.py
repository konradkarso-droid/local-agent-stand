"""R09. Сравнение очередей на четырёх наборах R08, отдельно на новых контекстах."""
import argparse
from collections import Counter
from fractions import Fraction
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from construction.research import r07, r08, reading_series as series, shared_readings as pool


def card(sites, forecast):
    b = forecast.job.blanks
    rates = r08.rates(r08.FROZEN)
    chances = tuple(rates[pool.bucket(v)] for v in forecast.job.support)
    return series.Card(tuple(sites[j] for j in forecast.positions), (None,) * b + forecast.signs,
                       (Fraction(0),) * b + chances, b)


def calibration(groups):
    table, costs = r08.calibrate(groups)
    if table != r08.FROZEN:
        raise RuntimeError("Изменилась калибровка R08")
    totals, hits, extra = Counter(), Counter(), Counter()
    for held in range(r07.FOLDS):
        lib = r07.learn(groups, held).positive
        for stage in groups:
            for fold, batch in stage:
                if held != fold:
                    continue
                for unit in batch:
                    plan = r08.forecast(lib, unit.sites, extra)
                    row = card(unit.sites, plan)
                    known = {}
                    for j, p in enumerate(plan.positions):
                        site, guess = row.sites[j], row.guesses[j]
                        if site not in known:
                            known[site] = unit.answers[p]
                            continue
                        label = "empty" if guess is None else (
                            "agree" if known[site] == guess else "disagree")
                        prediction = known[site] if guess is None else guess
                        totals[label] += 1
                        hits[label] += int(prediction == unit.answers[p])
    repeats = {key: (hits[key], totals[key]) for key in totals}
    if repeats != series.REPEATS:
        raise RuntimeError("Изменилась калибровка повторов")
    return dict(r08=table, r08_cost=costs, repeats=repeats, repeat_cost=extra)


class Meter:
    """Разрешён единственный доступ к одному знаку за одно списание."""
    def __init__(self, batch, forecasts, budget):
        self.batch = batch
        self.forecasts = forecasts
        self.left = budget
        self.log = set()

    def ask(self, i, j):
        if not 0 <= i < len(self.batch) or not 0 <= j < self.forecasts[i].job.size:
            raise IndexError("Знак вне задачи")
        if (i, j) in self.log:
            raise ValueError("Повтор чтения")
        if self.left <= 0:
            raise ValueError("Чтение сверх бюджета")
        self.log.add((i, j))
        self.left -= 1
        unit, chosen = self.batch[i]
        return unit.answers[chosen[self.forecasts[i].positions[j]]]


def decide(prepared):
    batch, _, forecasts, plans, _ = prepared
    cards = tuple(card(tuple(u.sites[j] for j in selected), f)
                  for (u, selected), f in zip(batch, forecasts, strict=True))
    runs = {}
    for cap, schedules in plans.items():
        budget = sum(schedules["weak"][0])
        runs[cap] = {}
        for mode in (*schedules, *series.RULES):
            meter = Meter(batch, forecasts, budget)
            result = series.run(cards, cap, meter.ask, rule=series.RULES.get(mode),
                                reference=schedules.get(mode))
            if meter.left:
                raise RuntimeError("Бюджет использован не полностью")
            runs[cap][mode] = (*result, meter.log)
    return runs


def score(run, truth):
    predictions, copies, costs, reads = run
    correct, exact = set(), set()
    opens, mistakes, untouched = 0, 0, 0
    counts = Counter(i for i, _ in reads)
    for i, (row, labels) in enumerate(zip(predictions, truth, strict=True)):
        missing = row.count(None)
        opens += missing
        untouched += not counts[i]
        if row == labels:
            exact.add(i)
        elif not missing:
            mistakes += 1
        for j, (given, label) in enumerate(zip(row, labels, strict=True)):
            if given == label:
                correct.add((i, j))
    if not reads <= correct or reads.intersection(copies):
        raise RuntimeError("Смешаны чтения и прогнозы")
    wrong = sum(map(len, truth)) - opens - len(correct)
    result = dict(exact=len(exact), matched=len(correct), open=opens, wrong=wrong,
                  filled_wrong=mistakes, untouched=untouched, max_reads=max(counts.values()),
                  copies=len(copies), bad_copies=len(set(copies) - correct), costs=costs)
    return result, exact, correct


def compare(prepared, runs):
    batch, _, forecasts, _, _ = prepared
    # Второй расчёт R08 проверяет исходную базу и конфликтующие копии после решений.
    reference = r08.inspect(*prepared)
    truth = [tuple(u.answers[chosen[j]] for j in plan.positions)
             for (u, chosen), plan in zip(batch, forecasts, strict=True)]
    budgets = {}
    for cap, modes in runs.items():
        base = reference["budgets"][cap]
        scores = {name: score(result, truth) for name, result in modes.items()}
        out = {}
        for name, (metrics, functions, signs) in scores.items():
            if name in base:
                for key in ("exact", "matched", "open", "wrong", "untouched"):
                    if metrics[key] != base[name][key]:
                        raise RuntimeError("Не воспроизведён R08")
                if name in ("pooled", "protected"):
                    metrics["costs"]["utilities"] = len(batch) + reference["sites"]
                if name == "short":
                    metrics["costs"]["sort_items"] = len(batch)
            changes = {}
            for ref in ("weak", "protected", "pooled"):
                _, old_functions, old_signs = scores[ref]
                losses = old_functions - functions
                delta = dict(gained=len(functions - old_functions), lost=len(losses),
                             plus=len(signs - old_signs), minus=len(old_signs - signs),
                             moved=len(modes[name][-1] - modes[ref][-1]))
                if losses:
                    i = min(losses)
                    delta["example"] = dict(ordinal=i+1, shape=batch[i][0].shape[:12],
                                            size=len(truth[i]), blanks=forecasts[i].job.blanks,
                                            before=sum(t == i for t, _ in modes[ref][-1]),
                                            after=sum(t == i for t, _ in modes[name][-1]))
                changes[ref] = delta
            if name in series.RULES and name != "free" and changes["weak"]["lost"]:
                raise RuntimeError("Потеря защищённой функции")
            out[name] = dict(metrics, changes=changes)
        budgets[cap] = dict(reads=base["reads"], modes=out)
    return dict(functions=len(batch), sites=reference["sites"], costs=reference["costs"],
                budgets=budgets)


def criteria(rows):
    main = next(r for r in rows if r["control"] == "forge" and not r["novel"])
    primary = main["budgets"][2]["modes"]
    return dict(
        both=all(primary["live"][field] > primary["protected"][field]
                 for field in ("exact", "matched")),
        no_loss=all(not b["modes"]["live"]["changes"]["weak"]["lost"]
                    for r in rows for b in r["budgets"].values()),
        transfer=all(r["budgets"][2]["modes"]["live"]["exact"] >=
                     r["budgets"][2]["modes"]["protected"]["exact"] for r in rows))


def run(groups, root, forge, sandbox):
    library = r07.learn(groups).positive
    inputs = r08.controls(root, forge, sandbox, library)
    decisions = [decide(plan) for _, _, plan in inputs]
    rows = [dict(control=name, novel=novel, **compare(plan, runs))
            for (name, novel, plan), runs in zip(inputs, decisions, strict=True)]
    return dict(primary="live", criteria=criteria(rows), rows=rows)


def summary(report):
    """Плоские строки для сверки всех сочетаний без примеров и идентификаторов форм."""
    columns = ("control", "novel", "cap", "reads", "mode", "exact", "matched", "open", "wrong",
               "gained_vs_weak", "lost_vs_weak", "gained_vs_protected", "lost_vs_protected",
               "transitions")
    lines = []
    for row in report["rows"]:
        for cap, budget in row["budgets"].items():
            for mode, metrics in budget["modes"].items():
                delta = metrics["changes"]
                lines.append((row["control"], row["novel"], cap, budget["reads"], mode,
                              metrics["exact"], metrics["matched"], metrics["open"], metrics["wrong"],
                              delta["weak"]["gained"], delta["weak"]["lost"],
                              delta["protected"]["gained"], delta["protected"]["lost"],
                              metrics["costs"]["transitions"]))
    return dict(primary=report["primary"], criteria=report["criteria"], columns=columns, rows=lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--forge", type=Path)
    parser.add_argument("--sandbox", type=Path)
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--calibrate", action="store_true")
    output.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    training = r07.training(args.source)
    if args.calibrate:
        report = calibration(training)
    else:
        if not args.forge or not args.sandbox:
            parser.error("Нужны --forge и --sandbox")
        report = run(training, args.source, args.forge, args.sandbox)
        if args.summary:
            report = summary(report)
    print(json.dumps(report, sort_keys=True))
