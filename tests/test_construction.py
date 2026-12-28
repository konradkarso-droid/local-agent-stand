"""Проверки опыта без сети, компилятора, стороннего кода и файлов агента."""
from itertools import combinations, product
import operator
import unittest
from unittest.mock import Mock, patch

from construction import branches, branch_study, engine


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


class BranchConstruction(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workshop = branches.Workshop(Mini, 3)

    def attempt(self, answer, **options):
        x = (11, 13, 17)
        history, held = [], []

        def ask(row):
            self.assertFalse(held)
            self.assertNotIn(row, history)
            history.append(row)
            return answer(row)

        def control(guess, used):
            self.assertFalse(held)
            held.extend(branch_study.checks(3, guess, used))
            return [(row, answer(row)) for row in held]

        with patch.object(branches, "emit", return_value={"example": "ok"}) as emit:
            result = self.workshop.build((x, answer(x)), ask, control, policy="queue", **options)
        self.assertEqual(result["questions"], history)
        self.assertLessEqual(len(history), options.get("budget", 12))
        self.assertEqual(len(held), 3 if result["status"] in ("candidate", "veto") else 0)
        self.assertEqual(emit.called, bool(result.get("guard")))
        return result

    def test_numeric_mentions_never_define_scope(self):
        self.assertEqual(branches.mentions("позиции 7, 42, +7, −5 и 101. Цена 3.14 и 3,14."), (7, 42, -5))
        self.assertEqual(len(branches.mentions(" ".join(map(str, range(16))))), 8)
        self.assertEqual(self.attempt(sum, hints=(42,))["status"], "gap")
        plain = self.attempt(sum, exact_values=(0,))
        self.assertEqual(plain["status"], "candidate")
        self.assertIsNone(plain["guard"])

    def test_delta_and_comparison_with_first_row_already_changed(self):
        for kind, i, j, predicate in (
                ("equal", 0, 1, lambda x: x[0] == x[1]),
                ("order", 2, 0, lambda x: x[2] > x[0]),
                ("threshold", 1, -22, lambda x: x[1] >= -22)):
            answer = lambda x: sum(x) - 4 * predicate(x)
            r = self.attempt(answer)
            self.assertEqual(r["status"], "candidate")
            self.assertEqual(r["change"], -4)
            self.assertEqual(r["guard"], branches.Guard(kind, i, j))

    def test_hidden_value_and_partial_archive(self):
        def answer(x):
            return sum(x) + 2 * (x[1] == 42)

        self.assertEqual(self.attempt(answer, hints=(43,))["status"], "gap")
        def replay(fn, rows, revision="task-2"):
            return self.attempt(fn, archive=branches.Archive("task-2", rows), revision=revision)

        self.assertEqual(replay(answer, {43: 129})["status"], "gap")
        for revision in (None, "task-1"):
            old = replay(answer, {42: 128}, revision)
            self.assertEqual(old["status"], "gap")
            self.assertEqual(old["reused"], [])
        hit = replay(answer, {42: 128})
        self.assertEqual(hit["reused"], [42])
        self.assertEqual(hit["guard"], branches.Guard("value", 1, 42))
        self.assertEqual(hit["guard"], self.attempt(answer, hints=(42,))["guard"])
        self.assertEqual(replay(sum, {42: 200})["status"], "conflict")
        self.assertEqual(replay(sum, {0: 1})["status"], "conflict")
        complete = replay(sum, {k: 3 * k for k in range(-100, 101)})
        self.assertEqual(complete["status"], "candidate")
        self.assertIsNone(complete["guard"])
        self.assertEqual(complete["overlap"] + len(complete["reused"]), 201)
        # Архив с чужой поправкой не получает подтверждения на независимых входах.
        self.assertNotEqual(replay(sum, {42: 128})["status"], "candidate")

    def test_incomplete_or_inconsistent_data(self):
        w = self.workshop
        held = Mock(side_effect=AssertionError)
        initial = ((0, 0, 0), 0)
        self.assertEqual(w.build(initial, sum, held, budget=0)["status"], "limit")
        self.assertEqual(w.build(initial, lambda _: None, held)["status"], "unanswered")
        self.assertEqual(w.build(((0, 0, 0), 5), sum, held)["status"], "conflict")
        for options in (dict(budget=13), dict(hints=(True,)), dict(archive={3: 1}),
                        dict(exact_values=(101,)), dict(archive=branches.Archive("a", {3: False}), revision="a"),
                        dict(archive=branches.Archive("a", {1000: 2}), revision="a")):
            with self.assertRaises(ValueError):
                w.build(initial, sum, held, **options)
        held.assert_not_called()

    def test_only_new_control_can_authorize_files(self):
        def answer(x):
            return sum(x) + (x[1] == 42)

        def build(control):
            return self.workshop.build(((11, 13, 17), 41), answer, control,
                                       policy="queue", hints=(42,))

        rows = [((2, k, 1), answer((2, k, 1))) for k in (41, 42, 43)]
        with patch.object(branches, "emit", side_effect=AssertionError):
            failed = build(lambda *_: [*rows[:2], ((2, 43, 1), 0)])
            self.assertEqual(failed["status"], "veto")
            for bad in ([], [rows[0]] * 3, [((11, 13, 17), 41), *rows[1:]],
                        [((3, k, 1), 4 + k) for k in (7, 8, 9)]):
                with self.assertRaises(ValueError):
                    build(lambda *_: bad)
