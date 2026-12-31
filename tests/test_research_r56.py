from collections import Counter
import unittest

from construction.research import r56


class RepeatControl(unittest.TestCase):
    def test_change_one_coordinate_only_when_both_probes_are_weak(self):
        pair = ((5, 17, 11, 19), (17, 6, 8, 10))
        simple = lambda a, b, c, d: (b-d)*c+a
        rival = lambda a, b, c, d: (a-c)*(d-b)-a
        second = lambda a, b, c, d: simple(a, b, c, d) + b-6
        value = lambda t, x: t(*x)
        stats = Counter()
        self.assertEqual(r56.contrast(value, simple, [rival], pair, stats), (pair[1], pair[1]))
        self.assertEqual(stats["neighbours"], 0)
        old, fresh = r56.contrast(value, simple, [rival, second], pair, stats)
        self.assertEqual(old, pair[0])
        self.assertEqual(sum(abs(a-b) for a, b in zip(old, fresh)), 1)
        for t in (rival, second):
            self.assertNotEqual(t(*fresh), simple(*fresh))

    def test_no_full_separator_keeps_the_best_of_the_pair(self):
        pair = ((3, 5, 7), (7, 5, 3))
        # У каждой из соседних строк есть свой соперник.
        rivals = [*r56.neighbours(pair[0]), pair[0], pair[1], pair[1]]
        counts = Counter()
        answer = r56.contrast(lambda t, x: int(t != x) if t else 0, None, rivals, pair, counts)
        self.assertEqual(answer, (pair[0], pair[0]))
        self.assertEqual(counts["neighbours"], 6)
        self.assertEqual(counts["fallback"], 1)

    def test_only_a_proved_question_may_replace_the_original(self):
        pair = ((1,), (2,))
        simple = [(1, 0, 3), (2, 0, 4)]
        value = lambda t, x: t[x[0]]
        self.assertEqual(r56.question(value, simple, [(1, 3, 4)], (0,), pair, Counter()), (0,))
        self.assertEqual(r56.question(value, simple, [(1, 3, 5)], (0,), pair, Counter()), (2,))

    def test_neighbour_must_preserve_an_isolated_repeat(self):
        value = lambda t, x: t.get(x[0], t[0])
        simple = [{0: 1}, {0: 2}]
        # Словари заменяем индексами. На старой строке цель 3 уже различима.
        table = simple + [{0: 1, 4: 3}, {0: 3}]
        def read(i, x):
            return value(table[i], x)
        args = read, [0, 1], [2, 3], (0,), ((5,), (7,))
        self.assertEqual(r56.question(*args, Counter(), "extended"), (4,))
        stats = Counter()
        self.assertEqual(r56.question(*args, stats, "guard"), (0,))
        self.assertEqual(stats["refused"], 1)

    def test_preserve_old_singletons_when_accepting_a_dispute(self):
        previous = ((0, 0), (1, 0), (1, 1), (2, 2))
        value = lambda t, x: t[x[0]]
        self.assertEqual(r56.guarded(value, previous, previous[:3], (0,), (1,)), (0,))
        self.assertEqual(r56.guarded(value, previous, previous[1:], (0,), (1,)), (1,))

    def test_window_comparison_rejects_missing_duplicate_or_changed_counts(self):
        records, rows = [], []
        for n in (3, 4):
            for label in r56.starts(n):
                records.append(dict(n=n, label=label, guard=dict(right=4, wrong=1, open=3, questions=8),
                                    guard_retry=dict(final=3, final_extra=2)))
                rows.append(f"{n} {label} 4 1 3 8 0 3 2")
        self.assertEqual(r56.compare(records, rows), 48)
        for invalid in (rows[:-1], rows + rows[:1], rows[1:] + [rows[0][:-1] + "3"]):
            with self.assertRaises(ValueError):
                r56.compare(records, invalid)
