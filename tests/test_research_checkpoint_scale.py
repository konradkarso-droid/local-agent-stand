"""R18. Полный состав масок, цена выбора и отсутствие будущих наблюдений."""
from collections import Counter
from struct import pack
import unittest
from unittest.mock import patch

from construction import process
from construction.research import checkpoint_scale as scale, r01, r15, r18


class P06:
    @staticmethod
    def best_cost(costs, current):
        best = min(costs, key=costs.get)
        return current if costs[current] <= costs[best] else best


CATALOG = [process.Options.full(("+", 0, 1), 2), process.Options.full(("*", 0, 0), 2)]
READ = ((4, 3, 60), 0, True)
EVENTS = [READ, READ, ((6, 2, 73), -4, True), ((6, 2, 73), 0, None)] + [READ] * 8


def trace(events):
    states = [CATALOG]
    for event in events:
        states.append(process.narrow(states[-1], *event, 0))
    return states


class CheckpointScale(unittest.TestCase):
    def test_identical_states_and_strict_per_task_cap_through_conflict(self):
        states = trace(EVENTS)
        self.assertTrue(states[3])
        self.assertFalse(states[4])
        for mode in r18.MODES:
            for limit in (0, 1, 23, 64, 128, 256):
                result = r18.measure(mode, limit, 3, EVENTS, states, P06)
                self.assertLessEqual(result["plan"]["peak"], limit)
                self.assertEqual(result["short"]["verified"], 1)
                self.assertEqual(result["full"]["verified"], len(EVENTS))
                if limit < 2:
                    self.assertEqual(result["plan"]["encodes"], 0)

    def test_interval_four_without_pressure_matches_r15(self):
        states = trace(EVENTS)
        old = r15.measure("every4", 3, EVENTS, states)
        for mode in ("early4", "late4"):
            row = r18.measure(mode, 4096, 3, EVENTS, states, P06)
            self.assertEqual(row["full"]["splits"], old["repeat_splits"])
            self.assertEqual(row["plan"]["retained"], old["history"] + old["encodes"])

    def test_choice_precedes_answer_and_prefix_does_not_depend_on_suffix(self):
        for mode in scale.AUTO:
            a = scale.Recorder(mode, 64, 3, CATALOG, P06)
            b = scale.Recorder(mode, 64, 3, CATALOG, P06)
            for event in EVENTS[:3]:
                for recorder in (a, b):
                    recorder.step(lambda: event)
            snapshots = []

            def read(recorder, answer):
                snapshots.append((bytes(recorder.data), recorder.prefix, recorder.cost.copy()))
                return answer

            a.step(lambda: read(a, EVENTS[3]))
            b.step(lambda: read(b, EVENTS[2]))
            self.assertNotEqual(a.base.live, b.base.live)
            self.assertEqual(snapshots[0], snapshots[1])
            self.assertEqual(a.cost["encodes"], 3)
            self.assertEqual(a.undo(Counter()), b.undo(Counter()))
            self.assertEqual(a.prefix, b.prefix)

    def test_benefit_matches_explicit_costs_and_p06_preserves_tie(self):
        marks = [scale.Mark(0, 20, 2, 6), scale.Mark(20, 44, 4, 9)]
        prefix = (0, 3, 6, 8, 9, 10, 11)
        spent = 0
        for target in range(7):
            nearest = max((m.depth for m in marks if m.depth <= target), default=0)
            spent += prefix[target] - prefix[nearest]
        saved = sum(prefix) - spent
        self.assertEqual(scale.benefit(marks, 6, "full", Counter()), saved)
        self.assertEqual(scale.benefit(marks, 6, "blend", Counter()), saved + 6*9)
        first = scale.Mark(0, 20, 1, 2)
        second = scale.Mark(0, 20, 2, 4)
        self.assertEqual(scale.choose([first], second, 20, "full", P06, Counter()), "stay")

    def test_unavailable_event_or_corrupt_frame_does_not_pop_state(self):
        for mode in ("replay", "late1", "full"):
            tape = scale.Recorder(mode, 128, 3, CATALOG, P06)
            for event in EVENTS[:2]:
                tape.step(lambda: event)
            if mode == "replay":
                tape.base.events[0] = None
            else:
                tape.data[0] ^= 1
            old = tape.base.live, tuple(tape.base.events), bytes(tape.data), tape.prefix
            with self.assertRaises(ValueError):
                tape.undo(Counter())
            self.assertEqual(old, (tape.base.live, tuple(tape.base.events), bytes(tape.data), tape.prefix))

    def test_rollback_does_not_reopen_questions_or_make_new_snapshots(self):
        tape = scale.Recorder("blend", 64, 3, CATALOG, P06)
        for event in EVENTS:
            tape.step(lambda: event)
        with patch.object(scale, "encode", side_effect=AssertionError), patch.object(
                process, "propose", side_effect=AssertionError):
            for expected in reversed(trace(EVENTS)[:-1]):
                self.assertEqual(tape.undo(Counter()), expected)

    def test_new_grid_excludes_previous_effective_thresholds(self):
        keys = [r01.key(*case) for case in r18.holdout()]
        self.assertEqual(len(set(keys)), 256)
        self.assertEqual(keys, [r01.key(*case) for case in r18.holdout()])
        for name in ("fresh", "edges", "varied", "demo", "mixed", "unseen"):
            self.assertTrue(set(keys).isdisjoint(r01.key(*c) for c in r18.lab.cases(name, False)))
        self.assertTrue(set(keys).isdisjoint(r01.key(*c) for c in r01.holdout()))

    def test_second_grid_is_disjoint_and_new_policy_charges_its_code(self):
        old = tuple(r18.holdout())
        new = [r01.key(*case) for case in r18.holdout(r18.SEED+1, 8, old)]
        self.assertEqual(len(set(new)), 128)
        self.assertTrue(set(new).isdisjoint(r01.key(*c) for c in old))
        row = pack(">8I", 8, 7, 6, 1, 3, 5, 6, 8)
        table = {scale.signature(CATALOG, 3, 64): row}
        self.assertEqual(scale.select(CATALOG, 3, 64, table, P06)[0], "late2")
        self.assertEqual(scale.select(CATALOG, 3, 128, table, P06)[0], "early4")
        tied = {scale.signature(CATALOG, 3, 64): bytes(32)}
        self.assertEqual(scale.select(CATALOG, 3, 64, tied, P06)[0], "early4")
        states = trace(EVENTS)
        actual = r18.measure_table(64, 3, EVENTS, states, table, P06)
        base = r18.measure("late2", 63, 3, EVENTS, states, P06)
        self.assertEqual(actual["plan"]["peak"], base["plan"]["peak"] + 1)
        self.assertEqual(actual["full"], base["full"])
