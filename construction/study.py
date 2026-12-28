"""Сравнение вопросов. Никаких записей в рабочий каталог Александра."""
import argparse
from collections import Counter, defaultdict
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import forge_setup
from construction import engine

# Четыре начала из tests/WindowsProbe.kt и отдельная серия.
STARTS = ((1, 1, 1, 1), (1, 2, 0, 1), (4, 2, 3, 1), (2, -1, 2, 0))
EXTRA = ((0, 0, 0, 0), (3, -5, 3, -5), (6, 0, 4, -3), (8, 9, 10, 11))
HELD = ((-7, 11, 13, -17), (91, -37, 83, -12), (-100, 0, 100, -1))


def load_forge(path):
    root = path.resolve(strict=True)
    forge_setup.verify_sources(root)
    sys.path.insert(0, str(root / forge_setup.DESKTOP))
    import program_build
    return program_build


def evaluate(key, x):
    # Проверяющий считает уже раскрытое выражение, без обхода дерева Кузницы.
    total = 0
    for factors, coefficient in key:
        for i in factors:
            coefficient *= x[i]
        total += coefficient
    return total


def split(forge, candidates, x):
    groups = defaultdict(list)
    for tree in candidates:
        y = forge.value(tree, x)
        if not forge.fits(tree, x, y) or forge.fits(tree, x, y + 1):
            raise ValueError("Разошлись доски проверки")
        groups[y].append(tree)
    return groups


def replay(forge, size, opening, universe, targets, strategy, limit, adapt=False):
    """Один и тот же открытый диалог проигрываем один раз для всех его продолжений."""
    results = {}
    actual = 0
    held = {x[:size] for x in HELD}

    def observe(live, truths, x, history, spend, lookups):
        nonlocal actual
        if x in history or x in held:
            raise ValueError("Повтор или утечка контроля")
        answers = split(forge, live, x)
        paths = defaultdict(list)
        for key in truths:
            paths[evaluate(key, x)].append(key)
        for y, cases in paths.items():
            group = answers.get(y, ())
            spend_here = 0
            reads = lookups
            if len(group) == 1:
                terminal = engine.signature(group[0])
            elif not group or len(history) == limit:
                terminal = "none" if not group else "limit"
            else:
                used = history | {x}
                if isinstance(strategy, engine.Pair):
                    if adapt and not set(strategy.inputs).intersection(used):
                        reads += 2 * len(group)
                    query = strategy.next(used, group if adapt else None)
                else:
                    decision = engine.choose(forge, size, group, used, strategy=strategy)
                    query, spend_here = decision.inputs, decision.forecasts
                    actual += spend_here
                if query:
                    observe(group, cases, query, used, spend + spend_here, reads)
                    continue
                terminal = "tie"
            for key in cases:
                outcome = terminal
                if isinstance(terminal, tuple):
                    accepted = all(forge.value(group[0], row) == evaluate(key, row) for row in held)
                    if terminal == key and not accepted:
                        raise ValueError("Ошибка расчёта на контроле")
                    outcome = "right" if terminal == key else ("false_pass" if accepted else "veto")
                results[key] = (outcome, len(history), spend + spend_here, reads)

    observe(universe, targets, opening, set(), 0, 0)
    return results, actual


def benchmark(forge, size, trees, starts, pair, limit=2):
    original = forge.rules(size)
    keys = [engine.signature(t) for t in trees]
    if len(set(keys)) != len(keys) or tuple(original) != trees[:len(original)]:
        raise ValueError("Изменились старые классы формул")
    old = set(keys[:len(original)])
    report = {}
    modes = [("base", original, "ordinary"), ("wide", trees, "ordinary"), ("mixed", trees, "mixed"),
             ("pair", trees, pair), ("adaptive", trees, pair)]
    for name, candidates, strategy in modes:
        stats = {"old": Counter(), "new": Counter()}
        count = 0
        for start in starts:
            result, actual = replay(forge, size, start[:size], candidates, keys, strategy, limit,
                                    adapt=name == "adaptive")
            count += actual
            for key in keys:
                outcome, questions, spend, reads = result[key]
                row = stats["old" if key in old else "new"]
                row.update(cases=1, questions=questions, forecasts=spend, lookups=reads)
                row[outcome] += 1
                if outcome == "right":
                    row["after" + str(questions)] += 1
        report[name] = dict(stats, shared_forecasts=count)
    return report


def audit(forge, size, trees):
    """Цена отдельного контроля не входит в прогноз. Никаких подсказок в поиск."""
    grid = tuple(product((-1, 0, 1), repeat=size))
    binary = [i for i, x in enumerate(grid) if -1 not in x]
    coarse, fine = set(), set()
    for tree in trees:
        key = engine.signature(tree)
        row = tuple(forge.value(tree, x) for x in grid)
        if any(evaluate(key, x) != y for x, y in zip(grid, row, strict=True)):
            raise ValueError("Разошлись дерево и коэффициенты")
        fine.add(row)
        coarse.add(tuple(row[i] for i in binary))
    if len(fine) != len(trees):
        raise ValueError("Остались повторы в каталоге")
    return dict(binary=len(coarse), ternary=len(fine), checks=len(trees) * len(grid))


def run(forge):
    for size in (3, 4):
        trees = engine.catalogue(forge, size)
        pair = engine.prepare_pair(forge, size, trees)
        prep = dict(inputs=pair.inputs, forecasts=pair.forecasts, comparisons=pair.comparisons)
        print(json.dumps(dict(size=size, preparation=prep, audit=audit(forge, size, trees))), flush=True)
        for label, inputs in (("original", STARTS), ("extra", EXTRA)):
            print(json.dumps(dict(size=size, rules=len(trees), series=label,
                                  results=benchmark(forge, size, trees, inputs, pair))), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    run(load_forge(parser.parse_args().forge))
