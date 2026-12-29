"""R15. Откат только отсева process.narrow при low=0, режим paired."""
from collections import Counter
from dataclasses import replace
from struct import pack, unpack, unpack_from
import zlib

from construction import process


MODES = ("replay", "every4", "snapshot", "lost", "smaller")


def key(group):
    return group.piece, group.axis, group.reverse


def encode(kind, depth, masks):
    """И у снимка, и у разности один формат. Каждый кадр читается отдельно."""
    body = bytearray(pack(">cH", kind, depth))
    for index, mask in sorted(masks.items()):
        if mask:
            size = (mask.bit_length() + 7) // 8
            body.extend(pack(">HH", index, size))
            body.extend(mask.to_bytes(size, "little"))
    payload = zlib.compress(body, 6)
    # При возврате читаем длину с конца стека без таблицы смещений.
    return payload + pack(">I", len(payload)), len(body)


def decode(frame, depth, catalog):
    if not frame or len(frame) < 4 or unpack(">I", frame[-4:])[0] != len(frame) - 4:
        raise ValueError("Кадр отсутствует или оборван")
    try:
        body = zlib.decompress(frame[:-4])
    except zlib.error as exc:
        raise ValueError("Не удалось распаковать кадр") from exc
    if len(body) < 3 or unpack(">H", body[1:3])[0] != depth:
        raise ValueError("Кадр другого шага")
    masks = {}
    offset = 3
    while offset < len(body):
        if len(body) - offset < 4:
            raise ValueError("Оборвана запись группы")
        index, size = unpack_from(">HH", body, offset)
        offset += 4
        if index >= len(catalog) or index in masks or len(body) - offset < size:
            raise ValueError("Запись группы не соответствует каталогу")
        bits = int.from_bytes(body[offset:offset + size], "little")
        if not bits or bits & ~catalog[index].mask:
            raise ValueError("Маска за пределами каталога")
        masks[index] = bits
        offset += size
    return body[:1], masks


class Tape:
    """Каталог полных масок, текущее состояние, журнал ответов и история отката."""

    def __init__(self, mode, n, catalog):
        self.catalog = tuple(catalog)
        self.n, self.mode = n, mode
        self.ids = {key(g): i for i, g in enumerate(self.catalog)}
        if mode not in MODES or n not in (3, 4) or len(self.ids) != len(self.catalog):
            raise ValueError("Неверный режим или каталог")
        header = bytearray(pack(">BH", n, len(self.catalog)))
        for g in self.catalog:
            if g.mask != process.Options.full(g.piece, g.axis).mask:
                raise ValueError("Нужны полные начальные маски")
            op, a, b = g.piece
            header.extend(pack(">cBBB?", op.encode("ascii"), a, b, g.axis, g.reverse))
        self.live = list(self.catalog)
        self.events, self.frames = [], []
        self.cost = Counter(catalog=len(header))

    def masks(self, live):
        return {self.ids[key(g)]: g.mask for g in live}

    def apply(self, live, event, depth):
        if not event or len(event) != self.n + 4:
            raise ValueError("Нет записи наблюдения")
        index, delta, entered, *x = unpack(">Hbb" + "b" * self.n, event)
        if index != depth or delta not in (0, -4) or entered not in (-1, 0, 1):
            raise ValueError("Некорректное наблюдение")
        return process.narrow(live, x, delta, None if entered == -1 else bool(entered), 0)

    def save(self, after, depth):
        if self.mode == "replay" or self.mode == "every4" and (not depth or depth % 4):
            return None
        before = self.masks(self.live)
        candidates = []
        if self.mode != "lost":
            candidates.append(("snapshot", *encode(b"S", depth, before)))
        if self.mode in ("lost", "smaller"):
            surviving = self.masks(after)
            removed = {i: bits ^ surviving.get(i, 0) for i, bits in before.items()}
            self.cost["xor"] += len(before)
            candidates.append(("lost", *encode(b"L", depth, removed)))
        # При равенстве берём снимок. Вторая упаковка не бесплатна.
        kind, frame, raw = min(candidates, key=lambda item: len(item[1]))
        self.cost["raw"] += raw
        self.cost["history"] += len(frame)
        self.cost["encodes"] += len(candidates)
        self.cost["encoded_input"] += sum(size for _, _, size in candidates)
        self.cost["comparisons"] += len(candidates) - 1
        self.cost["lost_frames"] += kind == "lost"
        return frame

    def step(self, x, delta, entered):
        depth = len(self.events)
        if entered is not None and type(entered) is not bool:
            raise ValueError("Нужен бит входа или его отсутствие")
        event = pack(">Hbb" + "b" * self.n, depth, delta, -1 if entered is None else entered, *x)
        after = self.apply(self.live, event, depth)
        frame = self.save(after, depth)
        self.cost.update(events=len(event), steps=1, forward_splits=len(self.live))
        self.frames.append(frame)
        self.events.append(event)
        self.live = after

    def restore(self, depth):
        frame = self.frames[depth]
        kind, masks = decode(frame, depth, self.catalog)
        self.cost.update(decodes=1, frame_reads=len(frame))
        if kind == b"L" and self.mode in ("lost", "smaller"):
            for i, bits in self.masks(self.live).items():
                if masks.get(i, 0) & bits:
                    raise ValueError("Утраченные и живые версии пересекаются")
                masks[i] = masks.get(i, 0) | bits
                self.cost["or"] += 1
        elif kind != b"S" or self.mode == "lost":
            raise ValueError("Неверный способ отката")
        self.cost["loaded_groups"] += len(masks)
        return [replace(self.catalog[i], mask=masks[i]) for i in sorted(masks)]

    def undo(self):
        """Снять один шаг. При отказе состояние и обе истории остаются на месте."""
        target = len(self.events) - 1
        if len(self.frames) != len(self.events):
            raise ValueError("Разрыв истории")
        if target < 0:
            raise ValueError("Уже в начале")
        if self.mode in ("replay", "every4"):
            start = 0 if self.mode == "replay" else target - target % 4
            live = self.restore(start) if start else list(self.catalog)
            for i in range(start, target):
                event = self.events[i]
                after = self.apply(live, event, i)
                self.cost.update(repeats=1, repeat_splits=len(live), event_reads=len(event))
                live = after
        else:
            live = self.restore(target)
        self.live = live
        self.events.pop()
        self.frames.pop()
