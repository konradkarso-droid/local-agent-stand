"""Запускать только на доверенных демонстрационных файлах, отдельно от выдачи программ."""
import argparse
import hashlib
from itertools import product
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import examples

KOTLIN = "88b39213506532c816ff56348c07bbeefe0c8d18943bffbad11063cf97cac3e6"


def kotlin_home(compiler, work):
    with compiler.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != KOTLIN:
            raise ValueError("Нужен compiler.zip из Forge-Tools")
        stream.seek(0)
        with zipfile.ZipFile(stream) as archive:
            archive.extractall(work)
    return work / "kotlinc"


def compile_kotlin(root, compiler, work, tasks=examples.TASKS):
    home = kotlin_home(compiler, work)
    sources = []
    for i, (n, _) in enumerate(tasks, 1):
        # Имена точек входа совпадают. Для совместной компиляции разделяем
        # файлы по пакетам во временной копии, оставляя тело без изменений.
        folder = work / f"p{i:02d}"
        folder.mkdir()
        for filename in ("Calculation.kt", "Parts.kt", "Main.kt", "Batch.kt"):
            if filename == "Batch.kt":
                args = ", ".join(f"row[{k}]" for k in range(n))
                body = ('fun main() { generateSequence(::readLine).forEach { line ->\n'
                        '    val row = line.split(" ").map(String::toInt)\n'
                        f'    println(calculate({args}))\n' '}}\n')
            else:
                body = (root / f"{i:02d}" / "kotlin" / filename).read_text(encoding="utf-8")
            dest = folder / filename
            dest.write_text(f"package p{i:02d}\n\n" + body, encoding="utf-8")
            sources.append(dest)
    return compile_sources(home, work, sources)


def compile_sources(home, work, sources):
    jar = work / "all.jar"
    subprocess.run(["java", "-Xmx1g", "-Dfile.encoding=UTF-8", "-cp", home / "lib/*",
                    "org.jetbrains.kotlin.cli.jvm.K2JVMCompiler", "-kotlin-home", home,
                    *sources, "-d", jar], check=True, timeout=180)
    return ["java", "-Xmx128m", "-cp", os.pathsep.join(map(str, (jar, home / "lib/kotlin-stdlib.jar")))]


def verify(root, compiler, suite=examples, rows=None, *, report=False):
    with tempfile.TemporaryDirectory() as tmp:
        kotlin = compile_kotlin(root, compiler, Path(tmp), suite.TASKS) if compiler else None
        total = 0
        for i, (n, target) in enumerate(suite.TASKS, 1):
            folder = root / f"{i:02d}" / "python"
            py = [sys.executable, "-B", "-S", "-X", "utf8"]
            batch = ("import sys\nfrom calculation import calculate\n"
                     "for line in sys.stdin: print(calculate(*map(int, line.split())))")
            runners = [(py + ["-c", batch], py + ["main.py"])]
            if kotlin:
                runners.append((kotlin + [f"p{i:02d}.BatchKt"], kotlin + [f"p{i:02d}.MainKt"]))
            lines = list(rows(n, i) if rows else product(suite.GRID, repeat=n))
            data = "".join(" ".join(map(str, row)) + "\n" for row in lines)
            expected = [target(*x) for x in lines]
            for command, launcher in runners:
                answer = subprocess.check_output(command, cwd=folder, input=data, text=True, timeout=30)
                parsed = answer.splitlines() if report else list(map(int, answer.splitlines()))
                if parsed != expected:
                    raise RuntimeError(f"Расхождение на задаче {i}")
                args = ((11, 13, 17, 19, 23, 29, 31, 37, 41, 43, 47, 53) * 6)[:n]
                value = subprocess.check_output([*launcher, *map(str, args)], cwd=folder, timeout=30)
                if (value.decode().strip() if report else int(value)) != target(*args):
                    raise RuntimeError(f"Ошибка запуска задачи {i}")
            total += len(lines)
        print("Python", total, "Kotlin", total if compiler else "пропущен", "задач", len(suite.TASKS))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--compiler", type=Path, help="compiler.zip из Forge-Tools для запуска Kotlin")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--branches", action="store_true", help="Испытать примеры с условной поправкой")
    group.add_argument("--nested", action="store_true", help="Испытать примеры с вложенными условиями")
    group.add_argument("--composition", action="store_true", help="Проверить композиции функций")
    group.add_argument("--linked", action="store_true", help="Проверить общее условие")
    group.add_argument("--hierarchy", action="store_true", help="Проверить дерево модулей")
    group.add_argument("--shared", action="store_true", help="Проверить общие зависимости")
    group.add_argument("--feedback", action="store_true", help="Проверить программу с обратной связью")
    group.add_argument("--repair", action="store_true", help="Проверить повторный расчёт после цикла")
    group.add_argument("--transfer", action="store_true", help="Проверить программы после переноса пробы")
    group.add_argument("--scale", action="store_true", help="Проверить автоматический выбор масштаба")
    group.add_argument("--questions", action="store_true", help="Проверить сборку после уточнений")
    group.add_argument("--process", action="store_true", help="Проверить программы со скрытой первой проверкой")
    args = parser.parse_args()
    if args.process:
        import process_examples
        verify(args.folder.resolve(), args.compiler, process_examples)
    elif args.questions:
        import question_examples
        verify(args.folder.resolve(), args.compiler, question_examples, question_examples.rows, report=True)
    elif args.scale:
        import scale_examples
        verify(args.folder.resolve(), args.compiler, scale_examples, scale_examples.rows, report=True)
    elif args.transfer:
        import transfer_examples
        verify(args.folder.resolve(), args.compiler, transfer_examples, transfer_examples.rows, report=True)
    elif args.repair:
        import repair_examples
        verify(args.folder.resolve(), args.compiler, repair_examples, repair_examples.rows, report=True)
    elif args.feedback:
        import feedback_examples
        verify(args.folder.resolve(), args.compiler, feedback_examples, feedback_examples.rows, report=True)
    elif args.shared:
        import shared_examples
        verify(args.folder.resolve(), args.compiler, shared_examples, shared_examples.rows)
    elif args.hierarchy:
        import hierarchy_examples
        verify(args.folder.resolve(), args.compiler, hierarchy_examples, hierarchy_examples.rows)
    elif args.linked:
        import linked_examples
        verify(args.folder.resolve(), args.compiler, linked_examples, linked_examples.rows)
    elif args.composition:
        import composition_examples
        verify(args.folder.resolve(), args.compiler, composition_examples, composition_examples.rows)
    elif args.nested:
        import nested_examples
        verify(args.folder.resolve(), args.compiler, nested_examples)
    elif args.branches:
        import branch_examples
        verify(args.folder.resolve(), args.compiler, branch_examples)
    else:
        verify(args.folder.resolve(), args.compiler)
