"""R25–R30. Публичные числовые строки, множество пар порогов и диалог окна."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import permutations, product
from math import prod
from pathlib import Path
from random import Random

from construction import engine
from construction.research import discount_front as df


IDS = tuple(Path(__file__).with_name("catalogue_ids.txt").read_text().split())
BASE = tuple(k for k in IDS if len(k) == 5)
QUESTIONS = tuple(tuple((i >> j) & 1 for j in range(3)) for i in range(8)) + tuple(
    permutations((2, 3, 5)))


def apply(code, inputs):
    """Польская запись из каталога, без выполнения текстов исходников."""
    stack = []
    for c in code:
        if c in "abcd":
            stack.append(inputs[ord(c)-97])
        else:
            b, a = stack.pop(), stack.pop()
            stack.append(a+b if c == "+" else a-b if c == "-" else a*b)
    return stack[0]


@lru_cache(maxsize=None)
def coefficients(code):
    """Второй путь через точные коэффициенты многочлена Кузницы."""
    def parse(i):
        if code[i] in "abcd":
            return ord(code[i])-97, i-1
        right, j = parse(i-1)
        left, k = parse(j)
        return (code[i], left, right), k
    tree, i = parse(len(code)-1)
    if i != -1:
        raise ValueError("Лишний операнд")
    return engine.signature(tree)


def expanded(code, inputs):
    return sum(k*prod(inputs[i] for i in term) for term, k in coefficients(code))


@dataclass(frozen=True)
class Case:
    axes: tuple
    amount: int
    rows: tuple


def bill(code, pair, axes, amount, x):
    discount = amount if all(x[j] >= v for j, v in zip(axes, pair, strict=True)) else 0
    return apply(code+"d-", (*x, discount))


def control(code, pair, axes, amount, x):
    i, j = axes
    return expanded(code, x) - (0 if x[i] < pair[0] or x[j] < pair[1] else amount)


def validate(case):
    i, j = case.axes
    if (type(i) is not int or type(j) is not int or i == j or {i, j} - {0, 1, 2}
            or type(case.amount) is not int or not 1 <= case.amount <= 100
            or not 1 <= len(case.rows) <= 12):
        raise ValueError("Неверные условия")
    seen = set()
    for x, y in case.rows:
        if (len(x) != 3 or any(type(v) is not int or abs(v) > 100 for v in x)
                or type(y) is not int or not -(2**31) <= y < 2**31 or x in seen):
            raise ValueError("Недопустимый пример")
        seen.add(x)


def possible(case):
    """Аналог DiscountTerms.possible с сохранением списка формул каждой пары."""
    validate(case)
    first, second = case.axes
    live = {}
    for code in BASE:
        xmax = ymax = 100
        no = []
        for x, expected in case.rows:
            diff = apply(code, x)-expected
            if diff == case.amount:
                xmax, ymax = min(xmax, x[first]), min(ymax, x[second])
            elif diff == 0:
                no.append((x[first], x[second]))
            else:
                break
        else:
            for a in range(-99, xmax+1):
                low = max((y+1 for x, y in no if x >= a), default=-99)
                for b in range(low, ymax+1):
                    live.setdefault((a, b), []).append(code)
    return {p: tuple(live[p]) for p in sorted(live)}


def brute(case):
    """Сверка на всех 40 000 точках для каждой совместимой базовой формулы."""
    first, second = case.axes
    result = {}
    for code in BASE:
        observations = [(x[first], x[second], expanded(code, x)-total)
                        for x, total in case.rows]
        if any(diff not in (0, case.amount) for _, _, diff in observations):
            continue
        for a in range(-99, 101):
            for b in range(-99, 101):
                for x, y, diff in observations:
                    if (x >= a and y >= b) != (diff > 0):
                        break
                else:
                    result.setdefault((a, b), []).append(code)
    return {p: tuple(v) for p, v in result.items()}


def corpus(holdout=False):
    """Сначала строятся наблюдения. Истинная программа остаётся у проверяющего."""
    rng = Random(3059 if holdout else 2501)
    seen = set()
    # Непересекающиеся физические области для разработки и контроля.
    low, high = (8, 94) if holdout else (-99, -10)
    for index in range(len(BASE)*(40 if holdout else 12)):
        while True:
            a, b = rng.randint(low, high), rng.randint(low, high)
            if (a, b) not in seen:
                seen.add((a, b))
                break
        width, height = rng.choice(((2, 3), (3, 3), (3, 4), (4, 4), (5, 4), (4, 6)))
        end = a+width-1, b+height-1
        amount = rng.randint(1, 100)
        axes = tuple(rng.sample(range(3), 2))
        points = [(a-1, 100), (100, b-1), end]
        if index % 3:
            points.append((rng.randrange(a, end[0]), rng.randrange(b, end[1])))
        code = BASE[index % len(BASE)]
        pair = end if index % 2 else (a, end[1])
        rows = []
        for x, y in points:
            row = [0 if index % 4 == 0 else rng.randint(-99, 100)]*3
            row[axes[0]], row[axes[1]] = x, y
            inputs = tuple(row)
            rows.append((inputs, control(code, pair, axes, amount, inputs)))
        yield Case(axes, amount, tuple(rows)), (pair, code)


def encode(pairs):
    """Сжимаем только действительные координаты порогов, край 100 остаётся простым."""
    scales = []
    for values in zip(*pairs, strict=True):
        levels = sorted(set(values))
        if len(levels) > len(df.AXIS):
            raise ValueError("За пределами точного стенда")
        scales.append(dict(zip(levels, df.AXIS[-len(levels):], strict=True)))
    return {p: tuple(level[x] for level, x in zip(scales, p, strict=True)) for p in pairs}


def finish(case, live, pair):
    """По известным порогам разбираем возможные формулы по Formula.question."""
    depths = {}
    calls = 0

    def walk(codes, depth):
        nonlocal calls
        if len(codes) == 1:
            depths[codes[0]] = depth
            return
        if depth+len(case.rows) >= 12:
            return
        best = None
        for x in QUESTIONS:
            groups = {}
            for code in codes:
                calls += 1
                answer = bill(code, pair, case.axes, case.amount, x)
                groups.setdefault(answer, []).append(code)
            counts = list(map(len, groups.values()))
            score = max(counts), sum(n*n for n in counts)
            if best is None or score < best:
                best = score
                chosen = x, groups
        x, groups = chosen
        if len(groups) < 2:
            raise RuntimeError("Вопрос не различает формулы")
        for value, group in groups.items():
            for code in group:
                if control(code, pair, case.axes, case.amount, x) != value:
                    raise RuntimeError("Неверная ветвь формулы")
            walk(group, depth+1)

    walk(live[pair], 0)
    return depths, calls


def prepare(case):
    live = possible(case)
    if not live:
        raise ValueError("Нет совместимых программ")
    mapping = encode(live)
    rules = tuple(mapping.values())
    old, forecasts = df.balanced(rules)
    mark = max(1, (len(rules)-1).bit_length()-1)
    cap = max(max(old.values()), mark+1)+1
    return live, mapping, (rules, old, mark, cap), forecasts


def limits(data, delay):
    rules, old, mark, cap = data
    due = {r: min(mark if d <= mark else cap, cap if delay is None else d+delay)
           for r, d in old.items()}
    return rules, due, old, mark, cap
