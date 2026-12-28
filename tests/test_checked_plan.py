"""Стыки коротких заказов и остановки. Полный процесс проверяет accept_plan.py."""
from dataclasses import replace
from pathlib import Path
import subprocess
import unittest
from unittest.mock import Mock, patch

import accept_plan
from construction import catalogue_probe, checked_plan as gate, nested


PANEL = nested.Plan(("+", ("*", ("*", 0, 0), 1), 2), ("*", 0, 0), 49, 1, 30, 0, -4)


class PlanTests(unittest.TestCase):
    def test_four_corners_are_fresh_even_for_square_and_double(self):
        for piece, v, edges in [(("*", 0, 0), 42, (36, 49)), (("+", 0, 0), 41, (40, 42)),
                                (("-", 0, 2), 1, (0, 1)), (("*", 0, 2), 100, (99, 100))]:
            plan = replace(PANEL, outer=v, piece=piece)
            first = gate.boundaries(plan, 3, set())
            other = gate.boundaries(plan, 3, set(first))
            self.assertTrue(set(first).isdisjoint(other))
            for batch in (first, other):
                self.assertEqual([(nested.partial(piece, x), x[1]) for x in batch],
                                 [(y, z) for y in edges for z in (29, 30)])
                self.assertTrue(all(abs(v) <= 100 for row in batch for v in row))

    def test_no_reuse_when_product_corner_exhausted(self):
        used = {(a, 29, b) for a, b in ((1, 41), (41, 1), (-1, -41), (-41, -1))}
        with self.assertRaises(ValueError):
            gate.boundaries(replace(PANEL, piece=("*", 0, 2), outer=42), 3, used)

    def test_invalid_plan_does_not_request_anything(self):
        for wrong in (dict(axis=0), dict(axis=3), dict(high=-3), dict(low=-2),
                      dict(inner=0), dict(outer=101), dict(piece=("/", 0, 2))):
            with self.assertRaises(ValueError):
                gate.boundaries(replace(PANEL, **wrong), 3, set())
        send = Mock()
        with self.assertRaises(ValueError):
            gate.execute(send, None, PANEL, [(0, 1, 2)] * 9)
        send.assert_not_called()

    def test_shared_error_rejected_by_different_description(self):
        forge = Mock(value=lambda root, x: x[0]**2 * x[1] + x[2], fits=lambda *args: True)
        correct = accept_plan.REQUIREMENTS[6]
        for outer in (36, 49, 64):
            plan = replace(PANEL, outer=outer)
            rows = gate.boundaries(plan, 3, set())
            if outer == 49:
                self.assertEqual(len(accept_plan.review(forge, plan, rows, correct)), 4)
            else:
                with self.assertRaises(accept_plan.Disagreement):
                    accept_plan.review(forge, plan, rows, correct)

    def test_duplicate_projections_expand_in_original_order(self):
        send = Mock(return_value=(3, 5))
        x, y = (1, 2, 0), (3, 2, 0)
        self.assertEqual(gate.batch(send, "ab+c+", [x, y, x]), [3, 5, 3])
        send.assert_called_once_with(["CALC1", "ab+c+", (x, y)])
        with self.assertRaises(ValueError):
            gate.batch(send, "ab+c+", [x])

    def test_order_and_limits(self):
        self.assertEqual(gate.join_steps("right", "-", 8), [["MULTIPLY", -1], ["ADD", 8]])
        self.assertEqual(gate.join_steps("left", "-", 8), [["SUBTRACT", 8]])
        binding = catalogue_probe.Binding("ab*c+", (0, 1, 2), ("left", "+", "*", 1, 2))
        send = Mock(side_effect=[(0,), (10000,)])
        with self.assertRaisesRegex(ValueError, "INT1"):
            gate.execute(send, binding, PANEL, [(0, 100, 100)])
        self.assertEqual(send.call_count, 2)

    @patch("construction.checked_plan.subprocess.run")
    def test_only_exact_answers_no_retry_on_block(self, run):
        order = ["INT1", 1, [["ADD", 1]]]
        root = Path("image")
        run.return_value.stdout = b"INT1 2\r\n"
        self.assertEqual(gate.broker(root, order), (2,))
        for wrong in (b"", b"INT1 2 3", b"CALC1 2", b"INT1 02", b"INT1 2147483648", b"a"*257):
            run.return_value.stdout = wrong
            with self.assertRaises(ValueError):
                gate.broker(root, order)
        run.reset_mock()
        run.side_effect = subprocess.CalledProcessError(2, "broker")
        with self.assertRaises(subprocess.CalledProcessError):
            gate.broker(root, order)
        run.assert_called_once()
        self.assertTrue(run.call_args.kwargs["check"])
