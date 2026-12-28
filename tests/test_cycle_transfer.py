"""Опыт определяет только дополнительную пробу на новой карте."""
from functools import partial
import unittest

from construction import cycle_transfer as ct, transfer_study as lab
from construction.feedback_runtime import finish, retry


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.arcs = lab.rules(lab.old.RING)
        self.pattern = lab.archive()
        self.propose = partial(ct.propose, self.pattern)

    def test_new_sizes_directions_and_thresholds(self):
        for size in (4, 7, 11, 15):
            spec, known = lab.examples.ring(size, 8671+size, shift=1)
            arcs = lab.rules(spec)[::-1]
            questions = []

            def ask(base):
                questions.append(base)
                return lab.examples.goal(arcs, base)

            result = ct.diagnose(size+1, arcs, self.propose, ask)
            self.assertEqual(questions, [result.probe])
            self.assertEqual(result.periods[1], size)
            self.assertEqual({arcs[i][:2] for i in result.patch}, set(known))
            self.assertLessEqual(result.bound, 32)
            _, repeat = retry(result.probe, arcs, result.patch)
            self.assertEqual(repeat.states[-1], result.expected)
            self.assertEqual(repeat.status, "stable")
            self.assertLessEqual(repeat.steps, result.bound)
            self.assertGreater(result.evaluations, 0)

    def test_archive_changes_probe_not_answer(self):
        pattern = ct.learn("other", 4, self.arcs, (50, 49, 49, 54), (50, 50, 50, 54))
        self.assertNotEqual(pattern.offsets, self.pattern.offsets)
        self.assertEqual(ct.propose(pattern, 4, self.arcs), (50, 49, 49, 54))
        self.assertEqual(self.propose(4, self.arcs), (50, 49, 49, 50))
        with self.assertRaises(ValueError):
            ct.learn("wrong", 4, self.arcs, lab.old.START[3], (49, 49, 49, 50))
        with self.assertRaises(ValueError):
            ct.learn("simple", 3, lab.rules(lab.old.DOUBLE), lab.old.START[1], lab.old.GOAL[1])

    def test_refuse_missing_conflicting_ambiguous_and_incomplete(self):
        for goal, budget, status in ((None, 42, "need_goal"), ((49, 49, 49, 50), 42, "ambiguous"),
                                     ((51, 49, 50, 50), 42, "impossible"), ((50,)*4, 2, "budget")):
            result = ct.diagnose(4, self.arcs, self.propose, lambda _: goal, budget=budget)
            self.assertEqual(result.status, status)
            with self.assertRaises(ValueError):
                _ = result.patch
        with self.assertRaises(ValueError):
            ct.diagnose(4, self.arcs, self.propose, lambda _: (200,))

    def test_tail_only_removed_for_matching(self):
        tail = ((0, 4, 53, 49, 2, 4), (4, 5, 50, 49, 2, 5))
        arcs = self.arcs+tail
        self.assertEqual(ct.upstream(6, arcs), self.arcs)
        self.assertEqual(self.propose(6, arcs), (50, 49, 49, 50, 0, 0))
        self.assertIsNone(ct.propose(lab.archive("outgoing"), 6, arcs))
        result = ct.diagnose(6, arcs, self.propose, partial(lab.examples.goal, arcs))
        self.assertEqual(result.patch, (0, 3))
        # На других входах потребители продолжают работать.
        base = (55, 55, 55, 55, 55, 55)
        self.assertEqual(finish(base, arcs, result.patch), finish(base, arcs))
        self.assertTrue(finish(base, arcs).endswith(" 336"))
        self.assertIsNone(self.propose(6, arcs+((1, 5, 49, 52, 1, 1),)))

    def test_no_question_without_two_cycles(self):
        simple = lab.rules(lab.old.DOUBLE)
        self.assertEqual(ct.diagnose(3, simple, self.fail, self.fail).patch, (0, 1))
        self.assertEqual(ct.diagnose(4, self.arcs[:-1], self.fail, self.fail).status, "no_cycle")
        for probe, status in ((None, "no_probe"), ((0,)*4, "miss"), ((50, 0, 0, 50), "miss")):
            result = ct.diagnose(4, self.arcs, lambda *_: probe, self.fail)
            self.assertEqual(result.status, status)
            with self.assertRaises(ValueError):
                _ = result.patch

    def test_scale_and_negative_control(self):
        for shift, expected in ((1, "candidate"), (6, "miss")):
            spec, _ = lab.examples.ring(9, 5517, shift=shift)
            arcs = lab.rules(spec)
            ask = partial(lab.examples.goal, arcs)
            coarse = partial(ct.propose, lab.archive("upper"))
            self.assertEqual(ct.diagnose(10, arcs, coarse, self.fail).status, "miss")
            self.assertEqual(ct.diagnose(10, arcs, self.propose, ask).status, expected)

    def test_local_solution_does_not_certify_another_ring(self):
        other = ((4, 5, 50, 49, 1, 5), (5, 6, 50, 49, 1, 6), (4, 6, 49, 50, 1, 4))
        result = ct.diagnose(7, self.arcs+other, self.propose, lambda _: (50,)*4+(49,)*3)
        self.assertEqual(result.plan.status, "candidate")
        self.assertEqual(result.status, "unproven")
        with self.assertRaises(ValueError):
            _ = result.patch
