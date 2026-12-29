"""R36. Общие стадии одной фиксированной арифметической программы."""
from collections import Counter

from construction.research import number_context as nc


class Ledger:
    """Снимок последнего входа. Контрольные ответы никогда не подставляются."""

    def __init__(self, mode="partial", *, count=True):
        if mode not in ("cold", "naive", "exact", "partial"):
            raise ValueError("Неизвестный режим")
        self.mode = mode
        self.cost = Counter() if count else None
        self.reset()

    def reset(self):
        self.row = self.ctx = self.trace = None

    def calculate(self, ctx, row):
        if type(ctx) is not nc.Context:
            raise ValueError("Неизвестная среда")
        nc.validate(row)
        counts = self.cost
        if counts is not None:
            counts["requests"] += 1
        same = self.row == row
        if same and (self.mode == "naive" or (self.mode != "cold" and self.ctx == ctx)):
            if counts is not None:
                counts["hit"] += 1
            return self.trace
        if same and self.mode == "partial" and self.trace.status != "outside":
            value = self._convert(ctx, row, counts)
        else:
            value = nc.evaluated_input(ctx, row)
            if counts is not None:
                counts["full"] += 1
                counts["domain"] += 1
                if value.status != "outside":
                    counts["mul_add"] += 2
                if value.status == "ok":
                    counts.update(divmod=1, predicate=1, result=1)
        self.row, self.ctx, self.trace = row, ctx, value
        return value

    def _convert(self, ctx, row, counts):
        if counts is not None:
            counts["domain"] += 1
        if not ctx.contains(row):
            return nc.Trace("outside")
        prior, old = self.ctx, self.trace
        a, b, c, d = row
        width = ctx.width
        if width == prior.width:
            product, total = old.product, old.total
        elif width and (not prior.width or width < prior.width):
            # Младшие биты обеих стадий уже известны.
            product = nc.narrow(old.product, width)
            total = nc.narrow(old.total, width)
            if counts is not None:
                counts["narrow"] += 2
        else:
            # При расширении потерянные старшие биты из снимка не извлекаются.
            product = nc.narrow(a*b, width)
            total = nc.narrow(product+c, width)
            if counts is not None:
                counts["mul_add"] += 2
        if not d:
            return nc.Trace("zero", product, total)
        overflow = (prior.width and prior.width != width and d == -1
                    and total == -(1 << (prior.width-1)))
        if total != old.total or overflow:
            q, r = nc.division(total, d, ctx)
            if counts is not None:
                counts["divmod"] += 1
        else:
            q, r = old.q, old.r
            if ctx.floor != prior.floor and r and (total < 0) != (d < 0):
                change = -1 if ctx.floor else 1
                q, r = q+change, r-change*d
                if counts is not None:
                    counts["corrections"] += 1
            if width and width != prior.width:
                q = nc.narrow(q, width)
                if counts is not None:
                    counts["narrow"] += 1
        selected = r if ctx.remainder else q
        previous = old.r if prior.remainder else old.q
        if (previous == selected and prior.threshold == ctx.threshold
                and prior.inclusive == ctx.inclusive):
            hit = old.hit
        else:
            hit = int(selected >= ctx.threshold if ctx.inclusive else selected > ctx.threshold)
            if counts is not None:
                counts["predicate"] += 1
        if (width == prior.width and selected == previous and hit == old.hit
                and (not hit or ctx.amount == prior.amount)):
            answer = old.answer
        else:
            answer = nc.narrow(selected-ctx.amount*hit, width)
            if counts is not None:
                counts["result"] += 1
        return nc.Trace("ok", product, total, q, r, hit, answer)
