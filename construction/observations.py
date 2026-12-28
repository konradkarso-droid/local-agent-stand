"""Выбор наблюдения до обращения к образцу. Доступны только текущие версии."""
from bisect import bisect_right
from dataclasses import dataclass

from construction import nested, process


class Projection:
    """Разные входы могут пересекать ровно те же строки и столбцы одной маски."""

    def __init__(self, group):
        self.group = group
        self.bounds = group.bounds()
        self.cuts = process.thresholds(group.piece)
        self.counts = {}

    def forecast(self, x):
        first, last, start, end = self.bounds
        rank = bisect_right(self.cuts, nested.partial(self.group.piece, x), first, last + 1)
        column = min(end + 1, max(start, x[self.group.axis]))
        key = rank, column
        if key not in self.counts:
            outside, inside, changed = self.group.partition(rank, column)
            self.counts[key] = outside.bit_count(), inside.bit_count(), changed.bit_count()
        return self.counts[key]


@dataclass(frozen=True)
class Observer:
    """Доступ к виду первой проверки требует явного разрешения со стороны задания."""
    p06: object
    allow_order: bool = False
    price: int = 0

    def __post_init__(self):
        if type(self.allow_order) is not bool or type(self.price) is not int or not 0 <= self.price <= 100:
            raise ValueError("Неверные параметры наблюдения")

    def propose(self, live, n, costs):
        # После любого уточнения маски могут измениться. Между ходами прогнозы
        # не переносим, даже если крайние значения порогов остались прежними.
        views = [Projection(group) for group in live]
        rows = {}
        for view in views:
            rows.update(dict.fromkeys(view.group.probes(n, view.bounds)))
        total = sum(g.mask.bit_count() for g in live)
        reverse = sum(g.mask.bit_count() for g in live if g.reverse)
        order = self.allow_order and 0 < reverse < total
        best, inputs = {}, {}
        for x in rows:
            a = b = c = reversed_changed = 0
            for view in views:
                outside, inside, changed = view.forecast(x)
                a += outside
                b += inside
                c += changed
                if view.group.reverse:
                    reversed_changed += changed

            # В дополнение к числу можно запросить только один бит.
            splits = {"result": (a + b, c), "both": (a, b, c)}
            if order:
                normal_changed = c - reversed_changed
                splits["order"] = (total - reverse - normal_changed, normal_changed,
                                   reverse - reversed_changed, reversed_changed)
            for name, sizes in splits.items():
                largest = max(sizes)
                if largest == total:
                    continue
                # Ожидаемая доля оставшихся версий при одинаковом весе каждой.
                # Для целочисленного сравнения умножаем цену на 100 * total².
                extra = 0 if name == "result" else self.price * total * total
                score = 100 * sum(s*s for s in sizes) + extra, largest
                if name not in best or score < best[name]:
                    best[name] = score
                    inputs[name] = x

        costs["rows"] += len(rows)
        costs["groups"] += sum(len(view.counts) for view in views)
        costs["lookups"] = costs.get("lookups", 0) + len(rows) * len(live)
        if not best:
            return None
        current = "result" if "result" in best else None
        channel = self.p06.best_cost(best, current)
        return inputs[channel], channel
