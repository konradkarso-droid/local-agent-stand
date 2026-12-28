"""Проверки дерева без сети и внешней установки Кузницы."""
from collections import Counter
from itertools import permutations
import operator
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from construction import composition_demo, hierarchy as tree, hierarchy_demo, hierarchy_study as lab
from construction.settlement import Link


class Shop:
    """Для проверки протокола известна единственная форма расчёта позиции."""
    n = 3
    LIMIT = 100
    pair = SimpleNamespace(inputs=((-90, 63, -72),))
    root = ("-", ("*", 0, ("+", 1, 2)), 2)

    def __init__(self):
        self.forge = self

    def recover_base(self, observations, obtain):
        return self.root

    @staticmethod
    def int32(x):
        return type(x) is int and -(2**31) <= x < 2**31

    @staticmethod
    def valid_args(x, n):
        return len(x) == n and all(type(i) is int and abs(i) <= 100 for i in x)

    @classmethod
    def value(cls, node, row):
        if type(node) is int:
            return row[node]
        op, i, j = node
        fn = {"+": operator.add, "-": operator.sub, "*": operator.mul}[op]
        return fn(cls.value(i, row), cls.value(j, row))

    @staticmethod
    def fits(node, row, goal):
        a, b, c = row
        return goal == a * (b + c) - c


def canonical(t):
    if type(t) is int:
        return t
    return frozenset(map(canonical, t))


def same_rule(t, values):
    if type(t) is int:
        return values.get(t, 0)
    a, b = [same_rule(child, values) for child in t]
    return a + b - (2 if a >= 42 and b >= 42 else 0)


class Hierarchy(unittest.TestCase):
    ws = {3: Shop()}
    spec = lab.tests.SHOP

    def test_equal_rules_need_three_active_inputs(self):
        for a, b, c, d in permutations(range(4)):
            for t in (((a, b), (c, d)), ((a, b), (c, (d, 4)))):
                for dense in (False, True):
                    def observe(values, phase):
                        self.assertEqual(len(values), 3)
                        return same_rule(t, values)
                    size = 4 if t[1][1] == d else 5
                    shape = tree.reconstruct(size, observe, Counter(), dense)
                    self.assertEqual(canonical(shape), canonical(t))
        with self.assertRaisesRegex(tree.Stop, "topology_gap"):
            tree.reconstruct(3, lambda values, phase: sum(values.values()), Counter())

    def test_substitute_rows_of_equal_value(self):
        # Одинаковое произведение c*d. Значение d меняет локальную скидку.
        def read(x, phase):
            a, b, d, c = x
            return a + b - c*d + ((-1 if d >= 30 else 1) if a+b >= 28 else 0)
        blocks = [(0,), (1,), (2, 3)]
        with self.assertRaisesRegex(tree.Stop, "boundary_gap"):
            tree.reconnect(4, blocks, read, Counter(), substitutes=False)
        costs = Counter()
        self.assertEqual(tree.reconnect(4, blocks, read, costs), ((0, 1, 2, 3),))
        self.assertGreater(costs["substitutions"], 0)

    def test_shop_end_to_end_and_same_program_in_both_languages(self):
        result, checks = lab.attempt(self.ws, self.spec)
        self.assertEqual(result["status"], "candidate")
        self.assertEqual(result["root"].rule, Link(95, 95, -4))
        self.assertEqual(len(checks), 5)
        self.assertGreater(result["costs"]["alternate"], 0)
        self.assertFalse(set(checks) & set(result["questions"]))
        n, fn = lab.tests.target(self.spec)
        for row in lab.tests.rows(n, 1):
            self.assertEqual(result["root"].value(self.ws[3], row), fn(*row))
        graph = hierarchy_demo.graph(result)
        self.assertEqual(len(graph["functions"]), 1)
        self.assertEqual(len(graph["modules"]), 3)
        for py in (True, False):
            main, helpers = composition_demo.render(graph, py)
            self.assertIn("module1(x1, x3, x5, x7, x9, x11)", main)
            self.assertIn("module2(x2, x4, x6, x8, x10, x12)", main)
            self.assertEqual(helpers.count("item1("), 5)
            self.assertIn("left >= 95", main)

    def test_wrong_rule_and_missing_answer_never_emit(self):
        n, fn = lab.tests.target(self.spec)
        fail = Mock(side_effect=AssertionError)
        for budget in (True, -1, 8193):
            with self.assertRaises(ValueError):
                tree.solve(self.ws, n, fail, fail, budget=budget)
        for sketch in (((0, 1, 2),), ((0, 1, 2), (0, 3, 4))):
            with self.assertRaises(ValueError):
                tree.solve(self.ws, n, fail, fail, sketch=sketch)
        r = tree.solve(self.ws, n, lambda x: fn(*x), fail, budget=2)
        self.assertEqual((r["status"], len(r["questions"])), ("limit", 2))
        with self.assertRaises(ValueError):
            hierarchy_demo.graph(r)
        self.assertEqual(tree.solve(self.ws, n, lambda x: None, fail)["status"], "unanswered")
        with patch.object(tree.settlement, "probes", return_value={}):
            self.assertEqual(tree.solve(self.ws, n, lambda x: fn(*x), fail)["status"], "inverse_gap")
        fail.assert_not_called()

    def test_joint_control_cannot_change_training(self):
        n, fn = lab.tests.target(self.spec)
        reference, checks = lab.attempt(self.ws, self.spec)
        answer = lambda row: fn(*row)
        r = tree.solve(self.ws, n, answer, lambda used, proposed: [(x, answer(x) + 1) for x in checks])
        self.assertEqual(r["status"], "veto")
        self.assertEqual(r["questions"], reference["questions"])
        with self.assertRaises(ValueError):
            tree.solve(self.ws, n, answer, lambda used, proposed: [(used[0], 0)] * 5)

    def test_four_functions_with_no_common_adjustment(self):
        jobs, (l, r, _) = self.spec
        outcome, _ = lab.attempt(self.ws, (jobs, (l, r, (95, 95, 0))))
        self.assertNotEqual(outcome["status"], "candidate")
