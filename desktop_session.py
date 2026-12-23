"""Одна беседа с JVM-ядром. Переход к отдельной Кузнице возможен лишь до первого вопроса."""

from contextlib import closing
import json
import os
from pathlib import Path
import select
import sqlite3
import subprocess
import sys
import time

import core_setup
import start


def temperature(system=Path("/sys/class")):
    """Учитываем пределы, объявленные самим устройством. Выдуманных порогов нет."""
    def value(path):
        try:
            return int(path.read_text().strip())
        except (ValueError, OSError):
            return None

    known = False
    for sensor in system.glob("hwmon/hwmon*/temp*_input"):
        base = str(sensor)[:-6]
        if any(value(Path(base + suffix)) == 1 for suffix in ("_alarm", "_crit_alarm", "_max_alarm")):
            return "CRITICAL"
        reading = value(sensor)
        if reading is None:
            continue
        for suffix in ("_crit", "_max"):
            limit = value(Path(base + suffix))
            if limit is not None and limit > 0:
                if reading >= limit:
                    return "CRITICAL"
                known = True
    for sensor in system.glob("thermal/thermal_zone*/temp"):
        reading = value(sensor)
        if reading is None:
            continue
        for trip in sensor.parent.glob("trip_point_*_type"):
            try:
                kind = trip.read_text().strip()
            except OSError:
                continue
            limit = value(trip.with_name(trip.name[:-4] + "temp"))
            if kind in ("critical", "hot") and limit is not None and limit > 0:
                if reading >= limit:
                    return "CRITICAL"
                known = True
    return "COMFORT" if known else "WARNING"


class Guard:
    def __init__(self, permitted, show):
        self.permitted = permitted
        self.show = show
        self.zone = None

    def __call__(self):
        if self.zone == "CRITICAL" or not self.permitted():
            return False
        previous = self.zone
        self.zone = temperature()
        if self.zone == "CRITICAL":
            self.show("Обнаружен перегрев. Останавливаю заказ.")
            return False
        if self.zone == "WARNING" and previous != self.zone:
            self.show("Температуру проверить не удалось. Только один короткий заказ после согласия, "
                      "без модели и автоматического повтора.")
        return True


