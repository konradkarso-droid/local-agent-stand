"""Восстановление связанного расчёта и до двух порогов по итоговым числам."""
from bisect import bisect_right
from dataclasses import dataclass
from functools import lru_cache
from math import isqrt

from construction import branches, engine, parts, study

# Область опыта совпадает с диапазоном консольных программ.
LIMIT = 100
CHANGES = tuple(k for k in range(-branches.MAX_CHANGE, branches.MAX_CHANGE + 1) if k)


def partial(piece, x):
    op, a, b = piece
    if op == "+":
        return x[a] + x[b]
    if op == "-":
        return x[a] - x[b]
    return x[a] * x[b]


@dataclass(frozen=True)
class Plan:
    root: tuple
    piece: tuple | None = None
    outer: int | None = None
    axis: int | None = None
    inner: int | None = None
    low: int = 0
    high: int = 0

    def path(self, row):
        if self.piece is None or partial(self.piece, row) < self.outer:
            return 0
        if self.axis is None or row[self.axis] < self.inner:
            return 1
        return 2

    def adjustment(self, row):
        return (0, self.low, self.high)[self.path(row)]


@dataclass(frozen=True)
class Band:
    """Все пороги одного входа с одинаковыми ответами на прежних примерах."""
    axis: int
    start: int
    end: int
    low: int | None
    high: int | None

    @property
    def width(self):
        return self.end - self.start + 1

    def split(self, x):
        high = max(0, min(self.width, x[self.axis] - self.start + 1))
        return self.width - high, high


def bands(active, axis):
    """Ненулевые наблюдения уже прошли первый порог. Для второго
    достаточно крайних значений входа в каждой группе поправок."""
    spans = {}
    for row, y in active:
        v = row[axis]
        lo, hi = spans.get(y, (v, v))
        spans[y] = min(lo, v), max(hi, v)
    if not spans:
        yield Band(axis, 1, LIMIT, None, None)
    elif len(spans) == 1:
        (y, (lo, hi)), = spans.items()
        if lo >= 1:
            yield Band(axis, 1, lo, None, y)
        if hi < LIMIT:
            yield Band(axis, max(1, hi + 1), LIMIT, y, None)
    elif len(spans) == 2:
        first, second = sorted(spans, key=spans.get)
        a, b = max(1, spans[first][1] + 1), spans[second][0]
        if a <= b:
            yield Band(axis, a, b, first, second)


