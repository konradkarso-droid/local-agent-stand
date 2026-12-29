"""R18. Ограниченная история снимков для обратного разбора отсева R15."""
from collections import Counter
from dataclasses import dataclass, replace
from struct import pack, unpack_from

from construction.research.reversible_steps import Tape, decode, encode


FIXED = tuple(prefix + str(k) for k in (1, 2, 4, 8) for prefix in ("early", "late"))
AUTO = ("age", "full", "blend")


@dataclass(frozen=True)
class Mark:
    start: int
    end: int
    depth: int
    work: int


def benefit(marks, depth, mode, cost):
    """Сколько повторной работы снимки сберегли бы при возврате сейчас."""
    edge = depth + 1
    total = 0
    for m in reversed(marks):
        total += (edge - m.depth) * m.work
        edge = m.depth
        cost["terms"] += 1
    if mode != "full" and marks:
        total += depth * marks[-1].work
    return total


def choose(marks, candidate, excess, mode, p06, cost):
    """Оставить всё как есть или заменить один непрерывный участок стека."""
    scores = {"stay": -benefit(marks, candidate.depth, mode, cost)}
    for first, start in enumerate(marks):
        for last in range(first, len(marks)):
            cost["size_tests"] += 1
            if marks[last].end - start.start >= excess:
                kept = marks[:first] + marks[last+1:] + [candidate]
                scores[first, last] = -benefit(kept, candidate.depth, mode, cost)
                # Удалять ещё больше при том же начале невыгодно.
                break
    cost.update(choices=1, options=len(scores))
    return p06.best_cost(scores, "stay")


class Recorder:
    """Единственная сохраняемая история сверх R15/replay — байты data и prefix."""

    def __init__(self, mode, limit, n, catalog, p06):
        if mode not in ("replay", *FIXED, *AUTO) or type(limit) is not int or limit < 0:
            raise ValueError("Неверный режим или предел истории")
        self.base = Tape("replay", n, catalog)
        self.mode, self.limit, self.p06 = mode, limit, p06
        self.data = bytearray()
        # У режимов с весами вместо глубины два байта на накопленный счётчик.
        self.prefix = bytes(2) if mode in ("full", "blend") and limit >= 2 else b""
        self.cost = Counter(peak=len(self.prefix))

    @property
    def size(self):
        return len(self.data) + len(self.prefix)

    def tail(self, end, cost):
        tag = end - 1 - len(self.prefix)
        if tag < 4:
            raise ValueError("Обрыв истории")
        size = unpack_from(">I", self.data, tag-4)[0]
        depth = self.data[tag]
        work = unpack_from(">H", self.data, tag+1)[0] if self.prefix else depth
        start = tag - size - 4
        if start < 0 or not depth:
            raise ValueError("Нет границы кадра")
        cost["headers"] += 1
        return Mark(start, end, depth, work)

    def marks(self):
        end = len(self.data)
        stack = []
        while end:
            m = self.tail(end, self.cost)
            stack.append(m)
            end = m.start
        return stack[::-1]

    def offer(self, depth):
        """До получения следующего наблюдения. Размер будущего пути не передаётся."""
        if not depth or self.mode == "replay" or self.limit < 2:
            return
        if self.mode in FIXED and depth % int(self.mode[-1]):
            return
        frame, raw = encode(b"S", depth, self.base.masks(self.base.live))
        record = frame + pack(">B", depth) + self.prefix
        width = len(record)
        self.cost.update(encodes=1, encoded_input=raw)
        self.cost["scratch"] = max(self.cost["scratch"], width)
        if width + len(self.prefix) > self.limit:
            self.cost["oversize"] += 1
            return
        excess = self.size + width - self.limit
        if excess > 0:
            if self.mode.startswith("early"):
                return
            marks = self.marks()
            if self.mode.startswith("late"):
                first = 0
                last = next(i for i, m in enumerate(marks) if m.end >= excess)
                self.cost["size_tests"] += last + 1
            else:
                work = int.from_bytes(self.prefix, "big") if self.prefix else depth
                candidate = Mark(0, width, depth, work)
                cut = choose(marks, candidate, excess, self.mode, self.p06, self.cost)
                if cut == "stay":
                    self.cost["kept"] += 1
                    return
                first, last = cut
            self.cost.update(evicted=last-first+1, shifted=len(self.data)-marks[last].end)
            del self.data[marks[first].start:marks[last].end]
        if self.size + width > self.limit:
            raise RuntimeError("Нельзя превысить бюджет даже перед вытеснением")
        self.data.extend(record)
        self.cost.update(writes=1, written=width)
        self.cost["peak"] = max(self.cost["peak"], self.size)

    def step(self, read):
        """Сначала выбираем снимок, только затем получаем одно наблюдение."""
        self.offer(len(self.base.events))
        event = read()
        groups = len(self.base.live)
        self.base.step(*event)
        self.base.frames.clear()  # У replay это единственная пустая ссылка.
        if self.prefix:
            self.prefix = pack(">H", int.from_bytes(self.prefix, "big") + groups)
            self.cost["updates"] += 1
        return self.base.live

    def undo(self, work):
        """Последовательный возврат. Журнал и стек сокращаются после успешной сверки."""
        target = len(self.base.events) - 1
        if target < 0:
            raise ValueError("Уже в начале")
        start = 0
        live = list(self.base.catalog)
        mark = self.tail(len(self.data), work) if self.data else None
        if mark:
            start = mark.depth
            if start > target:
                raise ValueError("Снимок впереди текущего шага")
            frame = self.data[mark.start:mark.end - 1 - len(self.prefix)]
            kind, masks = decode(frame, start, self.base.catalog)
            if kind != b"S":
                raise ValueError("Нужен снимок")
            live = [replace(live[i], mask=bits) for i, bits in sorted(masks.items())]
            work.update(decodes=1, loaded=len(live), frame_reads=mark.end-mark.start)
        for i in range(start, target):
            event = self.base.events[i]
            after = self.base.apply(live, event, i)
            work.update(repeats=1, splits=len(live), event_reads=len(event))
            live = after
        if mark and mark.depth == target:
            del self.data[mark.start:]
        if self.prefix:
            self.prefix = pack(">H", int.from_bytes(self.prefix, "big") - len(live))
            work["updates"] += 1
        self.base.events.pop()
        self.base.live = live
        return live


def signature(catalog, n, limit):
    """Только размеры исходной доски. Для двух каналов признак одинаков."""
    return pack(">HBBI", limit, n, len(catalog), sum(g.mask.bit_count() for g in catalog))


def select(catalog, n, limit, scores, p06):
    """Один выбор перед запуском. Известны только результаты калибровки."""
    price = Counter(features=len(catalog), table_reads=1)
    row = scores.get(signature(catalog, n, limit))
    if row is None:
        return "early4", price
    costs = dict(zip(FIXED, unpack_from(">8I", row), strict=True))
    price.update(choices=1, options=len(costs))
    return p06.best_cost(costs, "early4"), price
