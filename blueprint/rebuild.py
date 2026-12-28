"""Восстановить в новую папку. По явному ключу собрать настольный образ."""
import argparse
import hashlib
from itertools import permutations
import json
import lzma
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
BASE = "app/src/main/java/com/uroboros/"
ROOTS = {"desktop": "inputs/core/" + BASE, "mobile": BASE, "pair": "desktop/inputs/core/" + BASE}
SEEDS = ["will/forge/ForgeCore.kt", "util/TextFold.kt", "memory/nav/LemmaDictionary.kt"]
KOTLIN = "88b39213506532c816ff56348c07bbeefe0c8d18943bffbad11063cf97cac3e6"
JSON_JAR = "3cf6cd6892e32e2b4c1c39e0f52f5248a2f5b37646fdfbb79a66b46b618414ed"
MAX_SIZE = 128 * 1024**2
TARGET = "WindowsRules.kt"
HOLES = (b"@term-value@\n", b"@term-fits@\n", b"@term-format@\n", b"@formula-parse@\n")
# Две независимые сверки с закреплённой редакцией. Сначала без четырёх
# тел, затем без единственного тела, которому разрешено отличаться.
SKELETON = (6070, "6a74066376937d0cca0e06a6c3615ca4677be268a159c3debef502930210bf97")
FIXED = "9e7e486b5068c48acab726e6e9bae2e3d0510e1b4b98d12142eee06e16a8fee1"

# Сверены с независимым обходом Git до исполнения восстановленного кода.
# Ключ составляется по путям, длинам, SHA-256 и признакам исполняемости.
TRUSTED = {
    "desktop": "cae34476b61886fb76eed20d70d0de598cbe0d9a1280393baec43b3d2c464fec",
    "mobile": "370578311fb23ed0e700fc95e82b1d768ba745b1b72e93067a2ee6a1ad33967c",
    "pair": "86ad374e2d1d5f0b96bd1f9b66b2f012573900cf4f5d68a5f7d38aa08761e5dd",
}


