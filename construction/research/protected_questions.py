"""R39. Планы по возможным версиям. Модель собеседника и его ответы сюда не передаются."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from construction.research import number_context as nc, number_questions as nq


@dataclass(frozen=True)
class Plan:
    revision: str
    task: nq.Task
    tree: nq.Node

    def current(self, revision, task):
        if not revision or revision != self.revision or task != self.task:
            return None
        return self.tree


def deadlines(tree, depth=0):
    if tree.point is None:
        return {tree.models[0]: depth} if len(tree.models) == 1 else {}
    return {m: n for _, child in tree.branches for m, n in deadlines(child, depth + 1).items()}


def same_width_answers(points, amount):
    # Достаточное условие для полного набора версий R37. Модуль частного
    # не больше модуля суммы, остатка — не больше модуля делителя.
    return all(d and max(abs(a*b), abs(a*b+c), abs(d)) + amount <= nc.MAX32
               for a, b, c, d in points)


class NoProof(Exception):
    pass


def search(models, questions, split, budget, due, work, cap):
    """Узел — множество профилей и оставшийся срок. Внутри пути уже заданные
    вопросы стали константами, хранить их порядок в ключе не требуется."""
    @lru_cache(None)
    def visit(group, left):
        depth = budget - left
        if len(group) == 1:
            return nq.Node(group), 1, depth
        if due:
            work["deadline_checks"] += 1
            if any(due.get(m, budget+1) <= depth for m in group):
                work["refused"] += 1
                return None
        if not left:
            return nq.Node(group), 0, 0
        best = None
        seen = set()
        for point in questions:
            if cap is not None and work["tried"] >= cap:
                raise NoProof
            work["tried"] += 1
            branches = split(group, point)
            signature = tuple(chunk for _, chunk in branches)
            if len(signature) < 2 or signature in seen:
                continue
            seen.add(signature)
            # У всех версий, давших один ответ, единственный общий дочерний узел.
            result = []
            solved = total = 0
            for value, chunk in branches:
                tail = visit(chunk, left - 1)
                if tail is None:
                    break
                node, count, finish = tail
                solved += count
                total += finish
                result.append((value, node))
            else:
                score = solved, -total, -sum(len(chunk)**2 for chunk in signature)
                if best is None or score > best[0]:
                    best = score, nq.Node(group, point, tuple(result)), solved, total
        if best is not None:
            return best[1:]
        if any(m in due for m in group):
            return None
        return nq.Node(group), 0, 0

    try:
        answer = visit(models, budget)
        return answer[0] if answer else None
    finally:
        visit.cache_clear()


def build(task, mode, budget, ranking, revision, *, cap=320):
    if mode not in ("veto", "short", "unprotected", "full", "no_skip") or not revision:
        raise ValueError("Нужны известная стратегия и редакция")
    if type(budget) is not int or budget not in (2, 3) or type(cap) is not int or cap < 0:
        raise ValueError("Неверный бюджет")
    models = task.models()
    pool = task.probes()
    points = tuple(dict.fromkeys(pool.values()))
    work = Counter()
    if mode != "no_skip" and (not task.amount or same_width_answers(points, task.amount)):
        work["proved_open"] = 1
        return Plan(revision, task, nq.Node(models)), work
    ranked = tuple(dict.fromkeys(pool[k] for k in (*ranking, *pool) if k in pool))
    # Ни прогноз, ни свидетельство не переживают смену задачи или редакции.
    columns = {}

    def split(group, point):
        work["partitions"] += 1
        column = columns.setdefault(point, {})
        buckets = {}
        for m in group:
            if m not in column:
                column[m] = nc.evaluate(m, point).answer
                work["forecasts"] += 1
            buckets.setdefault(column[m], []).append(m)
        return tuple((v, tuple(chunk)) for v, chunk in buckets.items())

    def greedy(group, remaining, left):
        if left and len(group) > 1:
            for point in remaining:
                branches = split(group, point)
                if len(branches) > 1:
                    rest = tuple(p for p in remaining if p != point)
                    return nq.Node(group, point, tuple(
                        (value, greedy(chunk, rest, left-1)) for value, chunk in branches))
        return nq.Node(group)

    original = greedy(models, points, budget)
    work["original_forecasts"] = work["forecasts"]
    if original.point is None:
        return Plan(revision, task, original), work
    due = deadlines(original) if mode != "unprotected" else {}
    if mode == "veto":
        candidate = greedy(models, ranked, budget)
    else:
        shortlist = tuple(dict.fromkeys((*ranked[:2], original.point, pool.get("cut", original.point))))
        try:
            candidate = search(models, points if mode == "full" else shortlist, split,
                               budget, due, work, None if mode == "full" else cap)
        except NoProof:
            candidate = None
            work["capped"] += 1
    if candidate is not None and due:
        offered = deadlines(candidate)
        work["checked_profiles"] += len(due)
        if any(offered.get(m, budget+1) > n for m, n in due.items()):
            candidate = None
    if candidate is None:
        candidate = original
        work["fallback"] += 1
    return Plan(revision, task, candidate), work
