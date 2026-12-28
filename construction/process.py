"""Вложенные условия с нулевой первой поправкой. Поиск по результату и факту входа."""
from bisect import bisect_right
from dataclasses import dataclass, replace
from functools import lru_cache

from construction import engine, nested, parts

WIDTH = nested.LIMIT
# Бит i * WIDTH + j соответствует i-му внешнему порогу и внутреннему j+1.
# Отрицательный ответ исключает прямоугольник, остальные пары сохраняем вместе.
STRIPE = ((1 << (WIDTH * WIDTH)) - 1) // ((1 << WIDTH) - 1)


@lru_cache(maxsize=64)
def thresholds(piece):
    return tuple(dict.fromkeys(parts.interval(piece, k)[1] for k in range(1, WIDTH + 1)))


@dataclass(frozen=True)
class Options:
    piece: tuple
    axis: int
    mask: int
    reverse: bool = False

    @classmethod
    def full(cls, piece, axis):
        return cls(piece, axis, (1 << (WIDTH * len(thresholds(piece)))) - 1)

    def split(self, x):
        """Первая проверка не пройдена, вторая не пройдена, пройдены обе."""
        rank = bisect_right(thresholds(self.piece), nested.partial(self.piece, x))
        return self.partition(rank, max(0, x[self.axis]))

    def partition(self, rank, column):
        outer = self.mask & ((1 << (WIDTH * rank)) - 1)
        inner = self.mask & (STRIPE * ((1 << column) - 1))
        entered = inner if self.reverse else outer
        changed = outer & inner
        return self.mask ^ entered, entered ^ changed, changed

    def bounds(self):
        """Первая и последняя занятые строки и столбцы, нумерация с нуля."""
        first = (self.mask & -self.mask).bit_length() - 1
        last = self.mask.bit_length() - 1
        columns = self.mask
        step = WIDTH
        while step <= last:
            columns |= columns >> step
            step *= 2
        columns &= (1 << WIDTH) - 1
        return (first // WIDTH, last // WIDTH,
                (columns & -columns).bit_length() - 1, columns.bit_length() - 1)

    def probes(self, n, bounds=None):
        """Предлагаем пробы по границам проекций. Считаем по полной маске."""
        first, last, start, end = bounds or self.bounds()
        cuts = thresholds(self.piece)[first:last + 1]
        band = nested.Band(self.axis, start + 1, end + 1, None, None)
        yield from nested.rows(nested.Family(self.piece, cuts, (band,), ()), n, False, False)

    def plan(self, tree, low):
        if self.mask.bit_count() != 1:
            raise ValueError("Осталось несколько пар порогов")
        i, j = divmod(self.mask.bit_length() - 1, WIDTH)
        return nested.Plan(tree, self.piece, thresholds(self.piece)[i], self.axis, j + 1, low, -4)


def narrow(live, x, delta, entered, low):
    remaining = []
    for group in live:
        bits = 0
        for path, mask in enumerate(group.split(x)):
            if delta is not None and delta != (0, low, -4)[path]:
                continue
            if entered is None or entered == (path > 0):
                bits |= mask
        if bits:
            remaining.append(replace(group, mask=bits))
    return remaining


def distinct(live):
    """У одинаковых правил с двумя порядками проверки одна итоговая функция."""
    masks = {}
    for group in live:
        key = group.piece, group.axis
        masks[key] = masks.get(key, 0) | group.mask
    return sum(mask.bit_count() for mask in masks.values())


def propose(live, n, low, mode, costs, *, exclude=(), confirm=None, extra=()):
    """Сначала делим по результату. При равном качестве лишний канал не открываем."""
    best = choice = None
    rows = dict.fromkeys(extra)
    for group in live:
        rows.update(dict.fromkeys(group.probes(n)))
    for x in rows:
        if x in exclude:
            continue
        a = b = c = 0
        for group in live:
            outside, inside, changed = group.split(x)
            a += outside.bit_count()
            b += inside.bit_count()
            c += changed.bit_count()
        costs["rows"] += 1
        costs["groups"] += len(live)
        channels = {"result": (a, b, c) if low else (a + b, c)}
        if mode == "choose":
            channels["entered"] = (a, b + c)
        if mode in ("paired", "either_order"):
            channels["both"] = (a, b, c)
        for channel, sizes in channels.items():
            if max(sizes) == sum(sizes):
                continue
            score = sum(s*s for s in sizes), max(sizes), channel != "result"
            if confirm is not None:
                # Сколько соперников останется, если проверяемая версия права?
                index = confirm.path(x) if low else int(confirm.path(x) == 2)
                if sizes[index] == 1:
                    return x, channel
                score = (sizes[index], *score)
            if best is None or score < best:
                best, choice = score, (x, channel)
    return choice


