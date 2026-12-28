"""Локальные материалы для штатного сборщика. Никаких загрузок при восстановлении."""
from pathlib import Path
import shutil
import stat
import tempfile
import zipfile

import forge_setup as forge
import core_setup


def checked_copy(source, target, digest):
    if not source.is_file() or source.is_symlink():
        raise ValueError(f"Нет обычного файла {source.name}")
    with source.open("rb") as src, target.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    if forge.digest(target) != digest:
        raise ValueError(f"Не совпала контрольная сумма {source.name}")
    return target


def stage(inputs, work, boundary_files):
    # Не допускаем старые сборки даже в каталогах, где их игнорирует онлайн-установка.
    for name, expected in (("core", core_setup.SOURCES), ("forge", forge.SOURCES),
                           ("sandbox", boundary_files)):
        src = inputs / name
        if (src / "build").exists():
            raise ValueError(f"В {name} обнаружена старая сборка")
        forge.verify_sources(src, expected)
        dest = work / name
        shutil.copytree(src, dest, symlinks=True)
        forge.verify_sources(dest, expected)
        if (dest / "build").exists():
            raise ValueError(f"В копии {name} обнаружена старая сборка")
    checked_copy(inputs / "json.jar", work / "json.jar", core_setup.JSON_SHA)
    archive = checked_copy(inputs / "compiler.zip", work / "compiler.zip", forge.KOTLIN_SHA)
    with zipfile.ZipFile(archive) as package:
        package.extractall(work)
    home = work / "kotlinc"
    for script in (home / "bin").iterdir():
        script.chmod(script.stat().st_mode | stat.S_IXUSR)
    return home


def native(source, cache, image, *, inspect_only=False):
    """Только для уже проверенного снимка portable. Запускать в отдельном процессе."""
    import sys
    sys.path.insert(0, str(source / "prostranstvo/portable"))
    import build_probe
    import package

    def local(work, pin):
        _, digest = pin
        return checked_copy(cache / digest, work / digest, digest)

    build_probe.fetch = local
    with tempfile.TemporaryDirectory(dir=image.parent) as tmp:
        python = local(Path(tmp), (package.URL, package.SHA256))
        if inspect_only:
            def stage_only(work, target):
                build_probe.stage(work, target)
            package.assemble(image, source=python, engine=stage_only)
        else:
            package.assemble(image, source=python, engine=build_probe.build)
