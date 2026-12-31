"""Reapply the column cache from R39 to profile questions in R46."""
from collections import Counter, defaultdict

from construction.research import number_questions as nq, protected_questions as pq


def plan(rows, budget):
    columns = defaultdict(dict)
    work = Counter()

    def split(group, question):
        values = columns[question]
        children = defaultdict(list)
        for row in group:
            work['visits'] += 1
            if row not in values:
                work['forecasts'] += 1
                values[row] = row[question]
            children[values[row]].append(row)
        return tuple((v, tuple(child)) for v, child in children.items())

    def first(group, questions, left):
        if left and len(group) > 1:
            for q in questions:
                branches = split(group, q)
                if len(branches) > 1:
                    rest = tuple(k for k in questions if k != q)
                    return nq.Node(group, q, tuple((v, first(g, rest, left - 1)) for v, g in branches))
        return nq.Node(group)

    def convert(node):
        if node.point is None:
            return None, node.models
        return node.point, {v: convert(child) for v, child in node.branches}

    initial = first(rows, range(3), budget)
    if initial.point is None:
        return convert(initial), work
    due = pq.deadlines(initial)
    result = pq.search(rows, range(3), split, budget, due, work, None)
    if result is not None:
        dates = pq.deadlines(result)
        if all(dates.get(p, budget+1) <= date for p, date in due.items()):
            return convert(result), work
    return convert(initial), work
