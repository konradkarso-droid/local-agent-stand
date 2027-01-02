from hashlib import sha256
from itertools import product
from struct import pack
import unittest
from zlib import crc32

from construction.research.joint125 import Symbol, compact, encode, recover
from construction.research.loss124 import project
from construction.research.record120 import Helper, Mark
from construction.research.storage134 import bits, direct, load, numbers, save, slots


class StoredLabels(unittest.TestCase):
    def setUp(self):
        self.scope = sha256(b"catalog").digest()
        self.labels = tuple(product(range(3), repeat=2))
        self.rows = tuple((a, a + 1, 0, 0, b, b + 1, 0, 0) for a, b in self.labels)
        self.masks = ((0, 1), (4, 5))
        _, self.groups = project(self.rows, self.masks)
        edges = {(a, b) for _, ids in self.groups for a in ids for b in ids if a < b}
        action = compact(Symbol("plan", (0, 1), self.labels), self.labels, edges)
        trace = compact(Symbol("trace", (0, 4), self.labels), self.rows, edges)
        self.plan = dict.fromkeys(self.groups, (action, trace))

    def readings(self, plans, i):
        return {a: {q: encode(q, self.labels[i], self.rows[i]) for q in pair}
                for a, pair in slots(plans).items()}

    def test_same_size_for_one_and_different_for_two(self):
        for count, diff in ((1, 0), (2, 1)):
            def length(plan, aligned=False, mode="shared"):
                plans = dict.fromkeys(range(count), plan)
                return len(save(self.scope, plans, self.readings(plans, 7), mode, aligned))

            self.assertEqual(diff, length(direct(self.plan)) - length(self.plan))
            self.assertEqual(length(direct(self.plan), True), length(self.plan, True))
            self.assertEqual(2 * count, length(self.plan, mode="indexed") - length(self.plan))
            # Цена явных кодов в таблице превосходит эту экономию.
            self.assertGreater(length(self.plan, mode="full"), length(direct(self.plan), mode="full"))

    def test_restored_scheme_recovers_both_values_for_every_row(self):
        for original in (self.plan, direct(self.plan)):
            plans = {27: original}
            for i, row in enumerate(self.rows):
                block = save(self.scope, plans, self.readings(plans, i), "full")
                got, values = load(block, self.scope, {27: self.groups})
                self.assertEqual(plans, got)
                for mask in self.masks:
                    def column(q):
                        return tuple(encode(q, tag, r) for tag, r in zip(self.labels, self.rows))
                    masked = tuple(None if p in mask else v for p, v in enumerate(row))
                    args = self.rows, masked, self.masks, got[27], column
                    self.assertEqual(("open", None), recover(*args, self.fail))
                    expected = "one", tuple(row[p] for p in mask)
                    self.assertEqual(expected, recover(*args, values[27].get, max_errors=1))

    def test_mixed_schemes_round_trip_without_planner(self):
        plans = {3: {"x": (Helper(0), Mark(0, (-2**31, 1))), "y": (-1, 2**31 - 1)},
                 12: {"z": (2, 3)}}
        values = self.readings(plans, 8)
        self.assertEqual({3}, values.keys())
        for mode, aligned in product(("shared", "indexed", "full"), (True, False)):
            block = save(self.scope, plans, values, mode, aligned)
            common = plans if mode != "full" else None
            self.assertEqual((plans, values), load(block, self.scope, {3: "xy", 12: "z"}, common))

    def test_catalog_scheme_and_addresses_are_bound(self):
        plans = {26: self.plan}
        values = self.readings(plans, 2)
        for mode in ("full", "shared", "indexed"):
            block = save(self.scope, plans, values, mode)
            groups = {26: self.groups}
            with self.assertRaises(ValueError):
                load(block, sha256(b"other").digest(), groups, plans)
            with self.assertRaises(ValueError):
                load(block[:-1], self.scope, groups, plans)
            with self.assertRaises(ValueError):
                load(block[:-5] + bytes([block[-5] ^ 1]) + block[-4:], self.scope, groups, plans)
            if mode != "full":
                with self.assertRaises(ValueError):
                    load(block, self.scope, groups, {26: direct(self.plan)})
            if mode != "shared":
                # Даже после пересчёта CRC адрес сверяется с порядком задач.
                changed = block[:37] + pack(">H", 25) + block[39:-4]
                with self.assertRaises(ValueError):
                    load(changed + pack(">I", crc32(changed)), self.scope, groups, plans)

    def test_cross_byte_and_padding(self):
        self.assertEqual([4, 11, 3], numbers(bits([4, 11, 3], [3, 4, 2]), [3, 4, 2]))
        self.assertEqual([], numbers(b"", []))
        with self.assertRaises(ValueError):
            bits([4], [2])
        with self.assertRaises(ValueError):
            numbers(b"\x80", [2])
