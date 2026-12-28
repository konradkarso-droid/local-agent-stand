"""Совместимость с каталогом без запуска компилятора в общем наборе тестов."""
import unittest
from unittest.mock import patch

from construction import catalogue_probe as probe, engine, nested


class Catalogue:
    @staticmethod
    def rules(n):
        if n == 3:
            return [("+", ("*", 0, 1), 2)]
        if n == 4:
            return [("+", ("*", ("*", 0, 1), 3), 2)]
        raise AssertionError(n)


class CatalogueProbeTests(unittest.TestCase):
    @patch.object(probe.subprocess, "check_output")
    def test_java_launcher_never_receives_wildcards(self, run):
        command = ["java", "-cp", "product.jar", "probe.CatalogueProbeKt"]
        binding = probe.Binding("ab*c-", (0, 1, 2), ("left", "*", "+", 1, 3))
        plan = nested.Plan(("*", ("-", ("*", 0, 1), 2), ("+", 1, 3)),
                           ("*", 0, 1), 42, 2, 30, 0, -4)
        run.return_value = "108 104\n"
        probe.check(command, binding, plan, 4, lambda *x: 108, lambda *x: 104,
                    rows=[(6, 7, 30, 2)])
        run.assert_called_once_with(command, input="ab*c- 012 * 0 1 42 2 30 left * + 1 3\n6 7 30 2\n",
                                    text=True, timeout=60)

    def test_equivalent_expression_and_repeated_input(self):
        bindings = probe.index(Catalogue, 3)
        exact = ("+", ("*", 0, 1), 2)
        same = ("+", 2, ("*", 1, 0))
        square = ("+", ("*", 1, ("*", 0, 0)), 2)
        binding = bindings[engine.signature(exact)]
        self.assertEqual(binding.kind(exact, 3), "direct")
        self.assertEqual(binding.kind(same, 3), "equivalent")
        self.assertEqual(bindings[engine.signature(square)].slots, (0, 1, 2, 0))
        self.assertEqual(bindings[engine.signature(square)].kind(square, 3), "repeat")
        self.assertNotIn(engine.signature(("-", ("*", 0, 1), 2)), bindings)

    def test_no_fifth_slot(self):
        tree = ("+", ("*", ("*", 0, 0), 1), ("-", 2, 3))
        self.assertNotIn(engine.signature(tree), probe.index(Catalogue, 4))
        with self.assertRaises(ValueError):
            probe.index(Catalogue, 5)

    def test_single_split_keeps_operand_order_and_reuses_original_inputs(self):
        large = ("+", ("*", 0, 1), 2)
        small = ("-", 1, 3)
        right = probe.split_once(Catalogue, ("-", small, large), 4)
        left = probe.split_once(Catalogue, ("-", large, small), 4)
        self.assertEqual(right.slots, (0, 1, 2))
        self.assertEqual(right.join, ("right", "-", "-", 1, 3))
        self.assertEqual(left.join, ("left", "-", "-", 1, 3))
        self.assertIsNone(probe.split_once(Catalogue, ("-", large, large), 4))
        self.assertIsNone(probe.split_once(Catalogue, ("+", large, ("+", 0, 2)), 4))
        self.assertIsNone(probe.split_once(Catalogue, ("-", ("-", 0, ("*", 1, 2)), small), 4))

    def test_refuse_different_condition_and_mismatched_results(self):
        binding = probe.Binding("ab*d*c+", (0, 1, 2, 0))
        args = (3, lambda *x: 0, lambda *x: 0)
        with patch.object(probe.lab.samples, "GRID", (0,)), patch.object(
                probe.subprocess, "check_output") as run:
            with self.assertRaises(ValueError):
                probe.check([], binding, nested.Plan(0), *args)
            run.assert_not_called()
            plan = nested.Plan(0, ("*", 0, 0), 49, 1, 30, 0, -4)
            for answer in ("", "0 0\n0 0\n", "0 -4\n", "1 0\n"):
                run.return_value = answer
                with self.assertRaises(ValueError):
                    probe.check([], binding, plan, *args)
            run.return_value = "0 0\n"
            self.assertEqual(probe.check([], binding, plan, *args), 1)
