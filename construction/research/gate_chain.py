"""R15. Локальная модель с одним пакетом, без транспорта и внешних эффектов."""
from collections import Counter
from dataclasses import dataclass


@dataclass(frozen=True)
class Packet:
    number: int
    payload: bytes


class Receiver:
    """Условный получатель. Действие и запись квитанции здесь неделимы."""

    def __init__(self):
        self.receipts = {}
        self.actions = 0
        self.available = True

    def execute(self, packet):
        if not self.available:
            return
        if packet.number in self.receipts:
            if self.receipts[packet.number] != packet:
                raise ValueError("Номер занят другой командой")
            return
        self.actions += 1
        self.receipts[packet.number] = packet

    def receipt(self, number):
        return self.receipts.get(number) if self.available else None


class Chain:
    """Позиция 0 — источник, последняя позиция — буфер перед выдачей."""

    def __init__(self, mode, hops, packet, receiver):
        if mode not in ("replay", "snapshot", "lost") or hops < 1:
            raise ValueError("Неверная цепочка")
        self.mode, self.hops = mode, hops
        self.packet, self.receiver = packet, receiver
        self.pos = 0
        self.slots = bytearray([1] + [0] * hops)
        self.frames = []
        self.cost = Counter()
        self.status = "local"
        self.record_available = True

    def _move(self, offset):
        src, dst = self.pos, self.pos + offset
        if not 0 <= dst <= self.hops or not self.slots[src] or self.slots[dst]:
            raise ValueError("Нельзя переместить пакет")
        self.slots[src], self.slots[dst] = 0, 1
        self.pos = dst

    def forward(self, cut=None):
        if not self.record_available or self.status != "local" or self.pos == cut:
            return False
        frame = bytes(self.slots) if self.mode == "snapshot" else None
        self._move(1)
        if frame:
            self.frames.append(frame)
            self.cost["history"] += len(frame)
        self.cost["forward"] += 1
        return True

    def undo(self):
        if not self.record_available or self.status != "local" or self.pos == 0:
            return False
        target = self.pos - 1
        if self.mode == "snapshot":
            self.slots[:] = self.frames.pop()
            self.pos = target
            self.cost["restored_slots"] += len(self.slots)
        elif self.mode == "replay":
            self.slots[:] = bytes([1]) + bytes(self.hops)
            self.pos = 0
            self.cost["reset_slots"] += len(self.slots)
            for _ in range(target):
                self._move(1)
                self.cost["repeats"] += 1
        else:
            # При единственном пакете, фиксированном маршруте и пустом
            # приёмном буфере потерь нет. Инверсия — один обратный переход.
            self._move(-1)
            self.cost["inverse"] += 1
        return True

    def issue(self, packet, fault=None):
        if not self.record_available:
            return "blocked"
        if packet != self.packet:
            raise ValueError("Подмена пакета")
        if self.status != "local" or self.pos != self.hops:
            return self.status
        if fault not in (None, "before", "after"):
            raise ValueError("Неизвестный отказ")
        # Моделируем стойкую запись намерения ДО возможного внешнего эффекта.
        self.status = "unknown"
        if fault == "before":
            return self.status
        self.cost["sent"] += 1
        self.receiver.execute(self.packet)
        return self.status if fault == "after" else self.reconcile()

    def reconcile(self):
        if not self.record_available:
            return "blocked"
        if self.status == "unknown":
            self.cost["lookups"] += 1
            if self.receiver.receipt(self.packet.number) == self.packet:
                self.status = "confirmed"
        return self.status


def gates(hops):
    packet = Packet(7, b"example")
    results = {}
    for mode in ("replay", "snapshot", "lost"):
        chain = Chain(mode, hops, packet, Receiver())
        for cut in range(hops):
            if chain.forward(cut) or chain.issue(packet) != "local" or not chain.forward():
                raise RuntimeError("Выдача при обрыве в цепочке")
        for target in reversed(range(hops)):
            correct = bytes(target) + b"\x01" + bytes(hops - target)
            if not chain.undo() or chain.pos != target or chain.slots != correct:
                raise RuntimeError("Неверный откат буферов")
        results[mode] = chain.cost

    for fault in ("before", "after"):
        receiver = Receiver()
        chain = Chain("lost", hops, packet, receiver)
        for _ in range(hops):
            chain.forward()
        status = chain.issue(packet, fault)
        if status != "unknown" or chain.issue(packet) != status or chain.undo():
            raise RuntimeError("Повторная выдача или откат после намерения")
        receiver.available = False
        if chain.reconcile() != "unknown":
            raise RuntimeError("Подтверждение без квитанции")
        receiver.available = True
        final = chain.reconcile()
        if (receiver.actions, final) != ((0, "unknown") if fault == "before" else (1, "confirmed")):
            raise RuntimeError("Неверная развязка после обрыва")
        results[fault] = dict(chain.cost, first=status, final=final, actions=receiver.actions)
    return results
