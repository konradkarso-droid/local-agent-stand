"""Предварительный перенос словаря R129. Старые биты сохраняют смысл до выбора маски."""
from dataclasses import replace
from hashlib import sha256

from construction.research.joint125 import Symbol, cost
from construction.research.record120 import Helper, Mark
from construction.research.storage134 import describe_plans, fields, load
from construction.research.translate131 import link


def question(q, positions, stages):
    if type(q) is int:
        return q  # внешний x
    if isinstance(q, Mark):
        return Mark(positions[q.pos], q.cuts)
    if isinstance(q, Helper):
        stage, value = divmod(q.question, 4)
        if value == 3:
            # Полный номер может требовать изменения разрядности.
            # Без отдельного кодека разрешена только тождественная нумерация.
            if any(k != v for k, v in stages[stage].items()):
                raise ValueError("Изменилась прямая нумерация помощников")
            return q
        return Helper(4 * stage + stages[stage][value])
    if not isinstance(q, Symbol):
        raise ValueError("Неизвестный вопрос")
    if q.source == "trace":
        return replace(q, positions=tuple(positions[p] for p in q.positions))
    if q.source != "plan":
        raise ValueError("Другой канал")
    # Сохраняем порядок строк букв и их номера. Меняются только имена помощников.
    table = tuple(tuple(stages[p][v] for p, v in zip(q.positions, row, strict=True))
                  for row in q.alphabet)
    return replace(q, alphabet=table)


def port(old, new, expected):
    match = link(old, new, expected)
    if match is None:
        raise ValueError("Нет проверенного соответствия")
    stages = tuple({old.labels[i][s]: new.labels[j][s] for i, j in enumerate(match.paths)}
                   for s in range(3))
    moved = {}
    for q in fields(old.plan):
        r = question(q, match.slots, stages)
        if old.column(q) != tuple(new.column(r)[j] for j in match.paths):
            raise ValueError("Изменились значения вопроса")
        moved[q] = r
    plan = {}
    for (k, ids), pair in old.plan.items():
        mask = tuple(sorted(match.slots[p] for p in old.masks[k]))
        key = new.masks.index(mask), tuple(sorted(match.paths[i] for i in ids))
        if key in plan:
            raise ValueError("Слияние групп")
        plan[key] = tuple(moved[q] for q in pair)
    if plan.keys() != new.plan.keys() or cost(plan) != cost(old.plan):
        raise ValueError("Изменились условия чтения")
    # Формат R134 хранит назначение в порядке групп целевого каталога.
    return {key: plan[key] for key in new.plan}


def registration(revision, source, plan):
    """Идентификатор исторической схемы в доверенном реестре владельца."""
    if len(source) != 32:
        raise ValueError("Нет исходного каталога")
    return sha256(b"R135/old/" + revision.encode() + source + describe_plans(plan)).digest()


def binding(origin, revision, target):
    if len(origin) != 32 or len(target) != 32:
        raise ValueError("Нужны два идентификатора")
    return sha256(b"R135/new/" + revision.encode() + origin + target).digest()


def read_history(packet, expected, revision, target, groups, shared=None):
    """Для встроенной таблицы не нужны исходный каталог и исходная схема."""
    if packet[:32] != expected:
        raise ValueError("Другой источник")
    return load(packet[32:], binding(expected, revision, target), groups, shared)
