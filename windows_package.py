"""Сборка автономного окна Кузницы с JDK 17. Архитектуру пакета определяет ОС сборки."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import sys
import zipfile

import recovery
import windows_product
import core_setup
import forge_setup as forge
import start

MAIN = "com.uroboros.will.tasks.WindowsPlanKt"
MODULES = "java.desktop,java.logging,java.management,java.naming,java.sql,jdk.charsets,jdk.unsupported"


BOUNDARY = "1a6c633b83473b907f050ec3365732673de66c17"
BOUNDARY_FILES = "177a659997e89e31ff3e7c91431a1d126d7e3e5d753fb3003a90be2f37db487b"


def check_probes(root, kotlin, env, jars):
    # Отдельный модуль видит внутренние типы досок, но в образ не попадёт.
    probe = root / "probe.jar"
    core = jars / "alexander.jar"
    cp = os.pathsep.join(str(jars / name) for name in
                         ("alexander.jar", "product.jar", "rules.jar", "json.jar", "kotlin-stdlib.jar",
                          "kotlinx-coroutines-core-jvm.jar"))
    # До графического запуска проверяем тот же сценарий в консоли.
    # При ошибке увидим строку Kotlin, даже если Windows ждёт закрытия окна.
    subprocess.run(["java", "-Xmx384m", "-Dfile.encoding=UTF-8",
                    f"-Dalexander.core={core_setup.REVISION}", "-cp", cp, MAIN, "--check"],
                   cwd=root, env=env, check=True, timeout=60)
    subprocess.run(["java", "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", str(kotlin / "lib/*"),
                    "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-kotlin-home", kotlin,
                    "-Xfriend-paths=" + str(core), "-cp", cp, "-d", probe,
                    start.ROOT / "tests/HistoryProbe.kt", start.ROOT / "tests/StockProbe.kt",
                    start.ROOT / "tests/JoinedProbe.kt",
                    start.ROOT / "tests/WindowsProbe.kt", start.ROOT / "tests/WindowsRevision.kt",
                    start.ROOT / "tests/WindowsSpectrum.kt", start.ROOT / "tests/ExperimentProbe.kt",
                    start.ROOT / "communication/Receipt.kt", start.ROOT / "communication/OrderProbe.kt"],
                   env=env, check=True, timeout=120)
    subprocess.run(["java", "-Xmx384m", "-Dfile.encoding=UTF-8", "-cp", cp + os.pathsep + str(probe),
                    "com.uroboros.will.tasks.WindowsProbeKt", root], env=env, check=True, timeout=90)
    subprocess.run(["java", "-Xmx128m", "-cp", cp + os.pathsep + str(probe),
                    "com.uroboros.will.tasks.OrderProbeKt"], env=env, check=True, timeout=30)
    subprocess.run(["java", "-Xmx384m", "-Dfile.encoding=UTF-8", "-Djava.awt.headless=true",
                    "-cp", cp + os.pathsep + str(probe), "com.uroboros.will.tasks.JoinedProbeKt", root],
                   env=env, check=True, timeout=60)
    stock_restart(root / "stock-probe/Moved stock", probe, env)


def stock_restart(folder, probe, env):
    # Обе JVM читают классы именно из выданной программы. Вторая
    # открывает записи первой. У них нет доступа к классам стенда через classpath.
    app = folder / ("app" if os.name == "nt" else "lib/app")
    cp = os.pathsep.join(map(str, (app / "product.jar", app / "kotlin-stdlib.jar", probe)))
    for step in ("write", "reopen"):
        subprocess.run(["java", "-Xmx128m", "-Djava.awt.headless=true", "-Dfile.encoding=UTF-8",
                        "-cp", cp, "com.uroboros.will.tasks.StockProbeKt", step],
                       env=env, check=True, timeout=45)


def catalogue(root, jar, local=None):
    # The Linux setup and this package use exactly the same verified Forge sources.
    stage = root / "rules"
    stage.mkdir()
    src = stage / "source"
    if local is None:
        forge.checkout(src, forge.REVISION, forge.SELECTED)
    else:
        src = local / "forge"
    forge.verify_sources(src)
    subprocess.run([sys.executable, "-I", "-B", "-S", start.ROOT / "windows_catalogue.py", src, jar],
                   check=True, timeout=60)
    return src


def sandbox(root, jar, local=None, cache=None):
    stage = root / "boundary"
    stage.mkdir()
    src = stage / "source"
    if local is None:
        forge.checkout(src, BOUNDARY, ("LICENSE", "NOTICE", "prostranstvo/portable"), repo=start.UPSTREAM)
    else:
        src = local / "sandbox"
    forge.verify_sources(src, BOUNDARY_FILES)
    image = stage / "image"
    if local is None:
        command = [src / "prostranstvo/portable/package.py", image, "--with-falcon"]
    else:
        command = [start.ROOT / "recovery_native.py", src, cache, image]
    subprocess.run([sys.executable, "-I", "-B", "-S", *command], check=True, timeout=600)
    # The JAR pins portable/engine.sha256. The broker verifies each engine DLL during
    # staging for Falcon only. Arithmetic jobs never load or copy accelerator libraries.
    for name in ("probe.dll", "llama.dll", "ggml-cuda.dll", "cudart64_12.dll"):
        if not (image / "engine" / name).is_file():
            raise RuntimeError("Неполный комплект для пробы Falcon")
    # Exercise the production entry without user weights or a device requirement.
    # A missing card or driver must block immediately. On an RTX, a changed GGUF must block.
    changed = stage / "changed.gguf"
    changed.write_bytes(b"GGUF" + bytes(20))
    request = json.dumps(["FALCON1", str(changed.resolve()), 24, "0" * 64]).encode("ascii")
    denied = subprocess.run([image / "runtime/python.exe", "-I", "-B", "-S",
                             image / "portable/broker.py", "--falcon"],
                            input=request, capture_output=True, timeout=30)
    if denied.returncode != 2 or denied.stdout.strip() not in {
            b"BLOCKED DRIVER", b"BLOCKED CARD", b"BLOCKED HEAT", b"BLOCKED FILE"}:
        raise RuntimeError("Отказ для неподтверждённой модели не прошёл проверку.")
    # Fixed local reader is covered by the same manifest as the embedded interpreter.
    shutil.copyfile(start.ROOT / "windows_memory.py", image / "windows_memory.py")
    subprocess.run([sys.executable, "-B", start.ROOT / "tests/test_windows_memory.py",
                    image / "runtime/python.exe", image / "windows_memory.py"], check=True, timeout=90)
    entries = "".join(f"{forge.digest(p)}  {p.relative_to(image).as_posix()}\n"
                      for p in sorted(image.rglob("*")) if p.is_file() and p.parent != image / "engine")
    with zipfile.ZipFile(jar, "a") as archive:
        archive.writestr("sandbox.sha256", entries.encode("utf-8"))
    return image


def check_model_contract(root, kotlin, env, jars):
    # Проверяем классы именно из поставляемых JAR. Исполнитель с заданными
    # ответами собирается отдельно и не попадает в каталог приложения.
    probe = root / "model-test.jar"
    cp = os.pathsep.join(str(p) for p in sorted(jars.glob("*.jar")))
    subprocess.run(["java", "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", str(kotlin / "lib/*"),
                    "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-kotlin-home", kotlin,
                    "-cp", cp + os.pathsep + str(kotlin / "lib/kotlin-compiler.jar"), "-d", probe,
                    start.ROOT / "tests/PortableModel.kt", start.ROOT / "tests/PortableTasks.kt",
                    start.ROOT / "construction/CatalogueProbe.kt"],
                   env=env, check=True, timeout=120)
    subprocess.run(["java", "-Xmx384m", "-Dfile.encoding=UTF-8", "-cp", cp + os.pathsep + str(probe),
                    "checks.PortableModelKt"], env=env, check=True, timeout=30)
    # Компилятор есть только на машине сборки. Проверочные JAR остаются за пределами образа.
    test_cp = os.pathsep.join((cp, str(probe), str(kotlin / "lib/*")))
    subprocess.run(["java", "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", test_cp,
                    "checks.PortableTasksKt", kotlin, root], env=env, check=True, timeout=120)
    return cp + os.pathsep + str(probe)


def build(offline=None, *, check_only=False):
    if offline is not None:
        offline = offline.resolve(strict=True)
        if not check_only and os.name == "nt" and not (offline / "native").is_dir():
            raise ValueError("Нет материалов native для Windows. Для проверки ядра укажите --check-only.")
    start.STATE.mkdir(exist_ok=True)
    jdk = Path(os.environ["JAVA_HOME"]).resolve(strict=True)
    if not any(line.startswith('JAVA_VERSION="17.') for line in (jdk / "release").read_text().splitlines()):
        raise RuntimeError("Нужен JDK 17 со средством jpackage.")
    with tempfile.TemporaryDirectory(dir=start.STATE, prefix="plan-") as work:
        root = Path(work)
        out = root / "build"
        out.mkdir()
        local = None
        if offline is None:
            kotlin = forge.compiler(True)
            src = root / "sources"
            forge.checkout(src, core_setup.REVISION, core_setup.SELECTED)
            forge.verify_sources(src, core_setup.SOURCES)
            core_setup.get_json(out / "json.jar")
        else:
            local = root / "inputs"
            kotlin = recovery.stage(offline, local, BOUNDARY_FILES)
            src = local / "core"
            (local / "json.jar").rename(out / "json.jar")
        env = dict(os.environ, KOTLIN_HOME=str(kotlin), PATH=str(jdk / "bin") + os.pathsep + os.environ["PATH"])
        catalogue_src = catalogue(root, root / "rules.jar", local)
        product = windows_product.compile_product(root, kotlin, env)
        core_setup.assemble(src, out, env, planner=True, product=product)
        jars = root / "lib"
        jars.mkdir()
        for jar in (out / "alexander.jar", out / "json.jar", kotlin / "lib/kotlin-stdlib.jar",
                    kotlin / "lib/kotlinx-coroutines-core-jvm.jar"):
            shutil.copyfile(jar, jars / jar.name)
        shutil.copyfile(root / "rules.jar", jars / "rules.jar")
        shutil.copyfile(product, jars / "product.jar")
        windows_product.bundle(root, jars / "alexander.jar", kotlin, env)
        check_probes(root, kotlin, env, jars)
        probe_cp = check_model_contract(root, kotlin, env, jars)
        if check_only:
            return "Проверены ядро, Кузница и тестовый исполнитель. Образ и GPU не проверялись."
        cache = offline / "native" if offline is not None else None
        isolated = sandbox(root, jars / "alexander.jar", local, cache) if os.name == "nt" else None
        subprocess.run(["jpackage", "--type", "app-image", "--name", "Alexander",
                        "--app-version", "1.0.0", "--input", jars, "--dest", root / "image",
                        "--main-jar", "alexander.jar", "--main-class", MAIN,
                        "--add-modules", MODULES, "--java-options", "-Dfile.encoding=UTF-8",
                        "--java-options", f"-Dalexander.core={core_setup.REVISION}",
                        "--java-options", "-Xmx384m"], env=env, check=True, timeout=180)
        package = root / "image" / "Alexander"
        exe = package / ("Alexander.exe" if os.name == "nt" else "bin/Alexander")
        if isolated:
            isolated.rename(package / "app/sandbox")
        for file in ("LICENSE", "NOTICE", "WINDOWS.md"):
            shutil.copyfile(start.ROOT / file, package / file)
        shutil.copytree(kotlin / "license", package / "kotlin-license")
        (package / "source.txt").write_text(
            f"https://github.com/konradkarso-droid/agent-mobile/tree/{core_setup.REVISION}\n"
            "https://github.com/konradkarso-droid/local-agent-stand\n"
            f"https://github.com/konradkarso-droid/Sandbox/tree/{BOUNDARY}\n"
            "https://github.com/stleary/JSON-java/tree/20240303\n"
            "https://github.com/adoptium/temurin17-binaries/releases\n", encoding="utf-8")
        # Проверяем тот же запускатель и мини-среду, которые поедут в архив.
        subprocess.run([exe, "--check"], cwd=package, check=True, timeout=60)
        if isolated:
            probe = [exe, "--check-chain"]
            subprocess.run(probe, cwd=package, check=True, timeout=70)
            worker = package / "app/sandbox/portable/chain.py"
            original = worker.read_bytes()
            try:
                # Harmless, executable Python. Only the integrity check should stop it.
                worker.write_bytes(original + b"\n# changed\n")
                if subprocess.run(probe, cwd=package, timeout=70).returncode != 3:
                    raise RuntimeError("Установка с изменённым файлом не отклонена при проверке целостности.")
            finally:
                worker.write_bytes(original)
            subprocess.run(probe, cwd=package, check=True, timeout=70)
            # Проверка всего условного плана с тем же каталогом и изолированным
            # обработчиком. В приложение попадает только штатный product.jar.
            subprocess.run([sys.executable, "-I", "-B", "-S", "-X", "utf8",
                            start.ROOT / "tests/accept_plan.py", catalogue_src, probe_cp,
                            package / "app/sandbox"], env=env, check=True, timeout=360)
            proof = root / "proof"
            proof.mkdir()
            subprocess.run([exe, "--check-calculator", proof], cwd=package, check=True, timeout=110)
            subprocess.run([exe, "--check-stock", proof], cwd=package, check=True, timeout=80)
            (stock,) = proof.glob("StockJournal-*")
            if not (stock / "sources.zip").is_file() or not (stock / "receipt.json").is_file():
                raise RuntimeError("Выдача склада неполна")
            stock = stock.rename(root / "Stock journal")
            subprocess.run([stock / "StockJournal.exe", "--check"], cwd=stock, check=True, timeout=45)
            stock_restart(stock, root / "probe.jar", env)
            subprocess.run([stock / "StockJournal.exe", "--check"], cwd=stock, check=True, timeout=45)
            (product_dir,) = proof.glob("Calculator-*")
            if not (product_dir / "sources.zip").is_file() or not (product_dir / "receipt.json").is_file():
                raise RuntimeError("Выдача неполна")
            # Move outside the stand, including spaces, and check the emitted GUI itself.
            moved = root / "Moved calculator"
            product_dir.rename(moved)
            (copy_dir,) = (proof / "repair").glob("Calculator-*")
            fixed = root / "Moved repaired calculator"
            copy_dir.rename(fixed)
            subprocess.run([fixed / "Calculator.exe", "--check-repair"], cwd=fixed, check=True, timeout=60)
            subprocess.run([moved / "Calculator.exe", "--check"], cwd=moved, check=True, timeout=60)
            for name in ("discount", "range", "square", "joined"):
                (conditional,) = (proof / name).glob("Calculator-*")
                subprocess.run([conditional / "Calculator.exe", "--check-" + name], cwd=conditional,
                               check=True, timeout=60)
        target = start.STATE / "Alexander"
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        package.rename(target)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", type=Path, help="Собрать только из локальных материалов")
    parser.add_argument("--check-only", action="store_true", help="Проверить сборку ядра без установки и GPU")
    args = parser.parse_args()
    print(build(args.offline, check_only=args.check_only))
