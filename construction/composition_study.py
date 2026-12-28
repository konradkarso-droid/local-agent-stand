"""Одинаковые задачи и бюджет, разные стратегии поиска границ функций."""
import argparse
from collections import Counter
import json
from math import isqrt
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import composition_examples as tests
from construction import composition as build, nested, nested_study as lab, study


def attempt(ws, task, **options):
    n, target = task
    log, checks = [], []

    def ask(x):
        if checks or x in log:
            raise ValueError("Повтор или утечка контроля")
        log.append(x)
        return target(*x)

    def verify(used):
        if used != tuple(log) or checks:
            raise ValueError("Расхождение журнала")
        checks.extend(tests.controls(n, used))
        return [(x, target(*x)) for x in checks]

    result = build.solve(ws, n, ask, verify, **options)
    if result["questions"] != log:
        raise ValueError("Пропущенные обращения")
    return result, checks


def expected(spec, reference):
    """Проверка по независимой спецификации после выбора границ."""
    terms, changes = [], []
    for slots, i, k, m, low, high in spec:
        for factors, value in reference[i]:
            terms.append((tuple(sorted(slots[j] for j in factors)), value))
        if not low and not high:
            continue
        (op, a, b), axis = tests.tasks.SHAPES[i - 1]
        a, b = slots[a], slots[b]
        if op != "-" and b < a:
            a, b = b, a
        if a == b:
            k = (isqrt(k - 1) + 1)**2
        j, threshold, upper = (-1, None, 0) if low == high else (slots[axis], m, high)
        changes.append((op, a, b, k, j, threshold, low, upper))
    return tuple(sorted(terms)), tuple(sorted(changes))


def compare(r, spec, reference):
    if r["status"] != "candidate":
        return r["status"]
    if build.signature(r["calls"]) != expected(spec, reference):
        return "mismatch"
    original = {tuple(sorted(block[0])) for block in spec}
    return "same" if {c.slots for c in r["calls"]} == original else "equivalent"


def trial(ws, spec, mode):
    hints = {"one": 1, "sketch": 16}.get(mode, 0)
    answers = []

    def relation(i, j):
        answer = any(i in slots and j in slots for slots, *_ in spec)
        answers.append((i, j, answer))
        return answer

    r, checks = attempt(ws, tests.target(spec), mode="peaks" if hints else mode,
                        hints=hints, relation=relation if hints else None)
    return r, checks, answers


def report(ws, reference, label, cases, mode, stream):
    nested.proposal.cache_clear()
    counts, costs = Counter(), Counter()
    for spec in cases:
        r, checks, answers = trial(ws, spec, mode)
        result = compare(r, spec, reference)
        q = len(r["questions"])
        counts.update(cases=1, questions=q, controls=len(checks))
        counts["max"] = max(q, counts["max"])
        counts[result] += 1
        if result in ("same", "equivalent"):
            counts["right"] += 1
            counts["by100"] += int(q <= 100)
            counts["unique_same"] += int(result == "same" and len(r["alternatives"]) == 1)
        counts["with_hints"] += int(bool(answers))
        counts["most_hints"] = max(counts["most_hints"], len(answers))
        costs.update(r["costs"])
        if stream:
            print(json.dumps(dict(series=label, mode=mode, spec=spec, outcome=result,
                                  groups=[c.slots for c in r.get("calls", ())], costs=r["costs"],
                                  questions=r["questions"], checks=checks, hints=answers)), file=stream)
    print(json.dumps(dict(series=label, mode=mode, totals=counts, costs=costs)), flush=True)


def experiment(forge, stream=None):
    ws = lab.workshop_set(forge)
    reference = lab.references(ws)
    for name, specs in (("demo", tests.DEMO), ("old", tests.singles()), ("plain", tests.singles(0, 0)),
                        ("varied", tests.cases(441, 32)), ("fresh", tests.cases(113, 16)),
                        ("holdout", tests.cases(904, 32)),
                        ("repeat", map(tests.repeat, tests.cases(254, 16)))):
        cases = tuple(specs)
        modes = ("peaks", "one", "sketch")
        if name == "varied":
            modes = ("ordered", "zero", "pairs", "active") + modes
        if name in ("old", "plain"):
            modes = ("peaks",)
        for mode in modes:
            report(ws, reference, name, cases, mode, stream)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--log", type=Path)
    args = parser.parse_args()
    forge = study.load_forge(args.forge)
    if args.log:
        with args.log.open("x", encoding="utf-8") as output:
            experiment(forge, output)
    else:
        experiment(forge)
