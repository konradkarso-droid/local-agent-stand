"""R17. Перепланирование до вопроса с защитой сроков уже различимых заказов R03."""
from collections import Counter
from functools import lru_cache
from itertools import product
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import requirements as req, r03


def build(limit, width, baseline, questions, examples=req.EXAMPLES):
    """На входе только публичные условия и дерево прежнего планировщика."""
    if type(limit) is not int or type(width) is not int or not 1 <= limit <= 8 or not 2 <= width <= 32:
        raise ValueError("Недопустимый предел")
    rules = [r for r in product(range(1, 21), repeat=2)
             if all(q.predicts_yes(r) == q.index(a) for q, a in examples)]
    if not rules:
        raise ValueError("Противоречие во входных условиях")
    all_rules = (1 << len(rules)) - 1
    masks = {q: sum(q.predicts_yes(r) << i for i, r in enumerate(rules)) for q in questions}
    cost = Counter(predictions=len(rules) * len(masks))
    deadlines = [0] * (limit + 1)

    def protect(node, group, depth):
        if node.status == "candidate" and group.bit_count() == 1:
            deadlines[depth] |= group
        elif node.status == "ask" and depth < limit:
            yes = group & masks[node.question]
            protect(node.branches[0], group ^ yes, depth + 1)
            protect(node.branches[1], yes, depth + 1)

    protect(baseline, all_rules, 0)
    for i in range(1, len(deadlines)):
        deadlines[i] |= deadlines[i - 1]
    optional = all_rules ^ deadlines[-1]

    def lower(group, left):
        # Если версий больше, чем листьев, в листьях по 2..width останется
        # как минимум excess версий сверх первой и ещё по одной на лист.
        excess = max(0, group.bit_count() - (1 << left))
        return excess + (excess + width - 2) // (width - 1)

    def cuts(group):
        seen = set()
        for q, mask in masks.items():
            cost["partitions"] += 1
            yes = group & mask
            if yes and yes != group and yes not in seen:
                seen.add(yes)
                yield q, group ^ yes, yes

    def leaf(group):
        return req.Node("candidate", 1, rule=rules[group.bit_length() - 1])

    @lru_cache(maxsize=None)
    def trial(group, left, allowance):
        size = group.bit_count()
        if size == 1:
            return leaf(group)
        if deadlines[limit - left] & group:
            return None
        if not left:
            if size <= min(width, allowance):
                return req.Node("budget", size)
            return None
        for q, no, yes in cuts(group):
            a, b = lower(no, left - 1), lower(yes, left - 1)
            if a + b > allowance:
                continue
            x, y = (no & optional).bit_count(), (yes & optional).bit_count()
            if a > x or b > y:
                continue
            # При отказе любой ветви обе группы остаются доступны. На проверку
            # следующего разбиения не уходит ни одного ответа заказчика.
            for lost in range(a, min(x, allowance - b) + 1):
                cost["attempts"] += 1
                first = trial(no, left - 1, lost)
                if first is not None:
                    second = trial(yes, left - 1, min(y, allowance - lost))
                    if second is not None:
                        return req.Node("ask", size, question=q, branches=(first, second))
                cost["undo"] += 1
        return None

    def extend(node, group):
        if node.status == "candidate":
            return node
        if node.status == "ask":
            q = node.question
            yes = group & masks[q]
            children = node.branches
        else:
            # После лимита честно оплачиваем оставшиеся вопросы в порядке R03.
            q, _, yes = min(cuts(group), key=lambda t: max(t[1].bit_count(), t[2].bit_count()))
            children = (node, node)
        pair = tuple(leaf(g) if g.bit_count() == 1 else extend(child, g)
                     for child, g in zip(children, (group ^ yes, yes), strict=True))
        return req.Node("ask", group.bit_count(), question=q, branches=pair)

    for loss in range(lower(all_rules, limit), optional.bit_count() + 1):
        tree = trial(all_rules, limit, loss)
        if tree is not None:
            cost.update(states=trial.cache_info().misses, reuse=trial.cache_info().hits)
            trial.cache_clear()
            return tree, extend(tree, all_rules), cost
    raise ValueError("Нет дерева с заданной защитой")


def price_blind_spots(tree):
    """Audit the fixed tree after planning. Count only forced changes of question type."""
    examples = []

    def visit(node, live):
        if not node.branches:
            return
        q = node.question
        if q in req.TERMS and all(len({price.predicts_yes(r) for r in live}) == 1 for price in req.LIMITED):
            examples.append((live, vars(q)))
        for i, child in enumerate(node.branches):
            visit(child, [r for r in live if q.predicts_yes(r) == i])

    visit(tree, r03.support(req.EXAMPLES))
    return examples


def run():
    base = req.plan("joint", 8)
    old = r03.assess(base)
    report = []
    for width in (2, 3, 4, 32):
        tree, full, cost = build(8, width, base, req.POLICIES["joint"][0])
        short, final = r03.assess(tree), r03.assess(full)
        if (any(final[r][0] != "right" for r in old)
                or any(short[r][0] != "right" or short[r][2] > t[2]
                       for r, t in old.items() if t[0] == "right")):
            raise RuntimeError("Нарушена защита или дерево осталось неполным")
        summary = r03.summary(short)
        summary.pop("forecasts")  # прогнозы таблицы общие для всех путей
        forced = price_blind_spots(tree)
        report.append(dict(width=width, cost=cost, short=summary, forced=len(forced),
                           first_forced=forced[:1],
                           gained=[r for r in old if old[r][0] != "right" and short[r][0] == "right"],
                           depths=Counter(t[2] for t in final.values()),
                           total=sum(t[2] for t in final.values()),
                           later=[r for r, t in final.items() if t[2] > 9]))
    return report


if __name__ == "__main__":
    print(json.dumps(run(), ensure_ascii=False))
