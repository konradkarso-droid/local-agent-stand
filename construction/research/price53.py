"""Measure the whole R46/R53 planner, including the cache and tree conversion."""
import json
from pathlib import Path
from statistics import median
import sys
from time import process_time_ns

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import r46, r53, repeat53


def timing(rows, budget, repeats=10):
    modes = [('first', lambda data, n: r46.build(data, 'first', n)),
             ('protected', r46.protected), ('cached', r53.plan)]
    stamps = {key: [] for key, _ in modes}
    for turn in range(repeats + 1):
        output = {}
        for name, run in (modes if turn % 2 == 0 else modes[::-1]):
            start = process_time_ns()
            plans = [run(group, budget) for group in rows]
            elapsed = process_time_ns() - start
            output[name] = [plan for plan, work in plans]
            if turn:
                stamps[name].append(elapsed)
            del plans
        if output['cached'] != output['protected']:
            raise AssertionError('different tree')
    return {k: {'median_ms': round(median(v) / 1e6, 3), 'ns': v} for k, v in stamps.items()}


if __name__ == '__main__':
    boards = tuple(repeat53.fresh())
    print(json.dumps({budget: timing(boards, budget) for budget in (1, 2)}))
