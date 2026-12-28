"""Переносим способ задать вопрос. Правка и ответ всегда местные."""
from dataclasses import dataclass

from construction import cycle_bounds, cycle_repair as repair
from construction.feedback_runtime import LIMIT, retry


@dataclass(frozen=True)
class Pattern:
    source: str
    scale: str
    offsets: tuple


def upstream(size, arcs):
    """Снимаем конечные ветви для распознавания. Проверка всегда на полном графе."""
    incoming = [[] for _ in range(size)]
    consumers = [0]*size
    for i, j, _, _, _, t in arcs:
        sender = i if j == t else j
        incoming[t].append(sender)
        consumers[sender] += 1
    sinks = [i for i, count in enumerate(consumers) if not count]
    while sinks:
        for sender in incoming[sinks.pop()]:
            consumers[sender] -= 1
            if not consumers[sender]:
                sinks.append(sender)
    return tuple(edge for edge in arcs if consumers[edge[-1]])


def coordinates(size, arcs, scale):
    """Роль — направления и знаки связей. Отсчёт от верхнего порога
    с запасом на все вычитания. Это предположение только для выбора пробы.
    """
    if scale not in ("upper", "outgoing", "upstream"):
        raise ValueError("Неизвестный масштаб")
    if scale == "upstream":
        arcs = upstream(size, arcs)
    roles = [[] for _ in range(size)]
    upper, reserve, outgoing = [0]*size, [0]*size, [0]*size
    for i, j, k, m, d, t in arcs:
        for index, threshold in ((i, k), (j, m)):
            roles[index].append((index == t, d > 0))
            upper[index] = max(upper[index], threshold)
            if index != t and d > 0:
                outgoing[index] = max(outgoing[index], threshold)
        reserve[t] += max(-d, 0)
    if scale != "upper":
        upper = [edge or high for edge, high in zip(outgoing, upper)]
    return tuple((tuple(sorted(role)), high+loss)
                 for role, high, loss in zip(roles, upper, reserve))


def propose(pattern, size, arcs):
    offsets = dict(pattern.offsets)
    positions = coordinates(size, arcs, pattern.scale)
    if {role for role, _ in positions if role} != offsets.keys():
        return None
    return tuple(origin + offsets.get(role, 0) for role, origin in positions)


@dataclass(frozen=True)
class Decision:
    status: str
    plan: repair.Plan | None
    bound: int | None
    probe: tuple | None = None
    expected: tuple | None = None
    periods: tuple = ()
    evaluations: int = 0
    isolated: tuple = ()

    @property
    def patch(self):
        if self.status != "candidate":
            raise ValueError("Нет проверенной правки")
        return self.plan.patch


def certificate(size, arcs, patch, scales):
    bound = repair.convergence_bound(size, arcs, patch)
    if scales is not None and (bound is None or bound > LIMIT):
        for _, value in cycle_bounds.check(arcs, patch, scales(arcs)):
            if value is not None and (bound is None or value < bound):
                bound = value
            if bound is not None and bound <= LIMIT:
                break
    return bound


def diagnose(size, arcs, choose, ask, *, budget=4096, scales=None):
    """Одна дополнительная проба только без доказательства сходимости.
    ask получает новую доску лишь после двух воспроизведённых циклов.
    """
    arcs = tuple(arcs)

    isolated = repair.requirements(arcs, repair.isolate(size, arcs))["cycle"]
    if not isolated:
        return Decision("no_cycle", None, None)
    initial = repair.search(arcs, isolated, mode="guided", depth=len(arcs), budget=budget)
    if initial.status != "candidate":
        return Decision(initial.status, initial, None)
    bound = certificate(size, arcs, initial.patch, scales)
    if bound is not None and bound <= LIMIT:
        # В опыте с выбором масштаба граница без численного требования
        # остаётся отдельным результатом. Выдавать такую правку нельзя.
        return Decision("bounded" if scales is not None else "candidate", initial, bound)

    base = choose(size, arcs)
    if base is None:
        return Decision("no_probe", initial, bound)
    base = tuple(base)
    if len(base) != size or any(type(x) is not int for x in base):
        raise ValueError("Неверная проба")
    first, second = retry(base, arcs, initial.patch)
    cost = first.evaluations + (second.evaluations if second else 0)
    periods = (first.period, second.period if second else None)
    if second is None or second.status != "cycle":
        return Decision("miss", initial, bound, base, None, periods, cost)
    expected = ask(base)
    if expected is None:
        return Decision("need_goal", initial, bound, base, None, periods, cost, tuple(isolated))
    expected = tuple(expected)
    if len(expected) != size or any(type(x) is not int for x in expected):
        raise ValueError("Требуются целые значения всех модулей")
    # Начинаем заново. Исходная правка могла оказаться недостаточной.
    cases = [*isolated, repair.Requirement(base, expected)]
    plan = repair.search(arcs, cases, mode="guided", depth=len(arcs), budget=budget)
    bound, status = None, plan.status
    if status == "candidate":
        bound = certificate(size, arcs, plan.patch, scales)
        if bound is None or bound > LIMIT:
            status = "unproven"
    return Decision(status, plan, bound, base, expected, periods, cost)


def learn(source, size, arcs, base, expected, *, scale="upstream"):
    """Разбор решённого примера. Никаких номеров правил или целевых чисел в памяти."""
    arcs = tuple(arcs)
    result = diagnose(size, arcs, lambda *_: base, lambda _: expected)
    if not source or result.status != "candidate" or result.expected is None:
        raise ValueError("Нужен подтверждённый выход из повторного цикла")
    offsets = {}
    for value, (role, anchor) in zip(result.probe, coordinates(size, arcs, scale)):
        if not role:
            continue
        delta = value-anchor
        if offsets.setdefault(role, delta) != delta:
            raise ValueError("Одинаковые роли требуют разных смещений")
    pattern = Pattern(source, scale, tuple(sorted(offsets.items())))
    if not offsets or propose(pattern, size, arcs) != result.probe:
        raise ValueError("Опыт не воспроизводит исходную пробу")
    return pattern