def confirm_plan(forge, n, base, plan, options, totals, used, control, costs):
    """Вторая доска видит только конечные числа, даже если первая видела путь."""
    rivals = options
    for x, value in totals.items():
        rivals = narrow(rivals, x, value - forge.value(base, x), None, plan.low)
    rows = nested.control_rows(n, plan, used)
    if len(rows) != 3 or {plan.path(row) for row in rows} != {0, 1, 2}:
        return "untested"
    # В первой штатной пробе не выполнены сразу оба условия. Меняем только
    # второй вход, чтобы проверить первое условие независимо от второго.
    corner = list(rows[0])
    corner[plan.axis] = plan.inner
    for step in range(6):
        if step < 3:
            row = rows[step]
        else:
            if distinct(rivals) == 1:
                break
            test = propose(rivals, n, plan.low, "result", costs, exclude=used,
                           confirm=plan, extra=(tuple(corner),))
            if test is None:
                return "unproven"
            row, _ = test
        used.add(row)
        actual = control(row)
        if not forge.int32(actual):
            return "unanswered"
        expected = actual - plan.adjustment(row)
        if forge.value(plan.root, row) != expected or not forge.fits(base, row, expected):
            return "veto" if step < 3 else "counterexample"
        rivals = narrow(rivals, row, actual - forge.value(base, row), None, plan.low)
    return "candidate" if distinct(rivals) == 1 else "unproven"


def solve(workshop, read, control, *, low=0, mode="result", budget=20, observer=None):
    """Вход во вторую проверку доступен только при явном выборе режима с этим условием."""
    if (mode not in ("result", "choose", "paired", "either_order")
            or type(low) is not int or low not in (0, -2) or (mode == "either_order" and low)):
        raise ValueError("Неверные условия опыта")
    if type(budget) is not int or not 0 <= budget <= 24:
        raise ValueError("Неверный бюджет")
    if observer is not None and mode != "either_order":
        raise ValueError("Выбор наблюдения требует двух допустимых порядков")
    forge, n = workshop.forge, workshop.n
    history, totals = [], {}
    costs = dict(rows=0, groups=0)

    def finish(status, **extra):
        return dict(status=status, history=history, costs=costs, **extra)

    def obtain(x, channel="result"):
        if len(history) > budget:
            return "limit"
        if not forge.valid_args(list(x), n):
            raise ValueError("Вход вне области")
        if observer is not None and channel not in ("result", "both"):
            if channel != "order" or not observer.allow_order:
                raise ValueError("Этот вид наблюдения недоступен")
        value, flag = read(x, channel)
        history.append((x, channel, value, flag))
        if (channel != "entered" and value is None) or (channel != "result" and flag is None):
            return "unanswered"
        if (channel == "entered" and value is not None or channel == "result" and flag is not None
                or value is not None and not forge.int32(value)
                or flag is not None and type(flag) is not bool):
            raise ValueError("Ответ не соответствует вопросу")
        if value is not None:
            totals[x] = value

    stop = obtain((11, 13, 17, 19)[:n])
    if stop:
        return finish(stop)
    base = workshop.recover_base(totals, obtain)
    if isinstance(base, str):
        return finish(base)
    trees = parts.index(n, forge.LIMIT).get(engine.signature(base), {})
    options = [Options.full(p, j) for p in trees for j in range(n) if j not in p[1:]]
    if not options:
        return finish("unsupported")
    live = options
    if mode == "either_order":
        live = options + [replace(g, reverse=True) for g in options]
    for x, value in totals.items():
        live = narrow(live, x, value - forge.value(base, x), None, low)
    while True:
        count = distinct(live)
        if not count:
            return finish("conflict")
        if count == 1:
            break
        if len(history) > budget:
            return finish("limit", alternatives=count)
        question = (observer.propose(live, n, costs) if observer is not None
                    else propose(live, n, low, mode, costs))
        if question is None:
            return finish("gap", alternatives=count)
        stop = obtain(*question)
        if stop:
            return finish(stop)
        x, channel, value, entered = history[-1]
        if channel == "order":
            # В этом канале единственный бит означает, что первым проверили
            # отдельный вход. Дошёл ли расчёт до второго условия, неизвестно.
            live = [g for g in live if g.reverse == entered]
            entered = None
        delta = None if value is None else value - forge.value(base, x)
        live = narrow(live, x, delta, entered, low)

    group = live[0]
    plan = group.plan(trees[group.piece], low)
    used = {row for row, *_ in history}
    checks = dict(rows=0, groups=0)
    status = confirm_plan(forge, n, base, plan, options, totals, used, control, checks)
    costs.update(check_rows=checks["rows"], check_groups=checks["groups"])
    return finish(status, plan=plan) if status == "candidate" else finish(status)
