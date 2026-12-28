"""Опыт F29. Один из трёх или четырёх входов можно использовать дважды."""
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from itertools import combinations, permutations, product
from random import Random


def polynomial(tree):
    """Точный ключ для +, −, ×. В мономе (0, 0) два множителя A."""
    if type(tree) is int:
        return {(tree,): 1}
    op, a, b = tree
    left, right = polynomial(a), polynomial(b)
    if op == "*":
        terms = Counter()
        for x, u in left.items():
            for y, v in right.items():
                terms[tuple(sorted(x + y))] += u * v
    elif op in ("+", "-"):
        terms = Counter(left)
        for y, v in right.items():
            terms[y] += v if op == "+" else -v
    else:
        raise ValueError(op)
    return {key: value for key, value in terms.items() if value}


def signature(tree):
    return tuple(sorted(polynomial(tree).items()))


def bound(tree, limit):
    """Ограничение на модуль каждой промежуточной величины, включая корень."""
    if type(tree) is int:
        return limit
    op, left, right = tree
    a, b = bound(left, limit), bound(right, limit)
    return max(a, b, a * b if op == "*" else a + b)


def catalogue(forge, size, reusable=None):
    if size not in (3, 4):
        raise ValueError("Нужны три или четыре входа")
    parts = forge.arithmetic_parts(size)

    @lru_cache(maxsize=None)
    def assemble(leaves):
        unique = frozenset(leaves)
        if len(unique) == len(leaves):
            return parts[unique]
        # Делим дерево в корне. Две копии одной буквы могут остаться
        # вместе или уйти в разные части. Одинаковые разбиения берём один раз.
        found, seen = {}, set()
        for width in range(1, len(leaves)):
            for left in combinations(leaves, width):
                if left in seen:
                    continue
                seen.add(left)
                other = list(leaves)
                for letter in left:
                    other.remove(letter)
                for a, b, op in product(assemble(left), assemble(tuple(other)), forge.OPS):
                    tree = (op, a, b)
                    if bound(tree, forge.LIMIT) <= 2**31 - 1:
                        found.setdefault(signature(tree), tree)
        return tuple(found.values())

    # Ранее построенное выражение остаётся первым представителем своего класса.
    base = tuple(range(size))
    allowed = base if reusable is None else tuple(reusable)
    if any(type(i) is not int or i not in base for i in allowed):
        raise ValueError("Неизвестный вход в условии повторного использования")
    result = {signature(t): t for t in forge.rules(size)}
    for repeat in base:
        if repeat not in allowed:
            continue
        for tree in assemble(tuple(sorted((*base, repeat)))):
            key = signature(tree)
            if set(base) == {i for term, _ in key for i in term}:
                result.setdefault(key, tree)
    return tuple(result.values())


def ordinary(size):
    yield from product((0, 1), repeat=size)
    yield from permutations((2, 3, 5, 7)[:size])


def questions(size):
    # Небольшие разные по модулю числа, оба знака. Ответы задач неизвестны.
    for row in ((-7, 17, 13, 11), (11, 3, -17, 7), (5, -13, 2, 11), (17, -2, -7, 13)):
        yield row[:size]


@dataclass(frozen=True)
class Plan:
    inputs: tuple
    forecasts: int
    worst: int


@dataclass(frozen=True)
class Pair:
    inputs: tuple
    forecasts: int
    comparisons: int
    predicted: dict = field(repr=False)

    def next(self, used, live=None):
        options = [row for row in self.inputs if row not in used]
        if options:
            if live is None or len(options) == 1:
                return options[0]
            # Вторая проба гарантированно разделит остаток. Поэтому здесь
            # считаем, для скольких версий она вообще понадобится.
            def extra(row):
                counts = Counter(self.predicted[row][t] for t in live)
                return sum(n for n in counts.values() if n > 1)
            return min(options, key=extra)
        # Если при двух известных ответах осталась ничья, что-то изменилось
        # в каталоге. Брать первый вариант по порядку запрещено.
        raise ValueError("Пара больше не разделяет каталог")


