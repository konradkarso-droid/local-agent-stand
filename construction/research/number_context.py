"""R35. Только целые. 0 — Python int, 32 и 64 — знаковые Int и Long JVM."""
from dataclasses import dataclass
from typing import NamedTuple


MIN32, MAX32 = -(2**31), 2**31-1
MIN64, MAX64 = -(2**63), 2**63-1


@dataclass(frozen=True)
class Context:
    width: int
    floor: bool
    remainder: bool = False
    inclusive: bool = True
    threshold: int = 0
    amount: int = 7
    low: int = MIN64
    high: int = MAX64

    def __post_init__(self):
        if type(self.width) is not int or self.width not in (0, 32, 64):
            raise ValueError("Неподдерживаемый тип целых")
        if any(type(x) is not bool for x in (self.floor, self.remainder, self.inclusive)):
            raise ValueError("Неизвестный режим")
        if any(type(x) is not int for x in (self.threshold, self.amount, self.low, self.high)):
            raise ValueError("Требуются целочисленные параметры")
        if not (MIN64 <= self.low <= self.high <= MAX64 and MIN32 <= self.threshold <= MAX32
                and 0 <= self.amount <= MAX32):
            raise ValueError("Недопустимые границы")

    def contains(self, row):
        low, high = self.low, self.high
        if self.width == 32:
            low, high = max(low, MIN32), min(high, MAX32)
        return all(low <= x <= high for x in row)


class Trace(NamedTuple):
    status: str
    product: int | None = None
    total: int | None = None
    q: int | None = None
    r: int | None = None
    hit: int | None = None
    answer: int | None = None


def validate(row):
    if (type(row) is not tuple or len(row) != 4
            or any(type(x) is not int or not MIN64 <= x <= MAX64 for x in row)):
        raise ValueError("Нужны четыре целых числа из входного диапазона опыта")


def narrow(value, width):
    if not width:
        return value
    sign = 1 << (width-1)
    return (value+sign) % (2*sign)-sign


def division(total, d, ctx):
    q = abs(total)//abs(d)
    if (total < 0) != (d < 0):
        q = -q
    r = total-q*d
    if ctx.floor and r and (total < 0) != (d < 0):
        q, r = q-1, r+d
    return narrow(q, ctx.width), r


def evaluate(ctx, row):
    """Модель для планировщика. Все промежуточные значения входят в сверку."""
    validate(row)
    return evaluated_input(ctx, row)


def evaluated_input(ctx, row):
    """Общая ветвь после единственной проверки формы входа."""
    if not ctx.contains(row):
        return Trace("outside")
    a, b, c, d = row
    p = narrow(a*b, ctx.width)
    total = narrow(p+c, ctx.width)
    if not d:
        return Trace("zero", p, total)
    q, r = division(total, d, ctx)
    selected = r if ctx.remainder else q
    hit = int(selected >= ctx.threshold if ctx.inclusive else selected > ctx.threshold)
    return Trace("ok", p, total, q, r, hit, narrow(selected-ctx.amount*hit, ctx.width))


def python_native(ctx, row):
    """Контроль на настоящих Python int. Никаких свёрток после умножения."""
    if ctx.width != 0:
        raise ValueError("Контроль Python принимает режим int без ограничения разрядности")
    a, b, c, d = row
    if min(row) < ctx.low or max(row) > ctx.high:
        return Trace("outside")
    product = a*b
    total = product+c
    try:
        q, r = divmod(total, d)
    except ZeroDivisionError:
        return Trace("zero", product, total)
    if not ctx.floor and r and q < 0:
        q += 1
        r -= d
    piece = r if ctx.remainder else q
    hit = piece > ctx.threshold or (ctx.inclusive and ctx.threshold == piece)
    return Trace("ok", product, total, q, r, int(hit), piece-ctx.amount if hit else piece)
