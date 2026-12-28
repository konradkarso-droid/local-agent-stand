"""R02. Общая ошибка источника и независимые проверки границы квадратной панели."""
import argparse
from collections import Counter
from dataclasses import dataclass
from itertools import product
import json
from math import isqrt
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import nested_study, process, process_study as lab, study

CASES = tuple(product(range(2, 10), (21, 39, 61, 88)))
SCENARIOS = ("clean", "flip", "missing_flag", "missing_check", "stale", "shared_clean",
             "shared_fault", "independent")
CURRENT = 2


@dataclass(frozen=True)
class Source:
    origin: str
    revision: int
    answer: object


def review(ws, result, used, first, second, third, policy):
    """Проверка уже принятой программы. Из сведений об источнике нужны корень и редакция."""
    if result["status"] != "candidate":
        return result["status"], []
    if first.revision != CURRENT or second.revision != CURRENT:
        return "revision", []
    if not first.origin or not second.origin:
        return "unknown", []
    shared = first.origin == second.origin
    if policy == "strict":
        return ("shared" if shared else "candidate"), []
    if policy not in ("repeat", "checked"):
        raise ValueError(policy)
    source = second
    if policy == "checked" and shared:
        if (third is None or not third.origin or third.origin == first.origin
                or third.revision != CURRENT):
            return "unknown", []
        source = third
    plan = result["plan"]
    if plan.piece != ("*", 0, 0) or plan.axis != 1:
        return "unsupported", []
    # Обе точки определяет только предложенная программа. Доставку выбираем
    # свободно, чтобы не повторить вход с любой из первых двух досок.
    held = []
    side = isqrt(plan.outer)
    for a in (side - 1, side):
        row = next((a, plan.inner, c) for c in range(101) if (a, plan.inner, c) not in used)
        actual = source.answer(row)
        held.append((row, actual))
        if not ws.forge.int32(actual):
            return "unanswered", held
        if actual != ws.forge.value(plan.root, row) + plan.adjustment(row):
            return "boundary", held
    return "candidate", held


def quote(side, price):
    """Отдельная реализация расчёта по минимальной стороне, без масок и дерева Кузницы."""
    def answer(row):
        a, b, c = row
        amount = b * a ** 2 + c
        return amount - 4 if abs(a) >= side and b >= price else amount
    return answer


def sources(side, price, scenario):
    if scenario not in SCENARIOS:
        raise ValueError(scenario)
    offset = 1 if price < 50 else -1
    reported = side + offset if scenario in ("shared_fault", "independent") else side
    source = lab.samples.reader(7, reported ** 2, price, 0)
    changed = False

    def read(row, channel):
        nonlocal changed
        value, flag = source(row, channel)
        if channel == "both" and not changed:
            changed = True
            if scenario == "flip":
                flag = not flag
            elif scenario == "missing_flag":
                flag = None
        return value, flag

    first = Source("sample", CURRENT, read)
    if scenario in ("shared_clean", "shared_fault"):
        second = Source("sample", CURRENT, lambda row: source(row, "result")[0])
    elif scenario == "stale":
        second = Source("tariff", CURRENT - 1, quote(side - 1, price))
    elif scenario == "missing_check":
        second = Source("tariff", CURRENT, lambda row: None)
    else:
        second = Source("tariff", CURRENT, quote(side, price))
    # При разных источниках используем сам независимый контроль. При общем
    # происхождении открываем третий канал, отдельно от двух копий образца.
    return first, second, Source("tariff", CURRENT, quote(side, price))


def trial(ws, first, second, third):
    used = set()
    controls = []

    def read(row, channel):
        if row in used or controls:
            raise RuntimeError("Повтор или возврат к поиску")
        used.add(row)
        return first.answer(row, channel)

    def check(row):
        if row in used:
            raise RuntimeError("Повтор контроля")
        used.add(row)
        controls.append(row)
        return second.answer(row)

    result = process.solve(ws, read, check, mode="paired", budget=20)
    if len(result["history"]) > 21 or len(controls) > 6:
        raise RuntimeError("Нарушен бюджет")
    reviews = {policy: review(ws, result, used, first, second, third, policy)
               for policy in ("strict", "repeat", "checked")}
    return result, controls, reviews


def experiment(ws, reference, scenario):
    totals = Counter()
    outcomes = {policy: Counter() for policy in ("raw", "strict", "repeat", "checked")}
    for side, price in CASES:
        result, controls, reviews = trial(ws, *sources(side, price, scenario))
        # Эталон появляется только после всех решений.
        truth = nested_study.compare(result, 7, (side ** 2, price, 0, -4), reference)
        costs = result["costs"]
        totals.update(search=len(result["history"]) - 1, controls=len(controls),
                      forecasts=costs["groups"], check_forecasts=costs.get("check_groups", 0))
        reviews["raw"] = result["status"], []
        for mode, (status, held) in reviews.items():
            outcomes[mode][truth if status == "candidate" else status] += 1
            if status != "candidate" and truth == "right":
                outcomes[mode]["refused_right"] += 1
            outcomes[mode]["extra"] += len(held)
    return dict(scenario=scenario, tasks=len(CASES), **totals, **outcomes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    args = parser.parse_args()
    ws = nested_study.workshop_set(study.load_forge(args.forge))
    reference = nested_study.references(ws)[7]
    for scenario in SCENARIOS:
        print(json.dumps(experiment(ws[3], reference, scenario)), flush=True)
