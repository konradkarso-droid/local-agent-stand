"""Опыт конструктора из проверенного снимка. Возвращаем только числа и форму деревьев."""
import sys
from pathlib import Path


def postfix(tree):
    if type(tree) is int:
        return "abcd"[tree]
    op, a, b = tree
    return postfix(a) + postfix(b) + str("+-*".index(op))


def reflect(tree):
    if type(tree) is int:
        return tree
    op, a, b = tree
    return op, reflect(b), reflect(a)


def profile(forge, mode="balanced"):
    # Не даём порядку канонизации в rules превратиться в априорный выбор
    # стороны. Отражение меняет смысл вычитания, заново считаем оба ответа.
    rules = forge.rules(4)
    if len(rules) != 266 or mode not in ("balanced", "catalogue"):
        raise ValueError("Неизвестный каталог")
    yield " ".join(str(forge.value((op, 0, 1), (7, 3))) for op in "+-*")
    trees = (*rules, *map(reflect, rules)) if mode == "balanced" else rules
    for tree in trees:
        for x in ((2, 3, 5, 7), (0, 2, 1, -3), (-5, -2, 3, 0), (1, 0, -1, 2)):
            y = forge.value(tree, x)
            for goal in (y, y + 1):
                if forge.fits(tree, x, goal) != (goal == y):
                    raise ValueError("Доски Кузницы разошлись")
                yield " ".join(map(str, (postfix(tree), *x, goal, y)))


if __name__ == "__main__":
    sys.path.append(str(Path(sys.argv[1]).resolve(strict=True)))
    import program_build
    for line in profile(program_build, sys.argv[2]):
        print(line)
