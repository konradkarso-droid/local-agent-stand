"""R24. Порог скидки по двум возрастающим величинам на неравномерной сетке."""
from functools import lru_cache
from itertools import product

from construction.research import one_front, requirements as req


AXIS = (-99, -61, -15, -1, 0, 3, 10, 28, 79, 100)
LEVEL = {value: i for i, value in enumerate(AXIS)}
GRID = tuple(product(AXIS, repeat=2))
# Внутри каждого вида вопросов сохраняем порядок x, y. Точка (100,100)
# у любой версии даёт положительный ответ.
QUESTIONS = tuple(sorted(GRID[:-1], key=lambda q: 100 not in q))


def encode(rule):
    """Диапазон 5–14 даёт всем вопросам единичную цену без штрафа расширения."""
    x, y = rule
    if type(x) is not int or type(y) is not int or x not in LEVEL or y not in LEVEL:
        raise ValueError("Порог вне заданной сетки")
    return 5+LEVEL[x], 14-LEVEL[y]


def translate(point):
    a, b = encode(point)
    return req.Question(None if a == 14 else a, None if b == 5 else b)


def transferred(rules, due, old, mark, cap):
    """Планы без сведений об ответах конкретной программы."""
    if set(rules) != set(due) or set(rules) != set(old):
        raise ValueError("Не все сроки заданы")
    codes = tuple(encode(r) for r in rules)
    questions = tuple(map(translate, QUESTIONS))
    return one_front.Frontier(codes, questions, dict(zip(codes, map(due.get, rules))),
                              dict(zip(codes, map(old.get, rules))), mark=mark, cap=cap)


def decode(tree):
    if tree.status == "candidate":
        a, b = tree.rule
        return AXIS[a-5], AXIS[14-b]
    q = tree.question
    original = (100 if q.units is None else AXIS[q.units-5],
                100 if q.km is None else AXIS[14-q.km])
    return original, *(decode(child) for child in tree.branches)


def total(rule, point, z=43):
    """Второе описание. До скидки x+y+z. Скидка 17, когда нет причины отказа."""
    x, y = point
    a, b = rule
    return x+y+z if x < a or y < b else x+y+z-17


def positive(rule, point):
    return total(rule, point) + 17 == point[0]+point[1]+43


def balanced(rules):
    """Прямое правило равного деления с приоритетом простого вопроса."""
    old = {}
    forecasts = 0

    def choose(group, depth):
        nonlocal forecasts
        if len(group) == 1:
            old[group[0]] = depth
            return
        best = len(group)
        for q in QUESTIONS:
            yes = tuple(r for r in group if positive(r, q))
            forecasts += len(group)
            worst = max(len(yes), len(group)-len(yes))
            if worst < best:
                best = worst
                right = yes
        choose(tuple(r for r in group if r not in right), depth+1)
        choose(right, depth+1)

    choose(tuple(rules), 0)
    return old, forecasts


def direct(rules, due, old, mark, cap):
    """Независимый расчёт на физических координатах. Масок и наследования нет."""
    cuts = [(q, frozenset(r for r in rules if positive(r, q))) for q in QUESTIONS]

    @lru_cache(maxsize=None)
    def search(group, depth):
        if any(depth > due[r] for r in group) or len(group) > 2**(cap-depth):
            return {}
        if len(group) == 1:
            rule, = group
            score = depth, int(depth > old[rule]), 0, depth
            return {int(depth <= mark): (score, rule)}
        if any(depth == due[r] for r in group):
            return {}
        best = {}
        # Все вопросы одинаковой цены. При равной оценке остаётся самый
        # ранний из вопросов с тем же направленным разбиением.
        seen = set()
        for i, (q, yes) in enumerate(cuts):
            right = group & yes
            if not right or right == group or right in seen:
                continue
            seen.add(right)
            left_plans = search(group-right, depth+1)
            if not left_plans:
                continue
            right_plans = search(right, depth+1)
            for x, (a, first) in left_plans.items():
                for y, (b, second) in right_plans.items():
                    value = a[0]+b[0], a[1]+b[1], 0, max(a[3], b[3]), i, x, y
                    if x+y not in best or value < best[x+y][0]:
                        best[x+y] = value, (q, first, second)
        return best

    plans = search(frozenset(rules), 0)
    search.cache_clear()
    return {n: (v[:4], tree) for n, (v, tree) in plans.items()}


def audit(tree, rules, due, old, mark):
    """Фиксированное дерево. На каждом пути сверяем итог физической формулы."""
    depths = {}
    for rule in rules:
        node = tree
        steps = 0
        while len(node) == 3:
            q, no, yes = node
            node = yes if positive(rule, q) else no
            steps += 1
        if node != rule or steps > due[rule]:
            raise RuntimeError("Неверная скидка или срок")
        depths[rule] = steps
    score = (sum(depths.values()), sum(d > old[r] for r, d in depths.items()),
             0, max(depths.values()))
    return sum(d <= mark for d in depths.values()), score, depths
