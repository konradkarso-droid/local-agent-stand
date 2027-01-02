import json
from struct import pack
import unittest
import zlib

from construction.research.codec148 import dump, package, transform
from construction.research.measure148 import record
from construction.research.reader149 import read_links


def sealed(body):
    return body + pack(">I", zlib.crc32(body))


class CheckedLinks(unittest.TestCase):
    def setUp(self):
        # У последней задачи две ссылки через строку, ключ содержит разделители JSON.
        self.rows = []
        for i in range(3):
            pool = ((1, 21, 1), (1, 38, 1), (1, -7 - i % 2, 1))
            row = record(149, i, 0, pool, (50, 91), (0, -1, -10 - i % 2))
            self.rows.append(list(row))
        self.rows[-1][1] = 'ключ"],[\\'
        self.data = dump(self.rows)
        self.rows = json.loads(self.data)
        self.block, self.ref = package(self.data, "links")

    def reject(self, block, expected=None):
        for by_row in (False, True):
            with self.subTest(by_row=by_row), self.assertRaises(ValueError):
                read_links(block, self.ref if expected is None else expected, by_row=by_row)

    def test_return_exact_bytes_including_distant_references(self):
        for data in (self.data, b"[]"):
            block, ref = package(data, "links")
            for by_row in (False, True):
                result = read_links(block, ref, by_row=by_row)
                self.assertIs(type(result), bytes)
                self.assertEqual(result, data)

    def test_late_damage_cannot_return_a_prefix(self):
        for field, value in ((2, 3), (2, 0), (3, True), (5, -1), (6, {}), (1, []), (1, "other")):
            columns = transform(self.rows, "links")
            columns[field][-1] = value
            self.reject(sealed(self.block[:9] + zlib.compress(dump(columns), 9)))

    def test_wrong_column_shape_and_trailing_data(self):
        columns = transform(self.rows, "links")
        for raw in (dump(columns[:-1]), dump(columns + [[]]), dump(columns) + b"x",
                    dump([*columns[:-1], columns[-1][:-1]])):
            self.reject(sealed(self.block[:9] + zlib.compress(raw, 9)))

    def test_receipt_length_crc_and_mode(self):
        self.reject(self.block, bytes(32))
        self.reject(*package(self.data, "patch"))
        self.reject(self.block[:-1])
        self.reject(self.block[:-1] + bytes([self.block[-1] ^ 1]))
        self.reject(sealed(self.block[:-5]))
        self.reject(sealed(self.block[:-4] + zlib.compress(b"another")))
        self.reject(sealed(self.block[:5] + pack(">I", 17) + self.block[9:-4]))
