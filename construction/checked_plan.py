"""Сверка числового плана через штатные короткие заказы CALC1 и INT1."""
from itertools import product
import json
import subprocess

from construction import engine, nested, parts


def _corner(plan, n, used, outer, inner):
    variables = sorted(set(plan.piece[1:]))
    x = [0] * n
    x[plan.axis] = inner
    free = set(range(n)).difference(variables, (plan.axis,))
    # Начинаем около нуля, чтобы у произведений пробовать и отрицательные пары.
    domain = sorted(range(-100, 101), key=abs)
    for values in product(domain, repeat=len(variables)):
        for i, v in zip(variables, values):
            x[i] = v
        if nested.partial(plan.piece, x) != outer:
            continue
        for seed in range(1, 101) if free else (0,):
            for i in free:
                x[i] = seed - 17 * i
            if tuple(x) not in used:
                return tuple(x)
    raise ValueError("Не осталось нового примера на границе")


def boundaries(plan, n, used):
    """Все четыре сочетания двух проверок на ближайших достижимых значениях."""
    if (n not in (3, 4) or plan.piece not in parts.pieces(n)
            or plan.axis not in range(n) or plan.axis in plan.piece[1:]
            or (plan.low, plan.high) != (0, -4)
            or not all(type(v) is int and 1 <= v <= 100 for v in (plan.outer, plan.inner))
            or engine.bound(plan.root, 100) + 4 >= 2**31):
        raise ValueError("План вне области проверки")
    first, last = parts.interval(plan.piece, plan.outer)
    return [_corner(plan, n, used, outer, inner)
            for outer, inner in product((first - 1, last), (plan.inner - 1, plan.inner))]


def broker(image, order):
    """Только установленный изолированный исполнитель Windows. Без повтора при отказе."""
    raw = json.dumps(order, separators=(",", ":")).encode("ascii")
    if len(raw) > 1024:
        raise ValueError("Слишком большой заказ")
    reply = subprocess.run([image / "runtime/python.exe", "-I", "-B", "-S",
                            image / "portable/broker.py", "--run"], cwd=image,
                           input=raw, stdout=subprocess.PIPE, timeout=35, check=True).stdout
    if len(reply) > 256:
        raise ValueError("Слишком длинный ответ")
    line = reply.decode("ascii").removesuffix("\n").removesuffix("\r")
    values = tuple(map(int, line.split(" ")[1:]))
    count = len(order[2]) if order[0] == "CALC1" else 1
    if (len(values) != count or line != " ".join((order[0], *map(str, values)))
            or any(not -(2**31) <= v < 2**31 for v in values)):
        raise ValueError("Неверный ответ Песочницы")
    return values


def batch(send, rule, rows):
    # Разные входы могут совпасть после проекции на одну часть плана.
    unique = tuple(dict.fromkeys(rows))
    results = dict(zip(unique, send(["CALC1", rule, unique]), strict=True))
    return [results[x] for x in rows]


def join_steps(side, op, small):
    if side not in ("left", "right"):
        raise ValueError("Неизвестный порядок ветвей")
    if op == "-" and side == "right":
        return [["MULTIPLY", -1], ["ADD", small]]
    return [[{"+": "ADD", "-": "SUBTRACT", "*": "MULTIPLY"}[op], small]]


def execute(send, binding, plan, rows):
    """Вычислить план по частям. В исполнитель не передаются правильные ответы."""
    if (plan.low, plan.high) != (0, -4) or not 1 <= len(rows) <= 8:
        raise ValueError("Неподдерживаемая поправка или размер пакета")
    large = batch(send, binding.rule, [tuple(x[i] for i in binding.slots) for x in rows])
    joins = [[] for _ in rows]
    if binding.join:
        side, op, *term = binding.join
        if len(term) == 1:
            small = [x[term[0]] for x in rows]
        else:
            sign, left, right = term
            small = batch(send, f"ab{sign}c+", [(x[left], x[right], 0) for x in rows])
        if any(abs(v) > 999 for v in small):
            raise ValueError("Малая ветвь не помещается в параметр INT1")
        joins = [join_steps(side, op, v) for v in small]

    # На целых x >= k равносильно x - (k - 1) > 0. Вторую разность
    # получаем тем же деревом, подставляя нейтральное число для операции.
    op, a, b = plan.piece
    outside = [(x[a], x[b], plan.outer - 1) for x in rows]
    inside = [(x[plan.axis], int(op == "*"), plan.inner - 1) for x in rows]
    diff = batch(send, f"ab{op}c-", outside + inside)
    clamp = ["CLAMP", 0, 1]
    result = []
    for i, value in enumerate(large):
        inner = diff[i + len(rows)]
        if not -199 <= inner <= 100:
            raise ValueError("Недопустимая разность на втором пороге")
        discount, = send(["INT1", diff[i], [clamp, ["MULTIPLY", inner], clamp, ["MULTIPLY", 4]]])
        if discount not in (0, 4):
            raise ValueError("Недопустимая скидка")
        total, = send(["INT1", value, [*joins[i], ["SUBTRACT", discount]]])
        result.append((total + discount, total))
    return result
