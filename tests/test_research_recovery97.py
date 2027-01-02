import unittest

from construction.research.frames104 import by_rank, convert, products, repeat, transfer
from construction.research.monitor100 import frontier, missing
from construction.research.recovery97 import Bit, archive, exact, measure, plan, trace, varying
from construction.research.reserve103 import detect, reserve
from construction.research.transfer101 import fresh


PAIR = ((7, -15, 319, 100), (7, -15, 536, 100))
MIXED = ((0, 0, 113, 100, 100, 0, 113, 100),
         (100, 0, 113, 100, 0, 0, 113, 100),
         (100, 100, 145, 100, 14, 59, 104, 100),
         (100, 0, 113, 100, 14, 0, 113, 100))


class Recovery(unittest.TestCase):
    def test_erased_column_is_unavailable_including_incident_links(self):
        self.assertEqual((2,), varying(PAIR))
        self.assertEqual(0, exact(PAIR, 2)["ok"])
        self.assertEqual(0, plan(PAIR, 2, ("any", "any")).solved)
        saved = Bit("cut", 2, 400)
        tree = plan(PAIR, 2, ("any",), saved)
        with self.assertRaises(ValueError):
            list(trace(tree, PAIR[0], 2))
        self.assertEqual((1,), list(trace(tree, (7, -15, None, 100), 2, saved, True))[-1])
        with self.assertRaises(ValueError):
            plan(PAIR, 2, ("any",), Bit("link", 2, 1))

    def test_one_archive_per_task_not_per_hole(self):
        rows = tuple((x, y, 0, 0) for x in (0, 1) for y in (0, 1))
        self.assertEqual(1, archive(rows, (0, 1), "any", tuple, 1)["full"])
        self.assertEqual(2, archive(rows, (0, 1), "any", tuple, 2)["full"])
        choice = reserve(rows)
        self.assertEqual((0, 1, 1), (choice["base_full"], choice["full"], choice["saved"]))
        self.assertEqual(0, reserve(((1, 1, 1, 1), (2, 2, 1, 1)))["saved"])

    def test_value_does_not_require_a_unique_path(self):
        rows = (PAIR[0], PAIR[0], (8, -15, 536, 100))
        tree = plan(rows, 2, ("any", "any"))
        result = measure(rows, 2, tree)
        self.assertEqual((3, 2, 2), (result["ok"], result["several_paths"], result["undo"]))
        self.assertEqual(3, result["reads"])

    def test_removing_truth_can_make_wrong_answer_unique(self):
        self.assertEqual([(536, 319, 0), (319, 536, 0)], list(missing(PAIR, 2)))
        self.assertEqual(2, detect(PAIR)["wrong.pass"])
        self.assertEqual(4, detect(((1, 1, 0, 0), (2, 2, 0, 0)))["wrong.stop"])

    def test_moving_frontier_can_recover_or_stay_uncertain(self):
        rows = tuple((i, 1, 2, 2) for i in range(4))
        self.assertEqual(0, frontier(rows, "local")["end"])
        self.assertEqual(4, frontier(rows, "cuts")["resolved"])
        self.assertEqual(0, frontier(rows, "none")["end"])
        self.assertEqual(2, frontier(PAIR, "joint")["never"])

    def test_calibration_scope_ties_and_unknown_samples(self):
        rows = ((0, 0, 1, 1), (2, 0, 2, 1))
        tree = plan(rows, 2, ("cut",))
        scaled = tuple(convert(row, "common") for row in rows)
        self.assertIsNone(by_rank(tree, rows, scaled, scaled[0], 2, same_scope=False))
        self.assertIsNone(by_rank(tree, rows, scaled, (1, 0, None, 1), 2, same_scope=True))
        self.assertIsNone(by_rank(tree, rows, scaled[:1]*2, scaled[0], 2, same_scope=True))
        self.assertEqual((0,), by_rank(tree, rows, scaled, scaled[0], 2, same_scope=True))
        for frame in ("common", "boost"):
            for row in PAIR:
                self.assertEqual(row, convert(convert(row, frame), frame, back=True))
        with self.assertRaises(ValueError):
            convert(PAIR[0], "boost", lossless=False)
        with self.assertRaises(ValueError):
            convert((1,), "boost", back=True)
        with self.assertRaises(ValueError):
            convert((1,), "unknown")

    def test_two_columns_resolve_only_calibrated_pairs(self):
        tree = plan(MIXED, 4, ("any", "any"))
        scaled = tuple(convert(row, "boost") for row in MIXED)
        self.assertIsNone(by_rank(tree, MIXED, scaled, scaled[1], 4, same_scope=True))
        for before, after in zip(MIXED, scaled):
            self.assertEqual(list(trace(tree, before, 4))[-1],
                             by_rank(tree, MIXED, scaled, after, 4, same_scope=True, paired=True))
        self.assertIsNone(by_rank(tree, MIXED, scaled, (0, 50), 4, same_scope=True, paired=True))
        uniform = (scaled[0],) * 4
        self.assertIsNone(by_rank(tree, MIXED, uniform, uniform[0], 4, same_scope=True, paired=True))
        self.assertEqual(0, repeat(MIXED, "link")["common.changed"])
        self.assertGreaterEqual(transfer(MIXED, "any")["boost.rescued"], 4)
        self.assertGreaterEqual(products(MIXED)["collision"], 1)

    def test_panel_is_pinned(self):
        self.assertIn("PanelPart105", fresh(105))
        with self.assertRaises(ValueError):
            fresh(106)
