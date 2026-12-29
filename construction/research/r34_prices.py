"""R34. На одних и тех же правках сравниваем и исходный полный перебор R28b."""
from collections import Counter
from itertools import islice
from pathlib import Path
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import catalogue_dialogue as cd, r21, r31, r34
from construction.research.edited_probes import step
from construction.research.threshold_witness import Search


def execute(mode, jobs):
    decisions = []
    cost = Counter()
    for goal, sequence in jobs:
        last = None
        for case in sequence:
            if mode == "list":
                answer = r31.reference(case, goal)[0]
            elif mode == "cold":
                answer = Search(case, goal, cost).run()
            else:
                last, _ = step(case, goal, cost, last)
                answer = last.result
            decisions.append(answer)
    return decisions


def compare(cases, repeats, count=12):
    jobs = [(goal, r34.editions(case, goal, i))
            for i, (case, goal) in enumerate(islice(cases, count))]
    forecasts = Counter()
    baseline = None
    methods = {}
    original = cd.apply

    def counted(code, point):
        forecasts[mode] += 1
        return original(code, point)

    for mode in ("list", "cold", "reuse"):
        methods[mode] = lambda name=mode: execute(name, jobs)
        with patch.object(cd, "apply", counted):
            answers = methods[mode]()
        if baseline is None:
            baseline = answers
        r21.check(baseline == answers, "Разные планы у сравниваемых методов")

    def check(key, answers):
        r21.check(answers == baseline, "Смена плана в замерах")

    times = r21.summarize([r21.measure(methods, repeats, check)])
    return dict(states=len(baseline), questions=sum(len(p.retained) for p in baseline),
                forecasts=forecasts, time=times)


def run(repeats):
    return dict(holdout=compare(r34.fresh(), repeats), edges=compare(r34.edges(), repeats))


if __name__ == "__main__":
    r21.cli(run)
