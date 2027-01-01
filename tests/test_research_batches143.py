from hashlib import sha256
import json
import unittest

from construction.research.batches143 import batched, read
from construction.research.delta138 import store
from construction.research.storage134 import save


class RegistryBatches(unittest.TestCase):
    def setUp(self):
        # Одна цепочка, потерь с несколькими ответами нет. Нужен валидный
        # поток даже при пустой схеме. Пять записей не делятся на две поровну.
        self.rows = [[1, str(i), [[1, 1, 0]], [0, 1], [3, 4], [2, 3], []] for i in range(5)]
        self.data = json.dumps(self.rows, separators=(",", ":")).encode()
        self.scope = sha256(self.data).digest()
        self.patch = store("local", b"")
        self.block = save(self.scope, {}, {}, "shared")

    def test_return_only_after_final_check(self):
        for size in (None, 1, 2, 5, 6):
            args = self.data, self.scope, self.patch
            self.assertEqual(read(*args, self.block, size), ({}, {}))
            with self.assertRaises(ValueError):
                read(*args, self.block[:-1], size)
            with self.assertRaises(ValueError):
                read(self.data[:-1], self.scope, self.patch, self.block, size)

    def test_duplicate_after_batch_boundary(self):
        self.rows[-1] = self.rows[0]
        bad = json.dumps(self.rows, separators=(",", ":")).encode()
        with self.assertRaises(ValueError):
            batched(bad, self.patch, 2)

    def test_invalid_size_and_missing_patch(self):
        for size in (True, 0, -1):
            with self.assertRaises(ValueError):
                batched(self.data, self.patch, size)
        with self.assertRaises(ValueError):
            batched(self.data, b"", 2)


if __name__ == "__main__":
    unittest.main()
