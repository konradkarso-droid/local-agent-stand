"""R29. Остановка, бюджет и повреждённые свидетельства."""
from dataclasses import replace
from unittest.mock import patch
import unittest

from construction.research import acceptance_probes as ap, catalogue_dialogue as cd, r28, r29


class ProbeBudget(unittest.TestCase):
    def setUp(self):
        self.candidate = ap.Candidate(1, "ab*c+", (0, 0), (0, 1), 17, ((7, 8, 9),))
        self.plan = ap.propose(self.candidate)
        self.rows = r28.evidence(self.plan, self.candidate)

    def verify(self, rows, revision=1):
        return ap.verdict(self.plan, self.candidate, rows,
                          answer_revision=revision, independent=True)

    def test_limit_cancellation_and_restart(self):
        self.assertEqual(len(self.rows), 4)
        limit = self.plan.predictions
        with patch.object(cd, "control", side_effect=AssertionError):
            for i in range(limit):
                self.assertEqual(r29.attempt(self.candidate, i), r29.Attempt("limit", i))
                attempt = r29.attempt(self.candidate, limit, lambda n: n == i)
                self.assertEqual(attempt, r29.Attempt("cancelled", i))
            self.assertIsNone(r29.attempt(self.candidate, limit, lambda n: n == limit).plan)
            self.assertEqual(r29.attempt(self.candidate, limit).plan, self.plan)
        for invalid in (-1, True, 2.0):
            with self.assertRaises(ValueError):
                r29.attempt(self.candidate, invalid)

    def test_bad_rows_do_not_throw_or_confirm(self):
        for rows in (None, (), self.rows[:-1]):
            self.assertEqual(self.verify(rows), "missing")
        for bad in (None, (), True, "ab", (1,), (1, 2, 3), (False, 1), ((0, 1, 17), None)):
            rows = (bad, *self.rows[1:])
            self.assertEqual(self.verify(rows), "invalid")
        for bad in (42, "text", self.rows+self.rows):
            self.assertEqual(self.verify(bad), "invalid")

    def test_stale_or_invalid_revision(self):
        self.assertEqual(self.verify(self.rows, 2), "stale")
        for revision in (None, -1, 0, True, "1", 1.0):
            self.assertEqual(self.verify(self.rows, revision), "invalid")
        self.assertEqual(self.verify(self.rows), "confirmed")

    def test_dropped_fourth_witness_is_incomplete(self):
        truncated = replace(self.plan, probes=self.plan.probes[:-1])
        self.assertEqual(ap.verdict(truncated, self.candidate, self.rows[:-1],
                                    independent=True, answer_revision=1), "incomplete")