class Coordinator:
    def __init__(self, folder, guard):
        self.guard = guard
        self.pending = None
        self.mode = None
        self.process = subprocess.Popen(core_setup.command(folder, os.environ), cwd=folder,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, bufsize=0)

    def close(self):
        p = self.process
        p.stdin.close()
        try:
            p.wait(timeout=2)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
        finally:
            p.stdout.close()

    def exchange(self, request=None):
        if request is not None:
            data = (json.dumps(request, ensure_ascii=False) + "\n").encode()
            if self.process.stdin.write(data) != len(data):
                raise OSError("Запрос передан не полностью.")
        end = time.monotonic() + 20
        fd = self.process.stdout.fileno()
        data = bytearray()
        while len(data) < 32768:
            if not select.select([fd], [], [], max(0, end - time.monotonic()))[0]:
                raise TimeoutError("Ядро не ответило вовремя.")
            block = os.read(fd, 4096)
            if not block:
                raise EOFError("Ядро завершило работу.")
            data.extend(block)
            if b"\n" in block:
                if not data.endswith(b"\n") or data.count(b"\n") != 1 or len(data) > 32768:
                    break
                row = json.loads(data)
                if isinstance(row, dict):
                    return row
                break
        raise ValueError("Нарушен протокол ядра.")

    def discuss(self, read, show):
        prompt = "Что сделать?"
        for _ in range(5):
            if not self.guard():
                break
            text = read(prompt)
            if not self.guard() or not text or not text.isprintable():
                break
            if text.strip().casefold() in {"отмена", "отмени", "отменить", "не надо", "стоп"}:
                break
            reply = self.exchange(dict(op="turn", text=text))
            op = reply.get("op")
            if op == "mode" and reply.get("mode") in ("program", "repair", "build", "review"):
                self.mode = reply["mode"]
                return True
            if op == "plan":
                show(reply["message"])
                return False
            if op != "question":
                break
            prompt = reply["message"]
        show("Заказ не запущен.")
        return False

    def admit(self, db, key, turn, index, opened, control):
        if self.pending is not None or not self.guard():
            return False
        zone = self.guard.zone
        reply = self.exchange(dict(op="step", key=key, turn=turn, index=index,
                                   open=opened, control=control, confirmed=True,
                                   owner=str(os.geteuid()), zone=zone))
        decision = reply.get("op")
        if (reply.get("turn") != turn or decision not in ("admit", "denied")
                or type(reply.get("risk")) is not int):
            return False
        grant = reply.get("grant")
        if decision == "admit" and not (isinstance(grant, str) and grant):
            return False
        with db.transaction() as cx:
            if not cx.execute("SELECT 1 FROM journal WHERE id=? AND origin='alexander' AND status='running'",
                              (key,)).fetchone():
                return False
            cx.execute("""CREATE TABLE IF NOT EXISTS alexander_steps (
                       order_id TEXT, step INTEGER, turn TEXT, decision TEXT, grant_id TEXT,
                       risk INTEGER, zone TEXT, outcome TEXT, write_decision TEXT,
                       PRIMARY KEY(order_id,step), UNIQUE(order_id,turn))""")
            cx.execute("INSERT INTO alexander_steps VALUES (?,?,?,?,?,?,?,NULL,NULL)",
                       (key, index, turn, decision, grant, reply["risk"], zone))
        if decision == "denied":
            return False
        self.pending = db, key, turn
        return True

    def verify(self, status, opened, control):
        if self.pending is None or not self.guard():
            return False
        db, key, turn = self.pending
        self.pending = None

        def counts(row):
            return {k: row[k] for k in ("total", "kotlin", "python", "both_wrong", "different")
                    if isinstance(row, dict) and type(row.get(k)) is int}

        reply = self.exchange(dict(op="result", turn=turn, status=status,
                                   open=counts(opened), control=counts(control)))
        passed = status == "passed"
        if (reply.get("op") != "verified" or reply.get("turn") != turn
                or reply.get("accepted") is not True or reply.get("passed") is not passed
                or reply.get("write") != ("ALLOW" if passed else "NONE")):
            return False
        with db.transaction() as cx:
            changed = cx.execute("""UPDATE alexander_steps SET outcome=?, write_decision=?
                              WHERE order_id=? AND turn=? AND decision='admit' AND outcome IS NULL
                              AND EXISTS (SELECT 1 FROM journal WHERE id=? AND status='running')""",
                                 (status, reply["write"], key, turn, key))
            return changed.rowcount == 1


def converse(folder, permitted, read, show, session):
    guard = Guard(permitted, show)
    if not guard():
        return dict(status="cancelled")
    core = None
    try:
        if folder:
            try:
                core = Coordinator(Path(folder), guard)
                if core.exchange() != {"op": "ready"}:
                    raise ValueError("Нет подтверждения готовности.")
            except (OSError, EOFError, ValueError) as error:
                if core:
                    core.close()
                    core = None
                show(f"Ядро не подтвердило запуск ({type(error).__name__}).")
        if core is None:
            if not guard():
                return dict(status="cancelled")
            answer = read("Ядро Александра недоступно. Открыть отдельный диалог Кузницы без него? "
                          "Ответь «Да» или «Отмена». Это не разрешает запуск задания.")
            if not guard() or not answer or answer.strip().casefold() != "да":
                return dict(status="cancelled")
            show("Работает отдельная Кузница. Проверка Песочницы и подтверждение плана обязательны.")
        elif not core.discuss(read, show):
            return None
        if core and core.mode == "review":
            import calculator_review
            return calculator_review.review(start.STATE, guard, read, show)
        return session(start.ROOT, Path.cwd(), read, guard, show, coordinator=core)
    finally:
        if core:
            core.close()


def main(folder):
    import alexander_dialogue
    import alexander_session

    def show(message):
        print(message, file=sys.stderr, flush=True)

    try:
        address, permitted, read = alexander_dialogue.terminal_io()
        result = converse(folder, lambda: permitted(address), lambda text: read(text, 300),
                          show, alexander_session.session)
        if result is None:
            return 1
        if result["status"] == "reviewed":
            return 0
        show(alexander_session.explain(result))
        if "path" in result:
            show(result["path"])
        return 0 if result["status"] == "passed" else 1
    except (OSError, EOFError, ValueError, RuntimeError, sqlite3.Error, KeyError, KeyboardInterrupt):
        show("Беседа прервана. Если заказ получил номер, проверь квитанцию. Повтора не будет.")
        return 2
