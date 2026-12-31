"""R55. Сравнение маршрутов на одних и тех же открытых ответах."""
import argparse
from collections import Counter
from itertools import permutations
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import engine, study
from construction.research import protected_questions as r39
from construction.research.number_questions import Node

MODES = ("window", "retry", "explicit", "guard")


def probes(n):
    # Порядок при равенстве оценок как в WindowsRules.kt, младший бит первый.
    return tuple(tuple((bits >> i) & 1 for i in range(n)) for bits in range(1 << n)) + tuple(
        permutations((2, 3, 5, 7)[:n]))


def openings(n):
    rng = Random(5501)
    fresh = tuple(tuple(rng.sample(range(1, 20), n)) for _ in range(8))
    return {"F29": tuple(row[:n] for row in study.STARTS + study.EXTRA), "next": fresh}


def planner(value, basic, ordinary, pair, mode, work):
    """После первого ответа доступны лишь согласные версии. Контроль не передаётся."""
    if mode not in MODES:
        raise ValueError(mode)
    columns = {}

    def split(group, x):
        buckets = {}
        cache = columns.setdefault(x, {})
        for model in group:
            work["visits"] += 1
            if model not in cache:
                cache[model] = value(model, x)
                work["forecasts"] += 1
            buckets.setdefault(cache[model], []).append(model)
        return tuple((v, tuple(g)) for v, g in buckets.items())

    def ask(group, wide):
        def score(row):
            sizes = [len(g) for _, g in split(group, row)]
            if wide:
                return len(sizes) == 1, sum(k for k in sizes if k > 1)
            return max(sizes), sum(k*k for k in sizes)
        x = min(pair if wide else ordinary, key=score)
        if len(split(group, x)) <= 1:
            raise ValueError("Нет различающего вопроса")
        return x

    def plain(group, left):
        if len(group) < 2 or not left:
            return Node(group)
        row = ask(group, False)
        return Node(group, row, tuple((y, plain(g, left-1)) for y, g in split(group, row)))

    def route(group, left, initial, expanded=False):
        old = tuple(t for t in group if t in basic)
        if mode == "guard" and initial and old:
            base = plain(old, left)
            choices = pair if base.point is None else tuple(dict.fromkeys((*pair, base.point)))
            due = r39.deadlines(base)
            result = r39.search(group, choices, split, left, due, work, None)
            if result is not None:
                work["proved"] += 1
                return result
            work["fallback"] += 1
        wide = expanded or mode == "explicit" or (not old and (initial or mode != "window"))
        live = group if wide else old
        if len(live) < 2 or not left:
            return Node(live)
        row = ask(live, wide)
        # Для всех возможных ответов строим продолжение, в том числе
        # остановку обычного окна, если все прежние варианты исключены.
        return Node(live, row, tuple((y, route(g, left-1, False, wide)) for y, g in split(group, row)))
    return lambda group: route(group, 2, True)


def outcomes(tree, keys, opening, held):
    """Эталон отвечает по коэффициентам. Даже правильное число не доказывает тождество."""
    def walk(node, targets, used):
        if node.point is None:
            chosen = keys[node.models[0]] if len(node.models) == 1 else None
            for key in targets:
                status = "open" if chosen is None else ("right" if key == chosen else "wrong")
                same = lambda x: study.evaluate(chosen, x) == study.evaluate(key, x)
                weak = (1,)*len(opening)
                yield key, (status, len(used)-1, status == "wrong" and all(map(same, held)),
                            status == "wrong" and weak not in used and same(weak))
            return
        if node.point in used or node.point in held or len(used) > 2:
            raise ValueError("Повтор, утечка контроля или превышен лимит")
        branches = {}
        for key in targets:
            branches.setdefault(study.evaluate(key, node.point), []).append(key)
        children = dict(node.branches)
        for y, cases in branches.items():
            yield from walk(children[y], cases, used | {node.point})
    return walk(tree, tuple(keys.values()), {opening})


def run(forge, n, trees, pair, starts):
    basic = set(forge.rules(n))
    if not basic <= set(trees):
        raise ValueError("Потерян исходный каталог")
    signatures = {t: engine.signature(t) for t in trees}
    if len(set(signatures.values())) != len(trees):
        raise ValueError("Неразличимые представители")
    old_keys = {signatures[t] for t in basic}
    held = tuple(x[:n] for x in study.HELD)
    reports = {m: {"old": Counter(), "new": Counter(), "work": Counter()} for m in MODES}
    for start in starts:
        if start in held:
            raise ValueError("Открыт контроль")
        groups = study.split(forge, trees, start)
        baseline = {}
        for mode, report in reports.items():
            plan = planner(forge.value, basic, probes(n), pair, mode, report["work"])
            found = {}
            for y, group in groups.items():
                keys = {t: signatures[t] for t in group}
                if not all(study.evaluate(key, start) == y for key in keys.values()):
                    raise ValueError("Не совпал первый ответ")
                found.update(outcomes(plan(tuple(group)), keys, start, held))
            if len(found) != len(trees):
                raise ValueError("Потеряны задания")
            if mode == "window":
                baseline = found
            for key, (status, count, passed, weak) in found.items():
                stats = report["old" if key in old_keys else "new"]
                stats[status] += 1
                stats["questions"] += count
                stats["missed"] += int(passed)
                stats["weak"] += int(weak)
                if baseline[key][0] == "right":
                    stats["lost"] += int(status != "right")
                    stats["later"] += int(status == "right" and count > baseline[key][1])
    return reports


def compare(rows, measurements):
    """Сверить итоговые счётчики окна, отдельно вернуть цену различающего контроля."""
    pending = {(str(m["n"]), m["set"], str(i)): (m["results"], group)
               for m in measurements for i, group in enumerate(("old", "new"))}
    counts = Counter()
    for line in rows:
        n, label, category, *values = line.split()
        report, key = pending.pop((n, label, category))
        numbers = list(map(int, values))
        stats = report["window"][key]
        expected = [stats.get(k, 0) for k in ("right", "wrong", "open", "weak", "questions")]
        if (len(numbers) != 8 or numbers[:5] != expected or sum(numbers[5:7]) != expected[1]
                or numbers[-1] != report["explicit"][key]["right"]):
            raise ValueError(f"{n} {label} {key} — не совпали результаты окна")
        counts["first"] += numbers[5]
        counts["second"] += numbers[6]
    if pending:
        raise ValueError("Неполный протокол окна")
    return counts


def main():
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--starts", action="store_true")
    mode.add_argument("--forge", type=Path)
    mode.add_argument("--compare", type=Path, nargs=2, metavar=("RESULTS", "WINDOW"))
    args = parser.parse_args()
    if args.starts:
        for n in (3, 4):
            for name, rows in openings(n).items():
                print(n, name, *(",".join(map(str, row)) for row in rows))
        return
    if args.compare:
        data, window = (file.read_text(encoding="utf-8").splitlines() for file in args.compare)
        print(dict(compare(window, map(json.loads, data))))
        return
    forge = study.load_forge(args.forge)
    for n in (3, 4):
        trees = engine.catalogue(forge, n)
        pair = engine.prepare_pair(forge, n, trees, positive_examples=True).inputs
        for label, starts in openings(n).items():
            print(json.dumps({"n": n, "set": label, "pair": pair,
                              "results": run(forge, n, trees, pair, starts)}), flush=True)


if __name__ == "__main__":
    main()
