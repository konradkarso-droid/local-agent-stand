"""Границы функций, независимый контроль и проверка переноса между вызовами."""
from collections import Counter
from itertools import permutations
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from construction import composition as build, composition_demo as demo, composition_study as lab
from construction import linked_study, settlement


class Panels:
    LIMIT = 100
    n = 3
    pair = SimpleNamespace(inputs=((-90, 63, -72),))

    def __init__(self):
        self.forge = self

    @staticmethod
    def int32(value):
        return type(value) is int and -(2**31) <= value < 2**31

    @staticmethod
    def valid_args(x, n):
        return len(x) == n and all(type(i) is int and abs(i) <= 100 for i in x)

    @classmethod
    def value(cls, tree, x):
        if type(tree) is int:
            return x[tree]
        op, l, r = tree
        a, b = cls.value(l, x), cls.value(r, x)
        return a * b if op == "*" else a + b

    @classmethod
    def fits(cls, tree, x, y):
        return cls.value(tree, x) == y

    def recover_base(self, observations, obtain):
        x, = observations
        matches = []
        for a, b, c in permutations(range(3)):
            root = ("+", c, ("*", a, ("*", a, b)))
            if abs(self.value(root, x) - observations[x]) <= 4:
                matches.append(root)
        return matches[0] if len(matches) == 1 else "conflict"


class Composition(unittest.TestCase):
    ws = {3: Panels()}
    panels = lab.tests.PANELS
    task = linked_study.tests.TASKS[0]

    def test_partition_and_evidence(self):
        for n, size in ((3, 1), (6, 10), (7, 35), (9, 280), (12, 21175)):
            groups, masks = build.catalogue(n)
            self.assertEqual(len(set(groups)), size)
            for pos in (0, len(groups) - 1):
                self.assertEqual(sorted(i for g in groups[pos] for i in g), list(range(n)))
                for (i, j), mask in masks.items():
                    self.assertEqual(bool(mask & (1 << pos)), any(i in g and j in g for g in groups[pos]))
        for n in (1, 5, 13):
            with self.assertRaises(ValueError):
                build.catalogue(n)
        self.assertEqual(len(build.split(6, sum, "peaks", Counter())), 10)

    def test_two_equal_totals_need_a_boundary(self):
        task = lab.tests.target(self.panels)
        r, _ = lab.attempt(self.ws, task)
        self.assertEqual(r["status"], "candidate")
        self.assertEqual(len(r["alternatives"]), 2)
        with self.assertRaises(ValueError):
            demo.graph(r)
        confirmed, _, hints = lab.trial(self.ws, self.panels, "one")
        self.assertEqual(hints, [(0, 1, False)])
        self.assertEqual([c.slots for c in confirmed["calls"]], [(0, 2, 4), (1, 3, 5)])
        self.assertIsNone(confirmed["link"])
        with self.assertRaises(ValueError):
            lab.attempt(self.ws, task, hints=1, relation=lambda i, j: 1)

    def test_rule_joins_two_calls_without_hints(self):
        r, checks = lab.attempt(self.ws, self.task)
        self.assertEqual(r["status"], "candidate")
        self.assertEqual(r["link"], settlement.Link(60, 80, -3))
        self.assertEqual(len(checks), 5)
        self.assertFalse(set(checks) & set(r["questions"]))
        self.assertNotIn("hints", r["costs"])
        data = demo.graph(r)
        self.assertEqual(len(data["functions"]), 1)
        self.assertEqual([s["args"] for s in data["sum"]], [list("ace"), list("dfb")])
        for py in (True, False):
            main, helpers = demo.render(data, py)
            self.assertEqual(main.count("item1("), 2)
            self.assertEqual(helpers.count("item1("), 1)
            self.assertEqual(helpers.count("a * a"), 1)
            self.assertIn("joint(value1, value2)", main)
            self.assertIn("right >= 80", helpers)
        for k, m in ((1, 100), (100, 1)):
            task = linked_study.tests.target(self.panels, (k, m, 2))
            r, _ = lab.attempt(self.ws, task)
            self.assertEqual(r["link"], settlement.Link(k, m, 2))

    def test_difference_in_one_threshold_prevents_reuse(self):
        spec = (self.panels[0], ((3, 5, 1), 7, 42, 31, -2, -4))
        r, _, _ = lab.trial(self.ws, spec, "sketch")
        data = demo.graph(r)
        self.assertEqual(len(data["functions"]), 2)
        self.assertEqual(len(data["helpers"]), 2)

    def test_one_more_distinguishing_question(self):
        spec = (((0, 4, 3), 7, 42, 30, -2, -4), ((1, 5, 2), 7, 42, 30, -2, -4))
        task = linked_study.tests.target(spec, (83, 81, -4))
        passive, unused = lab.attempt(self.ws, task, challenge=False)
        self.assertEqual((passive["status"], unused), ("ambiguous", []))
        r, _ = lab.attempt(self.ws, task)
        self.assertEqual(r["questions"][:-1], passive["questions"])
        self.assertEqual(r["costs"]["disputes"], 1)
        self.assertEqual(r["link"], settlement.Link(83, 81, -4))
        self.assertEqual(r["alternatives"], (((0, 3, 4), (1, 2, 5)),))

    def test_no_spurious_helpers(self):
        task = lab.tests.target((((0, 1, 2), 7, 42, 30, 0, 0),))
        r, _ = lab.attempt(self.ws, task)
        main, helpers = demo.render(demo.graph(r), True)
        self.assertEqual(helpers, "")
        self.assertEqual(main.count("def "), 1)

    def test_no_emission_on_stop_or_bad_controls(self):
        unused = Mock(side_effect=AssertionError)
        for n in (-1, 513, True):
            with self.assertRaises(ValueError):
                build.solve(self.ws, 6, unused, unused, budget=n)
        first = build.solve(self.ws, 6, unused, unused, budget=0)
        self.assertEqual(first["status"], "limit")
        with self.assertRaises(ValueError):
            demo.graph(first)
        self.assertEqual(build.solve(self.ws, 6, lambda x: None, unused)["status"], "unanswered")
        with patch.object(settlement, "probes", return_value={}):
            r, checks = lab.attempt(self.ws, self.task)
            self.assertEqual((r["status"], checks), ("unresolved", []))
        unused.assert_not_called()
        target = self.task[1]
        answer = lambda row: target(*row)
        with self.assertRaises(ValueError):
            build.solve(self.ws, 6, answer, lambda used: [(used[0], answer(used[0]))] * 5)
        def wrong(used):
            return [(row, answer(row) + 1) for row in lab.tests.controls(6, used)]
        self.assertEqual(build.solve(self.ws, 6, answer, wrong)["status"], "veto")