@dataclass(frozen=True)
class Family:
    piece: tuple
    cuts: tuple
    bands: tuple
    labels: tuple

    @property
    def count(self):
        # При двух разных наблюдавшихся поправках обе ветви определены.
        # При одной ещё возможна постоянная поправка. До первого срабатывания
        # различаем 8 постоянных и 8 × 7 упорядоченных пар на каждый порог.
        slots = sum(b.width for b in self.bands)
        if not self.labels:
            return 8 + 56 * slots
        if len(self.labels) == 1:
            return 1 + 7 * slots
        return slots

    def forecast(self, x, on):
        """Сколько версий предсказывают каждую из возможных поправок."""
        out = {}
        if not self.labels:
            return {k: on * (self.count // 8) for k in CHANGES}
        if len(self.labels) == 1:
            # Привычный ответ повторяется на той же стороне порога.
            # На другой возможна каждая из семи остальных поправок.
            unknown = 0
            for b in self.bands:
                low, high = b.split(x)
                unknown += low if b.low is None else high
            if unknown:
                out = {k: on * unknown for k in CHANGES}
            out[self.labels[0]] = on * (self.count - 7 * unknown)
        else:
            for b in self.bands:
                low, high = b.split(x)
                out[b.low] = out.get(b.low, 0) + on * low
                out[b.high] = out.get(b.high, 0) + on * high
        return out


def families(plans, n, facts):
    active = [(x, y) for x, y in facts if y]
    labels = tuple(sorted({y for x, y in active}))
    if len(labels) > 2:
        return
    by_axis = [tuple(bands(active, j)) for j in range(n)]
    for piece in plans:
        start, end = 1, LIMIT
        for x, y in facts:
            v = partial(piece, x)
            if y:
                end = min(end, v)
            else:
                start = max(start, v + 1)
        if start > end:
            continue
        # Для квадрата и удвоения соседние пороги могут давать одну
        # и ту же программу на всей целочисленной области.
        cuts = tuple(dict.fromkeys(parts.interval(piece, k)[1] for k in range(start, end + 1)))
        groups = tuple(b for j in range(n) if j not in piece[1:] for b in by_axis[j])
        if groups or len(labels) <= 1:
            yield Family(piece, cuts, groups, labels)


def rows(family, n, staged, reach):
    """Выбираем значение промежуточного расчёта и решаем обратную
    задачу для двух входов. Остальные позиции свободны для второй проверки."""
    op, a, b = family.piece
    cuts = family.cuts
    mid = [0] * n
    for band in family.bands:
        mid[band.axis] = (band.start + band.end) // 2
    fills = [[0] * n, [LIMIT] * n, mid]
    fills.extend([LIMIT if (j >> bit) & 1 else 0 for j in range(n)]
                 for bit in range((n - 1).bit_length()))
    if staged:
        fills = fills[:1]
    indices = [(len(cuts) - 1) // 2, 2 * len(cuts) // 3, len(cuts) - 1]
    if reach and len(family.labels) < 2:
        # Пока одна из поправок неизвестна, один ответ может разделить
        # до девяти групп. Пробуем попасть около верхнего края диапазона.
        indices.append((8 * len(cuts) - 1) // 9)
        fills.extend([[LIMIT // 2] * n, [LIMIT // 4 if j % 2 else 3 * LIMIT // 4 for j in range(n)]])
    for i in dict.fromkeys(indices):
        k = cuts[i]
        if a == b:
            v = isqrt(k) if op == "*" else k // 2
            pairs = [(v, v), (-v, -v)] if op == "*" else [(v, v)]
        elif op == "*":
            pairs = [(k, 1), (1, k), (-k, -1)]
        else:
            pairs = [(k, 0), (0, k if op == "+" else -k)]
            if reach and len(family.labels) < 2:
                pairs += [(LIMIT, k - LIMIT if op == "+" else LIMIT - k)]
        for left, right in pairs:
            for fill in fills:
                x = fill.copy()
                x[a], x[b] = left, right
                yield tuple(x)


@lru_cache(maxsize=512)
def proposal(live, plain, n, policy):
    """Цена без повторного использования. Прежняя строка заведомо
    не делит совместимые версии, порядок прежних строк несущественен."""
    outer = sum(len(f.cuts) for f in live) + plain
    staged = policy == "stages" and outer > 1
    best, choice = None, None
    seen = set()
    forecasts = 0
    for family in live:
        for x in rows(family, n, staged, policy == "reach"):
            if x in seen:
                continue
            seen.add(x)
            sizes = {0: int(plain)}
            for f in live:
                on = bisect_right(f.cuts, partial(f.piece, x))
                off = len(f.cuts) - on
                forecasts += 1
                if staged:
                    sizes[0] += off
                    sizes[1] = sizes.get(1, 0) + on
                else:
                    sizes[0] += off * f.count
                    if on:
                        for k, count in f.forecast(x, on).items():
                            sizes[k] = sizes.get(k, 0) + count
            buckets = [v for v in sizes.values() if v]
            if len(buckets) < 2:
                continue
            score = (sum(v * v for v in buckets), max(buckets))
            if policy == "worst":
                score = score[::-1]
            if best is None or score < best:
                best, choice = score, x
    return choice, len(seen), forecasts


def propose(live, plain, used, n, policy, costs):
    # В выборе хода важны совпадения поправок. Их численные значения
    # остаются в реальном состоянии, в кеше только номера групп.
    canonical = []
    for f in live:
        names = {y: i + 1 for i, y in enumerate(f.labels)}
        spans = tuple(Band(b.axis, b.start, b.end, names.get(b.low), names.get(b.high))
                      for b in f.bands)
        canonical.append(Family(f.piece, f.cuts, spans, tuple(names.values())))
    misses = proposal.cache_info().misses
    x, count, forecasts = proposal(tuple(canonical), plain, n, policy)
    costs["uncached"] += forecasts
    if proposal.cache_info().misses > misses:
        costs["rows"] += count
        costs["families"] += forecasts
    else:
        costs["reused"] += 1
    if x in used:
        raise ValueError("Предложен повторный пример")
    return x


def determine(base, plans, n, facts):
    """Не выдаём решение при ничьей или непроверенной ветви."""
    plain = not any(d for _, d in facts)
    live = tuple(families(plans, n, facts))
    count = int(plain) + sum(len(f.cuts) * f.count for f in live)
    if count != 1:
        return None, live, plain, count
    if plain:
        return Plan(base), live, plain, count
    f, = live
    args = plans[f.piece], f.piece, f.cuts[0]
    if f.bands:
        b, = f.bands
        plan = Plan(*args, b.axis, b.start, b.low, b.high)
    else:
        plan = Plan(*args, low=f.labels[0])
    return plan, live, plain, count


def solve(workshop, first, ask, control, *, policy="joint", budget=12, expand=True, known_piece=None):
    """Сначала поиск по открытым ответам. После него ровно три новых контроля."""
    if policy not in ("stages", "joint", "worst", "reach") or type(budget) is not int or not 0 <= budget <= 20:
        raise ValueError("Неверные параметры опыта")
    forge, n = workshop.forge, workshop.n
    history, questions = {}, []
    costs = dict(rows=0, families=0, uncached=0, reused=0)

    def done(status, **extra):
        return dict(status=status, questions=questions, costs=costs, **extra)

    def record(x, y):
        if not forge.valid_args(list(x), n) or not forge.int32(y) or tuple(x) in history:
            raise ValueError("Неверная или повторная строка")
        history[tuple(x)] = y

    def obtain(x):
        if len(questions) >= budget:
            return "limit"
        questions.append(x)
        y = ask(x)
        if y is None:
            return "unanswered"
        record(x, y)
        return None

    record(*first)
    base = workshop.recover_base(history, obtain)
    if isinstance(base, str):
        return done(base)
    options = parts.index(n, forge.LIMIT).get(engine.signature(base), {})
    if not expand:
        known = set(parts.direct(base))
        options = {k: v for k, v in options.items() if k in known}
    if known_piece is not None:
        # Отдельная серия частичного чертежа. Подсказка не сообщает
        # наличие развилки, значения порогов или поправки.
        options = {k: v for k, v in options.items() if k == known_piece}
    if not options:
        return done("unsupported")
    facts = []
    while True:
        for x, y in list(history.items())[len(facts):]:
            v = forge.value(base, x)
            if not forge.fits(base, x, v):
                raise ValueError("Разошлись доски")
            if abs(y - v) > branches.MAX_CHANGE:
                return done("conflict")
            facts.append((x, y - v))
        plan, live, plain, count = determine(base, options, n, facts)
        if not count:
            return done("conflict")
        if plan:
            break
        if len(questions) >= budget:
            return done("limit", alternatives=count)
        x = propose(live, plain, history, n, policy, costs)
        if x is None:
            return done("gap", alternatives=count)
        stop = obtain(x)
        if stop:
            return done(stop)

    checks = control(plan, tuple(history))
    if len(checks) != 3:
        raise ValueError("Нужны три отдельные проверки")
    paths = set()
    for x, y in checks:
        record(x, y)
        paths.add(plan.path(x))
        goal = y - plan.adjustment(x)
        if forge.value(plan.root, x) != goal or not forge.fits(base, x, goal):
            return done("veto")
    if len(paths) != 1 + int(plan.piece is not None) + int(plan.axis is not None):
        return done("untested")
    return done("candidate", plan=plan)


def control_rows(n, plan, used):
    """Соседние стороны обоих предполагаемых порогов на новых входах."""
    if plan.piece is None:
        return [r[:n] for r in study.HELD]
    op, a, b = plan.piece
    k = plan.outer
    rows = []
    for side in (-1, 0, 1):
        for seed in range(32):
            x = [73 - 3 * i - seed for i in range(n)]
            v = k + min(0, side)
            if a == b:
                x[a] = (isqrt(v) if op == "*" else v // 2)
                if seed % 2 and op == "*":
                    x[a] *= -1
            elif op == "*":
                x[a], x[b] = (-1, -v) if seed % 2 else (1, v)
                if seed % 4 >= 2:
                    x[a], x[b] = x[b], x[a]
            else:
                x[a], x[b] = v - seed, seed if op == "+" else -seed
            if plan.axis is not None:
                x[plan.axis] = (plan.inner - 1 - seed if side == 0 else
                                min(100, plan.inner + seed) if side > 0 else -50 + seed)
            if tuple(x) not in used and tuple(x) not in rows:
                rows.append(tuple(x))
                break
    return rows
