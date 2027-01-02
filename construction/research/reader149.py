"""R149. Прочитать links R148 и выдать тот же полный JSON после проверки."""
from hashlib import sha256
from io import BytesIO
import json
from struct import pack, unpack
import zlib

from construction.research.codec148 import LIMIT, MODES, dump, expand, suffix


LINKS = (2, 3, 5, 6)


def _inflate(block):
    if type(block) is not bytes or len(block) < 13:
        raise ValueError("Оборванный блок")
    version, mode, size = unpack(">4sBI", block[:9])
    if version != b"R148" or mode != MODES.index("links") or not 2 <= size <= LIMIT:
        raise ValueError("Нужен блок links R148")
    view = memoryview(block)
    if pack(">I", zlib.crc32(view[:-4])) != block[-4:]:
        raise ValueError("Не совпала контрольная сумма")
    stream = zlib.decompressobj()
    try:
        raw = stream.decompress(view[9:-4], LIMIT + 1)
    except zlib.error as error:
        raise ValueError("Повреждено сжатие") from error
    if len(raw) > LIMIT or not stream.eof or stream.unused_data:
        raise ValueError("Оборванное, лишнее или слишком длинное содержимое")
    return raw, size


def _full(raw):
    columns = json.loads(raw)
    if type(columns) is not list or len(columns) != 7 or any(type(c) is not list for c in columns):
        raise ValueError("Неверные столбцы")
    for j in LINKS:
        columns[j] = expand(columns[j], False)
    return zip(*columns, strict=True)


def _values(decoder, text, lo, hi, links):
    # Первый проход уже проверил синтаксис всего столбца. Здесь читаем
    # его по элементам. Ссылкам достаточно истории своего столбца.
    history = []
    pos = lo + 1
    while pos < hi - 1:
        value, pos = decoder.raw_decode(text, pos)
        if links:
            if type(value) is int and 1 <= value <= len(history):
                value = history[-value]
            elif type(value) is not list:
                raise ValueError("Нет исходной записи")
            history.append(value)
        yield value
        pos += 1


def _rows(raw):
    text = raw.decode("ascii")
    decoder = json.JSONDecoder()
    columns = []
    pos = 1
    if not text.startswith("["):
        raise ValueError("Нужен массив столбцов")
    for j in range(7):
        values, end = decoder.raw_decode(text, pos)
        if type(values) is not list or text[end:end+1] != ("," if j < 6 else "]"):
            raise ValueError("Неверная граница столбца")
        del values
        columns.append(_values(decoder, text, pos, end, j in LINKS))
        pos = end + 1
    if pos != len(text):
        raise ValueError("Лишние данные")
    return zip(*columns, strict=True)


def _assemble(rows, size):
    output = BytesIO()
    output.write(b"[")
    for n, key, pool, xs, ys, tests, labels in rows:
        if type(key) is str:
            name = key + suffix(ys)
        elif type(key) is list and len(key) == 1 and type(key[0]) is str:
            name = key[0]
        else:
            raise ValueError("Неверное имя задачи")
        if output.tell() > 1:
            output.write(b",")
        output.write(dump((n, name, pool, xs, ys, tests, labels)))
        if output.tell() >= size:
            raise ValueError("Превышена длина")
    output.write(b"]")
    return output.getvalue()


def read_links(block, expected, *, by_row):
    raw, size = _inflate(block)
    try:
        rows = _rows(raw) if by_row else _full(raw)
        del raw
        result = _assemble(rows, size)
    except (TypeError, RecursionError) as error:
        raise ValueError("Неверная структура") from error
    digest = sha256(block[:9])
    digest.update(result)
    if len(result) != size or digest.digest() != expected:
        raise ValueError("Чужая привязка или другая длина")
    return result
