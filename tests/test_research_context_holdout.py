"""R38. Новые данные, отсутствие отличия и правдоподобный неправильный ответ."""
from unittest.mock import patch
import unittest

from construction.research import number_context as nc, number_questions as nq, r35, r36, r37, r38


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

    def test_new_points_and_shared_source(self):
        from construction.research import r38_check as check
        task = nq.Task(32, False, -3, 17, "wide")
        alternatives = check.echoes(task)
        self.assertFalse(set(alternatives.values()) & set(task.probes().values()))
        model = task.models()[0]
        for x, y in alternatives.items():
            self.assertEqual(nc.evaluate(model, x), nc.evaluate(model, y))
        x = next(iter(alternatives))
        rows = [(x, nc.evaluate(model, x).answer)]
        for result, status in ((None, "invalid"), (True, "invalid"), (rows[0][1]+1, "refuted")):
            self.assertEqual(check.review(rows, alternatives, lambda y: result,
                                          independent=True)[0], status)
        self.assertEqual(check.review(rows, alternatives, lambda y: 1, independent=False),
                         ("shared", 0))
        self.assertEqual(check.review(rows, {}, lambda y: 1, independent=True),
                         ("unavailable", 0))

    def test_past_split_can_lose_a_known_success(self):
        task = nq.Task(32, False, -3, 17, "wide")
        model = task.models()[0]
        observe = lambda m, row: nc.evaluate(m, row).answer
        prior, _ = r38.learn_pairs(r37.boards(r37.CALIBRATION))
        simple, _ = nq.build(task, "order", 2)
        informed, _ = nq.build(task, "memory", 2, prior[r38.category(task)])
        self.assertEqual(r37.solve(simple, model, observe)[0], "correct")
        self.assertEqual(r37.solve(informed, model, observe)[0], "uncertain")
