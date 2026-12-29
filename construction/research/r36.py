"""R36. Смена языка, ширины, режима деления, области, условия и поправки."""
from collections import Counter
from dataclasses import replace
from itertools import chain
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import number_context as nc, r21, r35
from construction.research.number_reuse import Ledger


MODES = ("cold", "exact", "naive", "partial")


def settings():
    py, native = nc.Context(0, True), nc.Context(32, False)
    rem = replace(native, remainder=True)
    threshold = replace(rem, threshold=-4, inclusive=False)
    bounded = replace(threshold, low=-100, high=100)
    rounded = replace(rem, width=64)
    return {
        "repeat": (py,)*12,
        "language": (py, native, replace(native, width=64), py, replace(py, floor=False),
                     replace(native, floor=True), native, py),
        "conditions": (native, rem, threshold, bounded, replace(bounded, amount=17),
                       threshold, replace(threshold, inclusive=True), native),
        "mixed": (py, native, rem, threshold, bounded, replace(bounded, amount=17),
                  replace(bounded, width=64), replace(rounded, floor=True),
                  rounded, replace(py, remainder=True), py, py),
    }


def play(jobs, mode, *, instrument=True):
    ledger = Ledger(mode, count=instrument)
    traces = []
    for row, contexts in jobs:
        for ctx in contexts:
            traces.append(ledger.calculate(ctx, row))
    return traces, ledger.cost


def comparison(standard, alternative):
    counts = Counter()
    for wanted, value in zip(standard, alternative, strict=True):
        if wanted == value:
            counts["equal"] += 1
        elif value.status == wanted.status and value.answer == wanted.answer:
            counts["hidden"] += 1
        elif wanted.status != "ok" and value.status == "ok":
            counts["missed_stop"] += 1
        elif wanted.status == "ok" and value.status != "ok":
            counts["false_stop"] += 1
        elif wanted.status != value.status:
            counts["wrong_stop"] += 1
        else:
            counts["wrong"] += 1
    return counts


def compare(jobs, repeats):
    answers = {}
    costs = {}
    for mode in MODES:
        trace, work = play(jobs, mode)
        answers[mode] = trace
        costs[mode] = work
        if mode != "naive":
            r21.check(trace == answers["cold"], "Перенос исказил состояние")
    naive = comparison(answers["cold"], answers["naive"])
    methods = {k: (lambda m=k: play(jobs, m, instrument=False)[0]) for k in MODES}

    def checked(key, value):
        r21.check(value == answers[key], "Счётчик изменил результат")

    times = r21.measure(methods, repeats, checked)
    return dict(costs=costs, naive=naive, time=r21.summarize([times]))


def run(repeats):
    rows = tuple(chain.from_iterable(group for _, group in r35.groups()))+r35.EXTREMES
    return {name: compare(tuple((row, options) for row in rows), repeats)
            for name, options in settings().items()}


if __name__ == "__main__":
    r21.cli(run)
