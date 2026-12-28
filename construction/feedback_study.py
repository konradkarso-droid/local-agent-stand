"""Сравнение способов найти направление поправки и пересчитать граф."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import feedback_examples as examples
from construction import feedback, nested_study, shared_study, study


def prepare(ws, spec):
    static, held = shared_study.attempt(ws, examples.initial(spec), retain_probes=True)
    static["held"] = tuple(held)
    return static


def attempt(ws, spec, static, mode="active"):
    ports, trace = examples.model(spec)
    closed = False
    reads = set()

    def read(row, slot=None):
        if closed or (row, slot) in reads:
            raise ValueError("Повтор или утечка контроля")
        reads.add((row, slot))
        states = trace(row, 2)
        return sum(states[-1]) if slot is None else states[1][ports[slot]]

    def control(used, proposed, labels):
        nonlocal closed
        if closed or any(x not in used for x, _ in reads):
            raise ValueError("История уточнений изменилась")
        closed = True
        ordinary = examples.shared.trees.items.controls(len(ports), tuple(used) + proposed)
        rows = [*proposed, *ordinary[:4-len(proposed)], ordinary[-1]]
        return [(x, tuple(tuple(state[ports[i]] for i in labels) for state in trace(x))) for x in rows]

    forge = ws[3].forge
    routed = feedback.route(static, forge, read, read, mode=mode)
    result = feedback.certify(static, forge, routed, control)
    return result, routed


def check_graph(result, spec):
    ports, _ = examples.model(spec)
    order = [ports[next(feedback.leaves(node)).slots[0]] for node in result["root"].roots]
    expected = {(min(i, j), max(i, j)): t for i, j, _, t in spec[2]}
    actual = {tuple(sorted((order[i], order[j]))): order[t] for i, j, k, m, d, t in result["arcs"]}
    if expected != actual:
        raise ValueError("Неверное направление")
    return order


def benchmark(spec, result, forge, seed):
    order = check_graph(result, spec)
    ports, trace = examples.model(spec)
    rng = Random(seed)
    counts = Counter()
    arcs = result["arcs"]
    for _ in range(32):
        row = tuple(rng.randint(-100, 100) for _ in ports)
        expected = tuple(tuple(board[i] for i in order) for board in trace(row))
        base = tuple(node.value(forge, row) for node in result["root"].roots)
        if feedback.run(base, arcs).states != expected:
            raise ValueError("Расхождение траекторий")

    for _ in range(128):
        # Искусственная нагрузка непосредственно на модули, вблизи их порогов.
        base = tuple(rng.randint(48, 52) for _ in order)
        quick = feedback.run(base, arcs)
        scan = feedback.run(base, arcs, indexed=False)
        if scan.states != quick.states or scan.evaluations != quick.evaluations:
            raise ValueError("Разошлись список и индекс")
        full = feedback.run(base, arcs, selective=False)
        if (quick.states, quick.status, quick.period) != (full.states, full.status, full.period):
            raise ValueError("Не все зависимые правила пересчитаны")
        counts.update(runs=1, full=full.evaluations, selective=quick.evaluations,
                      visits=quick.visits, scan=scan.visits, lookups=quick.lookups, rounds=quick.steps)
        counts[quick.status] += 1
        counts["max_period"] = max(counts["max_period"], quick.period)
        for t in range(1, len(quick.states)):
            a, b = quick.states[t-1:t+1]
            if sum(a) == sum(b):
                if a != b:
                    counts["false_stable"] += 1
                    counts["hidden_"+quick.status] += 1
                    counts["wrong_total"] += int(quick.status == "stable" and quick.answer != sum(b))
                break
    return counts


def experiment(forge, stream=None):
    ws = nested_study.workshop_set(forge)
    reference = nested_study.references(ws)
    series = [("demo", 0, examples.DEMO)]
    for name, seed in (("range", 581), ("close", 873)):
        for count in (4, 8, 16):
            series.append((name, count, examples.cases(count, seed+count, 16, close=name == "close")))
    for label, n, cases in series:
        totals = Counter()
        for index, spec in enumerate(cases):
            static = prepare(ws, spec)
            if shared_study.compare(static, examples.initial(spec), reference) != "right":
                raise ValueError("Не восстановлен первый шаг")
            details = {}
            totals.update(cases=1, edges=len(spec[2]), questions=len(static["questions"]))
            for mode in ("local", "pair", "blind", "active"):
                result, routed = attempt(ws, spec, static, mode)
                costs = routed.get("costs", {})
                status = result["status"]
                if status == "candidate":
                    check_graph(result, spec)
                elif mode != "blind" or status != "ambiguous":
                    raise ValueError((label, n, index, mode, status))
                totals[mode+"_"+status] += 1
                totals.update({mode+"_"+k: v for k, v in costs.items()})
                details[mode] = dict(status=status, costs=costs)
            counts = benchmark(spec, result, forge, 4839+100*n+index)
            maximum = counts.pop("max_period")
            totals["max_period"] = max(totals["max_period"], maximum)
            totals.update(counts)
            if stream:
                print(json.dumps(dict(series=label, size=n, index=index, spec=spec,
                                      initial=len(static["questions"]), initial_costs=static["costs"],
                                      routes=details, runtime=counts, max_period=maximum)), file=stream)
        print(json.dumps(dict(series=label, size=n, totals=totals)), flush=True)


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
