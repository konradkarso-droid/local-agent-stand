from collections import Counter
import unittest

from construction.research import r62


class SecondQuestion(unittest.TestCase):
    def test_only_a_complete_separator_replaces_the_prior_choice(self):
        pair = ((5, 17, 11, 19), (17, 6, 8, 10))
        target = (90, 47, 51, 69)
        def value(rule, x):
            return rule if x == target else rule % 2
        live = range(4)
        counts = Counter()
        self.assertEqual(r62.separate(value, live, pair[0], pair, counts), pair[0])
        self.assertEqual(counts["fallback"], 1)
        self.assertEqual(r62.separate(value, live, pair[0], pair, counts, True), target)
        self.assertEqual(r62.separate(lambda t, x: 0, live, pair[0], pair, counts, True), pair[0])

    def test_range_duplicates_and_early_exit(self):
        pair = ((50, 50, 50), (50, 50, 50))
        self.assertEqual(set(r62.combined(pair)), {(100, 100, 100)})
        seen = set()
        def checked(rule, x):
            self.assertNotIn((rule, x), seen)
            seen.add((rule, x))
            return 0
        counts = Counter()
        r62.separate(checked, range(3), pair[0], pair, counts, True)
        self.assertEqual(counts["rows"], 8)
        self.assertEqual(counts["forecasts"], 16)
        counts.clear()
        self.assertEqual(r62.separate(lambda t, x: t, range(3), pair[0], pair, counts, True), pair[0])
        self.assertEqual(counts["rows"], 1)
