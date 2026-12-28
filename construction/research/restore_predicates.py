"""R05. Восстановление операций по таблицам истинности в автономном комплекте."""
from hashlib import sha256
from itertools import product
import operator as op
from pathlib import Path
import sys


def digest(files):
    h = sha256()
    for name, body in sorted(files.items()):
        h.update(name.encode() + b"\0" + len(body).to_bytes(8, "big") + body)
    return h.hexdigest()


def vocabulary(kotlin):
    """Старшие четыре бита — семейство, младшие — ответы слева направо."""
    a, b = object(), object()
    groups = [
        ([(1, 2), (1, 1), (2, 1)], {
            "<": op.lt, "<=": op.le, "==": op.eq, "!=": op.ne, ">=": op.ge, ">": op.gt}),
        (list(product((False, True), repeat=2)),
         {"&&": op.and_, "||": op.or_} if kotlin else {"and": op.and_, "or": op.or_}),
    ]
    if not kotlin:
        groups.extend([
            ([(a, a), (a, b)], {"is": op.is_, "is not": op.is_not}),
            ([(1, (1,)), (1, ())], {"in": lambda x, y: x in y, "not in": lambda x, y: x not in y}),
        ])
    words = {}
    for family, (examples, operations) in enumerate(groups):
        for text, fn in operations.items():
            code = 16 * family + sum(int(fn(x, y)) << i for i, (x, y) in enumerate(examples))
            if code in words:
                raise ValueError("Неоднозначная операция")
            words[code] = f" {text} ".encode()
    return words


def restore(parts, rules, expected):
    result, offset = {}, 0
    for name, part in sorted(parts.items()):
        if not name.endswith((".py", ".kt")) or Path(name).name != name:
            raise ValueError("Неизвестный модуль")
        table = vocabulary(name.endswith(".kt"))
        head, *tails = part.split(b"\0")
        body = bytearray(head)
        for tail in tails:
            if offset == len(rules) or rules[offset] not in table:
                raise ValueError("Отсутствующая или неизвестная операция")
            body.extend(table[rules[offset]])
            body.extend(tail)
            offset += 1
        result[name] = bytes(body)
    if not result or offset != len(rules) or digest(result) != expected:
        raise ValueError("Нарушена целостность комплекта")
    return result


if __name__ == "__main__":
    parts = {p.stem: p.read_bytes() for p in Path.cwd().glob("*.part")}
    files = restore(parts, Path("rules.bin").read_bytes(), sys.argv[1])
    target = Path("construction")
    target.mkdir()
    for name, body in files.items():
        with (target / name).open("xb") as stream:
            stream.write(body)
