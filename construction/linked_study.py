"""Парные опыты с общей поправкой по двум результатам и без неё."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import linked_examples as tests
from construction import composition as build, composition_study as lab, nested, nested_study, study


def compare(r, spec, rule, reference):
    if r["status"] != "candidate":
        return r["status"]
    if not rule[2]:
        if r["link"] is not None:
            return "mismatch"
        return lab.compare(r, spec, reference)
    link = r["link"]
    if link is None or link.amount != rule[2]:
        return "mismatch"
    keys = [(build.signature([c]), k) for c, k in zip(r["calls"], (link.first, link.second), strict=True)]
    wanted = [(lab.expected([part], reference), k) for part, k in zip(spec, rule[:2], strict=True)]
    return "same" if sorted(keys) == sorted(wanted) else "mismatch"


def report(ws, reference, label, cases, mode, stream):
    nested.proposal.cache_clear()
    counts, costs = Counter(), Counter()
    for spec, rule in cases:
        r, checks = lab.attempt(ws, tests.target(spec, rule),
                                mode="peaks" if mode == "peaks" else "linked",
                                challenge=mode != "passive")
        outcome = compare(r, spec, rule, reference)
        counts[outcome] += 1
        counts["cases"] += 1
        counts["questions"] += len(r["questions"])
        counts["max"] = max(counts["max"], len(r["questions"]))
        counts["controls"] += len(checks)
        if outcome in ("same", "equivalent"):
            counts["right"] += 1
            counts["unique_same"] += int(outcome == "same" and len(r["alternatives"]) == 1)
        costs.update(r["costs"])
        if stream:
            print(json.dumps(dict(series=label, mode=mode, spec=spec, rule=rule, outcome=outcome,
                                  groups=[c.slots for c in r.get("calls", ())], costs=r["costs"],
                                  questions=r["questions"], checks=checks)), file=stream)
    print(json.dumps(dict(series=label, mode=mode, totals=counts, costs=costs)), flush=True)


def experiment(forge, stream=None):
    ws = nested_study.workshop_set(forge)
    reference = nested_study.references(ws)
    report(ws, reference, "demo", tests.DEMO, "linked", stream)
    for label, panels in (("panels", True), ("mixed", False)):
        cases = tuple(tests.cases(1319, 64, panels))
        plain = [(s, (k, m, 0)) for s, (k, m, d) in cases]
        report(ws, reference, label + "_plain", plain, "linked", stream)
        for mode in ("peaks", "passive", "linked"):
            report(ws, reference, label, cases, mode, stream)
        report(ws, reference, label + "_fresh", tests.cases(978, 64, panels), "linked", stream)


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
