"""R108. Отдельное вычисление трёх действий в файловом контуре Песочницы."""
import base64
from dataclasses import asdict
from pathlib import Path
import struct
from tempfile import TemporaryDirectory


BATCH = 448
IDLE = '(module (func (export "main")))'
# В одном задании x и три тройки коэффициентов a, b, clip.
# Обмен принимает Base64. Восемь символов A..P передают восемь цифр
# результата от младшей тетрады к старшей без знаковых преобразований.
GUEST = r"""
(module
 (import "env" "call" (func $call (param i32 i32 i32 i32) (result i32)))
 (memory (export "memory") 2 2)
 (data (i32.const 16) "@frame@")
 (data (i32.const 8192) "@jobs@")
 (func (export "main") (local $p i32) (local $v i32) (local $dst i32)
                       (local $j i32) (local $k i32)
   (local.set $p (i32.const 8192))
   (local.set $dst (i32.const @start@))
   (loop $row
     (local.set $v (i32.load (local.get $p)))
     (local.set $p (i32.add (local.get $p) (i32.const 4)))
     (local.set $j (i32.const 3))
     (loop $part
       (local.set $v (i32.add (i32.mul (local.get $v) (i32.load (local.get $p)))
                              (i32.load offset=4 (local.get $p))))
       (if (i32.load offset=8 (local.get $p)) (then
         (if (i32.lt_s (local.get $v) (i32.const 0)) (then (local.set $v (i32.const 0))))
         (if (i32.gt_s (local.get $v) (i32.const 100)) (then (local.set $v (i32.const 100))))))
       (local.set $p (i32.add (local.get $p) (i32.const 12)))
       (br_if $part (local.tee $j (i32.sub (local.get $j) (i32.const 1)))))
     (local.set $k (i32.const 8))
     (loop $digit
       (i32.store8 (local.get $dst) (i32.add (i32.const 65) (i32.and (local.get $v) (i32.const 15))))
       (local.set $dst (i32.add (local.get $dst) (i32.const 1)))
       (local.set $v (i32.shr_u (local.get $v) (i32.const 4)))
       (br_if $digit (local.tee $k (i32.sub (local.get $k) (i32.const 1)))))
     (br_if $row (i32.lt_u (local.get $p) (i32.const @end@))))
   (if (i32.lt_s (call $call (i32.const 8) (i32.const 9) (i32.const 16) (i32.const @size@))
                 (i32.const 1)) (then unreachable))))
"""


def module(data, count):
    from env.exchange import pack_json
    from sandbox.exchange_executor import FRAME_LIMIT
    import wasmtime

    if not 1 <= count <= BATCH or len(data) != 40 * count:
        raise ValueError("Неполный пакет")
    placeholder = "A" * (8 * count)
    frame = struct.pack("<I", FRAME_LIMIT) + pack_json(
        dict(tool="files.write", name="values.bin", offset=0, data=placeholder))
    if len(frame) > FRAME_LIMIT:
        raise ValueError("Слишком большой пакет")

    def escape(raw):
        return "".join(f"\\{b:02x}" for b in raw)

    wat = GUEST.replace("@frame@", escape(frame)).replace("@jobs@", escape(data))
    wat = wat.replace("@start@", str(16 + frame.index(placeholder.encode())))
    wat = wat.replace("@end@", str(8192 + len(data))).replace("@size@", str(len(frame)))
    return bytes(wasmtime.wat2wasm(wat))


def unpack(blob, count):
    digits = base64.b64encode(blob)
    if len(digits) != count * 8 or any(n < 65 or n > 80 for n in digits):
        raise ValueError("Показания оборваны или испорчены")
    result = []
    for pos in range(0, len(digits), 8):
        value = sum((d - 65) << (4 * j) for j, d in enumerate(digits[pos:pos+8]))
        result.append(value if value < 2**31 else value - 2**32)
    return result


def batch(driver, jobs):
    from env.exchange import ExchangeStore
    from sandbox.exchange_executor import ExchangeConfig
    from sandbox.run_session import run_contours
    from verification import exchange_observer
    from verification.observer5 import BROKEN, read_journal

    data = b"".join(struct.pack("<10i", x, *(v for part in path for v in part))
                    for path, x in jobs)
    cfg = asdict(ExchangeConfig(budget=40, gate_price=2, price=7))
    run = run_contours(driver, None, "формулы", {1: module(data, len(jobs)), 2: IDLE},
                       cfg, rounds=1, files={"cases.bin": data}, checker=exchange_observer.check)
    failed = {k: v for k, v in run["laws"].items() if v[0] == BROKEN}
    if (failed or run.get("runs") != [(1, ("завершён", "")), (2, ("завершён", ""))]
            or run["failures"] or run["crashes"]):
        raise ValueError((failed, run.get("runs"), run.get("loads")))
    root = Path(run["workdir"])
    records, error = read_journal(root / "journal5.jsonl")
    calls = [r for r in records if r["kind"] == "инструмент"]
    if error or [(r["tool"], r["name"], r["charge"]) for r in calls] != [("files.write", "values.bin", 4)]:
        raise ValueError("Нет одиночной оплаченной записи")
    store = ExchangeStore(root / "exchange-state", create=False)
    if len(store.inputs) != 1 or store.read_blob(store.inputs[0]["sha256"]) != data:
        raise ValueError("Чужой вход")
    return unpack(store.read_blob(calls[0]["sha256"]), len(jobs))


def observe(requests):
    from sandbox.process5 import Driver

    jobs = list(dict.fromkeys(requests))
    out = {}
    with TemporaryDirectory() as work:
        driver = Driver(Path(work), kind="exchange")
        try:
            for i in range(0, len(jobs), BATCH):
                part = jobs[i:i+BATCH]
                out.update(zip(part, batch(driver, part), strict=True))
        finally:
            driver.close()
    return out


if __name__ == "__main__":
    sample = ((1, 0, 0), (1, 0, 0), (1, 0, 0))
    cases = [(sample, n) for n in (-2**31, -1, 0, 100, 2**31-1)]
    if list(observe(cases).values()) != [x for _, x in cases]:
        raise ValueError("Не пройдена проверка границ Int")
    print("Int OK")
