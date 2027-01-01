"""Сборка переносимых классов Александра из проверенной ревизии agent-mobile."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import start
import forge_setup as forge


# Ядро диалога и инструменты сборки обновляются независимо.
REVISION = "5f21573391f0fce4f975156fcb25edf4c61f2782"
SOURCES = "0f6f6dec39b38028ddc12b4f8e024808a615ffeae0f2c4bc2e6293fe6cbadfb5"
JSON_SHA = "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed"
SRC = "app/src/main/java/com/uroboros"
MODELS = ("gguf_lib/src/main/java", "whisper_lib/src/main/java")
SELECTED = ("tools/brain-jvm", SRC, *MODELS)
ENTRY = "com.uroboros.will.tasks.DesktopAlexanderKt"


def get_json(path):
    # Те же источники и сумма, что в проверке brain-jvm.
    for host in ("maven-central.storage-download.googleapis.com", "repo.maven.apache.org", "repo1.maven.org"):
        url = f"https://{host}/maven2/org/json/json/20240303/json-20240303.jar"
        proc = subprocess.run(["curl", "-q", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                               "--connect-timeout", "10", "--max-time", "50", "-o", str(path), url])
        if proc.returncode == 0 and forge.digest(path) == JSON_SHA:
            return
        path.unlink(missing_ok=True)
    raise RuntimeError("Не удалось получить проверенную библиотеку org.json.")


def assemble(src, out, env, *, planner=False, product=None):
    root = src / SRC
    tools = src / "tools/brain-jvm"
    files = [root / name for name in (tools / "must-compile.txt").read_text(encoding="utf-8").splitlines()
             if name and not name.startswith("#")]
    for folder in MODELS:
        files.extend(p for p in sorted((src / folder).rglob("*.kt"))
                     if "models" in p.parts and "import android" not in p.read_text(encoding="utf-8"))
    entry = "WindowsPlan.kt" if planner else "DesktopAlexander.kt"
    files.extend([tools / "RoomStubs.kt", start.ROOT / entry])
    classes = out / "classes"
    coroutines = Path(env["KOTLIN_HOME"]) / "lib/kotlinx-coroutines-core-jvm.jar"
    cp = os.pathsep.join(map(str, (classes, out / "json.jar", coroutines)))
    subprocess.run(["javac", "-encoding", "UTF-8", "-d", classes, root / "documents/DocumentText.java"],
                   cwd=src, env=env, check=True, timeout=90)
    command = ["kotlinc", "-J-Xmx3g", "-nowarn", "-cp", cp, "-d", classes, *files]
    if planner:
        cp += os.pathsep + str(product)
        # Windows ограничивает длину командной строки. Файл аргументов
        # читает сам JDK. В него попадают только закреплённые пути из Git.
        args = out / "sources.args"
        args.write_text("".join('"' + path.relative_to(src).as_posix() + '"\n'
                                for path in files if path != start.ROOT / entry), encoding="utf-8")
        home = env["KOTLIN_HOME"]
        command = ["java", "-Xmx3g", "-Dfile.encoding=UTF-8", "-cp", str(Path(home) / "lib/*"),
                   "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-kotlin-home", home, "-nowarn",
                   "-cp", cp, "-d", classes, "@" + str(args), start.ROOT / entry,
                   start.ROOT / "DesktopAlexander.kt", start.ROOT / "WindowsChain.kt",
                   start.ROOT / "ForgeQuestions.kt",
                   start.ROOT / "WindowsRules.kt", start.ROOT / "WindowsCalculator.kt",
                   start.ROOT / "WindowsDiscount.kt", start.ROOT / "WindowsExperiment.kt",
                   start.ROOT / "WindowsDelivery.kt", start.ROOT / "WindowsRepair.kt",
                   start.ROOT / "WindowsCycle.kt", start.ROOT / "WindowsJournal.kt", start.ROOT / "WindowsModel.kt",
                   start.ROOT / "WindowsProgress.kt", start.ROOT / "WindowsWorkspace.kt",
                   start.ROOT / "WindowsGlass.kt", start.ROOT / "WindowsStock.kt",
                   start.ROOT / "WindowsMemory.kt", start.ROOT / "WindowsStudy.kt", start.ROOT / "WindowsFalcon.kt"]
    subprocess.run(command, cwd=src, env=env, check=True, timeout=600)
    subprocess.run(["jar", "--create", "--file", out / "alexander.jar", "-C", classes, "."],
                   cwd=src, env=env, check=True, timeout=90)
    shutil.rmtree(classes)


def command(folder, env):
    lib = Path(env["KOTLIN_HOME"]) / "lib"
    cp = ":".join(str(p) for p in (folder / "alexander.jar", folder / "json.jar",
                                    lib / "kotlin-stdlib.jar", lib / "kotlinx-coroutines-core-jvm.jar"))
    return [str(Path(env["JAVA_HOME"]) / "bin/java"), "-Xmx384m", "-Dfile.encoding=UTF-8", "-cp", cp, ENTRY]


def metadata(folder, env):
    return dict(revision=REVISION, code=forge.digest(start.ROOT / "DesktopAlexander.kt"),
                jar=forge.digest(folder / "alexander.jar"), java=env["JAVA_HOME"], kotlin=env["KOTLIN_HOME"])


def verify(folder, env):
    if folder.is_symlink() or any((folder / f).is_symlink() or not (folder / f).is_file()
                                  for f in ("json.jar", "alexander.jar", "installation.json")):
        raise RuntimeError("Неполная установка ядра или ссылка вместо файла.")
    saved = json.loads((folder / "installation.json").read_text())
    if forge.digest(folder / "json.jar") != JSON_SHA or saved != metadata(folder, env):
        raise RuntimeError("Изменилась сборка ядра или её окружение.")
    result = subprocess.run([*command(folder, env), "--check"], cwd=folder, env=env,
                            capture_output=True, timeout=30, check=True)
    if result.stdout.strip() != b"ALEXANDER-1":
        raise RuntimeError("Ядро не подтвердило совместимость со стендом.")


def prepare(install, env):
    name = "alexander-core-" + REVISION[:12] + "-" + forge.digest(start.ROOT / "DesktopAlexander.kt")[:12]
    folder = start.STATE / name
    if folder.exists() or folder.is_symlink():
        verify(folder, env)
        return folder
    if not install:
        raise RuntimeError("Ядро не установлено. Нужна подготовка через --prepare-forge.")
    with tempfile.TemporaryDirectory(dir=start.STATE, prefix="core-setup-") as work:
        src = Path(work) / "sources"
        out = Path(work) / "compiled"
        out.mkdir()
        forge.checkout(src, REVISION, SELECTED)
        forge.verify_sources(src, SOURCES)
        get_json(out / "json.jar")
        assemble(src, out, env)
        (out / "installation.json").write_text(json.dumps(metadata(out, env)))
        verify(out, env)
        out.rename(folder)
    return folder
