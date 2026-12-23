"""Подготовка диалога Кузницы на Linux. Полное ядро Александра ещё переносится."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

import start

REPO = "https://github.com/konradkarso-droid/agent-mobile.git"
REVISION = "daf3c4e32e354d9150e711de00e417176d0221d5"
SOURCES = "9e2109883bb5330ce104b94e6783a6f5a6598ed57c2f3fbd0addc27e37eba889"
DESKTOP = Path("tools/forge/desktop")
SELECTED = (str(DESKTOP), "tools/code-spectrum",
            "app/src/main/java/com/uroboros/util/LexemeSpectrum.kt",
            "app/src/main/java/com/uroboros/util/FragmentContracts.kt")
OUTPUTS = ("forge-spectrum.jar", "mixed.jar", "mixed.so")
VERSION = "1.9.22"
KOTLIN_SHA = "88b39213506532c816ff56348c07bbeefe0c8d18943bffbad11063cf97cac3e6"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def verify_sources(root, expected=None):
    # Проверяем также добавленные файлы в каталогах импорта.
    value = hashlib.sha256()
    if root.is_symlink() or not root.is_dir():
        raise RuntimeError("Отсутствует каталог Кузницы.")
    # Обход по компонентам пути с тем же регистром на Windows и Linux.
    for path in sorted(root.glob("**/*"), key=lambda p: p.relative_to(root).parts):
        relative = path.relative_to(root)
        if path.is_symlink():
            raise RuntimeError("В установке Кузницы обнаружена ссылка.")
        if path.is_dir() or relative.parts[0] == "build":
            continue
        if not path.is_file():
            raise RuntimeError("Необычный файл в установке Кузницы.")
        value.update(relative.as_posix().encode() + b"\0" + bytes.fromhex(digest(path)))
    if value.hexdigest() != (SOURCES if expected is None else expected):
        raise RuntimeError("Состав или содержимое исходников изменились.")


def manifest(root, env):
    build = root / "build"
    if not all((build / f).is_file() for f in OUTPUTS):
        raise RuntimeError("Сборка Кузницы неполна.")
    files = {f: digest(build / f) for f in OUTPUTS}
    return dict(files=files, java=env["JAVA_HOME"], kotlin=env["KOTLIN_HOME"])


def verify_build(root, env):
    verify_sources(root)
    stamp = root / "build" / "installation.json"
    if not stamp.is_file() or json.loads(stamp.read_text()) != manifest(root, env):
        raise RuntimeError("Изменилась сборка Кузницы или путь к её инструментам.")


def checkout(src, revision, selected, *, repo=REPO):
    src.mkdir()
    start.git(src, "init", "-q")
    start.git(src, "fetch", "-q", "--depth=1", repo, revision)
    if start.git(src, "rev-parse", "FETCH_HEAD", capture=True).strip() != revision:
        raise RuntimeError("Git вернул другую версию исходников.")
    start.git(src, "-c", "core.autocrlf=false", "checkout", "-q", "FETCH_HEAD", "--", *selected)
    if os.name == "nt":
        # В Windows pack-файлы бывают только для чтения. Служебный
        # каталог удалит TemporaryDirectory вместе с каталогом сборки.
        (src / ".git").rename(src.parent / "checkout.git")
    else:
        shutil.rmtree(src / ".git")


def install_sources(directory, env):
    if directory.exists() or directory.is_symlink():
        verify_build(directory, env)
        return
    with tempfile.TemporaryDirectory(dir=start.STATE, prefix="forge-setup-") as work:
        src = Path(work) / "sources"
        checkout(src, REVISION, SELECTED)
        verify_sources(src)
        for args in (["tools/code-spectrum/run.sh", "--build-inventory"],
                     [str(DESKTOP / "build-mixed.sh")]):
            subprocess.run(["bash", *args], cwd=src, env=env, check=True)
        (src / "build/installation.json").write_text(json.dumps(manifest(src, env)))
        verify_build(src, env)
        src.rename(directory)


def jdk():
    configured = os.environ.get("JAVA_HOME")
    path = shutil.which("javac")
    if not configured and not path:
        raise RuntimeError("Нужен OpenJDK 17 с javac. Установите openjdk-17-jdk.")
    home = Path(configured).resolve() if configured else Path(path).resolve().parents[1]
    if not all((home / f).is_file() for f in ("bin/java", "bin/javac", "include/jni.h", "lib/server/libjvm.so")):
        raise RuntimeError("Для сборки нужен полный JDK 17. Проверьте JAVA_HOME.")
    if not any(line.startswith('JAVA_VERSION="17.') for line in (home / "release").read_text().splitlines()):
        raise RuntimeError("Укажите JDK 17 в JAVA_HOME.")
    return home


def compiler(install):
    home = start.STATE / ("kotlin-" + VERSION)
    if os.environ.get("KOTLIN_HOME"):
        home = Path(os.environ["KOTLIN_HOME"]).resolve()
    elif not home.exists() and install:
        start.STATE.mkdir(exist_ok=True)
        url = f"https://github.com/JetBrains/kotlin/releases/download/v{VERSION}/kotlin-compiler-{VERSION}.zip"
        with tempfile.TemporaryDirectory(dir=start.STATE, prefix="compiler-") as work:
            package = Path(work) / "compiler.zip"
            subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                            "--retry", "2", "--max-time", "300", "-o", str(package), url], check=True)
            if digest(package) != KOTLIN_SHA:
                raise RuntimeError("Контрольная сумма Kotlin не совпала.")
            with zipfile.ZipFile(package) as archive:
                archive.extractall(work)
            selected = Path(work) / "kotlinc"
            (selected / "bin/kotlinc").chmod(0o755)
            selected.rename(home)
    jars = ("kotlin-compiler", "kotlin-stdlib", "kotlin-reflect", "kotlin-script-runtime",
            "annotations-13.0", "trove4j")
    if not os.access(home / "bin/kotlinc", os.X_OK) or not all(
            (home / "lib" / (jar + ".jar")).is_file() for jar in jars):
        raise RuntimeError(f"Нет Kotlin {VERSION}. Проверьте KOTLIN_HOME или запустите --prepare-forge.")
    return home


def environment(java, kotlin):
    env = dict(os.environ, JAVA_HOME=str(java), KOTLIN_HOME=str(kotlin),
               PATH=os.pathsep.join((str(java / "bin"), str(kotlin / "bin"), os.environ["PATH"])))
    version = subprocess.run([str(kotlin / "bin/kotlinc"), "-version"], env=env, check=True,
                             text=True, capture_output=True, timeout=30)
    if f"kotlinc-jvm {VERSION} " not in version.stderr + version.stdout:
        raise RuntimeError(f"Для Кузницы нужен Kotlin {VERSION}.")
    return env


def isolation(source):
    # Та же проверка, что в локальном режиме. Для Кузницы не нужен движок GGUF.
    result = subprocess.run([sys.executable, "-B", "-c",
                             "from app.model_sandbox import check; import sys; sys.exit(check())"],
                            cwd=source, text=True, capture_output=True, timeout=15)
    if result.returncode:
        raise RuntimeError(result.stderr.strip() or "Нет подтверждения изоляции.")


def launch(*, install, chat):
    print("ПК · диалог с Кузницей. Память и мотивация Александра пока не перенесены.", flush=True)
    from desktop_session import temperature
    if install and temperature() == "CRITICAL":
        print("Обнаружен перегрев. Подготовка и запуск остановлены.", file=sys.stderr)
        return 2
    root = start.STATE / ("forge-" + REVISION)
    failure = []

    def probe(name, action):
        try:
            result = action()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile) as exc:
            print(f"{name} · недоступно · {exc}", file=sys.stderr, flush=True)
            failure.append(name)
            return None
        print(f"{name} · готово", flush=True)
        return result

    source = probe("Исходники Песочницы", lambda: start.prepare(install=install))
    if source:
        probe("Изоляция Bubblewrap", lambda: isolation(source))
    java = probe("JDK 17", jdk)
    kotlin = probe("Kotlin " + VERSION, lambda: compiler(install))
    if java and kotlin:
        env = probe("Совместимость компилятора", lambda: environment(java, kotlin))
        if env and (install or root.exists()):
            probe("Сборка Кузницы " + REVISION[:8],
                  lambda: install_sources(root, env) if install else verify_build(root, env))
        elif env:
            print("Кузница · нужна подготовка")
            failure.append("Кузница")
    else:
        print("Сборка Кузницы · пропущена до подготовки JDK и Kotlin")
    if java and not java.is_relative_to("/usr/lib"):
        print("JDK недоступен в Песочнице. Требуется установка в /usr/lib/jvm.", file=sys.stderr)
        failure.append("JDK")
    if failure:
        print("Заказ не запущен. Устраните указанные причины и повторите проверку.", file=sys.stderr)
        return 2
    import core_setup
    folder = probe("Переносимое ядро Александра", lambda: core_setup.prepare(install, env))
    if not chat:
        if not folder:
            print("Отдельный диалог Кузницы можно подтвердить через --forge.", file=sys.stderr)
            return 2
        print("Компоненты готовы. Для диалога запустите python3 start.py --forge.")
        return 0
    if not (sys.stdin.isatty() and sys.stderr.isatty()):
        print("Для диалога запустите --forge в своём терминале.", file=sys.stderr)
        return 2
    # Текущий каталог нужен для выбора исходников. Исключаем его из поиска модулей.
    code = ("import sys; sys.path[:0]=[sys.argv[2],sys.argv[1]]; "
            "from desktop_session import main; raise SystemExit(main(sys.argv[3]))")
    os.execve(sys.executable, [sys.executable, "-I", "-B", "-S", "-c", code,
                               str(root / DESKTOP), str(start.ROOT), str(folder) if folder else ""], env)
