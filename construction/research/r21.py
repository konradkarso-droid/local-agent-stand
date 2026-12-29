"""R21. Цена получения полного фронта, старого автовыбора и первого дерева."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median
import sys
from time import process_time_ns

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import cheap_forks, one_front, requirements as req, r03, r19, r20

WIDE = r19.JOINT + r19.RING


def check(ok, message):
    if not ok:
        raise RuntimeError(message)


def verify(result, rules, deadlines, reference, mark, target=None):
    """Повторяем каждый условный диалог проверкой отказов R03 без масок поиска."""
    tree, scores, extensions = result[:3]
    counts = Counter()
    depths = {}
    seen = []
    common = set(r19.JOINT)

    def visit(node, live, depth):
        check(live and len(live) == node.alternatives, "Неверная группа")
        if node.status == "candidate":
            check(live == [node.rule] and node.rule not in depths, "Ложный допуск")
            check(depth <= deadlines[node.rule], "Просрочка")
            depths[node.rule] = depth
            return
        check(node.status == "ask" and len(node.branches) == 2, "Неполное дерево")
        q = node.question
        if q not in common:
            seen.append(dict(question=vars(q), step=depth+1, cases=len(live)))
        for answer, child in zip(q.answers, node.branches, strict=True):
            group = [r for r in live if r03.consistent(r, ((q, answer),))]
            counts["checks"] += len(live)
            visit(child, group, depth+1)

    visit(tree, list(rules), 0)
    check(set(depths) == set(rules) and seen == extensions, "Потеряны правила или вопросы")
    count = sum(d <= mark for d in depths.values())
    score = (sum(depths.values()), sum(d > reference[r] for r, d in depths.items()),
             len(seen), max(depths.values()))
    check(count == (max(scores) if target is None else target)
          and score == scores[count], "Неверная цель или оценка")
    return depths, counts["checks"]


def control(pair):
    a, b, c, d = pair
    facts = ((req.Question(a, b), 0), (req.Question(c, d), 300))
    base = r19.audit(req.plan("joint", 9, facts), facts)
    due = {r: min(9, max(8, d)) for r, d in base.items()}
    return tuple(sorted(base)), WIDE, due, base


def original(cap):
    base = r19.audit(req.plan("joint", 9), req.EXAMPLES)
    due = {r: 8 if d <= 8 else cap for r, d in base.items()}
    return tuple(sorted(base)), WIDE, due, r19.reference(base)


def measure(methods, repeats, checked):
    """Один прогрев с проверкой, затем чередование порядка. Вне часов — сверка."""
    times = {key: [] for key in methods}
    for turn in range(repeats+1):
        for key in list(methods)[::(-1 if turn % 2 else 1)]:
            start = process_time_ns()
            value = methods[key]()
            elapsed = process_time_ns()-start
            checked(key, value)
            if turn:
                times[key].append(elapsed)
            del value
    return times


def summarize(rows):
    if not rows:
        return {}
    result = {}
    for key in rows[0]:
        totals = list(map(sum, zip(*(r[key] for r in rows), strict=True)))
        result[key] = dict(cpu_ns=totals, median_ns=median(totals) if totals else None)
    return result


def compare(args, cap, repeats):
    rules, questions, due, base = args
    narrow = rules, r19.JOINT, due, base
    kw = dict(mark=8, cap=cap)
    methods = {
        "narrow": lambda: cheap_forks.plan(*narrow, **kw),
        "wide": lambda: cheap_forks.plan(*args, **kw),
        "bulk": lambda: one_front.plan(*args, pairs=False, **kw),
        "one": lambda: one_front.plan(*args, **kw),
    }
    if cap == 9:
        def auto():
            return r19.choose_range(
                lambda extra: cheap_forks.plan(rules, r19.JOINT+extra, due, base, **kw),
                len(rules))
        methods["auto"] = auto
    outputs = {}

    def checked(key, value):
        check(outputs.setdefault(key, value) == value, "Нестабильный результат")

    times = measure(methods, repeats, checked)
    expected = outputs["wide"][:3]
    for key in "bulk", "one":
        check(outputs[key][:3] == expected, "Отличие точного плана от R20")
    checks = 0
    for key in ("narrow", "wide"):
        checks += verify(outputs[key], rules, due, base, 8)[1]
    row = dict(narrow=max(outputs["narrow"][1]), wide=max(expected[1]),
               costs={k: v[3] for k, v in outputs.items()}, checks=checks,
               scores=expected[1], time=times)
    if "auto" in outputs:
        auto = outputs["auto"]
        row.update(stop=row["narrow"] == 512-len(rules), same_tree=auto[0] == expected[0],
                   same_scores=auto[1] == expected[1])
    return row


def run(repeats):
    cases = [dict(pair=pair, **compare(control(pair), 9, repeats))
             for pair in (*r19.CONTROLS, *r20.extra_controls())]
    main = compare(original(10), 10, repeats)
    summary = {}
    for tag, rows in (("controls", cases[:4]), ("extra", cases[4:]), ("main", [main])):
        summary[tag] = dict(time=summarize([r["time"] for r in rows]),
                            work={key: sum((r["costs"][key] for r in rows), Counter())
                                  for key in rows[0]["costs"]},
                            checks=sum(r["checks"] for r in rows))
    return dict(cases=cases, main=main, summary=summary)


def cli(run, repeats=5):
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=repeats, choices=range(16))
    opts = parser.parse_args()
    print(json.dumps(run(opts.repeats), sort_keys=True, ensure_ascii=False))


if __name__ == "__main__":
    cli(run)
