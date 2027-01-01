#!/usr/bin/env python3
"""Prepare the pinned desktop Sandbox and open its local browser UI."""

import argparse
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
STATE = ROOT / ".stand"
CHECKOUT = STATE / "Sandbox"
UPSTREAM = "https://github.com/konradkarso-droid/Sandbox.git"
# Часовой учитывает завершение файлового контура. Прежние установки сохраняются.
REVISION = "e6eb243df40ed0c2d3944f45d0a32e591c12a1b1"
TARGET_REVISION = "7457adb86e58dcbf7dca7cba5befa1f97f06236d"
CYCLE_REVISION = "6962a28a2d698b0594d946f7b90ed0e5925dc3e5"
ATTEMPT_REVISION = "1b741642c2aea5a02e33148379a8ddc12a362c83"
ORDER_REVISION = "3c6495c1bb796bd0d3bc98a0f4e8b503d3f975d3"
MISSED_REVISION = "d4d91bf82a56a05f565c84771d8af1bab1f556b9"
DISPLAY_REVISION = "2921f477128af9d0484a35f0fd3c26962b43012e"
SESSION_REVISION = "04bda1430df6f60230a78584a9f5a5ac0639bdf8"
INBOUND_REVISION = "c9b6e1001f5e7f5255969930fe6d5caa37516eba"
LEGACY_REVISION = "eff731c6aa18f601dc97bdb373b2f96d2999c8e0"
PATCH = ROOT / "sandbox-stand.patch"
CHAT_PATCH = ROOT / "sandbox-chat.patch"


def git(checkout, *args, capture=False):
    return subprocess.run(
        ["git", "-C", str(checkout), *args],
        check=True, capture_output=capture, text=True,
    ).stdout


def prepare(*, install=True):
    if not CHECKOUT.exists():
        if not install:
            raise RuntimeError("Нужна подготовка. Запустите python3 start.py --prepare-forge.")
        STATE.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="prepare-", dir=STATE) as staging:
            incoming = Path(staging) / "Sandbox"
            incoming.mkdir()
            git(incoming, "init", "-q")
            git(incoming, "fetch", "-q", "--depth=1", UPSTREAM, REVISION)
            git(incoming, "checkout", "-q", "--detach", "FETCH_HEAD")
            if git(incoming, "rev-parse", "HEAD", capture=True).strip() != REVISION:
                raise RuntimeError("Git вернул другую ревизию Sandbox.")
            git(incoming, "apply", "--index", str(PATCH))
            incoming.rename(CHECKOUT)

    head = git(CHECKOUT, "rev-parse", "HEAD", capture=True).strip()
    if head == LEGACY_REVISION:
        print("Прежняя установка Sandbox без часового. Для нового экрана подготовьте стенд в отдельной папке.",
              file=sys.stderr)
    elif head == INBOUND_REVISION:
        print("Установлен Часовой только для входа. Привязка согласия к сеансу ещё не подключена. "
              "Для обновления подготовьте стенд в отдельной папке.", file=sys.stderr)
    elif head == SESSION_REVISION:
        print("Согласие на выдачу привязано к сеансу. На экране ещё нет результата сверки каждой заявки. "
              "Для нового экрана подготовьте стенд в отдельной папке.", file=sys.stderr)
    elif head == DISPLAY_REVISION:
        print("При пропуске наблюдения Часовой может показывать результат предыдущей сверки. "
              "Для обновления подготовьте стенд в отдельной папке.", file=sys.stderr)
    elif head == MISSED_REVISION:
        print("При повторном открытии папки запоздалый ответ может вернуть на экран прежнюю сверку. "
              "Для обновления подготовьте стенд в отдельной папке.", file=sys.stderr)
    elif head == ORDER_REVISION:
        print("При временной потере журнала Часовой может показать результат прошлой попытки скачивания. "
              "Для обновления подготовьте стенд в отдельной папке.", file=sys.stderr)
    elif head == ATTEMPT_REVISION:
        print("Прогноз Часового может учитывать другие задачи и адресатов. "
              "При смене прогона возможна устаревшая сверка. Для обновления подготовьте стенд в отдельной папке.",
              file=sys.stderr)
    elif head == CYCLE_REVISION:
        print("Прогноз Часового может учитывать другие файлы той же задачи. "
              "Для обновления подготовьте стенд в отдельной папке.", file=sys.stderr)
    elif head == TARGET_REVISION:
        print("Прогноз Часового может учитывать прерванные запуски файлового контура. "
              "Для обновления подготовьте стенд в отдельной папке.", file=sys.stderr)
    elif head != REVISION:
        raise RuntimeError("Рабочая копия Sandbox изменилась. Сохраните данные перед переустановкой.")
    if (git(CHECKOUT, "diff", "--name-only", capture=True).strip()
            or git(CHECKOUT, "ls-files", "--others", "--exclude-standard", capture=True).strip()):
        raise RuntimeError("В рабочей копии Sandbox есть изменения вне установочного патча.")
    git(CHECKOUT, "apply", "--reverse", "--check", "--index", str(PATCH), capture=True)
    expected = set(git(CHECKOUT, "apply", "--numstat", str(PATCH), capture=True)
                   .strip().splitlines())
    staged = set(git(CHECKOUT, "diff", "--cached", "--numstat", capture=True)
                 .strip().splitlines())
    # Старые установки содержат только основной патч. Сначала проверяем его
    # и отсутствие чужих изменений. Проверка без установки ничего не пишет.
    if staged == expected:
        if not install:
            return CHECKOUT / "prostranstvo"
        git(CHECKOUT, "apply", "--index", str(CHAT_PATCH))
    else:
        expected.update(git(CHECKOUT, "apply", "--numstat", str(CHAT_PATCH), capture=True)
                        .strip().splitlines())
        if staged != expected:
            raise RuntimeError("Рабочая копия Sandbox содержит другие установочные изменения.")
    git(CHECKOUT, "apply", "--reverse", "--check", "--index", str(CHAT_PATCH), capture=True)
    return CHECKOUT / "prostranstvo"


