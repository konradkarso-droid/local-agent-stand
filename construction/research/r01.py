"""R01. Парный опыт по цене наблюдения порядка при лимите 15 вместе с контролем."""
import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import nested_study, observations, parts, process_study as lab, study
from construction.research.budget import Gate

SEED = 140728
FROZEN = frozenset({(6, 2), (8, 2), (12, 2)})


def key(i, k, m, reverse):
    piece, _ = lab.samples.tasks.SHAPES[i - 1]
    return i, parts.interval(piece, k)[1], m


def holdout():
    seen = {key(*case) for series in ("fresh", "edges", "varied", "demo", "mixed", "unseen")
            for case in lab.cases(series, False)}
    rng = Random(SEED)
    for i in range(1, len(lab.samples.TASKS) + 1):
        orders = [True, False] * 8
        rng.shuffle(orders)
        for reverse in orders:
            while True:
                case = i, rng.randint(1, 100), rng.randint(1, 100), reverse
                item = key(*case)
                if item not in seen:
                    seen.add(item)
                    yield case
                    break


@dataclass
class Trial:
    verdict: str
    history: list
    held: list
    plan: object
    costs: dict

    @property
    def calls(self):
        return len(self.history) - 1 + len(self.held)

    @property
    def by15(self):
        return self.verdict == "right" and self.calls <= 15


def run(ws, refs, case, observer):
    i, k, m, reverse = case
    result, verdict, held = lab.attempt(ws, refs, i, k, m, 0, "either_order",
                                        budget=20, swapped=reverse, observer=observer)
    history = result["history"]
    if len(history) > 21 or len(held) > 6 or (verdict == "right" and len(held) < 3):
        raise RuntimeError("Нарушен бюджет или пропущен контроль")
    return Trial(verdict, history, held, result.get("plan"), result["costs"])


def differences(before, after):
    changes = Counter(gained15=0, lost15=0, saved_calls=0, lost_full=0, new_wrong=0)
    for old, new in zip(before, after, strict=True):
        changes["gained15"] += new.by15 and not old.by15
        changes["lost15"] += old.by15 and not new.by15
        changes["saved_calls"] += old.calls - new.calls
        changes["lost_full"] += old.verdict == "right" and new.verdict != "right"
        changes["new_wrong"] += old.verdict != "wrong" and new.verdict == "wrong"
    return changes


def admit(size, changes):
    return (size >= 16 and changes["gained15"] >= changes["lost15"] + 2
            and changes["saved_calls"] > 0 and not changes["lost_full"]
            and not changes["new_wrong"])


def calibrate(ws, refs, p06):
    buckets = defaultdict(list)
    for case in lab.cases("mixed", False):
        reuse = run(ws, refs, case, observations.Observer(p06))
        probe = Gate(p06, lambda shape: True)
        auto = run(ws, refs, case, probe)
        buckets[probe.shape].append((reuse, auto))
    accepted = []
    for shape, pairs in sorted(buckets.items()):
        changes = differences(*zip(*pairs))
        ok = admit(len(pairs), changes)
        if ok:
            accepted.append(shape)
        print(json.dumps(dict(shape=shape, size=len(pairs), admit=ok, **changes)))
    return frozenset(accepted)


def summarize(trials):
    counts = Counter(right=0, wrong=0, by15=0, order=0, both=0, profile_groups=0)
    for trial in trials:
        counts.update(trial.costs)
        counts[trial.verdict] += 1
        counts.update(channel for _, channel, *_ in trial.history[1:])
        counts.update(calls=trial.calls, controls=len(trial.held), by15=int(trial.by15))
    return dict(tasks=len(trials), **counts)


def evaluate(ws, refs, p06):
    runs = {"reuse": [], "auto": [], "r01": []}
    for case in holdout():
        for name in ("reuse", "auto"):
            runs[name].append(run(ws, refs, case, observations.Observer(p06, allow_order=name == "auto")))
        gate = Gate(p06, FROZEN.__contains__)
        trial = run(ws, refs, case, gate)
        baseline = runs["auto" if gate.allow_order else "reuse"][-1]
        if (trial.history, trial.held, trial.plan, trial.verdict) != (
                baseline.history, baseline.held, baseline.plan, baseline.verdict):
            raise RuntimeError("Журнал отличается от выбранного режима")
        runs["r01"].append(trial)
    for name, trials in runs.items():
        print(json.dumps(dict(mode=name, **summarize(trials))))
    for old, new in (("reuse", "auto"), ("reuse", "r01"), ("auto", "r01")):
        print(json.dumps(dict(before=old, after=new, **differences(runs[old], runs[new]))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--calibrate", action="store_true")
    args = parser.parse_args()
    forge = study.load_forge(args.forge)
    import level_choice  # Из проверенного комплекта Кузницы.
    ws = nested_study.workshop_set(forge)
    refs = nested_study.references(ws)
    if args.calibrate:
        accepted = calibrate(ws, refs, level_choice)
        if accepted != FROZEN:
            raise RuntimeError("Решение на mixed отличается от зафиксированного")
        print("mixed", sorted(accepted))
    else:
        evaluate(ws, refs, level_choice)
