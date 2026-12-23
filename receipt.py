"""Чтение локального итога без установки, исполнения или повторной выдачи заказа."""
from contextlib import closing
import re
import sqlite3


def show(state, key):
    if not re.fullmatch("alexander-[0-9a-f]{32}", key):
        print("Проверьте номер заказа Александра.")
        return 2
    path = state / "journal.sqlite3"
    if path.is_symlink() or not path.is_file():
        print("Журнал недоступен.")
        return 2
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            row = db.execute("SELECT status FROM journal WHERE id=? AND origin='alexander'", (key,)).fetchone()
            if row is None:
                print("Такого заказа Александра нет в журнале.")
                return 2
            steps = []
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='alexander_steps'").fetchone():
                steps = db.execute("""SELECT step,decision,zone,outcome,write_decision FROM alexander_steps
                                      WHERE order_id=? ORDER BY step""", (key,)).fetchall()
    except sqlite3.Error:
        print("Квитанцию прочитать не удалось.")
        return 2
    status = row[0] if row[0] != "running" else "unknown"
    print(f"Заказ {key} · {status}")
    for index, decision, zone, outcome, write in steps:
        print(f"Шаг {index+1} · {decision} · {zone} · {outcome or 'unknown'} · запись {write or '—'}")
    if status == "passed":
        archive = state / key / "result.zip"
        if archive.parent.is_symlink() or archive.is_symlink() or not archive.is_file():
            print("В журнале есть успех, но архив недоступен.")
            return 2
        print(archive)
    elif status == "unknown":
        print("Завершение не подтверждено. Повторного запуска нет.")
    return 0
