"""Fresh boards written after freezing the R53 planner."""
from collections import Counter
import json
from itertools import product
from pathlib import Path
from random import Random
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import r46, r52, r53


def fresh():
    rng = Random(5383)
    space = list(product(range(28, 33), range(13, 17), range(7, 12)))
    used = set()
    for size in (4, 6, 8, 10, 12):
        while sum(len(row) == size for row in used) < 30:
            group = tuple(rng.sample(space, size))
            if frozenset(group) not in used:
                used.add(frozenset(group))
                yield group


def comparison(boards):
    counts = {}
    for budget in (1, 2):
        c = Counter()
        for rows in boards:
            expected, work = r46.protected(rows, budget)
            actual, details = r53.plan(rows, budget)
            if actual != expected or details['visits'] != work:
                raise ValueError((budget, rows))
            c['trees'] += 1
            c['prior'] += work
            c['cached'] += details['forecasts']
            c['partitions_tried'] += details['tried']
            first = r46.build(rows, 'first', budget)[0]
            for p in rows:
                a, path, status = r46.solve(actual, p.__getitem__)
                b, path0, _ = r46.solve(first, p.__getitem__)
                if a not in (p, None) or status == 'cycle' or len(path) > budget:
                    raise ValueError((budget, p))
                c['profiles'] += 1
                c['original'] += b == p
                c['resolved'] += a == p
                c['questions'] += len(path)
                c['late'] += b == p and (a != p or len(path) > len(path0))
        counts[budget] = c
    return counts


if __name__ == '__main__':
    print(json.dumps({name: comparison(tuple(rows)) for name, rows in (
        ('R46', r46.BOARDS), ('R52', r52.boards()), ('fresh', fresh()))}, indent=2))
