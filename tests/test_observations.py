"""Перенос расчёта только внутри текущего шага и проверка прав на наблюдение."""
from dataclasses import replace
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from construction import observations, parts, process, process_study

if __package__:
    from .test_nested import SquareSample
else:
    from test_nested import SquareSample


def minimum(scores, current):
    best = min(scores, key=scores.get)
    return current if current in scores and scores[current] <= scores[best] else best


P06 = SimpleNamespace(best_cost=minimum)


class ObservationTests(unittest.TestCase):
    def test_projection_is_exact_with_holes_edges_and_both_orders(self):
        for piece in (("*", 0, 0), ("+", 0, 0), ("-", 0, 2)):
            full = process.Options.full(piece, 1)
            mask = sum(1 << (100 * i + j) for i in (1, 3, 5) for j in (20, 54, 99)
                       if (i, j) != (3, 54))
            for reverse in (False, True):
                g = replace(full, mask=mask, reverse=reverse)
                view = observations.Projection(g)
                for x in product((-100, 0, 1, 2, 4, 6, 9, 100), (0, 21, 54, 55, 99, 100), (-1, 0, 1)):
                    self.assertEqual(view.forecast(x), tuple(m.bit_count() for m in g.split(x)))
                self.assertLess(len(view.counts), 60)
                next_view = observations.Projection(replace(g, mask=mask | (1 << 354)))
                self.assertEqual(next_view.bounds, view.bounds)
                self.assertNotEqual(view.forecast((4, 55, 0)), next_view.forecast((4, 55, 0)))

    def test_auto_asks_for_one_bit_and_forgets_it_during_confirmation(self):
        for reverse in (True, False):
            source = process_study.samples.reader(7, 42, 30, 0, swapped=reverse)
            control = Mock(side_effect=lambda row: source(row, "result")[0])
            p06 = Mock()
            p06.best_cost.side_effect = minimum
            r = process.solve(SquareSample(), source, control, mode="either_order",
                              observer=observations.Observer(p06, allow_order=True))
            self.assertEqual(r["status"], "candidate")
            self.assertGreaterEqual(control.call_count, 3)
            self.assertEqual([flag for _, c, _, flag in r["history"] if c == "order"], [reverse])
            self.assertTrue(all(c in ("result", "order", "both") for _, c, *_ in r["history"]))
            self.assertEqual(p06.best_cost.call_count, len(r["history"]) - 1)
            self.assertEqual((r["plan"].outer, r["plan"].inner), (49, 30))

    def test_original_questions_preserved_and_no_extra_field_without_permission(self):
        source = process_study.samples.reader(7, 42, 30, 0, swapped=True)
        def run(observer):
            return process.solve(SquareSample(), source, lambda row: source(row, "result")[0],
                                 mode="either_order", observer=observer)

        previous, current = run(None), run(observations.Observer(P06))
        self.assertEqual(previous["history"], current["history"])
        self.assertEqual(previous["plan"], current["plan"])
        self.assertLess(current["costs"]["groups"], previous["costs"]["groups"])
        self.assertEqual(current["costs"]["lookups"], previous["costs"]["groups"])
        self.assertFalse(any(c == "order" for _, c, *_ in current["history"]))
        expensive = run(observations.Observer(P06, allow_order=True, price=100))
        self.assertEqual(expensive["plan"], previous["plan"])
        self.assertTrue(all(c == "result" for _, c, *_ in expensive["history"]))

    def test_no_guess_on_missing_order_or_forbidden_channel(self):
        source = process_study.samples.reader(7, 42, 30, 0)
        def read(row, channel):
            if channel == "order":
                return source(row, "result")
            return source(row, channel)

        forbidden = Mock(side_effect=AssertionError)
        observer = observations.Observer(P06, allow_order=True)
        r = process.solve(SquareSample(), read, forbidden, mode="either_order", observer=observer)
        self.assertEqual(r["status"], "unanswered")
        self.assertNotIn("plan", r)
        with self.assertRaises(ValueError):
            process.solve(SquareSample(), read, forbidden, mode="result", observer=observer)
        bad = Mock(allow_order=False)
        bad.propose.return_value = ((0, 0, 0), "order")
        with self.assertRaises(ValueError):
            process.solve(SquareSample(), read, forbidden, mode="either_order", observer=bad)
        forbidden.assert_not_called()

    def test_unseen_thresholds_disjoint_even_for_square_equivalences(self):
        def keys(series):
            for i, k, m, _ in process_study.cases(series, False):
                piece = process_study.samples.tasks.SHAPES[i - 1][0]
                yield i, parts.interval(piece, k)[1], m

        unseen = set(keys("unseen"))
        self.assertEqual(len(unseen), 256)
        for series in ("mixed", "fresh", "edges", "demo"):
            self.assertTrue(unseen.isdisjoint(keys(series)))
