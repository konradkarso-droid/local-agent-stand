"""Общие итоги нескольких модулей. Наблюдается только ответ всей программы."""
from collections import Counter
from dataclasses import dataclass
from itertools import combinations

from construction import branches, composition, hierarchy, settlement

Stop = composition.Stop


@dataclass(frozen=True)
class Edge:
    left: int
    right: int
    rule: settlement.Link


@dataclass(frozen=True)
class Network:
    roots: tuple
    edges: tuple[Edge, ...]

    def value(self, forge, row):
        # Одна сумма на модуль. Правила читают её независимо в исходном виде.
        values = [node.value(forge, row) for node in self.roots]
        return sum(values) + sum(e.rule.apply(values[e.left], values[e.right]) for e in self.edges)


def recover(calls, observe, costs, *, mode="active"):
    """Сворачиваем только соседей в одном дереве. Оставшиеся связи
    используют уже посчитанные итоги и могут иметь общие концы."""
    if mode not in ("active", "flat", "exhaustive"):
        raise ValueError("Неизвестный режим восстановления графа")
    nodes = dict(enumerate(calls))
    amounts, rules, triples = {}, {}, {}

    def amount(i, j):
        if i > j:
            i, j = j, i
        return amounts[i, j]

    def rule(i, j):
        # Представители всегда упорядочены. Остальные входы нулевые.
        if (i, j) not in rules:
            def delta(a, b):
                return observe({i: a, j: b}, "thresholds") - a - b
            status, link = settlement.infer_rule(delta)
            if status != "ok" or link is None:
                raise Stop("conflict")
            rules[i, j] = link
            costs["rules"] += 1
        return rules[i, j]

    def triple(i, j, negative):
        key = (min(i, j), max(i, j), negative)
        if key not in triples:
            triples[key] = observe({i: 100, j: 100, negative: -100}, "triples") - 100
            costs["placements"] += 1
        return triples[key]

    for i, j in combinations(nodes, 2):
        d = observe({i: 100, j: 100}, "pairs") - 200
        if abs(d) > branches.MAX_CHANGE:
            raise Stop("conflict")
        amounts[i, j] = d
        if d and mode != "active":
            rule(i, j)
    if mode == "exhaustive":
        for i, j, k in combinations(nodes, 3):
            triple(i, j, k)
            triple(i, k, j)
            triple(j, k, i)

    def siblings(i, j):
        # Братья имеют одинаковую связь с любым третьим расчётом.
        others = [k for k in nodes if k != i and k != j]
        costs["candidates"] += 1
        if any(amount(i, k) != amount(j, k) for k in others):
            return False
        for k in others:
            if not amount(i, k):
                continue
            # Если отрицателен один из братьев, сумма пары нулевая.
            # Если отрицателен внешний расчёт, поправка пары сохраняется.
            for a, b, neg, expected in ((i, k, j, 0), (j, k, i, 0), (i, j, k, amount(i, j))):
                costs["predictions"] += 1
                if triple(a, b, neg) != expected:
                    return False
        return True

    if mode != "flat":
        while True:
            pair = next(((i, j) for i, j in combinations(nodes, 2)
                         if amount(i, j) and siblings(i, j)), None)
            if pair is None:
                break
            i, j = pair
            # У последней изолированной пары «отдельное правило» и
            # «родительский модуль» эквивалентны при любых входах.
            if not any(amount(i, k) for k in nodes if k != i and k != j):
                costs["equivalent_roots"] += 1
            nodes[i] = hierarchy.Module(nodes[i], nodes.pop(j), rule(i, j))
            costs["merges"] += 1

    order = {k: index for index, k in enumerate(nodes)}
    edges = tuple(Edge(order[i], order[j], rule(i, j))
                  for i, j in combinations(nodes, 2) if amount(i, j))
    degrees = Counter(v for e in edges for v in (e.left, e.right))
    costs["consumers"] = sum(degrees.values())
    costs["shared"] = sum(d > 1 for d in degrees.values())
    costs["fanout"] = max(degrees.values(), default=0)
    return Network(tuple(nodes.values()), edges)


def challenges(network, calls, make_row, history):
    """Одновременно включаем два правила с общим источником. Приоритет
    у поправок разных знаков. Проверки проводятся после выбора графа."""
    numbers = {c.slots: i for i, c in enumerate(calls)}

    def last(i):
        node = network.roots[i]
        while isinstance(node, hierarchy.Module):
            node = node.right
        return numbers[node.slots]

    adjacent = [[] for _ in network.roots]
    for e in network.edges:
        r = e.rule
        adjacent[e.left].append((e.right, r.first, r.second, r.amount))
        adjacent[e.right].append((e.left, r.second, r.first, r.amount))
    pairs = [(abs(a[3]+b[3]), i, a, b) for i, group in enumerate(adjacent)
             for a, b in combinations(group, 2)]
    proposals = []
    for _, i, (j, k, p, _), (l, m, q, _) in sorted(pairs):
        row = make_row({last(i): max(k, m), last(j): p, last(l): q})
        if row is not None and row not in history and row not in proposals:
            proposals.append(row)
            if len(proposals) == 3:
                break
    return tuple(proposals)
