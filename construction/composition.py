"""Построение суммы связанных функций по ответам всей программы."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

from construction import branches, engine, nested, settlement


@dataclass(frozen=True)
class Call:
    slots: tuple
    plan: nested.Plan

    def value(self, forge, row):
        args = tuple(row[i] for i in self.slots)
        return forge.value(self.plan.root, args) + self.plan.adjustment(args)


def signature(calls):
    """Достаточное условие равенства, в координатах входов всей программы."""
    terms, changes = Counter(), []
    for call in calls:
        slots, plan = call.slots, call.plan
        for powers, amount in engine.signature(plan.root):
            terms[tuple(sorted(slots[i] for i in powers))] += amount
        if plan.piece is not None:
            op, a, b = plan.piece
            a, b = slots[a], slots[b]
            if op != "-" and b < a:
                a, b = b, a
            j = -1 if plan.axis is None else slots[plan.axis]
            changes.append((op, a, b, plan.outer, j, plan.inner, plan.low, plan.high))
    return (tuple(sorted((key, v) for key, v in terms.items() if v)), tuple(sorted(changes)))


def partitions(slots):
    """Без повторений от перестановки самих функций."""
    if not slots:
        yield ()
        return
    for size in (3, 4):
        if len(slots) - size in (1, 2, 5):
            continue
        for tail in combinations(slots[1:], size - 1):
            rest = tuple(i for i in slots[1:] if i not in tail)
            for groups in partitions(rest):
                yield ((slots[0], *tail), *groups)


@lru_cache(maxsize=10)
def catalogue(n):
    """По одному биту на разбиение. Маска пары отмечает, где её нельзя разделить."""
    if type(n) is not int or n not in (3, 4, 6, 7, 8, 9, 10, 11, 12):
        raise ValueError("Нужна сумма групп по три или четыре входа, всего до 12")
    variants = tuple(partitions(tuple(range(n))))
    masks = {pair: bytearray((len(variants) + 7) // 8) for pair in combinations(range(n), 2)}
    for k, groups in enumerate(variants):
        for slots in groups:
            for pair in combinations(slots, 2):
                masks[pair][k // 8] |= 1 << (k % 8)
    return variants, {p: int.from_bytes(b, "little") for p, b in masks.items()}


def best_pair(live, pending, costs):
    total = live.bit_count()
    if total < 2:
        return None
    best, choice = 0, None
    for pair, mask in pending.items():
        together = (live & mask).bit_count()
        costs["pair_scores"] += 1
        score = together * (total - together)
        if score > best:
            best, choice = score, pair
    return choice


def split(n, ask, mode, costs, relation=None, hints=0):
    variants, masks = catalogue(n)
    costs["partitions"] = len(variants)
    if mode == "ordered":
        return [v for v in variants if all(g[-1] - g[0] + 1 == len(g) for g in v)]
    if len(variants) == 1:
        return variants
    live = (1 << len(variants)) - 1
    pending = dict(masks)
    start = tuple(11 + 7 * i for i in range(n))
    end = tuple(-97 + 5 * i for i in range(n))
    if mode in ("peaks", "linked"):
        start = tuple(100 - i for i in range(n))
        end = tuple(-1 - i % 4 for i in range(n))
    if mode == "zero":
        start, end = (0,) * n, start

    def read(*switch):
        return ask(tuple(end[k] if k in switch else start[k] for k in range(n)))

    y = read()
    while pending and live:
        if mode in ("active", "peaks", "linked"):
            # Один ненулевой отклик исключит все разбиения, где входы порознь.
            # Приоритет парам, по которым гипотезы расходятся сильнее всего.
            pair = best_pair(live, pending, costs)
            if pair is None:
                break
            i, j = pair
        else:
            i, j = next(iter(pending))
        mask = pending.pop((i, j))
        costs["pairs"] += 1
        diff = read(i, j) + y - read(i) - read(j)
        # Для двух разных функций вклад общего условия в эту разность
        # равен поправке, умноженной на разности двух индикаторов.
        if abs(diff) > (branches.MAX_CHANGE if mode == "linked" else 0):
            live &= mask
            costs["links"] += 1
        # Равенство в одной точке не доказывает независимость.
    # Отдельный канал частичного чертежа. Нужен только для ещё спорных связей.
    for _ in range(hints):
        pair = best_pair(live, masks, costs)
        if pair is None:
            break
        answer = relation(*pair)
        costs["hints"] += 1
        if answer is None:
            break
        if type(answer) is not bool:
            raise ValueError("Требуется ответ о принадлежности к одной функции")
        live &= masks[pair] if answer else ~masks[pair]
    result = []
    while live:
        bit = live & -live
        result.append(variants[bit.bit_length() - 1])
        live ^= bit
    return result


class Stop(Exception):
    pass


def total(calls, link, forge, row):
    values = [c.value(forge, row) for c in calls]
    return sum(values) + (link.apply(*values) if link else 0)


def consistent(call, forge, history, allowance):
    """Если остальные входы неизменны, остаток может сдвинуться только
    на общую поправку. При неположительном итоге она точно выключена."""
    residuals = {}
    for row, y in history.items():
        key = tuple(v for i, v in enumerate(row) if i not in call.slots)
        amount = call.value(forge, row)
        delta = y - amount
        values, inactive = residuals.setdefault(key, (set(), set()))
        values.add(delta)
        if amount <= 0:
            inactive.add(delta)
        if len(inactive) > 1 or len(values) > 2 or max(values) - min(values) > allowance:
            return False
    return True


def dispute(solutions, forge, history, read, costs):
    """Меняем один вход около уже посещённой границы. Запрашиваем пример,
    только если прогнозы расходятся. Ответы контроля сюда не попадают."""
    for x in reversed(tuple(history)):
        for i, old in enumerate(x):
            for value in (old - 1, old + 1, 0, 100, -100):
                row = (*x[:i], value, *x[i+1:])
                if abs(value) > 100 or row in history:
                    continue
                forecast = {k: total(group[0][0], group[0][1], forge, row)
                            for k, group in solutions.items()}
                costs["dispute_predictions"] += len(forecast)
                if len(set(forecast.values())) > 1:
                    answer = read(row, "disputes")
                    return {k: group for k, group in solutions.items() if forecast[k] == answer}
    return solutions


def solve(workshops, n, ask, control, *, mode=None, budget=160, relation=None, hints=0,
          challenge=True):
    """По умолчанию доступны только число входов и итог. Подсказки учитываются отдельно."""
    if mode is None:
        mode = "linked" if n in (6, 7, 8) else "peaks"
    if mode not in ("peaks", "active", "pairs", "zero", "ordered", "linked"):
        raise ValueError("Неизвестный способ поиска границ")
    if mode == "linked" and n not in (6, 7, 8):
        raise ValueError("Для общего условия нужны две функции")
    if type(budget) is not int or not 0 <= budget <= 512:
        raise ValueError("Предел от 0 до 512 запросов")
    if type(hints) is not int or not 0 <= hints <= 16 or (hints and not callable(relation)):
        raise ValueError("Нужен источник сведений о границах и лимит до 16 ответов")
    forge = workshops[3].forge
    history, local = {}, {}
    costs = Counter()
    viable = []
    unresolved = False

    def finish(status, **extra):
        return dict(status=status, mode=mode, costs=dict(costs), questions=list(history), **extra)

    def read(row, phase="boundary"):
        if row not in history:
            if len(history) >= budget:
                raise Stop("limit")
            if not forge.valid_args(list(row), n):
                raise ValueError("Некорректный вход")
            answer = ask(row)
            if answer is None:
                raise Stop("unanswered")
            if not forge.int32(answer):
                raise ValueError("Требуется целочисленный ответ")
            history[row] = answer
            costs[phase] += 1
        return history[row]

    def learn(slots):
        work = workshops[len(slots)]

        def isolated(args):
            row = [0] * n
            for i, v in zip(slots, args, strict=True):
                row[i] = v
            return read(tuple(row), "local")

        def check(plan, used):
            return [(x, isolated(x)) for x in nested.control_rows(len(slots), plan, used)]

        # У остальных функций нулевой вход всегда даёт ноль. Локальные
        # проверки входят в общий бюджет поиска, поскольку влияют на границы.
        first = work.pair.inputs[0]
        result = nested.solve(work, (first, isolated(first)), isolated, check, budget=20)
        costs["fits"] += 1
        costs.update(result["costs"])
        return result

    try:
        candidates = split(n, read, mode, costs, relation, hints)
        costs["remaining"] = len(candidates)
        limit = branches.MAX_CHANGE if mode == "linked" else 0
        for groups in candidates:
            calls = []
            for slots in groups:
                if slots not in local:
                    local[slots] = learn(slots)
                part = local[slots]
                if part["status"] != "candidate":
                    if part["status"] not in ("conflict", "veto"):
                        unresolved = True
                    break
                calls.append(Call(slots, part["plan"]))
                if len(candidates) > 1 and not consistent(calls[-1], forge, history, limit):
                    costs["early_stops"] += 1
                    break
            else:
                calls = tuple(calls)
                if sum(engine.bound(c.plan.root, forge.LIMIT) + 4 for c in calls) + limit >= 2**31:
                    return finish("overflow")
                link = None
                if mode == "linked":
                    if any(abs(total(calls, None, forge, x) - y) > limit for x, y in history.items()):
                        continue
                    status, link = settlement.infer(calls, forge, read, costs)
                    if status == "unresolved":
                        unresolved = True
                    if status != "ok":
                        continue
                viable.append((calls, link))
    except Stop as stop:
        return finish(str(stop))

    if unresolved:
        return finish("unresolved")
    # Сверяемся также с примерами, заданными для других разбиений.
    solutions = {}
    for calls, link in viable:
        if all(total(calls, link, forge, x) == y for x, y in history.items()):
            key = signature(calls) if link is None else (link, tuple(signature([c]) for c in calls))
            solutions.setdefault(key, []).append((calls, link))
    if challenge and len(solutions) > 1:
        try:
            solutions = dispute(solutions, forge, history, read, costs)
        except Stop as stop:
            return finish(str(stop))
    if not solutions:
        return finish("conflict")
    if len(solutions) > 1:
        return finish("ambiguous")
    equivalent, = solutions.values()
    calls, link = min(equivalent, key=lambda group: len(group[0]))
    costs["equivalent"] = len(equivalent)
    checks = control(tuple(history))
    if len(checks) != 5:
        raise ValueError("Нужны пять новых проверок программы")
    seen = set(history)
    for x, y in checks:
        if not forge.valid_args(list(x), n) or not forge.int32(y) or x in seen:
            raise ValueError("Некорректная или повторная проверка")
        seen.add(x)
        if total(calls, link, forge, x) != y:
            return finish("veto")
    alternatives = tuple(tuple(c.slots for c in group) for group, _ in equivalent)
    return finish("candidate", calls=calls, link=link, alternatives=alternatives)
