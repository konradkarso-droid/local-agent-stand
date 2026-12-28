"""Численный прогноз не может стать требованием или голосом за правку."""
from collections import Counter
from functools import partial
from unittest.mock import Mock, patch
import unittest

from construction import cycle_questions as cq, cycle_scale, question_study as lab
from construction import repair_study, transfer_study


class QuestionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pattern = transfer_study.archive()
        cls.arcs = next(a for name, a, _ in repair_study.trials() if name == "range-16-6")

    def selection(self):
        p06 = Mock()
        p06.protect.return_value = "rules"
        p06.best_cost.side_effect = lambda costs, current: min(costs, key=costs.get)
        return cycle_scale.Selection(p06, {}, self.pattern)

    def test_one_question_separates_three_minima(self):
        read = Mock(return_value=None)
        report = cq.inquire(self.selection(), 10, self.arcs, lambda _: None, read, checks=0)
        self.assertEqual(report.status, "unanswered")
        step, = report.steps
        read.assert_called_once_with(step.question)
        self.assertEqual(step.question.base, (0, 23, 29, 97, 0, 0, 0, 1, 0, 71))
        self.assertEqual(set(step.predictions), {224, 228, 229})
        self.assertNotIn("229", report.pending)
        for value in step.predictions:
            result = cq.inquire(self.selection(), 10, self.arcs, lambda _: None,
                                lambda _: value, checks=0)
            self.assertEqual((result.left, result.status), (1, "need_goal"))
            with self.assertRaises(ValueError):
                _ = result.decision.patch

    def test_internal_challenges_before_external_question(self):
        report = cq.inquire(self.selection(), 10, self.arcs, lambda _: None, self.fail)
        self.assertEqual(report.costs["new_cycles"], 9)
        self.assertEqual((report.status, report.left), ("need_goal", 1))
        self.assertEqual(sum(report.predicted), 219)
        self.assertNotIn("219", report.pending)
        with self.assertRaises(ValueError):
            _ = report.decision.patch
        # Даже если ответ совпал с прогнозом, нет общей границы сходимости.
        explicit = cq.inquire(self.selection(), 10, self.arcs, lambda _: report.predicted, self.fail)
        self.assertEqual(explicit.status, "unproven")
        with self.assertRaises(ValueError):
            _ = explicit.decision.patch

    def test_equal_anchor_separate_outcomes(self):
        for case in lab.examples.DEMO:
            spec, expected = case
            arcs = transfer_study.rules(spec)
            size = len(spec[1])
            goal = partial(lab.examples.goal, arcs)
            old = self.selection().diagnose(size, arcs, goal)
            self.assertEqual(old.status, "ambiguous")
            report = cq.inquire(self.selection(), size, arcs, goal, partial(lab.examples.answer, case))
            self.assertEqual(report.status, "candidate")
            self.assertEqual({arcs[e][:2] for e in report.decision.patch}, set(expected))
            step, = report.steps
            self.assertNotEqual(step.question.base, old.probe)
            self.assertEqual(step.left, 1)
            self.assertIsNone(report.pending)
            self.assertLessEqual(report.decision.bound, 32)

    def test_refusals_do_not_issue_a_patch(self):
        spec, _ = lab.examples.DEMO[0]
        arcs = transfer_study.rules(spec)
        goal = partial(lab.examples.goal, arcs)
        for status, value, options in (("unanswered", None, {}), ("invalid", True, {}),
                                       ("conflict", -10000, {}), ("question_limit", None, {"questions": 0}),
                                       ("forecast_limit", None, {"forecasts_limit": 1}),
                                       ("budget", None, {"budget": 1})):
            read = Mock(return_value=value)
            result = cq.inquire(self.selection(), len(spec[1]), arcs, goal, read, **options)
            self.assertEqual(result.status, status)
            if options:
                read.assert_not_called()
            with self.assertRaises(ValueError):
                _ = result.decision.patch
        for options in ({"mode": "bad"}, {"questions": True}, {"checks": 17},
                        {"forecasts_limit": -1}):
            with self.assertRaises(ValueError):
                cq.inquire(self.selection(), len(spec[1]), arcs, goal, self.fail, **options)

    def test_equal_sums_allow_module_question(self):
        base = (1, 2)
        states = ((1, 2), (2, 1))
        total, first = cq.Question(base), cq.Question(base, 0)
        options = {q: tuple(q.value(x) for x in states) for q in (total, first)}
        self.assertEqual(cq.choose(options, (0, 1), "curious", 1, Counter()), first)
        self.assertIsNone(cq.choose({total: options[total]}, (0, 1), "curious", 1, Counter()))

    def test_rounds_require_explicit_contract(self):
        case = list(lab.trials(76000))[4]
        spec, known = case
        arcs = transfer_study.rules(spec)
        goal = partial(lab.examples.goal, arcs)
        read = partial(lab.examples.answer, case)
        standard = cq.inquire(self.selection(), len(spec[1]), arcs, goal, read, mode="coverage")
        self.assertEqual(standard.status, "indistinguishable")
        self.assertTrue(all(not s.question.rounds for s in standard.steps))
        with self.assertRaises(ValueError):
            _ = standard.decision.patch
        visible = cq.inquire(self.selection(), len(spec[1]), arcs, goal, read, allow_rounds=True)
        step, = visible.steps
        self.assertTrue(step.question.rounds)
        self.assertEqual(set(step.predictions), {3, 4, 5})
        self.assertEqual(step.question.base, visible.decision.probe)
        self.assertEqual({arcs[e][:2] for e in visible.decision.patch}, set(known))
        invalid = cq.inquire(self.selection(), len(spec[1]), arcs, goal, lambda _: 0, allow_rounds=True)
        self.assertEqual(invalid.status, "invalid")

    def test_window_does_not_merge_equal_predictions(self):
        a, b = cq.Question((1,)), cq.Question((2,))
        costs = Counter()
        with patch.object(cq.branches, "curious", return_value=1) as choose:
            result = cq.choose({a: (1, 1, 1, 2), b: (3, 4, 4, 3)}, range(4), "curious", 2, costs)
            profiles, remaining = choose.call_args.args
            self.assertEqual((len(profiles), len(profiles[0]), remaining), (4, 6, 2))
            self.assertEqual(result, b)
            self.assertEqual(costs["trees"], 1)

    def test_focus_changes_order_only(self):
        base = (0, 23, 30, 97, 0, 0, 0, 0, 0, 71)
        rows = list(cq.focused(self.arcs, base, 4))
        self.assertEqual(len(set(rows)), len(rows))
        self.assertEqual(set(rows), set(cq.nearby(base, 4)))
        self.assertEqual(rows[0], base)
        self.assertEqual(sum(rows[2]), sum(base))
