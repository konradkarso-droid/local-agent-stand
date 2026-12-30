import unittest
from collections import Counter

from construction.research import r49
from construction.research.r45 import Ledger


class SequenceTest(unittest.TestCase):
    def test_population_and_claim_location(self):
        pairs = list(r49.panel())
        cases = [s for p in pairs for s in p.texts()] + list(r49.controls())
        self.assertEqual(len(pairs), 96)
        self.assertEqual(len(cases), 240)
        self.assertEqual(len(set(cases)), len(cases))
        for p in pairs:
            self.assertEqual(p.phrase.count('@'), 1)
            a, b = p.texts()
            self.assertNotEqual(a, b)
            self.assertEqual(a.rsplit(', ', 1)[0], b.rsplit(', ', 1)[0])
        self.assertEqual(len(list(r49.legacy())), 74)

    def test_order_changes_refusal_even_when_cost_is_identical(self):
        early, late = list(r49.panel())[:2]
        self.assertEqual(early.actions, late.actions[::-1])
        self.assertEqual(list(early.states()), [(101, 'refused'), (148, 'ok')])
        self.assertEqual(list(late.states()), [(148, 'ok'), (46, 'ok')])
        self.assertRaises(ValueError, list, r49.Pair('bad', '', 9, (('OUT', 11),)).states())

    def test_exact_objection_required(self):
        pair = next(r49.panel())
        for wrong in (['clarify'], ['accept'], ['conflict', '46']):
            counts = Counter()
            r49.score(pair, [['accept'], wrong], counts)
            self.assertEqual(counts['ok'], 0)
        counts = Counter()
        r49.score(pair, [['accept'], ['conflict', '148']], counts)
        self.assertEqual(counts['ok'], 1)

    def test_trace_checks_every_operation(self):
        for p in r49.panel():
            trace = [f'START:{p.initial}']
            for (role, n), (value, status) in zip(p.actions, p.states(), strict=True):
                trace.append(f'{role}:{n}:{value}:{status}')
            expected = ['accept', '0', '/'.join(trace)]
            altered = ['accept', '0', '/'.join(trace[1:])]
            self.assertEqual(r49.check_trace(p, [expected, expected], Ledger), 'same')
            self.assertEqual(r49.check_trace(p, [expected, altered], Ledger), 'changed')
            self.assertEqual(r49.check_trace(p, [altered, altered], Ledger), 'mismatch')
