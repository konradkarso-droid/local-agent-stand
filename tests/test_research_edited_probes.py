"""R32. Стоимость и причины пересмотра контрольных точек."""
from collections import Counter
from dataclasses import replace
from itertools import islice
from unittest.mock import patch
import unittest

from construction.research import catalogue_dialogue as cd, r32
from construction.research.edited_probes import step


class EditedTests(unittest.TestCase):
    def test_selective_replay_exact_even_after_retractions(self):
        for goal, entries in islice(r32.histories(), 8):
            jobs = [(goal, entries["mixed"]), (goal, entries["axes"])]
            result = r32.compare(jobs, 0)
            self.assertLess(result["reuse"]["forecasts"], result["cold"]["forecasts"])
            self.assertGreater(result["reuse"]["refutation_hits"], 0)

    def test_no_hidden_responses_or_unbounded_predecessors(self):
        case, goal = next(cd.corpus())
        history = tuple(r32.shifting(case, goal))
        self.assertEqual(len(set(history)), 65)
        with patch.object(cd, "control", side_effect=AssertionError):
            last = None
            for new in history:
                last, _ = step(new, goal, Counter(), last)
                self.assertIsNone(last.previous)
                self.assertLessEqual(len(last._prices), 26*(len(new.rows)+4))

    def test_occupied_old_probe_replaced(self):
        case, goal = next(cd.corpus())
        first, _ = step(case, goal, Counter())
        old = first.result.retained[0]
        changed = replace(case, rows=case.rows+(old,))
        current, reason = step(changed, goal, Counter(), first)
        self.assertEqual(reason.kind, "occupied")
        self.assertNotIn(old, current.result.probes)

    def test_separate_candidate_and_bad_alias(self):
        case, goal = next(cd.corpus())
        first, _ = step(case, goal, Counter())
        other = (goal[0], cd.BASE[-1])
        fresh, _ = step(case, other, Counter(), first)
        self.assertEqual(fresh.cost["price_hits"], 0)
        with self.assertRaises(ValueError):
            step(case, ((True, goal[0][1]), goal[1]), Counter(), first)
