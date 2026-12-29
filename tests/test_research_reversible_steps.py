"""R15. Откат масок, граница внешнего действия и недоступные записи."""
from dataclasses import replace
import unittest
from unittest.mock import patch

from construction import process
from construction.research.gate_chain import Chain, Packet, Receiver, gates
from construction.research.reversible_steps import MODES, Tape, encode
from construction.research.r15 import measure


SQUARE = process.Options.full(("*", 0, 0), 2)
CATALOG = [SQUARE, process.Options.full(("+", 0, 1), 2), replace(SQUARE, reverse=True)]
READ = ((4, 3, 60), 0, True)


class TestRollback(unittest.TestCase):
    def test_all_prefixes_overlap_empty_sets_and_reverse_order(self):
        events = [READ, READ, ((6, 2, 73), -4, True), ((6, 2, 73), 0, None), READ]
        states = [CATALOG]
        for event in events:
            states.append(process.narrow(states[-1], *event, 0))
        self.assertEqual(states[1], states[2])
        self.assertTrue(states[3])
        self.assertFalse(states[4])
        with patch.object(process, "propose", side_effect=AssertionError):
            for mode in MODES:
                cost = measure(mode, 3, events, states)
                self.assertEqual(cost["verified"], 5)
                self.assertEqual(cost["repeats"], {"replay": 10, "every4": 6}.get(mode, 0))
                self.assertEqual(cost["encodes"], {
                    "replay": 0, "every4": 1, "smaller": 10,
                }.get(mode, 5))

    def test_conflict_undo_and_new_branch(self):
        for mode in MODES:
            tape = Tape(mode, 3, CATALOG)
            tape.step(*READ)
            saved = tape.live
            tape.step(READ[0], -4, True)
            self.assertFalse(tape.live)
            tape.undo()
            self.assertEqual(tape.live, saved)
            tape.step((7, 2, 70), 0, None)
            self.assertEqual(tape.live, process.narrow(saved, (7, 2, 70), 0, None, 0))
            tape.undo()
            tape.undo()
            self.assertEqual((tape.live, tape.events, tape.frames), (CATALOG, [], []))
            with self.assertRaises(ValueError):
                tape.undo()

    def test_damaged_or_missing_material_stops_before_changing_state(self):
        for mode in MODES:
            for damage in ("lost", "short", "wrong_step"):
                tape = Tape(mode, 3, CATALOG)
                for _ in range(5):
                    tape.step(*READ)
                log, index = (tape.events, 0) if mode == "replay" else (tape.frames, 4)
                log[index] = {
                    "lost": None, "short": log[index][:-1],
                    "wrong_step": tape.events[1] if mode == "replay" else encode(b"S", 3, {})[0]
                }[damage]
                before = tape.live, tuple(tape.events), tuple(tape.frames)
                with self.assertRaises(ValueError):
                    tape.undo()
                self.assertEqual((tape.live, tuple(tape.events), tuple(tape.frames)), before)

    def test_repeated_observation_loses_no_bits_and_needs_no_answers_for_inverse(self):
        tape = Tape("lost", 3, CATALOG)
        tape.step(*READ)
        saved = tape.live
        tape.step(*READ)
        self.assertEqual(tape.frames[-1], encode(b"L", 1, {})[0])
        tape.events[:] = [None, None]
        with patch.object(process, "narrow", side_effect=AssertionError):
            tape.undo()
            self.assertEqual(tape.live, saved)
            tape.undo()
            self.assertEqual(tape.live, CATALOG)


class TestGateChain(unittest.TestCase):
    packet = Packet(7, b"example")

    def ready(self):
        chain = Chain("lost", 2, self.packet, Receiver())
        chain.forward()
        chain.forward()
        return chain

    def test_every_local_cut_and_exact_rewind(self):
        for n in (1, 2, 8, 32):
            outcome = gates(n)
            self.assertEqual(outcome["lost"]["inverse"], n)
            self.assertEqual(outcome["snapshot"]["history"], n * (n + 1))
            self.assertEqual(outcome["replay"]["repeats"], n * (n - 1) // 2)

    def test_unknown_worlds_agree_until_independent_receipt(self):
        chains = [self.ready(), self.ready()]
        for chain, fault in zip(chains, ("before", "after")):
            self.assertEqual(chain.issue(self.packet, fault), "unknown")
            chain.receiver.available = False
            for _ in range(3):
                self.assertEqual(chain.issue(self.packet), "unknown")
                self.assertEqual(chain.reconcile(), "unknown")
                self.assertFalse(chain.undo())
        self.assertEqual([c.receiver.actions for c in chains], [0, 1])
        for chain in chains:
            chain.receiver.available = True
        self.assertEqual([c.reconcile() for c in chains], ["unknown", "confirmed"])
        self.assertEqual([c.issue(self.packet) for c in chains], ["unknown", "confirmed"])
        self.assertEqual([c.receiver.actions for c in chains], [0, 1])

    def test_missing_local_record_and_nonmatching_receipt_never_confirm(self):
        chain = self.ready()
        chain.record_available = False
        self.assertEqual(chain.issue(self.packet), "blocked")
        self.assertFalse(chain.undo())
        self.assertEqual(chain.receiver.actions, 0)
        chain.record_available = True
        chain.issue(self.packet, "before")
        chain.receiver.receipts[7] = Packet(7, b"other")
        self.assertEqual(chain.reconcile(), "unknown")
        with self.assertRaises(ValueError):
            chain.issue(Packet(7, b"other"))
        self.assertEqual(chain.receiver.actions, 0)

    def test_buffer_cannot_overwrite_and_confirmed_effect_cannot_be_undone(self):
        chain = Chain("snapshot", 1, self.packet, Receiver())
        chain.slots[1] = 1
        with self.assertRaises(ValueError):
            chain.forward()
        self.assertEqual(chain.frames, [])
        chain.slots[1] = 0
        self.assertTrue(chain.forward())
        for _ in range(2):
            self.assertEqual(chain.issue(self.packet), "confirmed")
            chain.receiver.execute(self.packet)  # Повтор на стороне получателя.
        self.assertFalse(chain.undo())
        self.assertEqual((chain.cost["sent"], chain.receiver.actions), (1, 1))
        with self.assertRaises(ValueError):
            chain.receiver.execute(Packet(7, b"other"))
