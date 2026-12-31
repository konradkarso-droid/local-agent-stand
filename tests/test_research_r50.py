import os
import unittest

from construction.research import origins47, r46, r50, r52, r53, r54, repeat53


class LinkedFields(unittest.TestCase):
    def test_separate_expected_value_and_role(self):
        sentences = set()
        for d, t, rate, count, n, w in r50.pairs():
            self.assertEqual(t.count('@'), 1)
            self.assertEqual(n, rate * count)
            self.assertNotEqual(n, w)
            self.assertNotEqual(rate, count)
            sentences.update((d, t.replace('@', str(v))) for v in (n, w))
        self.assertEqual(len(sentences), 224)
        bad = set(r50.controls())
        self.assertEqual(len(bad), 80)
        self.assertTrue(bad.isdisjoint(sentences))

    def test_missing_and_wrong_roles_do_not_score(self):
        def wrong(rows):
            return ['accept 999' if j % 2 == 0 else 'conflict 999 3 2997' for j in range(len(rows))]
        result = r50.measure(wrong)['counts']
        self.assertEqual(result['exact_B'] + result['exact_T'], 0)
        self.assertRaises(ValueError, r50.measure, lambda rows: [])

    def test_speed_without_units_exposes_old_reader(self):
        accepted = [item for item, verdict in zip(r50.controls(), r50.old(r50.controls()), strict=True)
                    if verdict.startswith('accept ')]
        self.assertEqual(len(accepted), 4)
        self.assertTrue(all(d == 'T' and 'со скоростью 3,' in t for d, t in accepted))

    def test_movement_order_matters(self):
        rows = list(r54.fresh())
        self.assertEqual(len(rows), 108)
        self.assertEqual(len(set(r54.controls())), 96)
        for i in range(0, len(rows), 6):
            before, after = rows[i+2:i+4]
            self.assertNotEqual(before[1], after[1])
            self.assertEqual(before[0].count('@'), 1)
            self.assertEqual(after[0].count('@'), 1)


class EarlierLimits(unittest.TestCase):
    def test_same_revision_cannot_consume_sibling_reply(self):
        ledger = r52.r45.Ledger()
        ledger.begin(10)
        ledger.change(ledger.task, 0, '-', 5)
        ledger.certify()
        a, b = [r52.Branch(r52.fork(ledger)) for _ in range(2)]
        one, two = a.request(0), b.request(0)
        self.assertEqual(one, two)
        self.assertFalse(a.receive(two, '+', 20))
        self.assertTrue(a.receive(one, '-', 9))
        self.assertFalse(a.receive(one, '-', 2))
        self.assertEqual(a.ledger.nodes[-1][0], 1)
        self.assertEqual(b.ledger.nodes, ledger.nodes)
        self.assertFalse(a.ledger.receipts)
        self.assertEqual(len(b.ledger.receipts), 1)

    def test_history_against_moving_items(self):
        self.assertEqual(r52.histories(), dict(stale_in_plain=54, stale_blocked=54,
                         consumed_once=27, states=4896, recalculated=2457))

    @unittest.skipUnless(os.environ.get('R47_DESKTOP'), 'requires the R47 source checker')
    def test_no_independence_without_provenance(self):
        results = r52.roles(origins47.load(os.environ['R47_DESKTOP']))
        self.assertEqual(results['shared_open'], 144)
        self.assertEqual(results['unknown_open'], 144)
        self.assertEqual(results['changed_fields'], 288)
        self.assertEqual(results['one_swap_different'], 144)
        self.assertEqual(results['two_swaps_same'], 144)

    def test_original_deadlines_retained(self):
        counts = r52.scheduling()
        for budget in (1, 2):
            first = counts[f'{budget}-first']
            safe = counts[f'{budget}-protected']
            self.assertGreater(safe['resolved'], first['resolved'])
            self.assertEqual(safe['late'], 0)
            self.assertGreater(counts[f'{budget}-split']['late'], 0)


class Columns(unittest.TestCase):
    def test_same_tree_and_no_reuse_between_builds(self):
        for rows in r46.BOARDS:
            for budget in (1, 2):
                previous, calls = r46.protected(rows, budget)
                actual, work = r53.plan(rows, budget)
                self.assertEqual(actual, previous)
                self.assertEqual(work['visits'], calls)
                self.assertLessEqual(work['forecasts'], 3 * len(rows))
                self.assertEqual(r53.plan(rows, budget), (actual, work))

    def test_new_and_old_profiles(self):
        rows = tuple(repeat53.fresh())
        self.assertEqual(len(set(map(frozenset, rows))), 150)
        for group in (rows, tuple(r52.boards())):
            for c in repeat53.comparison(group).values():
                self.assertEqual(c['late'], 0)
                self.assertLess(c['cached'], c['prior'])
                self.assertGreaterEqual(c['resolved'], c['original'])
