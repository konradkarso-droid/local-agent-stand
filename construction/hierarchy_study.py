"""Сравнение полного и выборочного восстановления дерева вызовов."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import hierarchy_examples as tests
from construction import composition, composition_study, hierarchy, nested, nested_study, study


def attempt(ws, spec, mode="active", budget=4096, hidden=None):
    n, fn = tests.target(spec, hidden=hidden)
    asked, checks = [], []

    def ask(x):
        if checks:
            raise ValueError("Использован ответ контроля")
        asked.append(x)
        return fn(*x)

    def verify(used, proposed):
        if used != tuple(asked) or checks:
            raise ValueError("История изменилась")
        ordinary = tests.items.controls(n, used + proposed)
        checks.extend([*proposed, *ordinary[:4-len(proposed)], ordinary[-1]])
        return [(x, fn(*x)) for x in checks]

    sketch = [job[0] for job in spec[0]] if mode == "sketch" else None
    r = hierarchy.solve(ws, n, ask, verify, dense=mode == "dense", budget=budget, sketch=sketch,
                        recover=mode != "strong", substitutes=mode != "extremes", alternate=mode != "ordinary")
    if asked != r["questions"] or len(set(asked)) != len(asked):
        raise ValueError("Повтор или пропуск запроса")
    return r, checks


def compare(result, spec, reference):
    """Сверяем дерево, все границы, привязки и коэффициенты после поиска.
    Разрешена перестановка детей с одновременной перестановкой порогов."""
    if result["status"] != "candidate":
        return result["status"]
    jobs, tree = spec

    def matches(node, target):
        if type(target) is int:
            job = jobs[target]
            return (isinstance(node, composition.Call) and node.slots == tuple(sorted(job[0]))
                    and composition.signature([node]) == composition_study.expected([job], reference))
        if not isinstance(node, hierarchy.Module):
            return False
        l, r, (k, m, d) = target
        link = node.rule
        return link.amount == d and (
            ((link.first, link.second) == (k, m) and matches(node.left, l) and matches(node.right, r))
            or ((link.first, link.second) == (m, k) and matches(node.left, r) and matches(node.right, l)))

    return "right" if matches(result["root"], tree) else "mismatch"


def report(ws, reference, cases, count, label, mode, stream):
    nested.proposal.cache_clear()
    stats, costs = Counter(), Counter()
    for spec in cases:
        hidden = None
        if label == "excluded":
            # По очереди исключаем позиции в левой половине.
            hidden = stats["cases"] % (count // 2)
        r, checks = attempt(ws, spec, mode, hidden=hidden)
        if hidden is not None:
            outcome = "false_pass" if r["status"] == "candidate" else r["status"]
        else:
            outcome = compare(r, spec, reference)
        q = len(r["questions"])
        stats.update(cases=1, questions=q, controls=len(checks))
        stats["max"] = max(stats["max"], q)
        stats[outcome] += 1
        stats["by512"] += int(outcome == "right" and q <= 512)
        costs.update(r["costs"])
        if stream:
            print(json.dumps(dict(series=label, mode=mode, size=count, spec=spec, outcome=outcome,
                                  questions=q, checks=len(checks), costs=r["costs"], hidden=hidden)), file=stream)
    print(json.dumps(dict(series=label, mode=mode, size=count, totals=stats, costs=costs)), flush=True)


def experiment(forge, stream=None):
    ws = nested_study.workshop_set(forge)
    reference = nested_study.references(ws)
    report(ws, reference, tests.DEMO, 0, "demo", "active", stream)
    for count in (2, 4, 8, 16):
        pairs = tuple(tests.cases(count, 171+count, 12))
        for mode in ("active", "dense"):
            report(ws, reference, pairs, count, "size", mode, stream)
    for count in (3, 5, 7, 12, 16):
        report(ws, reference, tests.cases(count, 659+count, 12, shared=True),
               count, "identical", "active", stream)
    for count in (4, 8):
        cases = tuple(tests.cases(count, 127+count, 24, wide=True))
        for mode in ("strong", "extremes", "active", "sketch"):
            report(ws, reference, cases, count, "all_shapes", mode, stream)
    for count in (4, 8, 16):
        report(ws, reference, tests.cases(count, 3232+count, 24, wide=True),
               count, "fresh", "active", stream)
    for count in (4, 8):
        cases = tuple(tests.cases(count, 883+count, 48, shape="balanced"))
        for mode in ("ordinary", "active"):
            report(ws, reference, cases, count, "excluded", mode, stream)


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
