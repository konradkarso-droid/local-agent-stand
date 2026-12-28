"""Вход во вторую проверку уточняет версию, но не закрывает численный контроль."""
from dataclasses import replace
from itertools import product
import unittest
from unittest.mock import Mock, patch

from construction import nested, process, process_study

if __package__:
    from .test_nested import SquareSample
else:
    from test_nested import SquareSample

SQUARE = ("*", 0, 0)
samples = process_study.samples


class ProcessTests(unittest.TestCase):
    def test_mask_agrees_with_explicit_pairs_in_both_orders(self):
        for piece in (SQUARE, ("-", 0, 2), ("+", 0, 0)):
            cuts = process.thresholds(piece)
            self.assertEqual(len(cuts), len(set(cuts)))
            for reverse in (False, True):
                group = replace(process.Options.full(piece, 1), reverse=reverse)
                # Одинаковый нулевой эффект совместим с разными причинами.
                live = process.narrow([group], (7, 42, -3), 0, None, 0)
                self.assertEqual(len(live), 1)
                x = (8, 41, -11)
                masks = live[0].split(x)
                for i, (k, m) in enumerate(product(cuts, range(1, 101))):
                    keep = not (nested.partial(piece, (7, 42, -3)) >= k and 42 >= m)
                    first, second = nested.partial(piece, x) >= k, x[1] >= m
                    if reverse:
                        first, second = second, first
                    path = 0 if not first else 1 + int(second)
                    for j, mask in enumerate(masks):
                        self.assertEqual(bool(mask & (1 << i)), keep and path == j)

    def test_distinct_counts_a_rule_once_across_orders(self):
        g = process.Options(SQUARE, 1, 3)
        self.assertEqual(process.distinct([g, replace(g, reverse=True, mask=6)]), 3)
        with self.assertRaises(ValueError):
            g.plan(SquareSample.root, 0)

    def build(self, mode, *, swapped=False, low=0, budget=20):
        ws = SquareSample()
        target = samples.tasks.task(7, 42, 30, low, -4)[1]
        oracle = samples.reader(7, 42, 30, low, swapped=swapped)
        seen, held = set(), set()

        def read(x, channel):
            self.assertFalse(held)
            seen.add(x)
            return oracle(x, channel)

        def control(x):
            self.assertNotIn(x, seen | held)
            held.add(x)
            return target(*x)

        r = process.solve(ws, read, control, mode=mode, low=low, budget=budget)
        self.assertLessEqual(len(r["history"]), budget + 1)
        if r["status"] == "candidate":
            self.assertTrue(3 <= len(held) <= 6)
        else:
            self.assertNotIn("plan", r)
        return r

    def test_paired_works_with_fewer_examples_and_reordered_conditions(self):
        result = self.build("result")
        self.assertTrue(all(c == "result" for _, c, *_ in result["history"]))
        plan = result["plan"]
        self.assertEqual((plan.piece, plan.axis, plan.outer, plan.inner), (SQUARE, 1, 49, 30))
        for mode, swapped in (("paired", False), ("either_order", False), ("either_order", True)):
            r = self.build(mode, swapped=swapped)
            self.assertEqual(r["plan"], plan)
            self.assertLess(len(r["history"]), len(result["history"]))
            self.assertTrue(any(c == "both" for _, c, *_ in r["history"]))
        self.assertEqual(self.build("paired", swapped=True)["status"], "veto")

    def test_redundant_observation_is_skipped(self):
        self.assertEqual(self.build("paired", low=-2), self.build("result", low=-2))
        with self.assertRaises(ValueError):
            self.build("either_order", low=-2)

    def test_change_of_order_preserves_numbers_at_the_same_input(self):
        x = (7, 29, 0)
        first = samples.reader(7, 42, 30, 0)
        second = samples.reader(7, 42, 30, 0, swapped=True)
        self.assertEqual(first(x, "both"), (1421, True))
        self.assertEqual(second(x, "both"), (1421, False))
        for i, k, m, reverse in process_study.cases("mixed", False):
            n, expected = samples.tasks.task(i, k, m, 0, -4)
            source = samples.reader(i, k, m, 0, swapped=reverse)
            for row in ((100, 100, -100, 0), (1, 100, 100, -1), (-100, 0, 0, 100)):
                self.assertEqual(source(row[:n], "result"), (expected(*row[:n]), None))

    def test_separate_observations_cannot_reuse_a_field(self):
        observed = set()
        oracle = samples.reader(7, 42, 30, 0)
        def read(row, channel):
            self.assertIn(channel, ("result", "entered"))
            self.assertNotIn((row, channel), observed)
            observed.add((row, channel))
            return oracle(row, channel)

        r = process.solve(SquareSample(), read, lambda x: oracle(x, "result")[0], mode="choose")
        self.assertEqual(r["status"], "candidate")
        self.assertEqual(len(r["history"]), len(observed))

    def test_limits_missing_and_contradictory_evidence(self):
        self.assertEqual(self.build("paired", budget=0)["status"], "limit")
        ws = SquareSample()
        oracle = samples.reader(7, 42, 30, 0)
        control = Mock(side_effect=AssertionError)
        for status in ("unanswered", "conflict"):
            def read(x, channel):
                if channel == "both":
                    return (None, None) if status == "unanswered" else (ws.value(ws.root, x) - 4, False)
                return oracle(x, channel)
            r = process.solve(ws, read, control, mode="paired")
            self.assertEqual(r["status"], status)
            self.assertNotIn("plan", r)
        with self.assertRaises(ValueError):
            process.solve(ws, lambda x, c: (0, True), control)
        control.assert_not_called()

    def test_three_paths_miss_a_bad_boundary_fourth_probe_vetoes_it(self):
        ws = SquareSample()
        plan = nested.Plan(ws.root, SQUARE, 49, 1, 30, 0, -4)
        actual = samples.tasks.task(7, 36, 30, 0, -4)[1]
        calls = []

        def check(x):
            calls.append(x)
            return actual(*x)

        def verify():
            return process.confirm_plan(ws, ws.n, ws.root, plan, [process.Options.full(SQUARE, 1)],
                                        {}, set(), check, dict(rows=0, groups=0))

        with patch.object(process, "propose", return_value=None):
            self.assertEqual(verify(), "unproven")
        self.assertEqual(len(calls), 3)
        calls.clear()
        self.assertEqual(verify(), "counterexample")
        self.assertEqual(len(calls), 4)
        self.assertEqual(calls[-1][:2], (6, 30))
        self.assertEqual(calls[0][:2], (6, -50))
