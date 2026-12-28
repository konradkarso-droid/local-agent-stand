"""Испытание восстановления общих зависимостей без разметки входов."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import shared_examples as tests
from construction import composition, composition_study, hierarchy, nested, nested_study, study


def attempt(ws, spec, mode="active", *, budget=4096, exclusive=False, retain_probes=False):
    n, fn = tests.target(spec, exclusive=exclusive)
    asked, checks = [], []

    def ask(x):
        if checks:
            raise ValueError("Использован ответ контроля")
        asked.append(x)
        return fn(*x)

    def verify(used, proposed):
        if used != tuple(asked) or checks:
            raise ValueError("История изменилась")
        ordinary = tests.trees.items.controls(n, used + proposed)
        checks.extend([*proposed, *ordinary[:4-len(proposed)], ordinary[-1]])
        return [(x, fn(*x)) for x in checks]

    result = hierarchy.solve(ws, n, ask, verify, budget=budget,
                             alternate=mode != "ordinary", retain_probes=retain_probes,
                             network="active" if mode == "ordinary" else mode)
    if asked != result["questions"] or len(set(asked)) != len(asked):
        raise ValueError("Повтор или пропуск запроса")
    return result, checks


def compare(result, spec, reference):
    """Проверяем все уровни, включая потребителей, независимо от нумерации."""
    if result["status"] != "candidate":
        return result["status"]
    jobs, groups, edges = spec
    network = result["root"]
    index = {tuple(sorted(job[0])): i for i, job in enumerate(jobs)}
    if {call.slots for call in result["calls"]} != set(index):
        return "mismatch"
    for call in result["calls"]:
        if composition.signature([call]) != composition_study.expected([jobs[index[call.slots]]], reference):
            return "mismatch"

    def pair(a, b, rule):
        k, m, d = rule
        return (1, a, b, k, m, d) if a < b else (1, b, a, m, k, d)

    def expected(node):
        if type(node) is int:
            return (0, node,)
        l, r, rule = node
        return pair(expected(l), expected(r), rule)

    def actual(node):
        if isinstance(node, composition.Call):
            return (0, index[node.slots],)
        rule = node.rule
        return pair(actual(node.left), actual(node.right), (rule.first, rule.second, rule.amount))

    roots = [actual(node) for node in network.roots]
    wanted = [expected(node) for node in groups]
    connections = [pair(roots[e.left], roots[e.right], (e.rule.first, e.rule.second, e.rule.amount))
                   for e in network.edges]
    links = [pair(wanted[i], wanted[j], rule) for i, j, rule in edges]
    return "right" if sorted(roots) == sorted(wanted) and sorted(connections) == sorted(links) else "mismatch"


def experiment(forge, stream=None):
    ws = nested_study.workshop_set(forge)
    reference = nested_study.references(ws)

    def report(series, size, cases, modes=("active",), budget=4096):
        cases = tuple(cases)
        for mode in modes:
            nested.proposal.cache_clear()
            totals, costs = Counter(), Counter()
            for spec in cases:
                exclusive = series == "exclusive"
                result, checks = attempt(ws, spec, mode, budget=budget, exclusive=exclusive)
                if exclusive:
                    outcome = "false_pass" if result["status"] == "candidate" else result["status"]
                else:
                    outcome = compare(result, spec, reference)
                n = len(result["questions"])
                totals.update(cases=1, questions=n, controls=len(checks))
                totals["max"] = max(totals["max"], n)
                totals[outcome] += 1
                costs.update(result["costs"])
                if stream:
                    print(json.dumps(dict(series=series, size=size, mode=mode, budget=budget,
                                          spec=spec, outcome=outcome, questions=n, checks=len(checks),
                                          costs=result["costs"])), file=stream)
            print(json.dumps(dict(series=series, size=size, mode=mode, budget=budget,
                                  totals=totals, costs=costs)), flush=True)

    report("demo", 0, tests.DEMO)
    for count in (4, 8, 16):
        report("scale", count, tests.cases(count, 219+count, 16), ("flat", "exhaustive", "active"), 8192)
        report("identical", count, tests.cases(count, 731+count, 12, layout="identical"))
        report("wide", count, tests.cases(count, 953+count, 24, wide=True))
        report("no_modules", count, tests.cases(count, 412+count, 12, layout="flat"))
        report("exclusive", count, tests.cases(count, 711+count, 32, layout="star"),
               ("ordinary", "active"))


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
