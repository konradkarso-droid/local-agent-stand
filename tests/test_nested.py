"""Проверки поиска без сети, компилятора, моделей и внешнего снимка."""
from collections import Counter
from itertools import permutations
import unittest
from unittest.mock import Mock

from construction import engine, nested, nested_demo, nested_study, parts


class SquareSample:
    """Единственное базовое дерево с записью a*(a*b) вместо (a*a)*b."""
    n = 3
    LIMIT = 100
    root = ("+", 2, ("*", 0, ("*", 0, 1)))

    def __init__(self):
        self.forge = self

    def recover_base(self, observations, obtain):
        return self.root

    @staticmethod
    def valid_args(x, n):
        return len(x) == n and all(type(i) is int and abs(i) <= 100 for i in x)

    @staticmethod
    def int32(value):
        return type(value) is int and -(2**31) <= value < 2**31

    @classmethod
    def value(cls, t, x):
        if type(t) is int:
            return x[t]
        op, a, b = t
        u, v = cls.value(a, x), cls.value(b, x)
        return {"+": u + v, "-": u - v, "*": u * v}[op]

    @staticmethod
    def fits(t, x, goal):
        a, b, c = x
        return goal == a * a * b + c


def panel(x, first=-2, second=-4):
    a, b, c = x
    change = (second if b >= 30 else first) if a * a >= 42 else 0
    return a * a * b + c + change


def run_case(fn=panel, check=None, **options):
    seen = []
    x = (11, 13, 17)

    def verify(plan, used):
        if seen:
            raise AssertionError("Лишний контроль")
        seen.extend(nested_study.control_rows(3, plan, used))
        return [(row, fn(row)) for row in seen]

    return nested.solve(SquareSample(), (x, fn(x)), fn, check or verify, **options)


class Nested(unittest.TestCase):
    def test_graph_reassociates_and_reuses_one_calculation(self):
        r = run_case(budget=20)
        self.assertEqual(r["status"], "candidate")
        plan = r["plan"]
        self.assertEqual(plan.piece, ("*", 0, 0))
        self.assertNotIn(plan.piece, set(parts.direct(SquareSample.root)))
        self.assertEqual(engine.signature(SquareSample.root), engine.signature(plan.root))
        self.assertEqual((plan.outer, plan.inner, plan.axis), (49, 30, 1))
        self.assertEqual(parts.interval(plan.piece, 42), (37, 49))
        self.assertEqual(parts.interval(("+", 1, 1), 9), (9, 10))
        graph = nested_demo.graph(plan, 3)
        seen = set(graph["inputs"])
        for node in graph["calculations"]:
            self.assertTrue(set(node["inputs"]) <= seen)
            self.assertNotIn(node["id"], seen)
            seen.add(node["id"])
        self.assertEqual(graph["conditions"][0]["input"], "part")
        for python in (False, True):
            code = nested_demo.render(graph, python)
            self.assertEqual(code.count("multiply(a, a)"), 1)
            self.assertIn("part >= 49", code)
            self.assertIn("b >= 30", code)

    def test_choice_cache_reuses_order_but_never_answers(self):
        nested.proposal.cache_clear()
        first = run_case(budget=20)
        second = run_case(lambda x: panel(x, 1, 3), budget=20)
        self.assertEqual(first["questions"], second["questions"])
        self.assertGreater(second["costs"]["reused"], 0)
        self.assertEqual((second["plan"].low, second["plan"].high), (1, 3))
        self.assertEqual(run_case(budget=1)["status"], "limit")

    def test_no_forced_branch(self):
        for a, b, expected in ((0, 0, 0), (1, 1, 1), (-2, 1, 2)):
            r = run_case(lambda x: panel(x, a, b), budget=20)
            data = nested_demo.graph(r["plan"], 3)
            self.assertEqual(len(data["conditions"]), expected)
            self.assertEqual(len(set(r["questions"])), len(r["questions"]))

    def test_control_and_stops_before_emission(self):
        no_read = Mock(side_effect=AssertionError)
        r = run_case(check=no_read, budget=0)
        self.assertEqual(r["status"], "limit")
        with self.assertRaises(ValueError):
            nested_demo.programs(SquareSample(), r)
        a = (11, 13, 17)
        r = nested.solve(SquareSample(), (a, panel(a)), lambda _: None, no_read)
        self.assertEqual(r["status"], "unanswered")
        no_read.assert_not_called()
        for opts in (dict(budget=True), dict(budget=21), dict(policy="missing")):
            with self.assertRaises(ValueError):
                run_case(**opts)
        with self.assertRaises(ValueError):
            run_case(check=lambda *_: [(a, panel(a))] * 3, budget=20)
        controls = [(0, 4, i) for i in range(3)]
        self.assertEqual(run_case(check=lambda *_: [(x, panel(x)) for x in controls],
                                  budget=20)["status"], "untested")
        self.assertEqual(run_case(check=lambda *_: [(x, panel(x) + 1) for x in controls],
                                  budget=20)["status"], "veto")

    def test_compact_forecast_against_explicit_programs(self):
        # Один допустимый внешний порог. Независимый перебор внутренних
        # порогов, обеих величин поправки и простого условия.
        piece = ("+", 0, 1)
        facts = [((41, 0, 11), 0)]
        options = [(m, a, b) for m in range(1, 101) for a, b in permutations(nested.CHANGES, 2)]
        options += [(1, d, d) for d in nested.CHANGES]
        for extra in (None, ((42, 0, 19), -2), ((42, 0, 81), 3)):
            if extra:
                x, y = extra
                facts.append(extra)
                options = [(m, a, b) for m, a, b in options if (a if x[2] < m else b) == y]
            family, = nested.families([piece], 3, facts)
            self.assertEqual(family.count, len(options))
            for v in (-100, 0, 18, 19, 20, 42, 80, 81, 100):
                expected = Counter(a if v < m else b for m, a, b in options)
                self.assertEqual(Counter(family.forecast((42, 0, v), 1)), expected)
