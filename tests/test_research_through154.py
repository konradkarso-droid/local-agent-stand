from hashlib import sha256
import unittest

from construction.research.codec148 import dump, package
from construction.research.delta138 import store
from construction.research.storage134 import save
from construction.research.through154 import restore


class CompleteReading(unittest.TestCase):
    def setUp(self):
        rows = [[1, str(i), [[1, 1, 0]], [0, 1], [3, 4], [2, 3], []] for i in range(5)]
        self.data = dump(rows)
        self.other = dump(rows[::-1])
        self.patch = store("local", b"")
        self.block = save(sha256(self.data).digest(), {}, {}, "shared")

    def test_scoped_plan_and_readings(self):
        for mode in ("raw", "links", "buffer", "row"):
            encoding = "raw" if mode == "raw" else "links"
            packet = package(self.data, encoding)
            other = package(self.other, encoding)
            with self.subTest(mode=mode):
                self.assertEqual(restore(mode, packet, self.patch, self.block), ({}, {}))
                # Другой полностью валидный реестр не соответствует потоку показаний.
                for archive, patch, block in (
                    (other, self.patch, self.block),
                    ((packet[0], other[1]), self.patch, self.block),
                    (packet, b"", self.block),
                    (packet, self.patch, self.block[:-1]),
                ):
                    with self.assertRaises(ValueError):
                        restore(mode, archive, patch, block)

    def test_no_fallback_to_raw(self):
        for mode in ("unknown", "row", "buffer"):
            with self.assertRaises(ValueError):
                restore(mode, package(self.data, "raw"), self.patch, self.block)
