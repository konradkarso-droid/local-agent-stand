"""Достаточные границы для повтора с неизменными вкладами из снимка.
Рассуждения относятся к любому целочисленному входу без переполнения.
"""
from collections import Counter
from graphlib import CycleError, TopologicalSorter


def live(arcs, patch):
    """Отправитель, его порог, получатель, его порог, величина."""
    fixed = set(patch)
    for index, (i, j, k, m, d, t) in enumerate(arcs):
        if index not in fixed:
            yield (i, k, j, m, d) if j == t else (j, m, i, k, d)


def rises(edges):
    """Пока число ниже q, правило с собственным порогом >= q
    не может перевести его через q вверх.
    """
    required = {(i, k) for i, k, j, m, _ in edges} | {(j, m) for i, k, j, m, _ in edges}
    parents = {v: set() for v in required}
    for i, k, j, m, _ in edges:
        for t, q in required:
            if j == t and m < q:
                parents[t, q].update(((i, k), (j, m)))
    last = {}
    try:
        for v in TopologicalSorter(parents).static_order():
            last[v] = 1 + max((last[u] for u in parents[v]), default=0)
    except CycleError:
        return None
    # Затем каждое правило может только выключиться, не более одного раза.
    return max(last.values(), default=0) + len(edges) + 2


def may_fall(arcs, edges):
    """Какие условия могут отключиться. Завышаем множество.
    В первом раунде уменьшение дают только вычитания. Далее отключение
    должно быть вызвано отключением на предыдущем раунде.
    """
    loss, threshold = Counter(), {}
    for i, j, k, m, d, t in arcs:
        if d < 0:
            loss[t] -= d
            q = k if t == i else m
            threshold[t] = min(q, threshold.get(t, q))

    def initial(t, q):
        return t in threshold and threshold[t] - loss[t] < q

    falling = {e for e, (i, k, j, m, _) in enumerate(edges) if initial(i, k) or initial(j, m)}
    while True:
        targets = {edges[e][2] for e in falling}
        more = {e for e, (i, _, j, _, _) in enumerate(edges) if i in targets or j in targets}
        if more <= falling:
            return falling
        falling.update(more)


def components(parents):
    """Компоненты взаимной достижимости. Не более 128 правил."""
    reach = {v: {v, *before} for v, before in parents.items()}
    for pivot in parents:
        for row in reach.values():
            if pivot in row:
                row.update(reach[pivot])
    group = {v: frozenset(u for u in row if v in reach[u]) for v, row in reach.items()}
    return {part: {group[u] for v in part for u in parents[v] if u not in part}
            for part in set(group.values())}


def rules(arcs, edges):
    """Сужаем возможные зависимости после первого шага.
    Вклад с порогом p на получателе не может переключить q, если
    p >= q + сумма положительных вкладов в тот же модуль.
    """
    falling = may_fall(arcs, edges)
    total = Counter()
    for _, _, t, _, amount in edges:
        total[t] += amount
    parents = {}
    for e in falling:
        i, k, j, m, _ = edges[e]
        parents[e] = set()
        for other in falling:
            _, _, t, p, _ = edges[other]
            if t in (i, j) and p < (k if t == i else m) + total[t]:
                parents[e].add(other)

    # Условия вне falling монотонны с начала и зависят лишь от таких же.
    start = max(1, len(edges)-len(falling))
    graph = components(parents)
    ready = {}
    for part in TopologicalSorter(graph).static_order():
        if len({edges[e][2] for e in part}) > 1:
            return None
        before = max((ready[v] for v in graph[part]), default=start)
        # После стабилизации внешних вкладов все условия компоненты
        # монотонно зависят от одной суммы. Первые два вектора сравнимы.
        ready[part] = before + 1 + len(part)
    return max(ready.values(), default=start) + 2


def check(arcs, patch, order):
    """Выборщик определяет только порядок проверок. Границу даёт сама проверка."""
    edges = tuple(live(arcs, patch))
    if len(edges) > 128 or any(d <= 0 for *_, d in edges):
        return
    for name in order:
        if name == "rules":
            yield name, rules(arcs, edges)
        elif name == "rises":
            yield name, rises(edges)
        else:
            raise ValueError("Неизвестный масштаб")
