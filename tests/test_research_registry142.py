from hashlib import sha256
import json
import unittest

from construction.research.registry142 import _from_catalog, _items, _summary, _tasks, checked
from construction.research.stream139 import Registry


class RegistryReading(unittest.TestCase):
    def setUp(self):
        # Три шага из x+1, x+2 и 0. При конечном нуле остаются девять путей.
        pool = [[1, 1, 0], [1, 2, 0], [0, 0, 0]]
        item = [101, "x" * 2500, pool, [0, 10], [0, 0], [7], [[0, 1, 2]] * 9]
        other = [102, "one", [[1, 1, 0]], [0], [3], [7], []]
        self.data = json.dumps([other, item], separators=(",", ":")).encode()
        self.registry = Registry.from_bytes(self.data)
        self.expected = self.registry.scope, _summary(_from_catalog(self.registry))

    def test_long_last_element_and_address_after_skipped_item(self):
        self.assertEqual(list(_from_catalog(self.registry)), list(_tasks(_items(self.data))))
        for mode in ("full", "all", "stream", "json", "active"):
            result, catalog = checked(self.data, self.expected, mode)
            self.assertEqual(result, self.expected[1])
            if mode in ("full", "all"):
                self.assertEqual(catalog, self.registry)
            elif mode == "active":
                self.assertEqual({1: self.registry.tasks[1]}, catalog.tasks)
                self.assertEqual(catalog.groups, self.registry.groups)
            else:
                self.assertIsNone(catalog)

    def test_no_result_on_wrong_item_or_wrong_expected_projection(self):
        for mode in ("full", "all", "stream", "json", "active"):
            with self.assertRaises(ValueError):
                checked(self.data.replace(b"101", b"109"), self.expected, mode)
            with self.assertRaises(ValueError):
                checked(self.data, (self.registry.scope, None), mode)
            for bad in (self.data[:-1], self.data[:-1] + b",]", self.data[:-2] + b"]"):
                with self.assertRaises(ValueError):
                    checked(bad, (sha256(bad).digest(), self.expected[1]), mode)

    def test_incomplete_labels_stop_even_if_input_digest_is_renewed(self):
        records = json.loads(self.data)
        records[-1][-1].pop()
        changed = json.dumps(records, separators=(",", ":")).encode()
        for mode in ("full", "all", "stream", "json", "active"):
            with self.assertRaises(ValueError):
                checked(changed, (sha256(changed).digest(), self.expected[1]), mode)
