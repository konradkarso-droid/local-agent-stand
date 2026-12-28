"""R03. Сопоставление условных планов беседы после завершения их построения."""
from collections import Counter
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import requirements as req

BUDGETS = (8, 12)


def consistent(rule, facts):
    """Вторая реализация через признаки отказа, без прогнозов и состояния поиска."""
    minimum, radius = rule
    for q, value in facts:
        if q.units is None:
            expected = not (radius < q.km)
        elif q.km is None:
            expected = not (minimum > q.units)
        else:
            expected = 300 if minimum > q.units or radius < q.km else 0
        if type(value) is not type(expected) or value != expected:
            return False
    return True


def support(facts):
    return [(n, d) for n in range(1, 21) for d in range(1, 21) if consistent((n, d), facts)]


def assess(root, examples=req.EXAMPLES):
    """Каждый совместимый заказ учитывается ровно в одном листе, включая отказы."""
    rows = {}

    def visit(node, path, cost):
        cost += node.forecasts
        if node.status == "ask":
            for value, child in zip(node.question.answers, node.branches, strict=True):
                visit(child, path + ((node.question, value),), cost)
            return
        compatible = support(examples + path)
        if not compatible or len(compatible) != node.alternatives:
            raise RuntimeError("Число совместимых заказов расходится")
        status = node.status
        if status == "candidate":
            status = "right" if compatible == [node.rule] else "wrong"
        elif node.rule is not None:
            raise RuntimeError("Выдано решение при остановке")
        for rule in compatible:
            if rule in rows:
                raise RuntimeError("Один заказ посчитан дважды")
            rows[rule] = status, len(compatible), len(path) + int(status == "missing"), cost

    visit(root, (), 0)
    if set(rows) != set(support(examples)):
        raise RuntimeError("Не все заказы учтены")
    return rows


def summary(rows):
    counts = Counter(right=0, wrong=0, budget=0, ambiguous=0, missing=0, questions=0,
                     needs_human=0, forecasts=0, largest=0)
    for status, remaining, questions, forecasts in rows.values():
        counts[status] += 1
        counts["needs_human"] += remaining > 1
        counts["largest"] = max(counts["largest"], remaining)
        counts["questions"] += questions
        counts["forecasts"] += forecasts
    # Каждый лист проверяется один раз на всех 400 парах. В таблице он
    # представлен по одной строке на каждый из оставшихся вариантов.
    classes = Counter(remaining for _, remaining, _, _ in rows.values())
    leaves = sum(amount // size for size, amount in classes.items())
    return dict(tasks=len(rows), checks=400 * leaves, **counts)


def compare(old, new):
    if old.keys() != new.keys():
        raise ValueError("Разные заказы")
    gained = [r for r in old if old[r][0] != "right" and new[r][0] == "right"]
    lost = [r for r in old if old[r][0] == "right" and new[r][0] != "right"]
    return dict(gained=len(gained), lost=len(lost), example_gain=gained[:1], example_loss=lost[:1])


if __name__ == "__main__":
    trees = {(b, mode): req.plan(mode, b) for b in BUDGETS for mode in req.POLICIES}
    print(json.dumps(dict(mode="examples", **summary(assess(req.plan("joint", 0))))))
    missing = req.respond(trees[8, "joint"], None)
    print(json.dumps(dict(mode="silent", **summary(assess(missing)))))
    for b in BUDGETS:
        results = {}
        for mode in req.POLICIES:
            tree = trees[b, mode]
            rows = results[mode] = assess(tree)
            print(json.dumps(dict(limit=b, mode=mode, first=vars(tree.question), **summary(rows))))
        if results["matched"] != results["terms"]:
            raise RuntimeError("Равносильные вопросы дали разные результаты")
        for old, new in (("totals", "terms"), ("price_first", "term_first"),
                         ("price_first", "joint"), ("term_first", "joint")):
            print(json.dumps(dict(limit=b, before=old, after=new, **compare(results[old], results[new]))))
