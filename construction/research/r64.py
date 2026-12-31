"""Возврат к открытым строкам после отказа в выдаче. R64–66."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import engine, study
from construction.research import r55, r56, r62


def starts(n):
    rows = r62.series(n)
    rng = Random(6601)
    occupied = set().union(*rows.values(), (x[:n] for x in study.HELD))
    fresh = []
    while len(fresh) < 8:
        x = tuple(rng.randint(-12, 12) for _ in range(n))
        if x not in occupied:
            fresh.append(x)
            occupied.add(x)
    return dict(rows, reserve=fresh)


def collisions(forge, trees, n, pair, openings):
    """Только листья R63 с единственной простой формулой и живым повтором."""
    basic = set(forge.rules(n))
    choices = r55.probes(n)
    held = {x[:n] for x in study.HELD}

    def visit(live, used):
        simple = [t for t in live if t in basic]
        if not simple or len(simple) == len(live):
            return
        rivals = [t for t in live if t not in basic]
        if len(simple) == 1:
            yield simple[0], rivals, used
            return
        if len(used) >= 3:
            return

        def score(x):
            sizes = Counter(forge.value(t, x) for t in simple).values()
            return max(sizes), sum(k*k for k in sizes)

        old = min(choices, key=score)
        x = r56.question(forge.value, simple, rivals, old, pair, Counter(), "guard")
        if len(used) == 2:
            x = r62.separate(forge.value, live, x, pair, Counter(), extend=True)
        if x in used or x in held:
            raise ValueError("Повтор или раскрытие контроля")
        for group in study.split(forge, live, x).values():
            yield from visit(group, used + (x,))

    for start in openings:
        if start in held:
            raise ValueError("Открыт контроль")
        for group in study.split(forge, trees, start).values():
            yield from visit(group, (start,))


def probes(n, pair, compact):
    if compact:
        yield from r55.probes(n)[1 << n:]
    yield from pair
    for row in pair:
        yield from r56.neighbours(row)
    yield from r62.combined(pair)


def choose(value, live, choices, occupied, stats):
    """Не получает ни верное правило, ни один из контрольных ответов."""
    for x in choices:
        if x in occupied:
            continue
        stats["rows"] += 1
        seen = {}
        for rule in live:
            y = value(rule, x)
            stats["forecasts"] += 1
            if y in seen:
                break
            seen[y] = rule
        else:
            return x, seen
    return None, {}


def run(forge, n, trees, pair, openings):
    keys = {t: engine.signature(t) for t in trees}
    if len(set(keys.values())) != len(trees):
        raise ValueError("Дублирование цели")
    held = tuple(x[:n] for x in study.HELD)
    plans = {label: tuple(dict.fromkeys(probes(n, pair, small)))
             for label, small in (("normal", False), ("small", True), ("both", True))}
    reports = {label: Counter() for label in plans}
    totals = Counter()
    for simple, rivals, used in collisions(forge, trees, n, pair, openings):
        live = [simple] + rivals
        _, control = r56.contrast(forge.value, simple, rivals, pair, Counter())
        if control in used or control in held:
            raise ValueError("Занятая контрольная строка")

        def truth(t, x):
            return study.evaluate(keys[t], x)

        for t in rivals:
            if not all(truth(t, x) == truth(simple, x) for x in used):
                raise ValueError("Расхождение на открытых строках")
        wrong = [t for t in rivals if truth(t, control) != truth(simple, control)]
        totals["groups"] += 1
        totals["wrong"] += len(rivals)
        totals["missed"] += len(rivals)-len(wrong)
        totals["retyped"] += len(used)*len(wrong)
        # R55. Ручной ввод тех же строк с разрешённым повтором.
        def score(x):
            sizes = Counter(forge.value(t, x) for t in live).values()
            return len(sizes) == 1, sum(size for size in sizes if size > 1)
        manual = min(pair, key=score)
        totals["manual_forecasts"] += len(pair)*len(live)
        totals["first_reused"] += len(wrong) if manual == control else 0
        for label, choices in plans.items():
            log = reports[label]
            reserved = {control, *used}
            if label == "both":
                reserved.update(pair)
            x, predicted = choose(forge.value, live, choices, reserved, log)
            if x is None:
                log["stopped"] += len(wrong)
                continue
            if x in reserved or x in held:
                raise ValueError("Повтор занятого входа")
            # Опечатка только в контроле у верного простого правила.
            if predicted.get(truth(simple, x)) != simple:
                raise ValueError("Прежнее правило необоснованно снято")
            log["simple"] += 1
            for t in wrong:
                answer = truth(t, x)
                selected = predicted.get(answer)
                if selected != t:
                    raise ValueError("Чужая формула")
                check = held[0]
                correct = truth(t, check)
                if not forge.fits(selected, check, correct) or forge.fits(selected, check, correct+1):
                    raise ValueError("Проверка принятия или отказа не прошла")
                log["recovered"] += 1
                log["max_input"] = max(log["max_input"], max(x))
                log["max_answer"] = max(log["max_answer"], abs(answer))
                log["small"] += int(max(x) <= 7)
                log["abs_sum"] += abs(answer)
    return dict(totals=totals, **reports)


def main():
    parser = argparse.ArgumentParser()
    args = parser.add_mutually_exclusive_group(required=True)
    args.add_argument("--starts", action="store_true")
    args.add_argument("--forge", type=Path)
    options = parser.parse_args()
    forge = study.load_forge(options.forge) if options.forge else None
    for n in (3, 4):
        if forge:
            trees = engine.catalogue(forge, n)
            prepared = engine.prepare_pair(forge, n, trees, positive_examples=True)
            pair = tuple(map(tuple, prepared.inputs))
        for label, rows in starts(n).items():
            if forge:
                print(json.dumps(dict(n=n, label=label, **run(forge, n, trees, pair, rows))), flush=True)
            else:
                print(n, label, *(",".join(map(str, row)) for row in rows))


if __name__ == "__main__":
    main()
