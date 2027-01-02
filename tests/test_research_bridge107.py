from collections import Counter
import unittest

from construction.research.bridge107 import panel
from construction.research.double116 import confirm
from construction.research.guard113 import limited, reverse_check
from construction.research.observe108 import unpack
from construction.research.rebuild109 import evaluate, neighbours, rebuild, verify
from construction.research.score110 import reserve


ROWS = ((7, -15, 319, 100), (7, -15, 536, 100))
TIED = ((100, 100), (100, 100))


class TwoDirections(unittest.TestCase):
    def test_mask_and_shared_result_do_not_supply_the_missing_value(self):
        ids = neighbours(ROWS, 2, (7, -15, None, 100))
        self.assertEqual(ids, (0, 1))
        self.assertEqual(("open", None), verify(ROWS, TIED, ids, 2, lambda _: 100, "all")[0])
        self.assertEqual(("one", 319), verify(ROWS, TIED, (0,), 2, lambda _: 100, "all")[0])
        self.assertEqual(("conflict", None), verify(ROWS, TIED, ids, 2, lambda _: 99, "all")[0])

    def test_reserved_bit_charged_once(self):
        bit, n, gain = reserve(ROWS, TIED)
        self.assertEqual((2, 2), (n, gain))
        for row in ROWS:
            result = limited(ROWS, TIED, (0, 1), 2, self.fail, bit, bit.read(row))
            self.assertEqual((("one", row[2]), 1), result)
        self.assertEqual((("open", None), 0), limited(ROWS, TIED, (0, 1), 2, self.fail, bit))

    def test_rebuild_uses_all_available_parts_and_wraps_before_clipping(self):
        keep = (1, 0, 0)
        wrap = (1, 1, 1)
        self.assertEqual((2**31-1, 2**31-1, -2**31, 0),
                         evaluate((keep, keep, wrap), 2**31-1))
        pool = (keep, (1, 0, 1))
        paths, rows = rebuild(pool, (2,), (2,))
        self.assertEqual((8, 8), (len(paths), len(rows)))
        self.assertEqual(((), ()), rebuild(pool, (2,), (3,)))

    def test_error_can_look_like_a_valid_path(self):
        forecast = ((7, 0), (7, 1))
        args = ROWS, forecast, (0, 1), 2, (0, 1)
        self.assertEqual(("one", 536), confirm(*args, (7, 1), False))
        self.assertEqual(("open", None), confirm(*args, (7, 1), True))
        self.assertEqual(("open", None), confirm(*args, (7, True), True))
        self.assertEqual(("conflict", None), confirm(*args, (9, 0), True))
        self.assertEqual(("open", None), confirm(ROWS, forecast, (0, 1), 2, (1, 1), (0, 0), True))
        stats = Counter()
        reverse_check(ROWS, forecast, (0, 1), 2, 1, 0, 319, stats)
        self.assertEqual(1, stats["wrong"])

    def test_two_distinguishing_inputs_detect_single_substitution(self):
        args = ROWS, ((7, 0), (8, 1)), (0, 1), 2, (0, 1)
        self.assertEqual(("one", 319), confirm(*args, (7, 0), True))
        for pair in ((7, 1), (8, 0)):
            self.assertEqual(("conflict", None), confirm(*args, pair, True))
        # Согласованная двойная подмена уже вне модели.
        self.assertEqual(("one", 536), confirm(*args, (8, 1), True))

    def test_truncated_output_or_unplanned_seed_is_rejected(self):
        self.assertEqual([0], unpack(bytes(6), 1))
        for blob in (bytes(5), bytes([255])*6):
            with self.assertRaises(ValueError):
                unpack(blob, 1)
        with self.assertRaises(ValueError):
            panel(118)
        self.assertIn("StagePlan.fromFragments", panel(101))

    def test_internal_bit_can_supply_second_difference_but_can_also_be_wrong(self):
        from construction.research.paired117 import replay, safe

        external = ((0, 100), (1, 100))
        ids = (0, 1)
        self.assertEqual(set(), safe(ids, ROWS, 2, external))
        self.assertEqual({0, 1}, safe(ids, ROWS, 2, ((0, 0), (1, 1))))
        bit, _, _ = reserve(ROWS, TIED)
        counts = Counter()
        for i in ids:
            replay(ROWS, external, ids, 2, bit, (0, 1), 0, i, external[i], ROWS[i][2], counts)
        self.assertEqual(2, counts["one"])
        self.assertEqual(2, counts["bit_errors"])
        self.assertEqual(4, counts["changed.conflict"])

    def test_minimum_double_cover_distinguishes_detection_from_correction(self):
        from construction.research.remaining118 import smallest

        three = ROWS + ((7, -15, 700, 100),)
        profiles = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
        self.assertEqual((0, 1, 2), smallest(three, profiles, (0, 1, 2), 2))
        self.assertIsNone(smallest(ROWS, TIED, (0, 1), 2))
        self.assertIsNone(smallest(ROWS, ((1, 0), (1, 1)), (0, 1), 2))
