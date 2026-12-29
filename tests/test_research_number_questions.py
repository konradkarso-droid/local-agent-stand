"""R37. История расхождений определяет очередь, но не выбирает ответ."""
from unittest.mock import patch
import unittest

from construction.research import number_context as nc, number_questions as nq, r37


class Questions(unittest.TestCase):
    def setUp(self):
        self.ranking, _, _ = nq.learn(tuple(r37.boards(r37.CALIBRATION)))

    def test_no_access_to_responses_and_strict_type(self):
        task = nq.Task(32, False, 11, 7, "wide")
        with patch.object(nc, "python_native", side_effect=AssertionError):
            tree, work = nq.build(task, "memory", 2, self.ranking)
        self.assertGreater(work["forecasts"], 0)
        self.assertIsNotNone(tree.point)
        for answer in (None, True, "", 10**80):
            self.assertIsNone(nq.respond(tree, answer))

    def test_no_out_of_bounds_probe(self):
        for task in r37.boards((-9, 9)):
            for point in task.probes().values():
                self.assertNotEqual(point[3], 0)
                self.assertTrue(all(m.contains(point) for m in task.models()))

    def test_tight_inputs_and_domain_change(self):
        tasks = [nq.Task(32, False, 11, 7, "small")]
        result = r37.compare(tasks, self.ranking, 3, lambda m, row: nc.evaluate(m, row).answer)
        for counts in result["counts"].values():
            self.assertEqual(counts["uncertain"], 8)
            self.assertEqual(counts["correct"], 0)

    def test_training_is_disjoint_and_no_forced_choice(self):
        self.assertFalse(set(r37.PRIMARY) & set(r37.CALIBRATION))
        board = nq.Task(32, True, 6, 7, "wide")
        node, _ = nq.build(board, "best", 0)
        self.assertIsNone(node.point)
        self.assertEqual(len(node.models), 8)
