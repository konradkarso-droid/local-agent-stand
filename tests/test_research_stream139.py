from dataclasses import replace
from hashlib import sha256
from struct import pack
from types import MappingProxyType
import unittest
from zlib import crc32

from construction.research.joint125 import Symbol
from construction.research.measure134 import Task
from construction.research.measure139 import MODES, consume, replay_first
from construction.research.storage134 import describe_plans, load, save
from construction.research.stream139 import Registry, collect, read, receipt


def reseal(body):
    return body + pack(">I", crc32(body))


class Stream(unittest.TestCase):
    def setUp(self):
        scope = sha256(b"catalog").digest()
        task = Task((), (), ((1, 0), (2, 0)), ((0,), (1,)), ((0, 1),))
        pair = Symbol("plan", (0,), ((0,), (1,))), Symbol("trace", (0,), ((1,), (2,)))
        group = (0, (0, 1))
        self.plans = {a: {group: pair} for a in (2, 13)}
        self.values = {a: dict.fromkeys(pair, 0) for a in self.plans}
        tasks = MappingProxyType(dict.fromkeys(self.plans, task))
        groups = MappingProxyType(dict.fromkeys(self.plans, (group,)))
        self.catalog = Registry(scope, tasks, groups)
        self.block = save(scope, self.plans, self.values, "full")
        self.expected = receipt(self.catalog, self.block)

    def rejected(self, block, expected=None, catalog=None):
        catalog = catalog or self.catalog
        if expected is None:
            # Даём испорченному блоку даже новую регистрацию, чтобы
            # проверить отдельно внутренний контроль и отсутствие выдачи.
            expected = receipt(catalog, block)
        for mode in MODES:
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                next(read(catalog, block, expected, mode))

    def test_consumers_receive_same_data(self):
        for mode in MODES:
            self.assertEqual((self.plans, self.values),
                             collect(read(self.catalog, self.block, self.expected, mode)))
        self.assertEqual(1, len({consume(self.catalog, self.block, self.expected, m) for m in MODES}))

    def test_immediate_recovery_with_no_external_read(self):
        for mode in MODES:
            self.assertEqual((2, 2, 0), replay_first(self.catalog, self.block, self.expected, mode, {}))

    def test_last_invalid_tuple_prevents_first_result(self):
        # Коды 00 и 11 возможны, 01 последней задачи несовместимы.
        bad = reseal(self.block[:-5] + b"\x01")
        self.assertNotEqual(load(bad, self.catalog.scope, self.catalog.groups)[1], self.values)
        self.rejected(bad, self.expected)
        self.rejected(bad)

    def test_wrong_but_consistent_tuple_needs_trusted_reference(self):
        other = reseal(self.block[:-5] + b"\x03")
        self.rejected(other, self.expected)
        # Оба показания другой истории согласованы, по ним подмену не узнать.
        for mode in MODES:
            plans, values = collect(read(self.catalog, other, receipt(self.catalog, other), mode))
            self.assertEqual(self.plans, plans)
            self.assertEqual({1}, set(values[13].values()))

    def test_bad_address_padding_length_and_crc(self):
        start = 37 + len(describe_plans({2: self.plans[2]}))
        self.rejected(reseal(self.block[:start] + b"\x00\x0c" + self.block[start+2:-4]))
        self.rejected(reseal(self.block[:-5] + b"\x80"))
        aligned = save(self.catalog.scope, self.plans, self.values, "full", True)
        self.rejected(reseal(aligned[:-5] + b"\x40"))
        self.rejected(reseal(self.block[:-5]))
        self.rejected(reseal(self.block[:-4] + b"\x00"))
        self.rejected(self.block[:-1] + bytes([self.block[-1] ^ 1]))

    def test_wrong_registry_group_or_mode_and_mutable_data(self):
        self.rejected(self.block, catalog=replace(self.catalog, scope=bytes(32)))
        swapped = MappingProxyType(dict(reversed(self.catalog.groups.items())))
        self.rejected(self.block, self.expected, replace(self.catalog, groups=swapped))
        self.rejected(self.block, catalog=replace(self.catalog, groups=swapped))
        wrong = MappingProxyType({**self.catalog.groups, 13: ((0, (1, 0)),)})
        self.rejected(self.block, self.expected, replace(self.catalog, groups=wrong))
        self.rejected(save(self.catalog.scope, self.plans, self.values, "shared"))
        self.rejected(bytearray(self.block), self.expected)
