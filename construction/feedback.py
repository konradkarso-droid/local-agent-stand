"""Восстановление получателя поправки и ограниченный цикл пересчёта."""
from collections import Counter
from itertools import product

from construction import composition, settlement
from construction.feedback_runtime import run

Stop = composition.Stop


def leaves(node):
    if isinstance(node, composition.Call):
        yield node
    else:
        yield from leaves(node.left)
        yield from leaves(node.right)


def possibilities(edges, chosen, values, index, costs):
    """Гипотезы о втором итоге только для активной пары или тройки.
    У нулевого модуля нет активной связи, он останется нулевым."""
    local = [p for p, e in enumerate(edges) if e.left in values and e.right in values]
    live = [p for p in local if edges[p].rule.apply(values[edges[p].left], values[edges[p].right])]
    ways = [(chosen[p],) if p in chosen else (edges[p].left, edges[p].right) for p in live]
    results = {}
    for receivers in product(*ways):
        costs["predictions"] += 1
        updated = dict(values)
        for p, t in zip(live, receivers):
            updated[t] += edges[p].rule.amount
        total = sum(values.values())
        for p in local:
            e = edges[p]
            total += e.rule.apply(updated[e.left], updated[e.right])
        result = receivers[live.index(index)]
        results.setdefault(total, set()).add(result)
    return results


def probes(edges, index, triples):
    """На паре проверяем возможное выключение. На тройке ищем
    соседнее правило, которому как раз не хватает этой прибавки."""
    e = edges[index]
    for a, b, low, high in ((e.left, e.right, e.rule.first, e.rule.second),
                            (e.right, e.left, e.rule.second, e.rule.first)):
        if e.rule.amount < 0:
            yield {a: low, b: 100}
        if not triples:
            continue
        for other in edges:
            if other == e or a not in (other.left, other.right):
                continue
            if a == other.left:
                c, k, m = other.right, other.rule.first, other.rule.second
            else:
                c, k, m = other.left, other.rule.second, other.rule.first
            x = max(low, k - e.rule.amount) if e.rule.amount > 0 else k
            if x >= low and (x >= k) != (x + e.rule.amount >= k):
                yield {a: x, b: high, c: m}


def route(result, forge, second, local, *, mode="active", budget=128):
    """Первый общий итог уже дал граф. Второй итог и отдельные чтения
    возвращают только целые значения. Контроль после сборки отделён."""
    if mode not in ("active", "pair", "local", "blind"):
        raise ValueError("Неизвестный режим")
    if type(budget) is not int or not 0 <= budget <= 256:
        raise ValueError("Неверный бюджет уточнений")
    if result["status"] != "candidate":
        return dict(status=result["status"])
    if result["costs"].get("equivalent_roots"):
        return dict(status="ambiguous_topology")
    network = result["root"]
    edges, roots = network.edges, network.roots
    n = sum(len(c.slots) for c in result["calls"])
    costs = Counter()
    reps = [next(leaves(node)) for node in roots]
    if "probes" in result:
        inverse = [result["probes"][c.slots] for c in reps]
        costs["cached_maps"] = len(inverse)
    else:
        inverse = [settlement.probes(c, forge, costs) for c in reps]

    def make_row(values):
        x = [0] * n
        for i, v in values.items():
            args = inverse[i].get(v)
            if args is None:
                raise Stop("inverse_gap")
            for slot, y in zip(reps[i].slots, args, strict=True):
                x[slot] = y
        return tuple(x)

    history = {}

    def read(row, slot=None):
        key = (row, slot)
        if key not in history:
            if len(history) >= budget:
                raise Stop("limit")
            y = second(row) if slot is None else local(row, slot)
            costs["second" if slot is None else "local"] += 1
            if y is None:
                raise Stop("unanswered")
            if not forge.int32(y):
                raise ValueError("Недопустимый ответ")
            history[key] = y
        return history[key]

    chosen = {}
    try:
        if mode != "local":
            for triples in (False, True):
                if triples and mode == "pair":
                    break
                for p in range(len(edges)):
                    if p in chosen:
                        continue
                    for values in probes(edges, p, triples):
                        possible = possibilities(edges, chosen, values, p, costs)
                        if any(len(options) != 1 for options in possible.values()):
                            continue
                        y = read(make_row(values))
                        if y not in possible:
                            raise Stop("conflict")
                        chosen[p], = possible[y]
                        costs["by_triple" if len(values) == 3 else "by_pair"] += 1
                        break
        for p, e in enumerate(edges):
            if p in chosen:
                continue
            if mode == "blind" or local is None:
                raise Stop("ambiguous")
            x = make_row({e.left: 100, e.right: 100})
            y = read(x, reps[e.left].slots[0])
            if y not in (100, 100 + e.rule.amount):
                raise Stop("conflict")
            chosen[p] = e.left if y != 100 else e.right
    except Stop as stop:
        return dict(status=str(stop), costs=dict(costs), resolved=len(chosen))
    arcs = tuple((e.left, e.right, e.rule.first, e.rule.second, e.rule.amount, chosen[p])
                 for p, e in enumerate(edges))
    return dict(status="routed", arcs=arcs, costs=dict(costs), resolved=len(chosen),
                observations=tuple(history.items()), make_row=make_row)


def certify(result, forge, routed, control):
    """Сверяем ответы поиска и пять новых полных траекторий.
    Несогласие закрывает выдачу, данные контроля не используются для ремонта."""
    if routed["status"] != "routed":
        return routed
    roots, arcs = result["root"].roots, routed["arcs"]

    def base(x):
        return tuple(node.value(forge, x) for node in roots)

    ports = {slot: i for i, node in enumerate(roots) for c in leaves(node) for slot in c.slots}
    used = set(result["questions"]).union(result.get("held", ()))
    for (x, slot), y in routed["observations"]:
        used.add(x)
        states = run(base(x), arcs, limit=2).states
        observed = sum(states[-1]) if slot is None else states[1][ports[slot]]
        if observed != y:
            return dict(status="conflict")
    proposed = []
    for i, j, k, m, d, t in arcs:
        try:
            x = routed["make_row"]({i: k, j: m})
        except Stop as stop:
            return dict(status=str(stop))
        if x not in used and x not in proposed:
            proposed.append(x)
            if len(proposed) == 3:
                break
    labels = tuple(next(leaves(r)).slots[0] for r in roots)
    checks = control(frozenset(used), tuple(proposed), labels)
    if len(checks) != 5 or not set(proposed).issubset(x for x, _ in checks):
        raise ValueError("Нужны пять новых проверок, включая предложенные")
    for x, states in checks:
        if not forge.valid_args(list(x), len(ports)) or x in used:
            raise ValueError("Повторная или неверная проверка")
        used.add(x)
        if (not all(forge.int32(v) for row in states for v in row)
                or run(base(x), arcs).states != states):
            return dict(status="veto")
    return dict(status="candidate", arcs=arcs, root=result["root"], calls=result["calls"],
                costs=result["costs"], routing=routed["costs"])
