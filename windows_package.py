"""Сборка автономного окна планирования JDK 17. Архитектуру пакета определяет ОС сборки."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import core_setup
import forge_setup as forge
import start

MAIN = "com.uroboros.will.tasks.WindowsPlanKt"
MODULES = "java.desktop,java.logging,java.management,java.naming,java.sql,jdk.charsets,jdk.unsupported"


def build():
    start.STATE.mkdir(exist_ok=True)
    jdk = Path(os.environ["JAVA_HOME"]).resolve(strict=True)
    if not any(line.startswith('JAVA_VERSION="17.') for line in (jdk / "release").read_text().splitlines()):
        raise RuntimeError("Нужен JDK 17 со средством jpackage.")
    kotlin = forge.compiler(True)
    env = dict(os.environ, KOTLIN_HOME=str(kotlin), PATH=str(jdk / "bin") + os.pathsep + os.environ["PATH"])
    with tempfile.TemporaryDirectory(dir=start.STATE, prefix="plan-") as work:
        root = Path(work)
        src = root / "sources"
        forge.checkout(src, core_setup.REVISION, core_setup.SELECTED)
        forge.verify_sources(src, core_setup.SOURCES)
        out = root / "build"
        out.mkdir()
        core_setup.get_json(out / "json.jar")
        core_setup.assemble(src, out, env, planner=True)
        jars = root / "lib"
        jars.mkdir()
        for jar in (out / "alexander.jar", out / "json.jar", kotlin / "lib/kotlin-stdlib.jar",
                    kotlin / "lib/kotlinx-coroutines-core-jvm.jar"):
            shutil.copyfile(jar, jars / jar.name)
        subprocess.run(["jpackage", "--type", "app-image", "--name", "Alexander",
                        "--app-version", "1.0.0", "--input", jars, "--dest", root / "image",
                        "--main-jar", "alexander.jar", "--main-class", MAIN,
                        "--add-modules", MODULES, "--java-options", "-Dfile.encoding=UTF-8",
                        "--java-options", "-Xmx384m"], env=env, check=True, timeout=180)
        package = root / "image" / "Alexander"
        exe = package / ("Alexander.exe" if os.name == "nt" else "bin/Alexander")
        for file in ("LICENSE", "NOTICE", "WINDOWS.md"):
            shutil.copyfile(start.ROOT / file, package / file)
        shutil.copytree(kotlin / "license", package / "kotlin-license")
        (package / "source.txt").write_text(
            f"https://github.com/konradkarso-droid/agent-mobile/tree/{core_setup.REVISION}\n"
            "https://github.com/konradkarso-droid/local-agent-stand\n"
            "https://github.com/stleary/JSON-java/tree/20240303\n"
            "https://github.com/adoptium/temurin17-binaries/releases\n", encoding="utf-8")
        # Проверяем тот же запускатель и мини-среду, которые поедут в архив.
        subprocess.run([exe, "--check"], cwd=package, check=True, timeout=60)
        target = start.STATE / "Alexander"
        package.rename(target)
    return target


if __name__ == "__main__":
    print(build())