def prepare_pair(forge, size, trees, *, positive_examples=False, magnitudes=range(2, 20)):
    """Поиск без примеров владельца. Свидетельство относится к данному каталогу."""
    rng = Random(67)
    probes = []
    for _ in range(16):
        sample = rng.sample(magnitudes, size)
        probes.append(tuple(v if positive_examples or i % 2 else -v for i, v in enumerate(sample)))
    columns = {x: tuple(forge.value(t, x) for t in trees) for x in probes}

    def priority(x):
        counts = Counter(columns[x])
        return len(trees) - sum(n == 1 for n in counts.values()), max(counts.values()), x

    order = sorted(columns, key=priority)
    checks = 0
    for i, x in enumerate(order):
        for y in order[i+1:]:
            seen = set()
            for pair in zip(columns[x], columns[y], strict=True):
                checks += 1
                if pair in seen:
                    break
                seen.add(pair)
            else:
                predictions = {p: dict(zip(trees, columns[p], strict=True)) for p in (x, y)}
                return Pair((x, y), len(columns) * len(trees), checks, predictions)
    raise ValueError("Среди проб нет пары, разделяющей весь каталог")


def choose(forge, size, matches, used, *, strategy="mixed"):
    """Раннее завершение допустимо только при полном разделении вариантов."""
    if len(matches) < 2 or strategy not in ("ordinary", "mixed"):
        raise ValueError("Нужны конкурирующие варианты и способ выбора")
    probes = ordinary(size) if strategy == "ordinary" else questions(size)
    best = None
    cost = 0

    def score(inputs):
        nonlocal cost, best
        if inputs in used:
            return False
        counts = Counter(forge.value(t, inputs) for t in matches)
        cost += len(matches)
        rank = max(counts.values()), sum(n * n for n in counts.values()), inputs
        if len(counts) > 1 and (best is None or rank < best):
            best = rank
        return rank[0] == 1

    for inputs in probes:
        if score(inputs) and strategy == "mixed":
            break
    if best is None and strategy == "mixed":
        # Степень по каждой букве не больше двух. Трёх значений достаточно,
        # чтобы различить разные многочлены при вырожденных пробах.
        for inputs in product((-1, 0, 1), repeat=size):
            if score(inputs):
                break
    if best is None:
        return Plan((), cost, len(matches))
    return Plan(best[2], cost, best[0])


def filter_rules(forge, matches, inputs, answer):
    result = []
    for tree in matches:
        direct = forge.value(tree, inputs) == answer
        if direct != forge.fits(tree, inputs, answer):
            raise ValueError("Доски разошлись")
        if direct:
            result.append(tree)
    return result


class Constructor:
    """Опыт в памяти. Подготовка общая, у каждого заказа отдельная история."""

    def __init__(self, forge, size, reusable=None, *, positive_examples=False):
        self.forge = forge
        self.size = size
        self.trees = catalogue(forge, size, reusable)
        self.positive_examples = positive_examples
        self.pair = prepare_pair(forge, size, self.trees, positive_examples=positive_examples)

    def build(self, examples, ask, control, *, adaptive=False):
        """ask видит только входы. Контроль предоставляется после завершения поиска."""
        live, used, questions_asked = self.trees, set(), []

        def check(inputs, answer):
            if (not self.forge.valid_args(list(inputs), self.size) or not self.forge.int32(answer)
                    or tuple(inputs) in used):
                raise ValueError("Неверный или повторный пример")
            if self.positive_examples and min(inputs) <= 0:
                raise ValueError("Входы примера должны быть положительными")
            used.add(tuple(inputs))

        if not 1 <= len(examples) <= 15:
            raise ValueError("Нужно от 1 до 15 примеров")
        for inputs, answer in examples:
            check(inputs, answer)
            live = filter_rules(self.forge, live, inputs, answer)
        while len(live) > 1:
            if len(questions_asked) == 2 or len(used) >= 15:
                return dict(status="limit", questions=questions_asked)
            x = self.pair.next(used, live if adaptive else None)
            y = ask(x)
            questions_asked.append(x)
            if y is None:
                return dict(status="unanswered", questions=questions_asked)
            check(x, y)
            live = filter_rules(self.forge, live, x, y)
        if not live:
            return dict(status="no_rule", questions=questions_asked)
        tree, = live
        rows = control()
        if not 1 <= len(rows) <= 16 - len(used):
            raise ValueError("Нужен отдельный контроль в пределах 16 строк")
        for inputs, answer in rows:
            check(inputs, answer)
            if not filter_rules(self.forge, (tree,), inputs, answer):
                return dict(status="veto", questions=questions_asked)
        files = self.forge.launchers(self.size)
        for lang in self.forge.LANGUAGES:
            for name, code in self.forge.sources(tree, self.size, lang).items():
                files[lang + "/" + name] = code
        return dict(status="candidate", questions=questions_asked, files=files,
                    formula=self.forge.formula(tree, "abcd"[:self.size]))