def tree_hash(kind, files):
    tree = dict(kind=kind, version=1, files=files)
    return hashlib.sha256(json.dumps(tree, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def safe_path(name):
    for part in name.split("/"):
        if (not part or part.rstrip(" .") != part or part.casefold() in
                {".git", ".stand", "__pycache__", "build", ".gradle", ".env"} or
                re.search(r'[<>:"\\|?*\x00-\x1f]', part) or
                re.fullmatch(r"(?i)(con|prn|aux|nul|com\d|lpt\d)(\..*)?", part)):
            raise ValueError(f"Недопустимый путь {name!r}")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def module(library, name):
    """Поиск по адресу из проверенного дерева, без пути из внешнего индекса."""
    for prefix in ("inputs/core/", "inputs/forge/"):
        if name.startswith(prefix):
            root = library.resolve(strict=True)
            path = root / name[len(prefix):]
            if not path.resolve().is_relative_to(root) or path.is_symlink():
                raise ValueError("Ссылка за пределы библиотеки")
            return path
    raise ValueError("Нет адреса мобильного модуля " + name)


def recipe():
    return json.loads((HERE / "rules.json").read_text(encoding="utf-8"))


def decide(name, spec):
    """Ищем порядок проверок, согласованный со всеми допустимыми входами."""
    conditions, cases = spec["predicates"], spec["cases"]
    domain = {"selection": {"010", "001", "000", "110", "101", "100"},
              "effect": {"000", "001", "010", "111"}}[name]
    if len(conditions) != 3 or len(cases) != len(domain) or {k for k, _ in cases} != domain:
        raise ValueError("Неполная таблица " + name)
    for order in permutations(range(3)):
        left, lines = dict(cases), []
        for i in order:
            rows = {k: v for k, v in left.items() if k[i] == "1"}
            if len(set(rows.values())) != 1:
                break
            lines.append((conditions[i], next(iter(rows.values()))))
            left = {k: v for k, v in left.items() if k not in rows}
        else:
            if len(set(left.values())) != 1:
                continue
            lines.append(("else", next(iter(left.values()))))
            body = "".join(f"                {p} -> {spec['type']}.{v}\n" for p, v in lines)
            return "when {\n" + body + "            }"
    raise ValueError("Противоречие в таблице " + name)


def unpack(data, work, expected=None):
    for name in ("book", "inventory", "parts", "plan", "values"):
        with lzma.open(data / (name + ".xz")) as stream, (work / name).open("xb") as target:
            total = 0
            while chunk := stream.read(1024**2):
                total += len(chunk)
                if total > MAX_SIZE:
                    raise ValueError("Слишком большой раздел")
                target.write(chunk)
    manifest = json.loads((work / "inventory").read_bytes())
    if type(manifest["version"]) is not int or manifest["version"] not in (1, 2, 3, 4) or manifest["kind"] not in ROOTS:
        raise ValueError("Неизвестный формат")
    files = manifest["files"]
    if not 1 <= len(files) <= 5000 or not 1 <= manifest["book"] <= 100000:
        raise ValueError("Неверный размер карты")
    kind = manifest["kind"]
    if tree_hash(kind, files) != (expected or TRUSTED[kind]):
        raise ValueError("Исходное дерево не подтверждено")
    refs = manifest.get("references", [])
    if (not isinstance(refs, list) or len(refs) > len(files) or
            any(type(i) is not int or not 0 <= i < len(files) for i in refs) or
            refs != sorted(set(refs)) or (manifest["version"] == 1 and refs) or
            (manifest["version"] == 2 and not refs) or (manifest["version"] >= 2 and kind != "desktop")):
        raise ValueError("Неверные ссылки на модули")
    seen, total = set(), 0
    for name, size, sha, executable in files:
        safe_path(name)
        total += size
        if (name.casefold() in seen or type(size) is not int or size < 0 or total > MAX_SIZE
                or type(executable) is not bool or not re.fullmatch("[0-9a-f]{64}", sha)):
            raise ValueError("Повреждён список файлов")
        seen.add(name.casefold())
    return manifest


def seed(work, manifest):
    spec = recipe()
    prefix = ROOTS[manifest["kind"]]
    expected = {name: sha for name, _, sha, _ in manifest["files"]}
    with (work / "book").open("rb") as stream:
        for i, name in enumerate(SEEDS):
            length, = struct.unpack(">I", stream.read(4))
            if length > 1024**2:
                raise ValueError("Слишком большой начальный модуль")
            block = stream.read(length)
            if i == 0:
                for key in ("effect", "selection"):
                    block = block.replace(f"@{key}@".encode(), decide(key, spec[key]).encode())
            if hashlib.sha256(block).hexdigest() != expected[prefix + name]:
                raise ValueError("Не совпал начальный модуль " + name)
            (work / Path(name).name).write_bytes(block)
        offset = stream.tell()
    # Полный файл тоже возвращается в дерево. Здесь нужен только сам класс
    # чтения словаря без объекта запуска приложения и его зависимостей.
    source = (work / "LemmaDictionary.kt").read_text(encoding="utf-8")
    before, marker, _ = source.partition("\nobject LemmaHolder {")
    if not marker:
        raise ValueError("Изменился класс словаря")
    (work / "Reader.kt").write_text(before[:before.rindex("\n}") + 2] + "\n", encoding="utf-8")
    with (work / "limits").open("w", encoding="utf-8", newline="\n") as out:
        for key, (address, yes, no) in spec["constants"].items():
            print(key, address, yes, no, file=out)
    return offset


def check_precision(manifest, precision, changes, expected, profile=None):
    if precision == "exact":
        if changes is not None or profile is not None:
            raise ValueError("Для точного восстановления профиль и бюджет изменений не применяются")
        return
    if profile not in (None, "balanced", "catalogue"):
        raise ValueError("Неизвестный профиль")
    if (precision not in ("trace", "behavior") or manifest["version"] != 4 or
            manifest["kind"] != "desktop" or expected is not None or
            tree_hash("desktop", manifest["files"]) != TRUSTED["desktop"]):
        raise ValueError("Для выбора реализации нужен закреплённый настольный чертёж версии 4")
    if changes is not None and (type(changes) is not int or not 0 <= changes <= 9):
        raise ValueError("Допустимо от 0 до 9 изменений")


def insert_bodies(source, generated):
    for i, hole in enumerate(HOLES):
        if source.count(hole) != 1:
            raise ValueError("Нарушена граница функции")
        if i != 1:
            source = source.replace(hole, (generated / str(i)).read_bytes())
    if hashlib.sha256(source).hexdigest() != FIXED:
        raise ValueError("Изменения за пределами Term.fits")
    return source.replace(HOLES[1], (generated / "1").read_bytes())


def realize(work, result, compiler, env, java, cp, precision, changes, manifest, profile):
    # До этого места проверены все модули, включая зависимости program_build.
    # В отдельном процессе импортируем конструктор только из этого снимка.
    desktop = result / "inputs/forge/tools/forge/desktop"
    samples = work / "profile"
    with samples.open("xb") as out:
        subprocess.run([sys.executable, "-IBS", "-X", "utf8", HERE / "profile_rules.py", desktop, profile],
                       cwd=work, stdout=out, env=env, check=True, timeout=30)
    generated = work / "generated"
    subprocess.run([*java, cp, "com.uroboros.will.forge.PrecisionKt", precision,
                    str(9 if changes is None else changes), samples],
                   input=(HERE / "formula.txt").read_bytes(), cwd=generated,
                   env=env, check=True, timeout=60)
    target = result / TARGET
    source = insert_bodies(target.read_bytes(), generated)
    # Проверяем действительный класс из готового файла до выдачи дерева,
    # в том числе при запуске без --build. Остальное приложение не требуется.
    prefix, marker, _ = source.partition("/** Снимок после".encode())
    if not marker:
        raise ValueError("Не найден конец Formula")
    (work / TARGET).write_bytes(prefix.replace(b"import com.uroboros.will.forge.RepairBoards\n", b""))
    shutil.copyfile(compiler.with_name("json.jar"), work / "json.jar")
    if digest(work / "json.jar") != JSON_JAR:
        raise ValueError("Неверная версия json.jar")
    home = work / "kotlinc"
    subprocess.run([*java, home / "lib/*", "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                    "-kotlin-home", home, "-nowarn", "-cp", "json.jar", TARGET, "-d", "candidate.jar"],
                   cwd=work, env=env, check=True, timeout=180)
    candidate = os.pathsep.join(("candidate.jar", "json.jar", str(home / "lib/kotlin-stdlib.jar")))
    subprocess.run([*java, candidate, HERE / "BlockCheck.java", "--contract", precision, HERE / "formula.txt"],
                   cwd=work, env=env, check=True, timeout=120)
    target.write_bytes(source)
    files = [row if row[0] != TARGET else [TARGET, len(source), digest(target), row[3]]
             for row in manifest["files"]]
    print("Точное совпадение дерева", "да" if files == manifest["files"] else "нет",
          "SHA-256 дерева", tree_hash("desktop", files), flush=True)


def assemble(work, result, manifest, compiler, env, library=None, precision="exact", changes=None, profile=None):
    refs = set(manifest.get("references", []))
    if refs and not library:
        raise ValueError("Для этого чертежа нужна библиотека --library")
    local = []
    for index, row in enumerate(manifest["files"]):
        if index not in refs:
            local.append(row)
            continue
        name, size, sha, executable = row
        src = module(library, name)
        if not src.is_file() or src.stat().st_size != size:
            raise ValueError("Нет подходящего модуля " + name)
        dest = result / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        if digest(dest) != sha:
            raise ValueError("Модуль другой редакции " + name)
        if executable:
            dest.chmod(0o755)
    if refs:
        print("Проверены модули из библиотеки", len(refs), flush=True)
    offset = seed(work, manifest)
    with compiler.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != KOTLIN:
            raise ValueError("Требуется архив Kotlin 1.9.22")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            archive.extractall(work)
    home = work / "kotlinc"
    java = [Path(env["JAVA_HOME"]) / "bin" / ("java.exe" if os.name == "nt" else "java"),
            "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp"]
    formula = manifest["version"] == 4
    functions = manifest["version"] >= 3
    extra = [HERE / "Synthesize.kt", HERE / "Traversal.kt"] if functions else []
    if formula:
        extra.append(HERE / "FormulaBlock.kt")
    flexible = precision != "exact"
    if flexible:
        extra.append(HERE / "Precision.kt")
    subprocess.run([*java, home / "lib/*", "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler",
                    "-kotlin-home", home, "-nowarn", "Reader.kt", "TextFold.kt", "ForgeCore.kt",
                    HERE / "Rebuild.kt", *extra, "-d", "forge.jar"], cwd=work, env=env, check=True, timeout=180)
    cp = os.pathsep.join((str(work / "forge.jar"), str(home / "lib/kotlin-stdlib.jar")))
    if functions:
        # Отдельный процесс получает только таблицу наблюдений. Ни контрольные
        # суммы, ни исходные файлы в подборе не участвуют.
        generated = work / "generated"
        generated.mkdir()
        if flexible:
            for i, hole in enumerate(HOLES):
                (generated / str(i)).write_bytes(hole)
            local = [[name, *SKELETON, flag] if name == TARGET else [name, size, sha, flag]
                     for name, size, sha, flag in local]
        else:
            solver, table = ("FormulaBlockKt", "formula.txt") if formula else ("SynthesizeKt", "term.txt")
            subprocess.run([*java, cp, "com.uroboros.will.forge." + solver],
                           input=(HERE / table).read_bytes(), cwd=generated,
                           env=env, check=True, timeout=30)
    with (work / "sizes").open("w", encoding="ascii") as out:
        for _, size, _, _ in local:
            print(size, file=out)
    target_index = []
    if functions:
        indices = [str(i) for i, row in enumerate(local) if row[0] == "WindowsRules.kt"]
        if len(indices) != 1:
            raise ValueError("Нет модуля для восстановления функций")
        target_index = [*indices, "4" if formula else "2"]
    subprocess.run([*java, cp, "com.uroboros.will.forge.RebuildKt", str(offset),
                    str(manifest["book"]), HERE / "limits.lem", *target_index],
                   cwd=work, env=env, check=True, timeout=180)
    for i, (name, size, sha, executable) in enumerate(local):
        src = work / "bodies" / str(i)
        if src.stat().st_size != size or digest(src) != sha:
            raise ValueError("Расхождение " + name)
        dest = result / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        src.rename(dest)
        if executable:
            dest.chmod(0o755)
    if flexible:
        realize(work, result, compiler, env, java, cp, precision, changes, manifest, profile or "balanced")
    print("Проверены файлы", len(manifest["files"]), flush=True)


def restore(data, tools, target, build=False, check=False, expected=None, library=None,
            precision="exact", changes=None, profile=None):
    target = target.absolute()
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    jdk = Path(env["JAVA_HOME"]).resolve(strict=True)
    env.update(JAVA_HOME=str(jdk), PATH=str(jdk / "bin") + os.pathsep + env["PATH"])
    with tempfile.TemporaryDirectory(dir=target.parent) as temp:
        work = Path(temp).resolve()
        result = work / "out"
        result.mkdir()
        manifest = unpack(data, work, expected)
        check_precision(manifest, precision, changes, expected, profile)
        if (build or check) and manifest["kind"] == "mobile":
            raise ValueError("Мобильный комплект восстанавливает только дерево")
        assemble(work, result, manifest, tools / "compiler.zip", env, library,
                 precision=precision, changes=changes, profile=profile)
        if build or check:
            project = result / "desktop" if manifest["kind"] == "pair" else result
            inputs = project / "inputs"
            for name, pin in (("compiler.zip", KOTLIN), ("json.jar", JSON_JAR)):
                if (inputs / name).exists():
                    raise ValueError(name)
                shutil.copyfile(tools / name, inputs / name)
                if digest(inputs / name) != pin:
                    raise ValueError(name)
            if os.name == "nt" and build:
                shutil.copytree(tools / "native", inputs / "native", symlinks=True)
            command = [sys.executable, "-B", "-X", "utf8", "windows_package.py", "--offline", "inputs"]
            if check:
                command.append("--check-only")
            subprocess.run(command, cwd=project, env=env, check=True)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        result.rename(target)
    print("Результат", target, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", type=Path)
    parser.add_argument("--data", type=Path, default=HERE / "data")
    parser.add_argument("--tools", type=Path, default=HERE / "inputs")
    parser.add_argument("--library", type=Path, help="Дерево мобильных исходников для внешних ссылок")
    parser.add_argument("--expected", help="Отдельно сохранённая сумма дерева для собственной версии")
    parser.add_argument("--precision", choices=("exact", "trace", "behavior"), default="exact",
                        help="Точное дерево, сохранение наблюдений либо только контракт формулы")
    parser.add_argument("--max-changes", type=int, help="Сколько правил обхода можно менять, 0–9")
    parser.add_argument("--profile", choices=("balanced", "catalogue"),
                        help="Подбор на формулах с отражениями (по умолчанию) или только на каталоге")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--build", action="store_true")
    mode.add_argument("--check", action="store_true")
    args = parser.parse_args()
    restore(args.data, args.tools, args.target, args.build, args.check, args.expected, args.library,
            args.precision, args.max_changes, args.profile)
