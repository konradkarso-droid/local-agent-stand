"""R19. Возврат к R17. Считаем индивидуальные сроки, все ответы и работу планировщика."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import requirements as req, r03
from construction.research.dialog_balance import plan


JOINT = req.POLICIES["joint"][0]
RING = tuple(q for q in req.TOTALS if q not in JOINT and
             4 <= q.units <= 17 and 4 <= q.km <= 17)
EXTRA = tuple(q for q in req.TOTALS if q not in JOINT)
# Замороженные сроки опубликованного дерева R17 (ширина 32). Остальные на шаге 8.
# Воспроизведение из обоих исходных деревьев описано в R19.md.
R17_DEPTHS = {
    7: [(6, 18)],
    9: [(16, 11), (11, 19), (11, 20), (9, 13), (8, 13), (10, 14), (9, 14),
        (8, 16), (8, 17), (8, 19), (8, 20), (7, 19), (7, 20)],
    10: [(17, 11), (17, 12)],
    11: [(17, 6), (17, 7), (17, 8), (16, 6), (16, 7), (16, 8), (16, 9)],
    12: [(17, 9), (17, 10)],
}
CONTROLS = ((18, 4, 7, 16), (19, 6, 2, 14), (16, 4, 1, 20), (17, 2, 4, 8))


def reference(rules):
    result = dict.fromkeys(rules, 8)
    for depth, cases in R17_DEPTHS.items():
        result.update(dict.fromkeys(cases, depth))
    return result


def audit(tree, examples):
    rows = r03.assess(tree, examples)
    if any(v[0] != "right" for v in rows.values()):
        raise RuntimeError("Неполное или неверное решение")
    return {r: v[2] for r, v in rows.items()}


def choose_range(run, size):
    """К девятому ответу на каждое раннее решение нужно минимум два пути."""
    first = run(())
    if max(first[1]) == (1 << 9) - size:
        return first
    tree, options, use, work = run(RING)
    return tree, options, use, first[3] + work


def compare(examples, base, old, extra, cap, *, target=None, flex=False, delay=None):
    deadlines = {}
    for rule, d in base.items():
        last = cap if d > 8 else 8 if flex else d
        if delay is not None:
            last = min(last, old[rule] + delay)
        deadlines[rule] = min(cap, last)
    def run(additions):
        return plan(sorted(base), JOINT + additions, deadlines, old, mark=8, cap=cap, target=target)

    if extra is None:
        if cap != 9 or target is not None:
            raise ValueError("Автоматическое расширение проверяем при пределе девять")
        tree, options, use, cost = choose_range(run, len(base))
    else:
        tree, options, use, cost = run(extra)
    actual = audit(tree, examples)
    count = sum(d <= 8 for d in actual.values())
    slower = [(r, old[r], d) for r, d in actual.items() if old[r] < d]
    faster = [(r, old[r], d) for r, d in actual.items() if old[r] > d]
    if (set(actual) != set(base) or any(d > deadlines[r] for r, d in actual.items())
            or (target is not None and count != target)
            or (sum(actual.values()), len(slower), len(use), max(actual.values())) != options[count]):
        raise RuntimeError("Проверка сроков не прошла")
    return dict(by8=count, total=sum(actual.values()), depths=Counter(actual.values()),
                slower=sorted(slower), faster=sorted(faster), use=use, cost=cost, frontier=options,
                lost=sorted(r for r, d in actual.items() if old[r] <= 8 < d),
                gained=sorted(r for r, d in actual.items() if d <= 8 < old[r]))


def benchmark():
    examples = req.EXAMPLES
    base = audit(req.plan("joint", 9), examples)
    old = reference(base)
    runs = {}

    def test(name, extra, cap, **kw):
        runs[name] = compare(examples, base, old, extra, cap, **kw)

    test("original", (), 12, target=247)
    test("unchanged", EXTRA, 12, target=247, delay=0)
    runs["same_fast"] = compare(examples, old, old, EXTRA, 12, target=247)
    for name, additions in (("joint", ()), ("ring", RING), ("full", EXTRA)):
        for flex in (False, True):
            for cap in (9, 10):
                test(f"{name}_{'flex' if flex else 'strict'}_{cap}", additions, cap, flex=flex)
    test("full_strict_11", EXTRA, 11, target=247)
    test("limited_delay", EXTRA, 11, target=247, delay=1)
    test("limited_delay_10", EXTRA, 10, flex=True, delay=1)
    # Повторный опыт на том же материале с одним выбранным дополнительным вопросом.
    for source, cap in (("ring_flex_9", 9), ("ring_flex_10", 10), ("limited_delay", 11)):
        step, = runs[source]["use"]
        q = req.Question(**step["question"])
        test(source + "_one", (q,), cap, flex=cap < 11, delay=1 if cap == 11 else None,
             target=runs[source]["by8"])
    return runs


def fork():
    """Повторяем развилку основной задачи при одинаковых первых четырёх ответах."""
    base = audit(req.plan("joint", 9), req.EXAMPLES)
    prior = reference(base)
    facts = req.EXAMPLES + tuple((req.Question(n, km), value) for n, km, value in (
        (None, 11, True), (13, 13, 0), (10, 14, 0), (8, 15, 0)))
    group = r03.support(facts)
    result = []
    for q in (req.Question(None, 18), req.Question(7, 17)):
        rows = []
        for value in q.answers:
            path = facts + ((q, value),)
            rules = r03.support(path)
            limits = {r: 3 if base[r] <= 8 else 4 for r in rules}
            old = {r: prior[r] - 5 for r in rules}
            # После пятого вопроса у обоих вариантов один и тот же словарь.
            tree, _, _, cost = plan(rules, JOINT, limits, old, mark=3, cap=4)
            depths = audit(tree, path)
            rows.append(dict(size=len(rules), by8=sum(t <= 3 for t in depths.values()),
                             after_fifth=sum(depths.values()), cost=cost))
        if sum(r["size"] for r in rows) != len(group):
            raise RuntimeError("Развилка потеряла часть заказов")
        result.append(dict(question=vars(q), branches=rows))
    return result


def controls():
    for a, b, c, d in CONTROLS:
        examples = ((req.Question(a, b), 0), (req.Question(c, d), 300))
        base = audit(req.plan("joint", 9, examples), examples)
        if len(base) != 271:
            raise RuntimeError("Изменился размер контроля")
        row = dict(facts=(a, b, c, d), initial=Counter(base.values()))
        for name, extra in (("joint", ()), ("ring", RING), ("one", (req.Question(7, 17),)), ("auto", None)):
            row[name] = compare(examples, base, base, extra, 9, flex=True)
        yield row


if __name__ == "__main__":
    print(json.dumps(dict(main=benchmark(), fork=fork(), controls=list(controls())), ensure_ascii=False))
