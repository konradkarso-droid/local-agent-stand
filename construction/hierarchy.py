"""Восстановление дерева расчётов по итогам. Разметки заданий здесь нет."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from itertools import combinations, product

from construction import branches, composition, engine, settlement

Stop = composition.Stop


def groups(n, read, costs, dense=False):
    """Ищем сильные связи, не перечисляя разбиения всех входов."""
    first = tuple(33 + i for i in range(n))
    # В смешанной разности вклад одного верхнего условия по модулю
    # не превосходит двух поправок. Один вход влияет лишь на свой путь
    # в дереве и на рёбра его корня. Вместе это не более числа листьев − 1.
    noise = 2 * branches.MAX_CHANGE * (n // 3 - 1)

    def test(indices):
        x = list(first)
        for i in indices:
            x[i] = -100
        return read(tuple(x), "boundary")

    start = test(())

    def signal(i, others):
        costs["differences"] += 1
        return abs(test((i, *others)) - test(others) - test((i,)) + start) > noise

    free = set(range(n))
    if dense:
        edges = {i: set() for i in free}
        for i, j in combinations(range(n), 2):
            if signal(i, (j,)):
                edges[i].add(j)
                edges[j].add(i)

    def expand(i, rest, block):
        if not rest or len(block) == 4 or not signal(i, rest):
            return
        if len(rest) == 1:
            block.append(rest[0])
            free.remove(rest[0])
        else:
            mid = len(rest) // 2
            expand(i, rest[:mid], block)
            expand(i, rest[mid:], block)

    while free:
        node = min(free)
        free.remove(node)
        block = [node]
        for i in block:
            if dense:
                neighbors = edges[i] & free
                block.extend(sorted(neighbors))
                free.difference_update(neighbors)
            else:
                expand(i, sorted(free), block)
        if len(block) > 4:
            raise Stop("boundary_gap")
        yield tuple(sorted(block))


def reconnect(n, blocks, read, costs, *, substitutes=True, sparse=False):
    """Если две части принадлежат разным функциям, их совместный
    итог обязан подчиняться условию их ближайшего общего узла.
    В разреженном графе общей поправки может вовсе не быть."""
    cache = {}

    def extremes(slots):
        if slots not in cache:
            samples = []
            for args in product((100, -100, 0), repeat=len(slots)):
                if not any(args):
                    continue
                row = [0] * n
                for i, v in zip(slots, args, strict=True):
                    row[i] = v
                samples.append((read(tuple(row), "isolate"), tuple(row)))
            cache[slots] = samples
        return max(cache[slots]), min(cache[slots])

    def together(a, b):
        charge = None
        for (u, x), (v, y) in product(extremes(a), extremes(b)):
            row = tuple(i+j for i, j in zip(x, y, strict=True))
            delta = read(row, "reconnect") - u - v
            costs["tests"] += 1
            if not sparse and not delta and min(u, v) >= 100:
                return True
            if delta:
                if min(u, v) <= 0 or abs(delta) > branches.MAX_CHANGE or charge not in (None, delta):
                    return True
                charge = delta
        return False

    def substitution(a, b):
        # У разных функций замена аргументов с сохранением частного
        # итога не может изменить общий результат при том же окружении.
        for src, other in ((a, b), (b, a)):
            _, y = extremes(other)[0]
            for value, x in extremes(src):
                same = [row for v, row in cache[src] if v == value and row != x]
                if not same:
                    continue
                before = read(tuple(i+j for i, j in zip(x, y, strict=True)), "reconnect")
                for alternative in same:
                    costs["substitutions"] += 1
                    changed = tuple(i+j for i, j in zip(alternative, y, strict=True))
                    if read(changed, "reconnect") != before:
                        return True
        return False

    def anchor(a, b):
        # Если a и b не связаны между собой, но оба связаны с c,
        # три отдельные функции обязаны дать обе поправки вместе.
        # Одно срабатывание вместо двух выдаёт общий источник.
        u, x = extremes(a)[0]
        v, y = extremes(b)[0]
        if min(u, v) < 100:
            return False
        xy = tuple(i+j for i, j in zip(x, y, strict=True))
        if read(xy, "reconnect") != u + v:
            return False
        for c in pending:
            if c in (a, b):
                continue
            w, z = extremes(c)[0]
            if w < 100:
                continue
            def joined(row):
                return read(tuple(i+j for i, j in zip(row, z, strict=True)), "anchor") - w
            first = joined(x) - u
            if not first:
                continue
            second = joined(y) - v
            if second and joined(xy) != u + v + first + second:
                return True
        return False

    pending = list(blocks)
    while any(len(g) < 3 for g in pending):
        pairs = [(a, b) for a, b in combinations(pending, 2) if len(a) + len(b) <= 4]
        match = next(((a, b) for a, b in pairs if together(a, b)), None)
        if not match and substitutes:
            match = next(((a, b) for a, b in pairs if substitution(a, b)), None)
        if not match and sparse:
            match = next(((a, b) for a, b in pairs if anchor(a, b)), None)
        if not match:
            raise Stop("boundary_gap")
        a, b = match
        pending.remove(a)
        pending.remove(b)
        pending.append(tuple(sorted(a + b)))
        costs["joins"] += 1
    return tuple(sorted(pending))


@dataclass(frozen=True)
class Module:
    left: Module | composition.Call
    right: Module | composition.Call
    rule: settlement.Link

    def value(self, forge, row):
        a = self.left.value(forge, row)
        b = self.right.value(forge, row)
        return a + b + self.rule.apply(a, b)


def reconstruct(size, observe, costs, dense=False):
    """В каждой тройке два положительных итога и один отрицательный.
    Поправка сработает только у самой близкой пары, если оба её итога +100."""
    known = {}

    def closest(triple):
        key = tuple(sorted(triple))
        if key not in known:
            costs["triples"] += 1
            winners = []
            for a, b in combinations(key, 2):
                amounts = {i: 100 if i in (a, b) else -100 for i in key}
                effect = observe(amounts, "topology") - 100
                if effect:
                    if abs(effect) > branches.MAX_CHANGE:
                        raise Stop("conflict")
                    winners.append(frozenset((a, b)))
                    if not dense:
                        break
            if len(winners) != 1:
                raise Stop("topology_gap")
            known[key] = winners[0]
        return known[key]

    if dense:
        for triple in combinations(range(size), 3):
            closest(triple)

    def representative(node):
        while isinstance(node, tuple):
            node = node[0]
        return node

    def insert(node, new):
        if type(node) is int:
            return node, new
        left, right = node
        i, j = representative(left), representative(right)
        pair = closest((i, j, new))
        if new not in pair:
            return node, new
        if i in pair:
            return insert(left, new), right
        return left, insert(right, new)

    tree = (0, 1)
    for i in range(2, size):
        tree = insert(tree, i)
    return tree


def assemble(tree, calls, observe):
    """По одному представителю с обеих сторон. Нулевые ветви
    не меняют результат. Границы каждого узла восстанавливаем отдельно."""
    if type(tree) is int:
        return calls[tree], tree
    left, i = assemble(tree[0], calls, observe)
    right, j = assemble(tree[1], calls, observe)

    def difference(x, y):
        return observe({i: x, j: y}, "thresholds") - x - y

    status, link = settlement.infer_rule(difference)
    if status != "ok" or link is None:
        raise Stop("missing_rule")
    return Module(left, right, link), i


def alternate_checks(root, calls, make_row, history):
    """При поиске порогов использовался первый доступный лист.
    Проверим те же границы с другой ветви, начиная с верхнего узла."""
    numbers = {c.slots: i for i, c in enumerate(calls)}

    def last(node):
        while isinstance(node, Module):
            node = node.right
        return numbers[node.slots]

    pending = [root]
    proposed = []
    for node in pending:
        children = [c for c in (node.left, node.right) if isinstance(c, Module)]
        if not children:
            continue
        pending.extend(children)
        row = make_row({last(node.left): node.rule.first, last(node.right): node.rule.second})
        if row is not None and row not in history and row not in proposed:
            proposed.append(row)
            if len(proposed) == 3:
                break
    return tuple(proposed)


def solve(workshops, n, ask, control, *, dense=False, budget=4096, sketch=None, recover=True,
          substitutes=True, alternate=True, network=None, retain_probes=False):
    """По умолчанию известны только размер и ответы на заданные вопросы.
    Отдельный режим частичного чертежа получает лишь группы нижнего уровня."""
    if type(n) is not int or not 6 <= n <= 64:
        raise ValueError("Нужно от 6 до 64 входов")
    if type(budget) is not int or not 0 <= budget <= 8192:
        raise ValueError("Предел от 0 до 8192 вопросов")
    forge = workshops[3].forge
    history, costs = {}, Counter()

    def finish(status, **extra):
        return dict(status=status, costs=dict(costs), questions=list(history), **extra)

    def read(row, phase):
        if row not in history:
            if len(history) >= budget:
                raise Stop("limit")
            if not forge.valid_args(list(row), n):
                raise ValueError("Недопустимый вход")
            y = ask(row)
            if y is None:
                raise Stop("unanswered")
            if not forge.int32(y):
                raise ValueError("Нужен целый ответ в пределах Int")
            history[row] = y
            costs[phase] += 1
        return history[row]

    def make_row(values):
        row = [0] * n
        for i, y in values.items():
            args = inverse[i].get(y)
            if args is None:
                return None
            for slot, x in zip(calls[i].slots, args, strict=True):
                row[slot] = x
        return tuple(row)

    def observe(values, phase):
        row = make_row(values)
        if row is None:
            raise Stop("inverse_gap")
        return read(row, phase)

    try:
        if sketch is None:
            blocks = tuple(groups(n, read, costs, dense))
            if recover:
                blocks = reconnect(n, blocks, read, costs, substitutes=substitutes, sparse=network is not None)
            elif any(len(g) < 3 for g in blocks):
                raise Stop("boundary_gap")
        else:
            blocks = tuple(sorted(tuple(sorted(g)) for g in sketch))
            indices = [i for g in blocks for i in g]
            if (any(type(i) is not int for i in indices) or sorted(indices) != list(range(n))
                    or any(len(g) not in (3, 4) for g in blocks)):
                raise ValueError("Чертёж должен покрывать каждый вход ровно один раз")
            costs["given_groups"] = len(blocks)
        if not 2 <= len(blocks) <= 16:
            raise Stop("size")
        calls, inverse = [], []
        for slots in blocks:
            part = composition.learn(workshops, n, slots, read, costs)
            if part["status"] != "candidate":
                raise Stop("local_" + part["status"])
            call = composition.Call(slots, part["plan"])
            calls.append(call)
            inverse.append(settlement.probes(call, forge, costs, negative=len(blocks) > 2))
        bound = sum(engine.bound(c.plan.root, forge.LIMIT) + branches.MAX_CHANGE for c in calls)
        size = len(calls)
        max_rules = size - 1 if network is None else size * (size - 1) // 2
        if bound + max_rules * branches.MAX_CHANGE >= 2**31:
            raise Stop("overflow")
        if network is None:
            tree = reconstruct(size, observe, costs, dense)
            root, _ = assemble(tree, calls, observe)
            challenge = alternate_checks
        else:
            from construction import shared
            root = shared.recover(calls, observe, costs, mode=network)
            challenge = shared.challenges
    except Stop as stop:
        return finish(str(stop))

    if any(root.value(forge, x) != y for x, y in history.items()):
        return finish("conflict")
    proposals = challenge(root, calls, make_row, history) if alternate else ()
    costs["alternate"] = len(proposals)
    checks = control(tuple(history), proposals)
    if len(checks) != 5:
        raise ValueError("Нужны пять новых проверок всей программы")
    if not set(proposals).issubset(x for x, _ in checks):
        raise ValueError("Пропущена проверка с другой ветви")
    seen = set(history)
    for x, y in checks:
        if not forge.valid_args(list(x), n) or not forge.int32(y) or x in seen:
            raise ValueError("Некорректная или повторная проверка")
        seen.add(x)
        if root.value(forge, x) != y:
            return finish("veto")
    result = finish("candidate", root=root, calls=tuple(calls))
    if retain_probes:
        result["probes"] = {c.slots: rows for c, rows in zip(calls, inverse, strict=True)}
    return result
