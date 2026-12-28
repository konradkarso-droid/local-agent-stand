"""Поиск промежуточного расчёта в алгебраически равных формах программы."""
from functools import lru_cache
from itertools import combinations, product
from math import isqrt

from construction import engine


def pieces(n):
    for i in range(n):
        yield ("*", i, i)
        yield ("+", i, i)
    for i, j in combinations(range(n), 2):
        yield ("+", i, j)
        yield ("*", i, j)
        yield ("-", i, j)
        yield ("-", j, i)


def inject(tree, slot, piece):
    if type(tree) is int:
        return piece if tree == slot else tree
    op, a, b = tree
    return op, inject(a, slot, piece), inject(b, slot, piece)


def direct(tree):
    """Доступные пары в единственном дереве первого каталога."""
    if type(tree) is int:
        return
    op, a, b = tree
    if type(a) is int and type(b) is int:
        if a != b or op != "-":
            yield (op, b, a) if op != "-" and b < a else tree
    else:
        yield from direct(a)
        yield from direct(b)


def interval(piece, threshold):
    """Возвращаем весь диапазон неразличимых на целых входах порогов."""
    if piece[1] == piece[2]:
        if piece[0] == "+":
            return (threshold - 1) // 2 * 2 + 1, (threshold + 1) // 2 * 2
        previous = isqrt(threshold - 1)
        return previous**2 + 1, (previous + 1)**2
    return threshold, threshold


@lru_cache(maxsize=2)
def index(n, limit):
    """Сжимаем пару листьев в одну новую переменную, подбираем продолжение.
    Эквивалентность проверяем после обратной подстановки."""
    if n not in (3, 4):
        raise ValueError("Нужны три или четыре входа")

    @lru_cache(maxsize=None)
    def assemble(leaves):
        if len(leaves) == 1:
            return leaves
        variants = {}
        for width in range(1, len(leaves)):
            for left in dict.fromkeys(combinations(leaves, width)):
                right = list(leaves)
                for i in left:
                    right.remove(i)
                for a, b, op in product(assemble(left), assemble(tuple(right)), ("+", "-", "*")):
                    root = (op, a, b)
                    variants.setdefault(engine.signature(root), root)
        return tuple(variants.values())

    plans = {}
    for part in pieces(n):
        for repeat in (None, *range(n)):
            pool = list(range(n))
            if repeat is not None:
                pool.append(repeat)
            pool.remove(part[1])
            if part[2] not in pool:
                continue
            pool.remove(part[2])
            for tree in assemble(tuple(sorted([*pool, n]))):
                root = inject(tree, n, part)
                if engine.bound(root, limit) + 4 >= 2**31:
                    continue
                key = engine.signature(root)
                plans.setdefault(key, {}).setdefault(part, root)
    return plans
