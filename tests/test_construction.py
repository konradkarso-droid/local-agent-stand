"""Проверки опыта без сети, компилятора, стороннего кода и файлов агента."""
from itertools import combinations, product
import operator
import unittest
from unittest.mock import Mock, patch

from construction import engine


class Mini:
    """Маленькая библиотека для проверки протокола, по одной сумме на подмножество."""
    OPS = {"+": operator.add, "-": operator.sub, "*": operator.mul}
    LIMIT = 100
    LANGUAGES = ("python", "kotlin")

    @classmethod
    def arithmetic_parts(cls, size):
        book = {}
        for n in range(1, size + 1):
            for subset in combinations(range(size), n):
                tree = subset[0]
                for i in subset[1:]:
                    tree = ("+", tree, i)
                book[frozenset(subset)] = (tree,)
        return book

    @classmethod
    def rules(cls, size):
        return cls.arithmetic_parts(size)[frozenset(range(size))]

    @classmethod
    def value(cls, tree, x):
        if type(tree) is int:
            return x[tree]
        op, a, b = tree
        return cls.OPS[op](cls.value(a, x), cls.value(b, x))

    @classmethod
    def fits(cls, tree, x, y):
        return cls.value(tree, x) == y

    @staticmethod
    def int32(x):
        return type(x) is int and -2**31 <= x < 2**31

    @staticmethod
    def valid_args(x, n):
        return len(x) == n and all(type(i) is int and abs(i) <= 100 for i in x)

    @staticmethod
    def launchers(size):
        return {}

    @staticmethod
    def sources(tree, size, lang):
        return {"source": str(tree)}

    @staticmethod
    def formula(tree, names):
        return str(tree)


class Construction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workshop = engine.Constructor(Mini, 3)

    def test_exact_key_respects_squares_and_cancellation(self):
        self.assertNotEqual(engine.signature(0), engine.signature(("*", 0, 0)))
        self.assertEqual(engine.signature(("-", ("+", 0, 1), 0)), engine.signature(1))
        self.assertEqual(engine.signature(("*", ("+", 0, 1), 0)),
                         engine.signature(("+", ("*", 0, 0), ("*", 1, 0))))
        grid = list(product((-1, 0, 1), repeat=3))
        rows = {tuple(Mini.value(t, x) for x in grid) for t in self.workshop.trees}
        self.assertEqual(len(rows), len(self.workshop.trees))
        for t in self.workshop.trees:
            self.assertEqual(set().union(*engine.polynomial(t)), {0, 1, 2})

    def test_budget_and_explicit_reuse(self):
        self.assertEqual(engine.catalogue(Mini, 3, ()), Mini.rules(3))
        allowed = {engine.signature(t) for t in engine.catalogue(Mini, 3, (0,))}
        self.assertIn(engine.signature(("+", ("*", 0, 0), ("+", 1, 2))), allowed)
        self.assertNotIn(engine.signature(("+", ("*", 1, 1), ("+", 0, 2))), allowed)
        with self.assertRaises(ValueError):
            engine.catalogue(Mini, 3, (3,))
        huge = ("*", ("*", 0, 0), ("*", 1, ("*", 2, 3)))
        self.assertGreater(engine.bound(huge, 100), 2**31 - 1)
        self.assertNotIn(engine.signature(huge), {engine.signature(t) for t in engine.catalogue(Mini, 4)})

    def test_two_probes_separate_every_class_in_both_orders(self):
        w = self.workshop
        pair = w.pair
        first, second = pair.inputs
        keys = {(Mini.value(t, first), Mini.value(t, second)) for t in w.trees}
        self.assertEqual(len(keys), len(w.trees))
        self.assertEqual(pair.next({first}), second)
        self.assertEqual(pair.next({second}), first)
        with self.assertRaises(ValueError):
            pair.next({first, second})
        with self.assertRaises(ValueError):
            engine.prepare_pair(Mini, 3, (w.trees[0], w.trees[0]))
        for target in w.trees:
            def answer(x):
                return Mini.value(target, x)
            history = []

            def ask(x):
                history.append(x)
                return answer(x)

            def control():
                history.append(None)
                return [((91, 13, -7), answer((91, 13, -7)))]

            r = w.build([((0, 0, 0), 0)], ask, control, adaptive=True)
            self.assertEqual(r["status"], "candidate")
            self.assertEqual(r["formula"], str(target))
            self.assertLessEqual(len(r["questions"]), 2)
            self.assertEqual(history, r["questions"] + [None])
            self.assertEqual(len(set(history)), len(history))

    def test_positive_examples_cover_questions_and_controls(self):
        w = engine.Constructor(Mini, 3, positive_examples=True)
        first = [((1, 1, 1), 3)]
        result = w.build(first, sum, lambda: [((100, 1, 1), 102)])
        self.assertEqual(result["status"], "candidate")
        self.assertTrue(result["questions"])
        self.assertTrue(all(min(row) > 0 for row in w.pair.inputs))
        with self.assertRaises(ValueError):
            w.build([((0, 1, 1), 2)], sum, lambda: [((100, 1, 1), 102)])
        with self.assertRaises(ValueError):
            w.build(first, sum, lambda: [((-1, 1, 1), 1)])

    def test_veto_and_stops_before_emission(self):
        w = self.workshop
        ask, held = Mock(return_value=None), Mock(side_effect=AssertionError)
        with patch.object(Mini, "sources", side_effect=AssertionError):
            self.assertEqual(w.build([((0, 0, 0), 0)], ask, held)["status"], "unanswered")
            self.assertEqual(w.build([((0, 0, 0), 1)], ask, held)["status"], "no_rule")
            held.assert_not_called()
            self.assertEqual(w.build([((0, 0, 0), 0)], sum, lambda: [((1, 2, 3), 9)])["status"], "veto")
            for bad in ([], [((0, 0, 0), 0)], [((100, 4, 101), 205)], [((1, 2, 3), True)]):
                with self.assertRaises(ValueError):
                    w.build([((0, 0, 0), 0)], sum, lambda: bad)
            with patch.object(Mini, "fits", return_value=False), self.assertRaises(ValueError):
                w.build([((0, 0, 0), 0)], sum, held)
