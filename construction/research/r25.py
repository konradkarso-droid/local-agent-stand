"""R25. Реальные идентификаторы и вычисления каталога, синтетические наблюдения."""
import argparse
from collections import Counter
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import catalogue_dialogue as cd, r21, r24


def jvm(app):
    with ZipFile(app/"rules.jar") as z:
        names = tuple(code for size in (3, 4) for code in sorted(
            json.loads(z.read(f"calculators/{size}.json"))))
    r21.check(names == cd.IDS, "Каталог изменился")
    probes = []
    for code in names:
        n = (len(code)+1)//2
        for x in product((-100, -1, 0, 1, 100), repeat=n):
            probes.append((code, x))
    request = "".join(code+" "+" ".join(map(str, x))+"\n" for code, x in probes)
    classpath = os.pathsep.join(str(app/name) for name in ("product.jar", "kotlin-stdlib.jar"))
    result = subprocess.run(["java", "-cp", classpath, str(Path(__file__).with_name("DiscountProbe.java"))],
                            input=request, text=True, capture_output=True, check=True, timeout=90)
    for (code, x), actual in zip(probes, result.stdout.splitlines(), strict=True):
        r21.check(cd.apply(code, x) == cd.expanded(code, x) == int(actual), "Ошибка арифметики")
    return dict(ids=len(names), predictions=len(probes))


def trial(case, truth, exhaustive=False):
    live, mapping, data, forecasts = cd.prepare(case)
    pair, code = truth
    r21.check(pair in live and code in live[pair], "Потерян исходный заказ")
    if exhaustive:
        r21.check(live == cd.brute(case), "Ошибка восстановления по строкам")
    args = cd.limits(data, 1)
    plans, work = r24.complete(*args)
    r21.check(plans and max(plans) >= sum(d <= data[2] for d in data[1].values()), "Потеря базы")
    score, tree = plans[max(plans)]
    _, actual, depths = cd.df.audit(tree, *args[:4])
    r21.check(actual == score, "Неверная оценка")
    counts = Counter(cases=1, pairs=len(live), formulas=sum(map(len, live.values())),
                     dimensions=len({c for v in live.values() for c in v}),
                     ambiguous=int(any(len(v) > 1 for v in live.values())),
                     forecasts=forecasts, splits=work["splits"], exhaustive=int(exhaustive))
    for p, rules in live.items():
        tail, calls = cd.finish(case, live, p)
        r21.check(set(tail) == set(rules), "Не закончена формула")
        counts["formula_forecasts"] += calls
        for cost in tail.values():
            counts["extra_formula_questions"] += cost
            counts["old_questions"] += data[1][mapping[p]]+cost
            counts["new_questions"] += depths[mapping[p]]+cost
    return counts


def run():
    return sum((trial(case, truth, i < len(cd.BASE))
                for i, (case, truth) in enumerate(cd.corpus())), Counter())


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--app", type=Path)
    opt = parser.parse_args()
    print(json.dumps(dict(jvm=jvm(opt.app) if opt.app else None, simulation=run())))
