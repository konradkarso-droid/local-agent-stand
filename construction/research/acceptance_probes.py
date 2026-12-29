"""R28–R30. До контрольных ответов строим различающие примеры для заданного каталога."""
from dataclasses import dataclass

from construction.research import catalogue_dialogue as cd


@dataclass(frozen=True)
class Candidate:
    revision: int
    code: str
    pair: tuple
    axes: tuple
    amount: int
    occupied: tuple

    def validate(self):
        if (type(self.revision) is not int or self.revision < 1 or self.code not in cd.BASE
                or len(self.pair) != 2 or any(type(v) is not int or not -99 <= v <= 100
                                             for v in self.pair)):
            raise ValueError("Неверный кандидат")
        cd.validate(cd.Case(self.axes, self.amount, tuple((x, 0) for x in self.occupied)))


@dataclass(frozen=True)
class Proposal:
    candidate: Candidate
    probes: tuple
    unresolved: tuple
    predictions: int


def window_points(candidate):
    """Порядок четырёх обязательных проверок WindowsCalculator.kt."""
    i, j = candidate.axes
    a, b = candidate.pair
    fixed = next(z for z in range(101) if all(x[3-i-j] != z for x in candidate.occupied))
    for k in range(4):
        row = [fixed]*3
        row[i], row[j] = a-1+k//2, b-1+k%2
        yield tuple(row)


def selected_points(candidate):
    i, j = candidate.axes
    a, b = candidate.pair
    for (x, y), z in zip(((a, b), (a-1, b), (a, b-1)), (17, -31, 53), strict=True):
        row = [z]*3
        row[i], row[j] = x, y
        while tuple(row) in candidate.occupied:
            row[3-i-j] += 1
        yield tuple(row)


def propose(candidate, *, window=False, tick=None):
    """Для иной формулы допустим даже произвольный выбор скидки на каждой строке."""
    candidate.validate()
    other = tuple(c for c in cd.BASE if c != candidate.code)
    rows = []
    calls = 0

    def evaluate(code, point):
        nonlocal calls
        if tick is not None:
            tick()
        calls += 1
        return cd.apply(code, point)

    def try_row(point):
        i, j = candidate.axes
        a, b = candidate.pair
        price = evaluate(candidate.code, point)
        if point[i] >= a and point[j] >= b:
            price -= candidate.amount
        remaining = tuple(code for code in other
                          if evaluate(code, point) in (price, price+candidate.amount))
        return remaining, (point, price)

    points = window_points(candidate) if window else selected_points(candidate)
    for point in points:
        other, row = try_row(point)
        rows.append(row)
    if other and not window:
        # Стоимость всех отклонённых проб остаётся в счётчике.
        for point in ((37, -67, 83), (-59, 71, 23), (79, 2, -11), *cd.QUESTIONS):
            if point in candidate.occupied or any(row[0] == point for row in rows):
                continue
            remaining, row = try_row(point)
            if not remaining:
                rows.append(row)
                other = remaining
                break
    return Proposal(candidate, tuple(rows), other, calls)


def verdict(plan, candidate, evidence, *, independent):
    """Сверка уже полученных контрольных строк. Установление происхождения вне модели."""
    if plan.candidate != candidate:
        return "stale"
    if plan.unresolved:
        return "unresolved"
    i, j = candidate.axes
    a, b = candidate.pair
    points = tuple(x for x, _ in plan.probes)
    needed = {(a, b), (a-1, b), (a, b-1)}
    if (len(points) not in (3, 4) or len(set(points)) != len(points)
            or set(points).intersection(candidate.occupied)
            or not needed <= {(x[i], x[j]) for x in points}):
        return "incomplete"
    if independent is not True:
        return "shared"
    if len(evidence) != len(plan.probes):
        return "missing"
    for (x, value), (point, expected) in zip(evidence, plan.probes, strict=True):
        if (type(x) is not tuple or len(x) != 3 or any(type(n) is not int for n in x)
                or x != point or type(value) is not int or not -(2**31) <= value < 2**31):
            return "invalid"
        if value != expected:
            return "refuted"
    return "confirmed"
