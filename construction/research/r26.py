"""R26. Защита каждого диалога при разных разрешённых задержках."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import catalogue_dialogue as cd, r21, r24


def compare(case, verify=True):
    live, mapping, data, _ = cd.prepare(case)
    rules, old, mark, _ = data
    cap = max(old.values())+2
    data = rules, old, mark, cap
    protected = {r for r, d in old.items() if d <= mark}
    baseline = len(protected)
    weights = {mapping[p]: len(c) for p, c in live.items()}
    weighted = sum(weights[r]*d for r, d in old.items())
    result = {}
    previous = set()
    for name, delay in (("locked", 0), ("one", 1), ("free", None)):
        args = cd.limits(data, delay)
        plans, cost = r24.complete(*args)
        if verify:
            r21.check(plans == cd.df.direct(*args), "Расхождение независимых деревьев")
        r21.check(baseline in plans and previous <= set(plans), "Утрачена исходная цель")
        previous = set(plans)
        for n, (score, tree) in plans.items():
            covered, actual, depths = cd.df.audit(tree, *args[:4])
            r21.check(covered == n and score == actual, "Оценка не совпала с путями")
            r21.check(all(depths[r] <= mark for r in protected), "Потерян ранний заказ")
            if delay == 0:
                r21.check(depths == old, "Нарушена защита")
            if n == max(plans):
                faster = sum(weights[r] for r in rules if depths[r] < old[r])
                slower = sum(weights[r] for r in rules if depths[r] > old[r])
                result[name] = Counter(cases=1, attainable=len(plans), splits=cost["splits"],
                                       wins=int(n > baseline), gain_pairs=n-baseline,
                                       gain_programs=sum(weights[r] for r in rules
                                                         if depths[r] <= mark < old[r]),
                                       early_base=baseline, programs=sum(weights.values()),
                                       old_questions=weighted,
                                       new_questions=sum(weights[r]*depths[r] for r in rules),
                                       faster=faster, slower=slower,
                                       with_delay=int(slower > 0),
                                       over_one=sum(weights[r] for r in rules
                                                    if depths[r] > old[r]+1))
    return result


def run():
    totals = {k: Counter() for k in ("locked", "one", "free")}
    examples = {}
    for i, (case, _) in enumerate(cd.corpus()):
        row = compare(case)
        for k, counts in row.items():
            totals[k].update(counts)
            if counts["slower"]:
                examples.setdefault(k, dict(index=i, rows=case.rows, axes=case.axes,
                                            amount=case.amount, counts=counts))
    return dict(totals=totals, examples=examples)


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
