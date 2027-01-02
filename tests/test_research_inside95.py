import unittest

from construction.research.inside95 import observe, rollback, summarize
from construction.research.transfer96 import score


class Inside95(unittest.TestCase):
    def test_selects_smallest_worst_group_before_answer(self):
        traces = [(7, 0, 1, 0), (7, 0, 2, 0), (7, 1, 3, 0)]
        result = observe(traces)
        self.assertEqual((0, 1, 1), (result["first"], result["second"], result["beforeClamp"]))
        self.assertEqual(1, result["single"])
        self.assertEqual(3, result["undo"])
        self.assertEqual(result, observe(traces[::-1]))

    def test_never_selects_when_identical(self):
        self.assertEqual(0, observe([(2, 8, 3, 0)] * 2)["split"])
        with self.assertRaises(ValueError):
            observe([(2, 8, 3, 0), (2, 8, 3, 1)])
        with self.assertRaises(ValueError):
            summarize([], 1)
        for group in ({1: 1}, {1: 3, 2: 2}, {1: 3, 2: 4}):
            with self.assertRaises(ValueError):
                rollback(3, group)

    def test_one_trace_cannot_choose_between_the_other_two(self):
        report = observe([(7, 0, 1, 0), (7, 0, 1, 0), (8, 1, 1, 0)])
        self.assertEqual(1, report["split"])
        self.assertEqual(0, report["single"])
        self.assertEqual(2, report["undo"])

    def test_transfer_requires_each_task_once(self):
        rows = [f"inside 0/{i}/0/0 different 1,2,3,4 1,2,9,4" for i in range(113)]
        self.assertEqual(113, score(rows)[1]["single"])
        for bad in (rows[:-1], [*rows[:-1], rows[0]], [*rows[:-1], rows[-1].replace("/0/0 ", "/1/0 ")]):
            with self.assertRaises(ValueError):
                score(bad)
