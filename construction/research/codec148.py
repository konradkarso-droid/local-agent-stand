"""R148. Хранение канонического реестра R134. Все ссылки внутри одного пакета."""
from hashlib import sha256
import json
from struct import pack, unpack
import zlib


MODES = ("raw", "columns", "keys", "links", "patch")
LIMIT = 8 << 20


def dump(value):
    return json.dumps(value, separators=(",", ":")).encode("ascii")


def suffix(outputs):
    return "/0/" + ",".join(map(str, outputs))


def reuse(column, patch):
    """Массив — буквальная запись, целое — расстояние назад, объект — правки."""
    last = {}
    for i, value in enumerate(column):
        if type(value) is not list:
            raise ValueError("Нужен массив")
        literal = dump(value)
        earlier = last.get(literal)
        last[literal] = i
        if earlier is not None:
            yield i - earlier
        elif patch and i and len(value) == len(column[i-1]):
            changed = {str(j): v for j, v in enumerate(value) if v != column[i-1][j]}
            yield changed if len(dump(changed)) < len(literal) else value
        else:
            yield value


def expand(column, patch):
    values = []
    for item in column:
        if type(item) is int and 1 <= item <= len(values):
            value = values[-item]
        elif type(item) is dict and patch and item and values:
            value = values[-1].copy()
            for key, entry in item.items():
                index = int(key)
                if str(index) != key or not 0 <= index < len(value):
                    raise ValueError("Неверный адрес поправки")
                value[index] = entry
        elif type(item) is list:
            value = item
        else:
            raise ValueError("Нет исходной записи")
        values.append(value)
    return values


def transform(rows, mode):
    columns = [[] for _ in range(7)]
    for row in rows:
        for column, value in zip(columns, row, strict=True):
            column.append(value)
    if mode != "columns":
        for i, key in enumerate(columns[1]):
            tail = suffix(columns[4][i])
            columns[1][i] = key[:-len(tail)] if key.endswith(tail) else [key]
    if mode in ("links", "patch"):
        for j in (2, 3, 5, 6):
            columns[j] = list(reuse(columns[j], mode == "patch"))
    return columns


def restore(columns, mode, size):
    if (type(columns) is not list or len(columns) != 7
            or any(type(c) is not list or len(c) != len(columns[0]) for c in columns)):
        raise ValueError("Неверные столбцы")
    if mode in ("links", "patch"):
        for j in (2, 3, 5, 6):
            columns[j] = expand(columns[j], mode == "patch")
    if mode != "columns":
        for i, key in enumerate(columns[1]):
            if type(key) is str:
                columns[1][i] = key + suffix(columns[4][i])
            elif type(key) is list and len(key) == 1 and type(key[0]) is str:
                columns[1][i] = key[0]
            else:
                raise ValueError("Неверное имя задачи")
    result = bytearray(b"[")
    for row in zip(*columns, strict=True):
        if len(result) > 1:
            result.extend(b",")
        result.extend(dump(row))
        if len(result) >= size:
            raise ValueError("Превышена длина реестра")
    return bytes(result) + b"]"


def package(data, mode):
    """Вернуть блок и отдельную ожидаемую привязку для доверенного получателя."""
    if type(data) is not bytes or not 2 <= len(data) <= LIMIT:
        raise ValueError("Нужны байты реестра допустимого размера")
    modes = MODES if mode == "best" else (mode,)
    rows = None
    packets = []
    for name in modes:
        raw = data
        if name != "raw":
            if rows is None:
                rows = json.loads(data)
                if type(rows) is not list or dump(rows) != data:
                    raise ValueError("Нужен канонический JSON R134")
            raw = dump(transform(rows, name))
        if len(raw) > LIMIT:
            raise ValueError("Слишком большое представление")
        header = pack(">4sBI", b"R148", MODES.index(name), len(data))
        body = header + zlib.compress(raw, 9)
        packets.append(body + pack(">I", zlib.crc32(body)))
    block = min(packets, key=len)
    # Отпечаток учитывает и выбранный режим. В сам блок его не вписываем.
    return block, sha256(block[:9] + data).digest()


def read(block, expected):
    if type(block) is not bytes or len(block) < 13:
        raise ValueError("Оборванный блок")
    version, index, size = unpack(">4sBI", block[:9])
    if version != b"R148" or index >= len(MODES) or not 2 <= size <= LIMIT:
        raise ValueError("Неверный заголовок")
    if pack(">I", zlib.crc32(block[:-4])) != block[-4:]:
        raise ValueError("Не совпала контрольная сумма")
    stream = zlib.decompressobj()
    try:
        raw = stream.decompress(block[9:-4], LIMIT + 1)
    except zlib.error as error:
        raise ValueError("Повреждено сжатие") from error
    if len(raw) > LIMIT or not stream.eof or stream.unused_data:
        raise ValueError("Оборванное, лишнее или слишком длинное содержимое")
    try:
        data = raw if index == 0 else restore(json.loads(raw), MODES[index], size)
    except (TypeError, RecursionError) as error:
        raise ValueError("Неверная структура") from error
    if len(data) != size or sha256(block[:9] + data).digest() != expected:
        raise ValueError("Чужая привязка или другая длина")
    return data
