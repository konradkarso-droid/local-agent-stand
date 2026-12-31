"""R62–63. Есть ли полное разделение на втором уточнении?"""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import engine, study
from construction.research import r55, r56


def combined(pair):
    for k in range(1, 6):
        for a, b in (pair, pair[::-1]):
            x = tuple(u + k*v for u, v in zip(a, b))
            if all(1 <= i <= 100 for i in x):
                yield x


def separate(value, live, current, pair, cost, extend=False):
    choices = dict.fromkeys((current, *pair, *(x for row in pair for x in r56.neighbours(row))))
    if extend:
        choices.update(dict.fromkeys(combined(pair)))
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
    cost, extended = Counter(), Counter()
    example = None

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
        if start in held:
            raise ValueError("Открыт контроль")
        for initial in study.split(forge, trees, start).values():
            first = ask(initial)
            if first is None:
                continue
            if first == start or first in held:
                raise ValueError("Недопустимый первый вопрос")
            for live in study.split(forge, initial, first).values():
                old = ask(live)
                if old is None or all(t in basic for t in live):
                    continue
                cost["branches"] += 1
                cost["targets"] += len(live)
                before = late(live, old)
                prior = study.split(forge, live, old)
                wrong = sum(len(part)-1 for part in prior.values() if sum(t in basic for t in part) == 1)
                for stats, extend in ((cost, False), (extended, True)):
                    new = separate(forge.value, live, old, pair, stats, extend)
                    if new in held or new in (start, first):
                        raise ValueError("Раскрыт контроль или повторён вход")
                    if old != new:
                        if extend and new in combined(pair) and example is None:
                            example = [start, forge.value(live[0], start), first,
                                       forge.value(live[0], first), old, new, len(live)]
                        stats["changed"] += 1
                        stats["avoided_wrong"] += wrong
                        if len({study.evaluate(keys[t], new) for t in live}) != len(live):
                            raise ValueError("Нет полного разделения")
                    after = late(live, new)
                    stats["before"] += len(before)
                    stats["after"] += len(after)
                    stats["lost"] += len(after - before)
    return dict(base=cost, extended=extended, example=example)


def series(n):
    rng = Random(6301)
    fresh = tuple(tuple(rng.randint(-3, 3) for _ in range(n)) for _ in range(8))
    return dict(r56.starts(n), fresh=fresh)


def compare(records, window):
    expected = {(n, name, phase) for n in (3, 4) for name in series(n)
                for phase in ("before", "after")}
    observed = {}
    for line in window:
        size, label, *values = line.split()
        name, phase = label.rsplit("-", 1)
        key = int(size), name, phase
        if key not in expected or key in observed or len(values) != 7:
            raise ValueError("Лишняя, повторная или повреждённая строка окна")
        observed[key] = tuple(map(int, values))
    if observed.keys() != expected:
        raise ValueError("Неполный протокол окна")
    totals = Counter()
    for r in records:
        n, name = r["n"], r["label"]
        before = observed.pop((n, name, "before"))
        after = observed.pop((n, name, "after"))
        data = Counter(r["extended"])
        if data["lost"] or before[:5] != after[:5] or after[4] != 0:
            raise ValueError("Изменились прежние решения или пропущена ошибка контроля")
        if before[2]-before[5] != data["before"] or after[2]-after[5] != data["after"]:
            raise ValueError("Не совпало число опозданий")
        if after[6] > before[6]:
            raise ValueError("Выросло число вопросов при возврате")
        totals.update(targets=sum(after[:3]), disputes=after[2], late=after[2]-after[5],
                      recovered=after[5]-before[5])
    if observed:
        raise ValueError("Неполный расчёт")
    return dict(totals)


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--forge", type=Path)
    group.add_argument("--starts", action="store_true")
    group.add_argument("--compare", type=Path, nargs=2, metavar=("RESULTS", "WINDOW"))
    args = parser.parse_args()
    if args.compare:
        data, window = (file.read_text(encoding="utf-8").splitlines() for file in args.compare)
        print(compare(map(json.loads, data), window))
        return
    forge = study.load_forge(args.forge) if args.forge else None
    for n in (3, 4):
        if forge:
            trees = engine.catalogue(forge, n)
            prepared = engine.prepare_pair(forge, n, trees, positive_examples=True)
            pair = tuple(map(tuple, prepared.inputs))
        for label, rows in series(n).items():
            if forge:
                print(json.dumps(dict(n=n, label=label, **run(forge, n, trees, pair, rows))), flush=True)
            else:
                print(n, label, *(",".join(map(str, row)) for row in rows))


if __name__ == "__main__":
    main()
