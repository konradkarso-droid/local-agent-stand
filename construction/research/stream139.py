"""R139. Последовательный разбор полных неизменяемых блоков R134."""
from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
from struct import pack
from types import MappingProxyType
from zlib import crc32

from construction.research.joint125 import encode
from construction.research.measure134 import Task, rebuild_registry
from construction.research.storage134 import Reader, load, slots


@dataclass(frozen=True)
class Registry:
    scope: bytes
    tasks: Mapping[int, Task]
    groups: Mapping[int, tuple]

    @classmethod
    def from_bytes(cls, data):
        tasks, groups = rebuild_registry(data)
        return cls(sha256(data).digest(), MappingProxyType(tasks), MappingProxyType(groups))


def receipt(registry, block):
    """Фиксируется владельцем при записи. Ожидание нельзя брать из проверяемого блока."""
    digest = sha256(b"R139/" + registry.scope)
    for address, keys in registry.groups.items():
        digest.update(pack(">HH", address, len(keys)))
        for k, ids in keys:
            digest.update(pack(">HH", k, len(ids)))
            digest.update(bytes(ids))
    digest.update(block)
    return digest.digest()


def validate(task, plan, stored):
    # При исправном снимке должен существовать один и тот же возможный
    # путь для всех показаний. Не выбираем этот путь для восстановления.
    try:
        possible = False
        for tag, row in zip(task.labels, task.rows, strict=True):
            values = {q: encode(q, tag, row) for q in stored}
            if values == stored:
                possible = True
    except (IndexError, ValueError) as error:
        raise ValueError("Вопросы не согласованы с каталогом") from error
    if not possible or any(left == right for left, right in plan.values()):
        raise ValueError("Нет согласованной пары")


def _tables(reader, groups, aligned):
    reader.seek(37)
    for address, keys in groups.items():
        plans = reader.plans({address: keys})
        questions = slots(plans).get(address, ())
        width = sum(q.bits for q in questions)
        if aligned:
            width = (width + 7) // 8 * 8
        yield address, plans[address], questions, width


def _stream(registry, block):
    """Без выдачи данных до конца проверки. Реестр и байты неизменяемы."""
    if block[-4:] != pack(">I", crc32(memoryview(block)[:-4])):
        raise ValueError("Не совпала контрольная сумма")
    if block[5:37] != registry.scope:
        raise ValueError("Другой каталог")
    reader = Reader(block)
    aligned = block[4] == 5

    # 1. В R134 длина данных определяется самой таблицей. Сперва
    # находим её конец и точное число битов без массива смещений.
    size = sum(width for *_, width in _tables(reader, registry.groups, aligned))
    start = reader.tell()
    if start + (size + 7) // 8 + 4 != len(block):
        raise ValueError("Неверная длина")
    if size % 8 and block[start] >> (size % 8):
        raise ValueError("Ненулевое дополнение")

    def walk():
        offset = (len(block) - 4) * 8 - size
        for a, plan, questions, width in _tables(reader, registry.groups, aligned):
            end = offset + width
            raw = int.from_bytes(block[offset // 8:(end + 7) // 8], "big")
            word = (raw >> (-end % 8)) & ((1 << width) - 1)
            offset = end
            stored = {}
            for q in reversed(questions):
                stored[q] = word & ((1 << q.bits) - 1)
                word >>= q.bits
            if word:
                raise ValueError("Ненулевое дополнение записи")
            yield a, plan, stored

    # 2. Проверяем все показания. Ошибка в конце останавливает всю выдачу.
    for a, plan, stored in walk():
        validate(registry.tasks[a], plan, stored)
    # 3. Только теперь можно отдать первую задачу.
    yield from walk()


def collect(items):
    plans, values = {}, {}
    for address, plan, stored in items:
        plans[address] = plan
        if stored:
            values[address] = stored
    return plans, values


def read(registry, block, expected, mode):
    """Одинаковый выход всех режимов, включая задачи без показаний."""
    if type(block) is not bytes or len(block) < 41 or block[:5] not in (b"134A\x04", b"134A\x05"):
        raise ValueError("Нужен полный блок R134")
    if receipt(registry, block) != expected:
        raise ValueError("Неверная привязка")
    if mode == "stream":
        yield from _stream(registry, block)
        return
    if mode == "collect":
        plans, values = collect(_stream(registry, block))
    elif mode == "load":
        plans, values = load(block, registry.scope, registry.groups)
        for a, plan in plans.items():
            validate(registry.tasks[a], plan, values.get(a, {}))
    else:
        raise ValueError(mode)
    for a, plan in plans.items():
        yield a, plan, values.get(a, {})
