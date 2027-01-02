"""Двоичная поправка к правилам, а не к самим показаниям. Доверенный реестр R134."""
from hashlib import sha256
from struct import pack, unpack
import zlib

from construction.research.recipes136 import initial, local, problems
from construction.research.storage134 import Reader, bits, describe_plans, load, numbers


def difference(base, exact):
    if tuple(base) != tuple(exact) or any(tuple(base[a]) != tuple(exact[a]) for a in base):
        raise ValueError("Разные адреса или порядок групп")
    flags = []
    patch = {}
    for a, plan in exact.items():
        for key, pair in plan.items():
            changed = base[a][key] != pair
            flags.append(int(changed))
            if changed:
                patch.setdefault(a, {})[key] = pair
    return bits(flags, [1] * len(flags)) + describe_plans(patch)


def apply(base, delta):
    count = sum(map(len, base.values()))
    size = (count + 7) // 8
    flags = iter(numbers(delta[:size], [1] * count))
    keys = {}
    for a, plan in base.items():
        changes = tuple(k for k in plan if next(flags))
        if changes:
            keys[a] = changes
    reader = Reader(delta[size:])
    patch = reader.plans(keys)
    if reader.read():
        raise ValueError("Лишняя поправка")
    return {a: plan | patch.get(a, {}) for a, plan in base.items()}


def store(mode, delta):
    if mode not in ("held", "local"):
        raise ValueError("Другое правило")
    data = b"R138" + bytes([mode == "local"]) + zlib.compress(delta, 9)
    return data + pack(">I", zlib.crc32(data))


def unpack_patch(data, limit=1 << 20):
    if (len(data) < 10 or data[:4] != b"R138" or data[4] > 1
            or unpack(">I", data[-4:])[0] != zlib.crc32(data[:-4])):
        raise ValueError("Неверная версия или повреждение")
    stream = zlib.decompressobj()
    try:
        raw = stream.decompress(data[5:-4], limit + 1)
    except zlib.error as error:
        raise ValueError("Повреждено сжатие") from error
    if len(raw) > limit or not stream.eof or stream.unused_data:
        raise ValueError("Неверный размер поправки")
    return (initial, local)[data[4]], raw


def corrected(registry, data):
    rule, raw = unpack_patch(data)
    base = {a: rule(p) for a, p in problems(registry).items()}
    return apply(base, raw)


def open_shared(registry, plans, block):
    # Сначала проверяем привязку к схеме от писателя. При несовпадении
    # не интерпретируем биты даже там, где покрытие кажется достаточным.
    if block[:5] != b"134A\x00":
        raise ValueError("Нужен плотный поток с общей схемой")
    return load(block, sha256(registry).digest(), {}, plans)[1]
