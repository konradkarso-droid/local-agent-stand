from hashlib import sha256
import json
from struct import pack
import unittest
from unittest.mock import patch
import zlib

from construction.research.codec148 import MODES, dump, package, read, transform
from construction.research.measure148 import record
from construction.research.registry142 import _items, _tasks


def reseal(body):
    return body + pack(">I", zlib.crc32(body))


class RegistryCompression(unittest.TestCase):
    def setUp(self):
        pool = ((1, 21, 1), (1, 38, 1), (1, -7, 1))
        xs = (50, 91)
        controls = tuple(range(0, -16, -1))
        other = controls[:-1] + (-51,)
        rows = [record(148, 1, i, pool, xs, t) for i, t in enumerate((controls, other, controls))]
        rows[-1] = (148, "другое имя", *rows[-1][2:])
        self.data = dump(rows)
        self.rows = json.loads(self.data)
        self.block, self.ref = package(self.data, "patch")

    def test_exact_bytes_and_tasks_with_all_corrections(self):
        costs = []
        for mode in MODES:
            block, ref = package(self.data, mode)
            result = read(block, ref)
            self.assertEqual(self.data, result)
            self.assertEqual(list(_tasks(_items(self.data))), list(_tasks(_items(result))))
            self.assertEqual(len(ref), 32)
            costs.append(len(block))
        best, ref = package(self.data, "best")
        self.assertEqual(len(zlib.compress(self.data, 9)) + 13, costs[0])
        self.assertEqual(min(costs), len(best))
        self.assertEqual(costs.index(min(costs)), best[4])
        self.assertEqual(self.data, read(best, ref))

    def test_previous_array_not_mutated_by_patch(self):
        pair = dump(self.rows[:2])
        self.assertEqual(pair, read(*package(pair, "patch")))
        columns = transform(self.rows, "patch")
        self.assertEqual(columns[5], [self.rows[0][5], {"15": -51}, 2])
        self.assertEqual(columns[2][1:], [1, 1])
        self.assertEqual(columns[1][-1], ["другое имя"])
        actual = json.loads(read(self.block, self.ref))
        self.assertEqual([r[5][-1] for r in actual], [-15, -51, -15])

    def test_wrong_address_and_patch_are_rejected_after_crc(self):
        for value in (0, 3, True, {"-1": 8}, {"16": 7}, {"00": 9}, {}):
            columns = transform(self.rows, "patch")
            columns[5][1] = value
            block = reseal(self.block[:9] + zlib.compress(dump(columns), 9))
            with self.subTest(value=value), self.assertRaises(ValueError):
                read(block, self.ref)

    def test_registry_order_mode_and_last_entry_bound(self):
        raw = dump(self.rows[::-1])
        other, current = package(raw, "patch")
        self.assertEqual(raw, read(other, current))
        with self.assertRaises(ValueError):
            read(other, self.ref)
        self.rows[-1][5][-1] -= 1
        changed, _ = package(dump(self.rows), "patch")
        with self.assertRaises(ValueError):
            read(changed, self.ref)
        # Даже если два режима на одной записи дают одну форму.
        single = dump(self.rows[:1])
        first, expected = package(single, "keys")
        second, _ = package(single, "links")
        self.assertEqual(first[9:-4], second[9:-4])
        with self.assertRaises(ValueError):
            read(second, expected)

    def test_corruption_length_and_second_zlib_stream(self):
        block = self.block
        for bad in (block[:-1], block[:-5] + bytes([block[-5] ^ 1]) + block[-4:],
                    reseal(block[:-5]), reseal(block[:-4] + zlib.compress(b"another")),
                    reseal(b"R149" + block[4:-4]), reseal(block[:4] + b"\xff" + block[5:-4]),
                    reseal(block[:5] + pack(">I", len(self.data)-1) + block[9:-4])):
            with self.assertRaises(ValueError):
                read(bad, self.ref)
        with patch("construction.research.codec148.LIMIT", len(self.data)):
            oversized = reseal(block[:9] + zlib.compress(b"x" * (len(self.data)+1)))
            with self.assertRaises(ValueError):
                read(oversized, self.ref)

    def test_empty_and_literal_names(self):
        for raw in (b"[]", dump([self.rows[-1]])):
            for mode in MODES:
                block, ref = package(raw, mode)
                self.assertEqual(sha256(block[:9] + raw).digest(), ref)
                self.assertEqual(raw, read(block, ref))
