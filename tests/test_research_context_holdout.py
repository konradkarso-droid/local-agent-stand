"""R38. Новые данные, отсутствие отличия и правдоподобный неправильный ответ."""
from unittest.mock import Mock, patch
import unittest

from construction.research import number_context as nc, number_questions as nq, r35, r36, r37, r38
from construction.research import r38_check as check


class ContextHoldout(unittest.TestCase):
    def test_domain_and_input_holdout(self):
        self.assertFalse(set(r38.HOLDOUT) & set(r37.CALIBRATION+r37.PRIMARY))
        old = {x for _, rows in r35.groups() for x in rows}
        new = tuple(r38.sequences())
        self.assertEqual(len({x for x, _ in new}), 2048)
        self.assertFalse(old & {x for x, _ in new})
        jobs = new[::61]
        self.assertEqual(r36.play(jobs, "cold")[0], r36.play(jobs, "partial")[0])

    def test_history_has_no_access_to_controls(self):
        tasks = tuple(r37.boards(r37.CALIBRATION))
        with patch.object(nc, "python_native", side_effect=AssertionError):
            ranking, cost = r38.learn_pairs(tasks)
        self.assertEqual(len(ranking), 14)
        self.assertEqual(cost["forecasts"], 5120)
        self.assertGreater(cost["comparisons"], cost["forecasts"])

    def test_zero_adjustment_hides_boundary(self):
        task = nq.Task(32, True, 8, 0, "wide")
        tree, _ = nq.build(task, "best", 3)
        for model in task.models():
            result, _ = r37.solve(tree, model, lambda m, row: nc.evaluate(m, row).answer)
            self.assertEqual(result, "uncertain")

    def test_a_realistic_but_wrong_reply_can_choose_a_wrong_profile(self):
        task = nq.Task(32, False, 8, 17, "wide")
        tree, _ = nq.build(task, "best", 3)
        failures = [r38.wrong_first(tree, m, lambda ctx, row: nc.evaluate(ctx, row).answer)
                    for m in task.models()]
        self.assertGreater(sum(f["wrong"] for f in failures), 0)

    def test_new_points(self):
        task = nq.Task(32, False, -3, 17, "wide")
        alternatives = check.echoes(task)
        self.assertFalse(set(alternatives.values()) & set(task.probes().values()))
        model = task.models()[0]
        for x, y in alternatives.items():
            self.assertEqual(nc.evaluate(model, x), nc.evaluate(model, y))

    def test_diagnostic_agreement_is_not_a_second_vote(self):
        x, y = (6, 7, 0, 3), (7, 6, 0, 3)
        same = Mock(return_value=14)
        first = check.Source(same, frozenset({"profile", "runtime"}))
        observation = check.Observation(first, ((x, 14),))
        self.assertEqual(check.diagnose(observation, {x: y}, first), ("agrees", 1))
        same.assert_called_once_with(y)
        same.reset_mock()
        different = Mock(side_effect=AssertionError)
        for source in (first, check.Source(same, frozenset({"renamed"})),
                       check.Source(different, frozenset({"other", "profile"}))):
            self.assertEqual(check.review(observation, {x: y}, source), ("shared", 0))
        same.assert_not_called()
        different.assert_not_called()

    def test_unknown_origins_on_either_side_stop_before_reading(self):
        x, y = (6, 7, 0, 3), (7, 6, 0, 3)
        left = check.Source(Mock(side_effect=AssertionError), frozenset({"left"}))
        for roots in (None, frozenset(), frozenset({" "}), frozenset({"a", 3}), {"mutable"}):
            right = check.Source(Mock(side_effect=AssertionError), roots)
            for original, other in ((left, right), (right, left)):
                observation = check.Observation(original, ((x, 14),))
                self.assertEqual(check.review(observation, {x: y}, other), ("unknown", 0))

    def test_disjoint_fixture_needs_valid_answers_and_fresh_points(self):
        # Два условных источника только для проверки ветвей допуска.
        x, y = (6, 7, 0, 3), (7, 6, 0, 3)
        first = check.Source({x: 14}.__getitem__, frozenset({"sample-A"}))
        record = check.Observation(first, ((x, first.read(x)),))
        for value, status in ((True, "invalid"), (None, "invalid"), (15, "refuted"), (14, "confirmed")):
            other = check.Source({y: value}.__getitem__, frozenset({"sample-B"}))
            self.assertEqual(check.review(record, {x: y}, other), (status, 1))
        for alternatives in ({}, {x: x}):
            self.assertEqual(check.review(record, alternatives, other), ("unavailable", 0))
        bad = check.Observation(first, ((x, True),))
        self.assertEqual(check.review(bad, {x: y}, other), ("invalid", 0))

    def test_single_substitution_and_correlated_error(self):
        task = nq.Task(32, False, -3, 17, "wide")
        tree, _ = nq.build(task, "best", 3)
        alternatives = check.echoes(task)
        errors = 0
        for model in task.models():
            a = check.Source(lambda x, m=model: nc.evaluate(m, x).answer, frozenset({"profile"}))
            b = check.Source(lambda x, m=model: check.rational(m, x), frozenset({"profile", "B"}))
            counts = check.trial(tree, model, alternatives, a, b)
            wrong = counts["injected"] - counts["stopped"]
            for field in ("repeat_bad_refuted", "rational_bad_refuted",
                          "shared_would_pass", "shared_blocked"):
                self.assertEqual(counts[field], wrong)
            errors += wrong
        self.assertGreater(errors, 0)

    def test_rational_control_handles_overflow_and_negative_rounding(self):
        for width, minimum in ((32, nc.MIN32), (64, nc.MIN64)):
            for down in (True, False):
                for rest in (True, False):
                    model = nc.Context(width, down, rest, threshold=3)
                    for x in ((minimum, 1, 0, -1), (minimum, 2, -7, 3), (7, 1, 0, -3),
                              (minimum, 1, -1, 1), (1, 2, 0, 0)):
                        self.assertEqual(check.rational(model, x), nc.evaluate(model, x).answer)

    def test_past_split_can_lose_a_known_success(self):
        task = nq.Task(32, False, -3, 17, "wide")
        model = task.models()[0]
        observe = lambda m, row: nc.evaluate(m, row).answer
        prior, _ = r38.learn_pairs(r37.boards(r37.CALIBRATION))
        simple, _ = nq.build(task, "order", 2)
        informed, _ = nq.build(task, "memory", 2, prior[r38.category(task)])
        self.assertEqual(r37.solve(simple, model, observe)[0], "correct")
        self.assertEqual(r37.solve(informed, model, observe)[0], "uncertain")
