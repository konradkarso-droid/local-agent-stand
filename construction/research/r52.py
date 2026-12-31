"""Recheck the transfer limits of R45–47 without changing the product."""
from collections import Counter
from copy import copy
from itertools import product
import json
from pathlib import Path
from random import Random
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import origins47, r45, r46, review_edits


class Branch:
    """R33 identity semantics for one process. A fork has no pending question."""
    def __init__(self, ledger):
        self.ledger = ledger
        self.pending = None
        self.edition = 0

    def request(self, key):
        self.edition += 1
        self.pending = review_edits.Request(str(self.ledger.task), 1, self.edition, (key,))
        return self.pending

    def receive(self, ticket, operation, value):
        if self.pending is None or ticket is not self.pending:
            return False
        self.pending = None
        self.ledger.change(self.ledger.task, ticket.points[0], operation, value)
        return True


def fork(root):
    # Nodes, proofs and event values are immutable tuples. Only containers change.
    result = copy(root)
    result.events = root.events.copy()
    result.nodes = root.nodes.copy()
    result.receipts = root.receipts.copy()
    return result


def histories():
    counts = Counter()
    for length in (32, 128, 384):
        root = r45.Ledger()
        root.begin(12)
        for k in range(length):
            root.change(root.task, k, '-' if k % 3 else '+', (k * 17 + 3) % 13)
        root.certify()
        # The same local task and revision may occur on both sides.
        for key in (0, length // 2, length - 1):
            for op in ('+', '-', 'withdraw'):
                a = Branch(fork(root))
                b = Branch(fork(root))
                earlier = a.request(key)
                current = a.request(key)
                twin = b.request(key)
                before = a.ledger.work
                for stale in (earlier, twin):
                    unprotected = fork(root)
                    unprotected.change(unprotected.task, stale.points[0], '+', 63)
                    counts['stale_in_plain'] += unprotected.nodes != root.nodes
                    counts['stale_blocked'] += not a.receive(stale, '+', 63)
                if not a.receive(current, op, 40) or a.receive(current, '+', 63):
                    raise AssertionError('answer consumption')
                counts['consumed_once'] += 1
                expected = r45.oracle(root.initial, [((op, 40) if j == key else v[:2])
                                                      for j, v in root.events.items()])
                if ([n[:2] for n in a.ledger.nodes] != expected or b.ledger.nodes != root.nodes
                        or a.ledger.receipts != {n[2] for n in root.nodes[:key]}):
                    raise AssertionError((length, key, op))
                counts['states'] += length
                counts['recalculated'] += a.ledger.work - before
    return counts


def boards():
    rng = Random(5219)
    space = list(product(range(11, 15), range(7, 11), range(1, 5)))
    for size in (3, 5, 7, 9):
        for _ in range(25):
            yield tuple(rng.sample(space, size))


def complete(tree):
    q, children = tree
    return len(children) == 1 if q is None else all(complete(t) for t in children.values())


def scheduling():
    totals = {}
    for budget in (1, 2):
        for mode in ('first', 'split', 'protected', 'selective'):
            counts = Counter()
            for rows in boards():
                first, work = r46.build(rows, 'first', budget)
                if mode == 'split':
                    tree, work = r46.build(rows, 'split', budget)
                elif mode == 'protected':
                    tree, work = r46.protected(rows, budget)
                elif mode == 'selective' and not complete(first):
                    tree, extra = r46.protected(rows, budget)
                    work += extra  # Includes rebuilding the first tree, too.
                    counts['reruns'] += 1
                else:
                    tree = first
                counts['forecasts'] += work
                for row in rows:
                    original, path, _ = r46.solve(first, row.__getitem__)
                    answer, log, status = r46.solve(tree, row.__getitem__)
                    if status == 'cycle' or len(log) > budget or answer not in (None, row):
                        raise AssertionError((mode, row))
                    counts['profiles'] += 1
                    counts['resolved'] += answer == row
                    counts['questions'] += len(log)
                    counts['late'] += original == row and (answer != row or len(log) > len(path))
            totals[f'{budget}-{mode}'] = counts
    return totals


def roles(sc):
    """Same product after a swap. Check each label before consuming the second source."""
    c = Counter()
    graphs = {
        'separate': {'original': (), 'repeat': ()},
        'shared': {'original': ('base',), 'repeat': ('base',), 'base': ()},
        'unknown': {'original': (), 'repeat': ('absent',)},
    }
    for domain, labels in (('buy', ('price', 'count')), ('trip', ('speed', 'time'))):
        for rate, qty in product(range(1, 10), repeat=2):
            if rate == qty:
                continue
            c['same_product'] += rate * qty == qty * rate
            for name, graph in graphs.items():
                traces = []
                for i, label in enumerate(labels):
                    scope = sc.Scope(domain, 'v1', (rate, qty, label))
                    first = sc.Trace(scope, 'original', f'input-{i}')
                    other = sc.Trace(scope, 'repeat', f'copy-{i}')
                    traces.append(sc.select(scope, [first], [other], graph, replay=True))
                    original = (rate, qty)[i]
                    if name == 'separate':
                        if sc.audit(first, sc.Receipt(first, original), original) != 'same':
                            raise AssertionError('rejected unchanged input')
                        c['changed_fields'] += sc.audit(first, sc.Receipt(first, original),
                                                       (qty, rate)[i]) == 'changed'
                if None in traces:
                    c[name + '_open'] += 1
                    continue
                # Both captures happen before the local receipt. The graph may be wrong.
                for case, left, right in (
                    ('clean', (rate, qty), (rate, qty)),
                    ('one_swap', (qty, rate), (rate, qty)),
                    ('two_swaps', (qty, rate), (qty, rate)),
                ):
                    c[case + ('_same' if left == right else '_different')] += 1
    return c


if __name__ == '__main__':
    sc = origins47.load(sys.argv[1])
    print(json.dumps(dict(histories=histories(), scheduling=scheduling(), roles=roles(sc)), indent=2))
