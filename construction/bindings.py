"""Проверенное разбиение выражений Кузницы для каталога и испытаний Windows."""
from dataclasses import dataclass
from functools import lru_cache

from construction import engine


def postfix(tree):
    if type(tree) is int:
        return "abcd"[tree]
    op, a, b = tree
    return postfix(a) + postfix(b) + op


def substitute(tree, slots):
    if type(tree) is int:
        return slots[tree]
    op, a, b = tree
    return op, substitute(a, slots), substitute(b, slots)


@dataclass(frozen=True)
class Binding:
    rule: str
    slots: tuple
    join: tuple = ()

    def kind(self, tree, n):
        if self.join:
            return "split"
        if len(self.slots) > n:
            return "repeat"
        return "direct" if postfix(tree) == self.rule else "equivalent"


def index(forge, n):
    if n not in (3, 4):
        raise ValueError("Нужны три или четыре входа")
    plain = tuple(range(n))
    choices = [plain]
    if n == 3:
        # Четвёртый слот получает значение уже известного входа.
        choices.extend((*plain, j) for j in plain)
    bindings = {}
    for slots in choices:
        for tree in forge.rules(len(slots)):
            signature = engine.signature(substitute(tree, slots))
            bindings.setdefault(signature, Binding(postfix(tree), slots))
    return bindings


def leaves(tree):
    if type(tree) is int:
        return (tree,)
    return leaves(tree[1]) + leaves(tree[2])


@lru_cache(maxsize=256)
def _projected(forge, slots):
    result = {}
    for candidate in forge.rules(len(slots)):
        key = engine.signature(substitute(candidate, slots))
        result.setdefault(key, postfix(candidate))
    return result


def split_once(forge, tree, n):
    """Пять листьев в одном расчёте. В каталог передаются только исходные входы."""
    if (n != 4 or len(leaves(tree)) != 5 or set(leaves(tree)) != set(range(n))
            or engine.bound(tree, 100) + 4 >= 2**31):
        return None
    op, left, right = tree
    large_left = len(leaves(left)) > len(leaves(right))
    large, small = (left, right) if large_left else (right, left)
    slots = leaves(large)
    key = engine.signature(large)
    rule = _projected(forge, slots).get(key)
    if rule is None:
        return None
    term = (small,) if type(small) is int else small
    join = ("left" if large_left else "right", op, *term)
    return Binding(rule, slots, join)


def assemblies(forge):
    """Только связи готовых операций. Пользовательские ответы здесь недоступны."""
    lines = []
    for size in (3, 4):
        trees = engine.catalogue(forge, size)
        pair = engine.prepare_pair(forge, size, trees, positive_examples=True)
        for probe in pair.inputs:
            lines.append("Q" + str(size) + "\t" + ",".join(map(str, probe)))
        direct = index(forge, size)
        for tree in trees:
            if len(leaves(tree)) == size:
                continue
            spec = direct.get(engine.signature(tree)) or split_once(forge, tree, size)
            if spec is None:
                raise ValueError(f"Нет сборки для {tree}")
            slots = "".join(map(str, spec.slots))
            lines.append("\t".join((postfix(tree), spec.rule, slots, *map(str, spec.join))))
    return "\n".join(lines) + "\n"
