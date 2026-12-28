"""Проверки дерева без сети и внешней установки Кузницы."""
from collections import Counter
from itertools import combinations, permutations, product
import operator
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from construction import composition_demo, hierarchy as tree, hierarchy_demo, hierarchy_study as lab
from construction import shared, shared_demo, shared_study as graphs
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


class SharedResults(unittest.TestCase):
    ws = {3: Shop()}
    spec = graphs.tests.SHOP

    def test_equal_pairs_require_a_third_calculation(self):
        # Для любых двух активных входов обе схемы дают одну поправку.
        # Третий вход отличает дерево от трёх независимых правил.
        def triangle(x):
            return sum(x.values()) - 2 * sum(x.get(i, 0) >= 42 and x.get(j, 0) >= 42
                                             for i, j in combinations(range(3), 2))

        def nested(x):
            return same_rule(((0, 1), 2), x)

        for i, j in combinations(range(3), 2):
            for a, b in product((-100, 0, 41, 42, 100), repeat=2):
                self.assertEqual(triangle({i: a, j: b}), nested({i: a, j: b}))
        probe = {0: 100, 1: -100, 2: 100}
        self.assertEqual((triangle(probe), nested(probe)), (98, 100))
        for target, shape in ((triangle, (3, 3)), (nested, (1, 0))):
            costs = Counter()
            result = shared.recover(range(3), lambda x, _: target(x), costs)
            self.assertEqual((len(result.roots), len(result.edges)), shape)
            self.assertGreater(costs["placements"], 0)

    def test_equivalent_isolated_pair_and_unlinked_input(self):
        r = (42, 42, -2)
        jobs = self.spec[0]
        specs = [(jobs, ((0, 1, r), 2, 3), ()), (jobs, (0, 1, 2, 3), ((0, 1, r),))]
        a, b = [graphs.attempt(self.ws, spec)[0] for spec in specs]
        self.assertEqual(a["status"], "candidate")
        self.assertEqual(a["questions"], b["questions"])
        graph = shared_demo.graph(a)
        self.assertEqual(graph, shared_demo.graph(b))
        self.assertEqual(graph["equivalent_roots"], 1)
        self.assertEqual(len(graph["totals"]), 3)

    def test_cancellation_and_consumer_isolation(self):
        r, checks = graphs.attempt(self.ws, self.spec)
        self.assertEqual(r["status"], "candidate")
        self.assertEqual(len(checks), 5)
        self.assertFalse(set(checks) & set(r["questions"]))
        self.assertEqual(r["costs"]["shared"], 1)
        self.assertEqual(r["costs"]["fanout"], 2)
        for b, c, change in [(61, 71, 0), (62, 71, -3), (61, 72, 3), (62, 72, 0)]:
            x = (1, 1, 1, 1, 47, b, 52, c, 0, 0, 0, 0)
            self.assertEqual(r["root"].value(self.ws[3], x), 95 + (b-2) + (c-2) + change)
        data = shared_demo.graph(r)
        self.assertEqual(data["totals"].count("module1"), 1)
        self.assertEqual(shared_demo.expanded_steps(data), 15)
        for py in (True, False):
            main, helpers = composition_demo.render(data, py)
            self.assertEqual(main.count("compute_module1("), 1)
            self.assertIn("compute_rule1(module1, value2)", main)
            self.assertIn("compute_rule2(module1, value4)", main)
            self.assertIn("return module1 + value2 + value4 + rule1 + rule2", main)

    def test_same_expression_at_different_positions(self):
        jobs = self.spec[0]
        spec = (jobs, tuple(range(4)), ((0, 1, (95, 60, -3)), (2, 3, (95, 70, 3)),
                                        (0, 2, (50, 60, -3))))
        r, _ = graphs.attempt(self.ws, spec)
        data = shared_demo.graph(r)
        self.assertEqual(len(data["functions"]), 1)
        self.assertEqual(len(data["totals"]), 4)
        self.assertEqual(len(data["adjustments"]), 3)
        self.assertEqual(len({tuple(data["steps"][n]["args"]) for n in data["totals"]}), 4)

    def test_one_evaluation_per_source(self):
        sources = [Mock() for _ in range(8)]
        for source in sources:
            source.value.return_value = 100
        edges = tuple(shared.Edge(0, i, Link(42, 42, -2)) for i in range(1, 8))
        self.assertEqual(shared.Network(tuple(sources), edges).value(None, ()), 786)
        for source in sources:
            source.value.assert_called_once_with(None, ())

    def test_negative_controls_no_release(self):
        n, fn = graphs.tests.target(self.spec)
        r, checks = graphs.attempt(self.ws, self.spec)
        self.assertGreater(r["costs"]["alternate"], 0)
        fail = Mock(side_effect=AssertionError)
        stopped = tree.solve(self.ws, n, lambda x: fn(*x), fail,
                             network="active", budget=len(r["questions"])-1)
        self.assertEqual(stopped["status"], "limit")
        fail.assert_not_called()
        def bad(used, proposed):
            return [(x, fn(*x) + int(x in proposed)) for x in checks]
        veto = tree.solve(self.ws, n, lambda x: fn(*x), bad, network="active")
        self.assertEqual(veto["status"], "veto")
        self.assertEqual(veto["questions"], r["questions"])
        for result in (stopped, veto, graphs.attempt(self.ws, self.spec, exclusive=True)[0]):
            with self.assertRaises(ValueError):
                shared_demo.graph(result)

    def test_unknown_link_needs_evidence(self):
        # Два раздельных положительных входа дают ту же поправку
        # с третьей группой. Вместе они дают её ровно один раз.
        def read(row, phase):
            a, b, c, d, e, f = row
            return sum(row) - 2 * int(a+b+c >= 42 and d+e+f >= 42)
        blocks = [(0,), (1, 2), (3, 4, 5)]
        self.assertEqual(tree.reconnect(6, blocks, read, Counter(), sparse=True),
                         ((0, 1, 2), (3, 4, 5)))
        with self.assertRaisesRegex(tree.Stop, "boundary_gap"):
            tree.reconnect(6, blocks, lambda x, phase: sum(x), Counter(), sparse=True)

    def test_all_1024_link_patterns_on_five_sources(self):
        class Source:
            def __init__(self, i):
                self.i = i

            def value(self, forge, row):
                return row[self.i]

        sources = tuple(map(Source, range(5)))
        pairs = list(combinations(range(5), 2))
        probes = list(product((41, 42), repeat=5))
        for mask in range(1 << len(pairs)):
            edges = [p for i, p in enumerate(pairs) if mask & (1 << i)]

            def observe(values, phase):
                return sum(values.values()) - 2 * sum(values.get(i, 0) >= 42 and values.get(j, 0) >= 42
                                                       for i, j in edges)

            graph = shared.recover(sources, observe, Counter())
            for row in probes:
                self.assertEqual(graph.value(None, row), observe(dict(enumerate(row)), None))

    def test_identical_operations_keep_separate_outputs(self):
        jobs = self.spec[0]
        r = (42, 42, -2)
        spec = (jobs, tuple(range(4)), ((0, 1, r), (0, 2, r), (0, 3, r)))
        result, _ = graphs.attempt(self.ws, spec)
        data = shared_demo.graph(result)
        self.assertEqual(len(data["operations"]), 1)
        self.assertEqual(data["adjustments"], ["rule1", "rule2", "rule3"])
        for py in (True, False):
            main, helpers = composition_demo.render(data, py)
            self.assertEqual(main.count("compute_rule1("), 3)
            self.assertEqual(helpers.count("compute_rule1("), 1)
            self.assertIn("rule1 + rule2 + rule3", main)
