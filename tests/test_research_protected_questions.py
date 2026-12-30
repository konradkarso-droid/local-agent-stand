"""R39. Срок проверяется у каждой версии, а не только у выбранного примера."""
from collections import Counter
from dataclasses import replace
import unittest
from unittest.mock import Mock, patch

from construction.research import number_context as nc, number_questions as nq, protected_questions as pq
from construction.research import r37, r38, r38_check as audit, r39


class ProtectedQuestions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.orders, _ = r38.learn_pairs(r37.boards(r37.CALIBRATION))

    def test_return_four_profiles_and_preserve_every_deadline(self):
        lost = set()
        for task in r39.boards():
            rank = self.orders[r38.category(task)]
            for budget in (2, 3):
                baseline = pq.deadlines(nq.build(task, "order", budget)[0])
                if budget == 2:
                    pairs = pq.deadlines(nq.build(task, "memory", budget, rank)[0])
                    lost.update((task.width, m) for m in baseline.keys() - pairs.keys())
                plan, _ = pq.build(task, "short", budget, rank, "first")
                for m, n in baseline.items():
                    status, path = r37.solve(plan.tree, m, lambda model, x: nc.evaluate(model, x).answer)
                    self.assertEqual(status, "correct")
                    self.assertLessEqual(len(path), n)
        self.assertEqual(len(lost), 4)
        self.assertTrue(all(m.floor and not m.width and m.threshold == -3 for _, m in lost))

    def test_no_individual_question_after_the_same_reply(self):
        # Одна проба выделяет A, другая B. После общего ответа нельзя
        # выбирать вторую пробу, зная, кто из них скрывается за ним.
        def split(group, selected):
            return ((1, (selected,)), (0, tuple(x for x in group if x != selected)))
        self.assertIsNone(pq.search(("A", "B", "C"), ("A", "B"), split, 1,
                                    {"A": 1, "B": 1}, Counter(), 10))
        plan = pq.search(("A", "B", "C"), ("A", "B"), split, 2,
                         {"A": 1, "B": 2}, Counter(), 10)
        self.assertEqual(plan.point, "A")
        self.assertEqual(pq.deadlines(plan), {"A": 1, "B": 2, "C": 2})

    def test_exhausted_proof_returns_exact_original(self):
        task = nq.Task(32, False, -3, 17, "wide")
        for cap in (0, 1):
            saved, cost = pq.build(task, "short", 2, self.orders[r38.category(task)], "A", cap=cap)
            self.assertEqual(cost["capped"], 1)
            self.assertEqual(saved.tree, nq.build(task, "order", 2)[0])
            self.assertIsNone(saved.current("B", task))
            self.assertIsNone(saved.current("A", replace(task, threshold=9)))
            self.assertIsNone(saved.current("A", replace(task, domain="positive")))

    def test_planning_cannot_read_control_and_cache_is_local(self):
        task = nq.Task(32, True, 8, 17, "three")
        rank = self.orders[r38.category(task)]
        with patch.object(nc, "python_native", side_effect=AssertionError), \
                patch.object(nc, "evaluate", wraps=nc.evaluate) as predict:
            _, work = pq.build(task, "short", 2, rank, "one")
            self.assertEqual(work["forecasts"], predict.call_count)
            self.assertEqual(predict.call_count, len({c.args for c in predict.call_args_list}))
            pq.build(task, "short", 2, rank, "two")
            self.assertEqual(predict.call_count, 2 * work["forecasts"])

    def test_ambiguity_is_never_permission(self):
        for task in (nq.Task(32, False, 8, 0, "wide"), nq.Task(64, True, 8, 17, "small")):
            saved, cost = pq.build(task, "short", 3, (), "one")
            self.assertEqual(cost["proved_open"], 1)
            self.assertFalse(pq.deadlines(saved.tree))
            self.assertEqual(saved.tree.models, task.models())
        self.assertFalse(pq.same_width_answers(((46341, 46341, 0, 1),), 17))

    def test_fresh_bounds_and_thresholds_do_not_reuse_the_old_ones(self):
        previous = r37.CALIBRATION + r37.PRIMARY + r38.HOLDOUT
        self.assertTrue(all(abs(x - y) > 1 for x in r39.FRESH for y in previous))
        for task in r39.boards(True):
            self.assertNotEqual(task.models(), nq.Task(**vars(task)).models())
            self.assertTrue(all(m.contains(x) for m in task.models() for x in task.probes().values()))

    def test_plausible_wrong_answer_is_not_confirmed_by_its_own_source(self):
        task = nq.Task(32, False, -3, 17, "wide")
        saved, _ = pq.build(task, "short", 2, self.orders[r38.category(task)], "one")
        chosen = next(iter(pq.deadlines(saved.tree)))
        wrong = next(m for m in task.models()
                     if audit.rational(chosen, saved.tree.point) != audit.rational(m, saved.tree.point))
        read = Mock(side_effect=lambda x: audit.rational(chosen, x))
        source = audit.Source(read, frozenset({"same"}))
        picked, log = audit.trace(saved.tree, source)
        self.assertNotEqual(picked, wrong)
        self.assertEqual(picked, chosen)
        probes = audit.echoes(task)
        read.reset_mock()
        self.assertEqual(audit.review(log, probes, source), ("shared", 0))
        read.assert_not_called()
        independent = audit.Source(lambda x: audit.rational(wrong, x), frozenset({"oracle"}))
        self.assertEqual(audit.review(log, probes, independent)[0], "refuted")

    def test_companion_reuses_calibration_without_reading_new_values(self):
        tasks = tuple(r37.boards(r37.CALIBRATION))
        ranks, before = r38.learn_pairs(tasks)
        with patch.object(nc, "evaluate", wraps=nc.evaluate) as predict:
            (normal, paired), work = r39.train(tasks)
            self.assertEqual(predict.call_count, before["forecasts"])
        self.assertEqual(normal, ranks)
        self.assertTrue(all(set(ranks[k]) == set(paired[k]) for k in ranks))
        self.assertTrue(all(abs(x-y) > 1 for x in r39.FINAL
                            for y in r39.FRESH+r38.HOLDOUT+r37.PRIMARY+r37.CALIBRATION))

    def test_paired_search_on_last_domains_matches_full_count(self):
        ranks, _ = r39.train(tuple(r37.boards(r37.CALIBRATION)))
        tasks = [r39.LastDomain(**vars(task)) for task in r37.boards(r39.FINAL, amount=19)]
        sizes = {}
        for mode in ("pairs", "companion", "full"):
            trees, cost = r39.plan(tasks, mode, 2, ranks)
            sizes[mode] = sum(len(pq.deadlines(t)) for t in trees)
            if mode == "companion":
                self.assertEqual(cost["capped"], 0)
                self.assertEqual(cost["forecasts"], 7168)
        self.assertEqual(sizes, {"pairs": 256, "companion": 384, "full": 384})
