"""R134. Двоичные блоки для замера на доверенных синтетических данных."""
from dataclasses import replace
from hashlib import sha256
from io import BytesIO
from struct import pack, unpack
from zlib import crc32

from construction.research.joint125 import Symbol
from construction.research.record120 import Helper, Mark


def direct(plan):
    """Те же наблюдения, но каждой строке алфавита свой номер."""
    def original(q):
        return replace(q, codes=()) if isinstance(q, Symbol) and q.codes else q
    return {group: tuple(map(original, pair)) for group, pair in plan.items()}


def fields(plan):
    return tuple(dict.fromkeys(q for pair in plan.values() for q in pair))


def slots(plans):
    result = {}
    for address, plan in plans.items():
        questions = tuple(q for q in fields(plan) if type(q) is not int)
        if questions:
            result[address] = questions
    return result


def bits(values, widths):
    word = size = 0
    for value, width in zip(values, widths, strict=True):
        if not 0 <= value < 1 << width:
            raise ValueError("Номер вне разрядной сетки")
        word = word << width | value
        size += width
    return word.to_bytes((size + 7) // 8, "big")


def numbers(data, widths):
    widths = tuple(widths)
    size = sum(widths)
    word = int.from_bytes(data, "big")
    if len(data) != (size + 7) // 8 or word >> size:
        raise ValueError("Неверная длина или ненулевое дополнение")
    result = []
    for width in widths:
        size -= width
        result.append((word >> size) & ((1 << width) - 1))
    return result


def describe(q):
    if type(q) is int:
        return pack(">Bi", 0, q)
    if isinstance(q, Helper):
        return bytes((1, q.question))
    if isinstance(q, Mark):
        return bytes((2, q.pos, len(q.cuts))) + pack(f">{len(q.cuts)}i", *q.cuts)
    kind = {"plan": 3, "trace": 4}[q.source]
    width = q.bits if q.codes else 0
    if q.codes and (width == 0 or len(q.codes) != len(q.alphabet)):
        raise ValueError("Неполная или постоянная перекодировка")
    header = bytes((kind, len(q.positions), len(q.alphabet), width, *q.positions))
    values = tuple(v for row in q.alphabet for v in row)
    table = bytes(values) if kind == 3 else pack(f">{len(values)}i", *values)
    return header + table + bits(q.codes, [width] * len(q.codes))


class Reader(BytesIO):
    def take(self, n):
        block = self.read(n)
        if len(block) != n:
            raise ValueError("Оборванная запись")
        return block

    def question(self):
        kind = self.take(1)[0]
        if kind == 0:
            return unpack(">i", self.take(4))[0]
        if kind == 1:
            return Helper(self.take(1)[0])
        if kind == 2:
            pos, n = self.take(2)
            return Mark(pos, unpack(f">{n}i", self.take(4 * n)))
        if kind not in (3, 4):
            raise ValueError("Неизвестный вид показания")
        n, count, width = self.take(3)
        positions = tuple(self.take(n))
        if kind == 3:
            table = tuple(tuple(self.take(n)) for _ in range(count))
        else:
            table = tuple(unpack(f">{n}i", self.take(4 * n)) for _ in range(count))
        codes = numbers(self.take((width * count + 7) // 8), [width] * count) if width else ()
        return Symbol("plan" if kind == 3 else "trace", positions, table, tuple(codes))

    def plans(self, groups):
        result = {}
        for address, keys in groups.items():
            if unpack(">H", self.take(2))[0] != address:
                raise ValueError("Неверный адрес схемы")
            questions = tuple(self.question() for _ in range(self.take(1)[0]))
            plan = {}
            for key in keys:
                i, j = self.take(2)
                if i == j or max(i, j) >= len(questions):
                    raise ValueError("Неверная пара вопросов")
                plan[key] = questions[i], questions[j]
            result[address] = plan
        return result


def describe_plans(plans):
    # Номера групп заданы порядком loss124.project, общим с каталогом.
    stream = BytesIO()
    for address, plan in plans.items():
        questions = fields(plan)
        stream.write(pack(">HB", address, len(questions)))
        for q in questions:
            stream.write(describe(q))
        for pair in plan.values():
            stream.write(bytes(map(questions.index, pair)))
    return stream.getvalue()


def widths(questions, aligned):
    for pair in questions.values():
        size = sum(q.bits for q in pair)
        yield 8 * ((size + 7) // 8) if aligned else size


def save(scope, plans, values, mode, aligned=False):
    """scope — отпечаток упорядоченного каталога. Один набор значений на задачу."""
    if len(scope) != 32:
        raise ValueError("Нужен SHA-256 каталога")
    schema = describe_plans(plans)
    places = slots(plans)
    words = []
    if values.keys() != places.keys():
        raise ValueError("Не все записи привязаны к задачам")
    for address, pair in places.items():
        word = 0
        if values[address].keys() != set(pair):
            raise ValueError("Другие показания")
        for q in pair:
            value = values[address][q]
            if not 0 <= value < (1 << q.bits):
                raise ValueError("Не поместилось показание")
            word = (word << q.bits) | value
        words.append(word)
    payload = bits(words, widths(places, aligned))
    # При общей схеме записываем привязку сразу к каталогу и схеме.
    binding = scope if mode == "full" else sha256(scope + schema).digest()
    metadata = schema if mode == "full" else b""
    if mode == "indexed":
        metadata = b"".join(pack(">H", a) for a in places)
    tag = ("shared", "indexed", "full").index(mode) * 2 + aligned
    block = b"134A" + bytes([tag]) + binding + metadata + payload
    return block + pack(">I", crc32(block))


def load(block, scope, groups, shared=None):
    """Без общей схемы нужны только каталог и полученные из него ключи групп."""
    if len(block) < 41 or block[-4:] != pack(">I", crc32(block[:-4])):
        raise ValueError("Не совпала контрольная сумма")
    reader = Reader(block[:-4])
    if reader.take(4) != b"134A":
        raise ValueError("Другая версия")
    mode, aligned = divmod(reader.take(1)[0], 2)
    if mode == 2:
        if reader.take(32) != scope:
            raise ValueError("Другой каталог")
        plans = reader.plans(groups)
    else:
        if mode > 1 or shared is None:
            raise ValueError("Нет схемы")
        if reader.take(32) != sha256(scope + describe_plans(shared)).digest():
            raise ValueError("Другая схема или каталог")
        plans = shared
    places = slots(plans)
    if mode == 1:
        for address in places:
            if reader.take(2) != pack(">H", address):
                raise ValueError("Подменён адрес записи")
    words = numbers(reader.read(), widths(places, aligned))
    values = {}
    for (address, pair), word in zip(places.items(), words, strict=True):
        stored = {}
        for q in reversed(pair):
            stored[q] = word & ((1 << q.bits) - 1)
            word >>= q.bits
        if word:
            raise ValueError("Ненулевое дополнение записи")
        values[address] = stored
    return plans, values