def check_host(source):
    for command in ("bwrap", "cmake", "c++", "patch"):
        if shutil.which(command) is None:
            raise RuntimeError(f"Нужна команда {command}. Установите зависимости из README.md.")
    # Use the same namespace probe that Sandbox runs before loading a model.
    code = ("from app.model_sandbox import check;"
            "import sys;"
            "error=check();"
            "sys.exit(error if error is not None else 0)")
    result = subprocess.run(
        [sys.executable, "-c", code], cwd=source, capture_output=True, text=True, timeout=10,
    )
    if result.returncode:
        raise RuntimeError(
            f"Не удалось создать изоляцию Sandbox: {result.stderr.strip()}\n"
            "Используйте Linux с доступными пространствами имён. Загрузка модели остановлена."
        )


def main():
    parser = argparse.ArgumentParser(description="Стенд локальной GGUF-модели и Кузницы")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--prepare", action="store_true", help="подготовить закреплённый код Sandbox")
    modes.add_argument("--check-host", action="store_true", help="проверить зависимости и изоляцию без модели")
    modes.add_argument("--receipt", metavar="ID", help="прочитать квитанцию заказа без повторного запуска")
    modes.add_argument("--forge", action="store_true", help="подготовить Кузницу и начать диалог")
    modes.add_argument("--prepare-forge", action="store_true", help="подготовить Кузницу без заказа")
    modes.add_argument("--check-forge", action="store_true", help="проверить компоненты Кузницы без скачивания")
    parser.add_argument("--no-browser", action="store_true", help="показать адрес в терминале")
    args = parser.parse_args()

    try:
        if args.receipt is not None:
            import receipt
            return receipt.show(STATE, args.receipt)
        if sys.platform != "linux" or platform.machine() != "x86_64":
            raise RuntimeError("Этот установочный комплект рассчитан на Linux x86-64.")
        if sys.version_info < (3, 11):
            raise RuntimeError("Нужен Python 3.11 или новее.")
        if args.forge or args.prepare_forge or args.check_forge:
            import forge_setup
            return forge_setup.launch(install=not args.check_forge, chat=args.forge)
        source = prepare()
        if args.prepare:
            print(f"Подготовлена Sandbox {git(CHECKOUT, 'rev-parse', 'HEAD', capture=True).strip()}.")
            return 0
        check_host(source)
        if args.check_host:
            print("Системные зависимости и изоляция загрузчика доступны.")
            return 0
        launch = [sys.executable, str(source / "start.py"), "--local"]
        if args.no_browser:
            launch.append("--no-browser")
        os.execv(sys.executable, launch)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr.rstrip(), file=sys.stderr)
        print(f"Стенд: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
