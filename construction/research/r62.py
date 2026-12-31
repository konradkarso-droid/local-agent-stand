"""R62. Есть ли полное разделение на втором уточнении?"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import engine, study
from construction.research import r55, r56


def separate(value, live, current, pair, cost):
    choices = dict.fromkeys((current, *pair, *(x for row in pair for x in r56.neighbours(row))))
    for row in choices:
        cost["rows"] += 1
        seen = set()
        for rule in live:
            y = value(rule, row)
            cost["forecasts"] += 1
            if y in seen:
                break
            seen.add(y)
        else:
            return row
    cost["fallback"] += 1
    return current


def run(forge, n, trees, pair, starts):
    basic = set(forge.rules(n))
    keys = {t: engine.signature(t) for t in trees}
    held = {x[:n] for x in study.HELD}
    probes = r55.probes(n)
    cost = Counter()

    def ask(live):
        simple = [t for t in live if t in basic]
        if len(simple) < 2:
            return None
        def score(x):
            sizes = Counter(forge.value(t, x) for t in simple).values()
            return max(sizes), sum(k*k for k in sizes)
        rivals = [t for t in live if t not in basic]
        return r56.question(forge.value, simple, rivals, min(probes, key=score), pair, Counter(), "guard")

    def late(group, row):
        answers = {}
        for t in group:
            y = study.evaluate(keys[t], row)
            if y != forge.value(t, row):
                raise ValueError("Разошлись прогнозы")
            answers.setdefault(y, []).append(t)
        return {t for part in answers.values() if len(part) > 1 and not any(t in basic for t in part)
                for t in part}

    for start in starts:
        for initial in study.split(forge, trees, start).values():
            first = ask(initial)
            if first is None:
                continue
            for live in study.split(forge, initial, first).values():
                old = ask(live)
                if old is None or all(t in basic for t in live):
                    continue
                cost["branches"] += 1
                cost["targets"] += len(live)
                new = separate(forge.value, live, old, pair, cost)
                if new in held or new in (start, first):
                    raise ValueError("Раскрыт контроль или повторён вход")
                if old != new:
                    cost["changed"] += 1
                    if len({study.evaluate(keys[t], new) for t in live}) != len(live):
                        raise ValueError("Нет полного разделения")
                before, after = late(live, old), late(live, new)
                cost["before"] += len(before)
                cost["after"] += len(after)
                cost["lost"] += len(after - before)
    return cost


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--forge", type=Path, required=True)
    forge = study.load_forge(parser.parse_args().forge)
    for n in (3, 4):
        trees = engine.catalogue(forge, n)
        prepared = engine.prepare_pair(forge, n, trees, positive_examples=True)
        pair = tuple(map(tuple, prepared.inputs))
        for label, rows in r56.starts(n).items():
            print(json.dumps(dict(n=n, label=label, **run(forge, n, trees, pair, rows))), flush=True)


if __name__ == "__main__":
    main()
