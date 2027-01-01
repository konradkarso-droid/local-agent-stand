"""R104. Проверять повтор вопроса при смене шкалы на тех же путях."""
from collections import Counter
from fractions import Fraction

from construction.research.recovery97 import group_by, plan, possible, trace, varying


SCALES = {
    "common": ((3, 7),) * 4,
    "boost": ((2, 0), (Fraction(1, 2), 0), (1, 0), (1, 0)),
}


def convert(row, frame, *, back=False, lossless=True):
    """Точность и редакцию обязан удостоверить поставщик шкалы."""
    if frame not in SCALES or lossless is not True:
        raise ValueError("Шкала не подтверждена")
    result = []
    for j, x in enumerate(row):
        scale, offset = SCALES[frame][j % 4]
        if x is None:
            result.append(None)
        elif back:
            original = Fraction(x - offset) / scale
            if original.denominator != 1:
                raise ValueError("Нет точного исходного Int")
            result.append(int(original))
        else:
            result.append(scale * x + offset)
    return tuple(result)


def products(rows):
    result = Counter()
    for i in range(0, len(rows[0]), 4):
        pairs = {(r[i], r[i+1]) for r in rows}
        if len(pairs) <= 1:
            continue
        result["pairs"] += 1
        scores = {a*b for a, b in pairs}
        if any((2*a)*Fraction(b, 2) != a*b for a, b in pairs):
            raise ValueError("Нарушена инвариантность")
        result["collision"] += len(scores) != len(pairs)
    # При потере u или v это произведение пересчитать нельзя.
    result["missing_factor"] += sum(pos % 4 < 2 for pos in varying(rows))
    return result


def repeat(rows, kind):
    result = Counter()
    for pos in varying(rows):
        tree = plan(rows, pos, (kind, kind))
        reverse = plan(rows[::-1], pos, (kind, kind))
        for i, world in enumerate(rows):
            masked = world[:pos] + (None,) + world[pos+1:]
            ordered = list(trace(tree, masked, pos))
            expected = ordered[-1]
            flipped = list(trace(reverse, masked, pos))
            if [tuple(len(rows)-1-j for j in g[::-1]) for g in flipped] != ordered:
                raise ValueError("Зависимость от порядка каталога")
            result["worlds"] += 1
            for frame in SCALES:
                changed = convert(masked, frame)
                raw = list(trace(tree, changed, pos))[-1]
                restored = convert(changed, frame, back=True)
                if restored != masked or list(trace(tree, restored, pos)) != ordered:
                    raise ValueError("Перенос изменил план")
                result[frame + ".changed"] += raw != expected
                values = possible(rows, raw, pos)
                result[frame + ".wrong"] += len(values) == 1 and world[pos] not in values
                result[frame + ".lost"] += i not in raw
    return result


def by_rank(tree, reference, current, sample, pos, *, same_scope, paired=False):
    """Те же упорядоченные идентификаторы путей и подтверждённая редакция.
    Таблицы содержат прогнозы в старых и новых единицах. Измерение только
    в новых единицах, коэффициент преобразования неизвестен.
    """
    if same_scope is not True or len(reference) != len(current):
        return None
    while tree.bit:
        bit = tree.bit
        if bit.touches(pos):
            raise ValueError("Удалённый столбец запрещён")
        allowed = (bit.left,) if bit.kind == "cut" else (bit.left, bit.right)
        ids = tree.ids
        yes = tree.children[1].ids
        answer = None
        for j in allowed:
            old = group_by(ids, lambda i: reference[i][j])
            new = group_by(ids, lambda i: current[i][j])
            a, b = sorted(old), sorted(new)
            if [old[v] for v in a] != [new[v] for v in b]:
                continue
            for rank, threshold in enumerate(a[:-1]):
                upper = tuple(i for i in ids if reference[i][j] > threshold)
                if upper in (yes, tree.children[0].ids):
                    if sample[j] not in new:
                        return None
                    answer = (sample[j] > b[rank]) == (upper == yes)
                    break
            if answer is not None:
                break
        if answer is None and paired and bit.kind == "link":
            # Таблица калибруется на тех же путях. Вне неё ни одного бита
            # угадывать нельзя, даже если исходный каталог очень мал.
            table = {}
            for i in ids:
                pair = current[i][bit.left], current[i][bit.right]
                table.setdefault(pair, set()).add(i in yes)
            options = table.get((sample[bit.left], sample[bit.right]), set())
            if len(options) == 1:
                answer = next(iter(options))
        if answer is None:
            return None
        tree = tree.children[answer]
    return tree.ids


def transfer(rows, kind):
    result = Counter()
    for pos in varying(rows):
        tree = plan(rows, pos, (kind, kind))
        masked = tuple(row[:pos] + (None,) + row[pos+1:] for row in rows)
        variants = {frame: tuple(convert(row, frame) for row in masked) for frame in SCALES}
        variants["rounded"] = tuple(tuple(x // 100 if x is not None else None for x in row)
                                    for row in masked)
        for i, world in enumerate(masked):
            expected = list(trace(tree, world, pos))[-1]
            result["active" if tree.bit else "idle"] += 1
            for frame, changed in variants.items():
                answer = by_rank(tree, masked, changed, changed[i], pos, same_scope=True)
                if answer is None:
                    result[frame + ".stop"] += 1
                    extra = by_rank(tree, masked, changed, changed[i], pos,
                                    same_scope=True, paired=True)
                    if extra is not None:
                        if extra != expected:
                            raise ValueError("Перенос пары изменил ответ")
                        result[frame + ".rescued"] += 1
                elif answer != expected:
                    raise ValueError("Изменился состав вариантов")
                elif tree.bit:
                    result[frame + ".kept"] += 1
    return result
