"""R24. Парное сравнение с прямым поиском по программам скидки."""
from collections import Counter
from pathlib import Path
from random import Random
import sys
from time import process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import discount_front as df, one_front as of, r21


def samples():
    rng = Random(2401)
    seen = set()
    for lo, hi, count in ((5, 8, 448), (9, 16, 448), (17, 24, 128)):
        cases = []
        while len(cases) < count:
            rules = tuple(sorted(rng.sample(df.GRID, rng.randint(lo, hi))))
            if rules not in seen:
                seen.add(rules)
                cases.append(rules)
        yield lo, cases


def complete(*args):
    f = df.transferred(*args)
    result = {}
    for n, score in f.scores.items():
        tree, _, extra = f.select(n)
        r21.check(not extra, "Непредусмотренная цена вопроса")
        result[n] = score, df.decode(tree)
    if not result:
        try:
            f.select()
        except of.Unreachable:
            pass
        else:
            raise RuntimeError("Отсутствующий план выдан")
    return result, f.cost


def trial(rules, i, repeats):
    cap = (len(rules)-1).bit_length()
    if i % 4 == 1:
        cap += 1
    mark = (len(rules)-1).bit_length()-1
    start = process_time_ns()
    old, forecasts = df.balanced(rules)
    preparation = process_time_ns()-start
    due = {r: min(cap, d if i % 4 == 2 else mark if d <= mark else cap)
           for r, d in old.items()}
    args = rules, due, old, mark, cap
    observed = {}

    def checked(key, value):
        r21.check(observed.setdefault(key, value) == value, "План не повторился")

    times = r21.measure(dict(direct=lambda: df.direct(*args), transferred=lambda: complete(*args)),
                        repeats, checked)
    plans, work = observed["transferred"]
    r21.check(plans == observed["direct"], "Ошибка переноса или порядка вопросов")
    checks = later = earlier = 0
    base = sum(d <= mark for d in old.values())
    for n, (score, tree) in plans.items():
        count, actual, depths = df.audit(tree, rules, due, old, mark)
        checks += sum(depths.values())
        r21.check((count, actual) == (n, score), "Неверная оценка")
        if n == max(plans):
            later = sum(d > old[r] for r, d in depths.items())
            earlier = sum(d < old[r] for r, d in depths.items())
    return dict(rules=rules, cap=cap, mark=mark, by_mark=base, base_max=max(old.values()),
                max_plan=max(plans, default=None), earlier=earlier, later=later,
                checks=checks, work=work, time=times if repeats else None,
                prep_ns=preparation, forecasts=forecasts)


def run(repeats):
    results = {}
    for lo, cases in samples():
        rows = [trial(rules, i, repeats if i < 16 else 0) for i, rules in enumerate(cases)]
        counts = Counter()
        for row in rows:
            if row["max_plan"] is None:
                counts["infeasible"] += 1
            elif row["max_plan"] > row["by_mark"]:
                counts["improved"] += 1
            else:
                counts["same"] += 1
            counts.update({k: row[k] for k in ("checks", "later", "earlier", "forecasts", "prep_ns")})
            counts["rescued"] += int(row["base_max"] > row["cap"] and row["max_plan"] is not None)
        results[lo] = dict(rows=rows, counts=counts, work=sum((r["work"] for r in rows), Counter()),
                           time=r21.summarize([r["time"] for r in rows if r["time"]]))
        print(lo, counts, file=sys.stderr, flush=True)
    return results


if __name__ == "__main__":
    r21.cli(run, 3)
