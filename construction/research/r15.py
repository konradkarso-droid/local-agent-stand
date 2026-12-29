"""R15. Откат масок реального поиска и локальных шагов модели Врат."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
import zlib

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import engine, parts, process, process_study as lab, study
from construction.research.gate_chain import gates
from construction.research.reversible_steps import MODES, Tape, encode


def trace(workshop, history):
    """Восстановить начальную доску из ответов. Эталон задания не нужен."""
    opening, _, value, _ = history[0]
    totals = {opening: value}

    def obtain(row):
        x, channel, value, _ = history[len(totals)]
        if x != row or channel != "result":
            raise ValueError("Разошлись записи поиска базы")
        totals[x] = value

    base = workshop.recover_base(totals, obtain)
    if isinstance(base, str):
        raise ValueError("Нет единственной базы")
    forge, n = workshop.forge, workshop.n
    trees = parts.index(n, forge.LIMIT)[engine.signature(base)]
    initial = [process.Options.full(p, j) for p in trees for j in range(n) if j not in p[1:]]
    events = []
    states = [initial]
    for x, channel, value, entered in history:
        if channel != ("result" if entered is None else "both"):
            raise ValueError("Ожидался режим paired")
        delta = value - forge.value(base, x)
        events.append((x, delta, entered))
        states.append(process.narrow(states[-1], x, delta, entered, 0))
    return events, states


def measure(mode, n, events, states):
    """Эталонные состояния существуют только на стороне сверки."""
    tape = Tape(mode, n, states[0])
    for step, event in enumerate(events, 1):
        tape.step(*event)
        if tape.live != states[step]:
            raise RuntimeError(f"Расхождение на прямом шаге {step}")
    final, _ = encode(b"S", len(events), tape.masks(tape.live))
    tape.cost.update(current=len(final), tasks=1)
    for step in reversed(range(len(events))):
        tape.undo()
        if tape.live != states[step]:
            raise RuntimeError(f"Расхождение при возврате к шагу {step}")
        tape.cost["verified"] += 1
    return tape.cost


def benchmark(forge):
    ws = lab.lab.workshop_set(forge)
    refs = lab.lab.references(ws)
    totals = Counter()
    scales = {k: {mode: Counter() for mode in MODES} for k in (1, 4, 8, "full")}
    comparisons = Counter()
    examples = {}
    for i, k, m, reverse in lab.cases("fresh", False):
        result, verdict, held = lab.attempt(ws, refs, i, k, m, 0, "paired", swapped=reverse)
        if verdict != "right":
            raise RuntimeError("База не воспроизведена")
        history = result["history"]
        n = len(history[0][0])
        events, states = trace(ws[n], history)
        if len(states[-1]) != 1 or process.distinct(states[-1]) != 1:
            raise RuntimeError("Не восстановлена единственная версия")
        last = states[-1][0]
        if last.plan(result["plan"].root, 0) != result["plan"]:
            raise RuntimeError("Итог поиска разошёлся с исходным")
        totals.update(result["costs"])
        totals.update(right=1, questions=len(history) - 1, controls=len(held),
                      by15=len(history) - 1 + len(held) <= 15)
        for limit, methods in scales.items():
            size = len(events) if limit == "full" else limit
            if len(events) < size:
                raise RuntimeError("Слишком короткий путь")
            costs = {}
            for mode in MODES:
                cost = measure(mode, n, events[:size], states)
                methods[mode].update(cost)
                costs[mode] = cost["history"]
            if limit == "full":
                a, b = costs["snapshot"], costs["lost"]
                outcome = "loss" if b > a else "gain" if b < a else "tie"
                comparisons[outcome] += 1
                examples.setdefault(outcome, dict(task=i, k=k, m=m, snapshot=a, lost=b))
    return dict(zlib=zlib.ZLIB_RUNTIME_VERSION, baseline=totals, scales=scales,
                lost_vs_snapshot=comparisons, examples=examples)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    args = parser.parse_args()
    report = benchmark(study.load_forge(args.forge))
    report["gates"] = {n: gates(n) for n in (2, 8, 32)}
    print(json.dumps(report, ensure_ascii=False))
