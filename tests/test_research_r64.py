from collections import Counter
import unittest

from construction import study
from construction.research import r64, r67


class NewQuestion(unittest.TestCase):
    def test_reserved_and_partly_separating_inputs_are_not_reused(self):
        old, tie, fresh = (4, 3, 7), (0, 0, 0), (2, 3, 5)

        def value(rule, x):
            self.assertNotEqual(x, old)
            return rule if x == fresh else rule % 2

        log = Counter()
        pool = (old, tie, fresh)
        row, answers = r64.choose(value, range(3), pool, {old}, log)
        self.assertEqual((row, answers), (fresh, {0: 0, 1: 1, 2: 2}))
        self.assertEqual(log, {"rows": 2, "forecasts": 6})
        self.assertEqual(r64.choose(value, range(3), pool, {old, fresh}, log), (None, {}))
        self.assertEqual(r64.choose(value, range(3), pool, set(pool), log), (None, {}))

    def test_guard_keeps_original_rule_and_checks_each_cost(self):
        large, worse, smaller, high = (8, 5, 3), (3, 2, 4), (2, 3, 4), (9, 2, 1)
        baseline = large, {3: 0, -100: 1}
        def value(rule, x):
            self.assertNotEqual(x, high)
            return (-4 if x == worse else -2, 10)[rule]

        def improve(pool, guard=True):
            return r67.improve(value, (0, 1), pool, set(), baseline, Counter(), guard)

        self.assertEqual(improve([worse], False)[0], worse)
        self.assertEqual(improve([high, worse]), baseline)
        self.assertEqual(improve([worse, smaller]), (smaller, {-2: 0, 10: 1}))
        self.assertEqual(r67.improve(value, (0, 1), [smaller], {smaller}, baseline,
                                     Counter(), True), baseline)

    def test_reserves_are_distinct_and_not_controls(self):
        for n in (3, 4):
            groups = r67.starts(n)
            old = set().union(*(rows for k, rows in groups.items() if k not in ('reserve', 'scale')))
            old.update(x[:n] for x in study.HELD)
            for label in ('reserve', 'scale'):
                self.assertEqual(len(set(groups[label]) - old), 8)
                old.update(groups[label])
            self.assertTrue(all(1 <= v <= 15 for row in r67.alternatives(n) for v in row))

    def test_compare_disallows_missing_mismatched_and_repeated_rows(self):
        import json
        records, costs, window = [], [], []
        for n in (3, 4):
            for name in r67.starts(n):
                if name != "scale":
                    records.append(json.dumps(dict(n=n, label=name, totals=dict(
                        groups=3, first_reused=1, wrong=4))))
                costs.append(json.dumps(dict(n=n, label=name, guard=dict(
                    solved=4, small=2, sum=37, peak=11, max_input=8))))
                window.append(f"{n} {name} 3 1 4 2 37 11 8")
        self.assertEqual(r67.compare(records, costs, window)["solved"], 4*len(window))
        for bad in [window[:-1], window + window[:1], [window[0]+"0", *window[1:]]]:
            with self.assertRaises(ValueError):
                r67.compare(records, costs, bad)
        with self.assertRaises(ValueError):
            r67.compare(records[:-1], costs, window)
