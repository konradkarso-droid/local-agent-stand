"""R05. Цена одного сборщика на растущем наборе модулей Кузницы."""
import argparse
import ast
from hashlib import sha256
import io
from itertools import product
import json
import lzma
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from construction import verify
from construction.research import restore_predicates as builder

MODULES = ("feedback_runtime", "cycle_repair", "cycle_bounds", "cycle_transfer", "cycle_scale",
           "engine", "branches", "cycle_questions", "parts", "settlement")
SIZES = (1, 2, 4, 5, 8, 10)
PINS = {
    1: "d51beb9417cf687ae70fd334a723eb982cc0401dc9a74df858f389b9188f88a7",
    2: "a92aa2da0b251bff6a14865d73bf406b3215385ab25c7b402564daeb78e8972c",
    4: "7ed5bc7996a40f79dc8a024f723275d238ad9a97a8371e152ba7b6103eefac33",
    5: "306f87670aca1725e580bb1cc11504cff4e3bd7d6c5e2482173d0bb43f3dfeea",
    8: "9df039a469277cb39e8c111c39b299433d9d3f32cee1595b5490da3822afd899",
    10: "e7f516a61a75fc1191e19f1e91866d16b1ca667df2d72e81e92af9dc4c3758a4",
}
KOTLIN = "1de8d81b921db66d6f78a98f73023e5f26e259598001a8e789e4c11ef765d46c"


# Ожидаемые ответы на три отношения, четыре пары логических значений,
# две проверки тождества и две проверки принадлежности соответственно.
CODES = {f" {word} ".encode(): code for word, code in {
    "<": 1, "<=": 3, "==": 2, "!=": 5, ">=": 6, ">": 4,
    "and": 24, "&&": 24, "or": 30, "||": 30,
    "is": 33, "is not": 34, "in": 49, "not in": 50,
}.items()}


def python_sites(body):
    """Рассматриваем только промежутки между операндами, указанные AST."""
    tree = ast.parse(body)
    offsets = [0]
    for line in body.splitlines(keepends=True):
        offsets.append(offsets[-1] + len(line))
    for node in ast.walk(tree):
        if isinstance(node, ast.Match):
            raise ValueError("Сопоставление с образцом не поддерживается")
        if isinstance(node, ast.Compare):
            values = [node.left, *node.comparators]
        elif isinstance(node, ast.BoolOp):
            values = node.values
        else:
            continue
        for a, b in zip(values, values[1:]):
            lo = offsets[a.end_lineno - 1] + a.end_col_offset
            hi = offsets[b.lineno - 1] + b.col_offset
            gap = body[lo:hi]
            # Скобки и разрывы строк оставляем в исходном виде.
            match = re.fullmatch(rb"[)\s]*?( (?:>=|<=|!=|==|>|<|and|or|is not|is|not in|in) )[(\s]*", gap)
            if match:
                yield lo + match.start(1), lo + match.end(1)


def capture(name, body):
    if b"\0" in body:
        raise ValueError("Нулевой байт в исходнике")
    if name == "Feedback.kt" and sha256(body).hexdigest() == KOTLIN:
        # Узкий разбор только для проверенного файла без таких фрагментов в строках и комментариях.
        sites = [m.span() for m in re.finditer(rb" (?:>=|<=|!=|==|>|<|&&|\|\|) ", body)]
    elif name.endswith(".py"):
        sites = sorted(python_sites(body))
    else:
        raise ValueError("Неизвестная редакция или язык")
    part, rules = bytearray(), bytearray()
    last = 0
    for start, end in sites:
        if start < last or body[start:end] not in CODES:
            raise ValueError("Неподдерживаемая операция")
        part.extend(body[last:start])
        part.append(0)
        rules.append(CODES[body[start:end]])
        last = end
    part.extend(body[last:])
    return bytes(part), bytes(rules)


def sources(size):
    names = ["Feedback.kt", *(m + ".py" for m in MODULES[:size])]
    return {name: (HERE.parent / name).read_bytes() for name in names}


def package(files):
    parts, rules = {}, bytearray()
    for name, body in sorted(files.items()):
        part, answers = capture(name, body)
        parts[name + ".part"] = part
        rules.extend(answers)
    return parts, {"rules.bin": bytes(rules)}, {"restore_predicates.py": Path(builder.__file__).read_bytes()}


def archive(files):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, body in sorted(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(body)
            tar.addfile(info, io.BytesIO(body))
    return lzma.compress(stream.getvalue(), preset=6)


def measure(size, source, parts, rules, tool):
    row = dict(modules=size, files=len(source), pin=builder.digest(source))
    for name, files in (("original", source), ("templates", parts), ("rules", rules),
                        ("builder", tool), ("payload", parts | rules), ("full", parts | rules | tool)):
        row[name] = [sum(map(len, files.values())), len(archive(files))]
    row["overhead"] = row["full"][1] - row["original"][1]
    return row


# Проверка доступа в доверенном опыте. Сам сборщик этого кода не требует.
ISOLATE = """
import sys, sysconfig
from pathlib import Path
root = Path.cwd()
stdlib = Path(sysconfig.get_path("stdlib")).resolve()

def guard(event, args):
    if event == "open" and not isinstance(args[0], int):
        path = Path(args[0]).resolve()
        if root not in path.parents and stdlib not in path.parents:
            raise PermissionError("outside package")
    if event.startswith(("socket.", "subprocess.")):
        raise PermissionError(event)

sys.addaudithook(guard)
try:
    (root.parent / "forbidden").read_bytes()
except PermissionError:
    pass
else:
    raise RuntimeError("no isolation")
"""


def isolated(folder, script, *args):
    return subprocess.run([sys.executable, "-IBS", "-X", "utf8", "-c", ISOLATE + script, *args],
                          cwd=folder, capture_output=True, text=True, timeout=30)


def deploy(bundle, folder, pin, reject=None):
    folder.mkdir()
    with tarfile.open(fileobj=io.BytesIO(archive(bundle)), mode="r:xz") as tar:
        tar.extractall(folder, filter="data")
    result = isolated(folder, 'exec(Path("restore_predicates.py").read_bytes())', pin)
    target = folder / "construction"
    if reject is not None:
        if result.returncode == 0 or target.exists() or reject not in result.stderr:
            raise RuntimeError("Не доказан отказ при повреждении", result.stderr)
        return
    if result.returncode:
        raise RuntimeError(result.stderr)
    return {p.name: p.read_bytes() for p in target.iterdir()}


# Импорт только после сравнения с прежними байтами. Никаких рабочих профилей.
SMOKE = """
sys.path.insert(0, str(root))
from construction import feedback_runtime as runtime
n = int(sys.argv[1])
arcs = ((0, 1, 2, 3, -1, 0),)
assert runtime.finish((2, 3), arcs) == "cycle 2 2 -"
assert runtime.finish((2, 3), arcs, (0,)) == "candidate 2 2 2 4"
if n >= 2:
    from construction import cycle_repair as repair
    goals = repair.requirements(arcs, [(2, 3)])["cycle"]
    assert repair.search(arcs, goals).patch == (0,)
if n >= 4:
    from construction import cycle_bounds, cycle_transfer
    assert tuple(cycle_bounds.live(arcs, (0,))) == ()
    assert cycle_transfer.diagnose(2, arcs, None, None).patch == (0,)
if n >= 5:
    from construction import cycle_scale
    assert cycle_scale.narrow(arcs)
    assert not list(cycle_scale.windows(2, arcs))
if n >= 8:
    from construction import engine, branches, cycle_questions
    assert engine.signature(("-", 0, 1)) == (((0,), 1), ((1,), -1))
    guard = branches.Guard("threshold", 0, 2)
    assert guard.applies((2,)) and not guard.applies((1,))
    assert cycle_questions.Question((2, 3)).value((1, 3)) == 4
if n >= 10:
    from construction import parts, settlement
    assert parts.interval(("*", 0, 0), 42) == (37, 49)
    status, link = settlement.infer_rule(lambda a, b: -2 if a >= 7 and b >= 9 else 0)
    assert status == "ok" and (link.first, link.second, link.amount) == (7, 9, -2)
for a in range(6):
    for b in range(6):
        for k in range(1, 5):
            for m in range(1, 5):
                print(runtime.finish((a, b), ((0, 1, k, m, -2, 0),), (0,)))
"""


def reference():
    # При единственном вычитании либо нет шага, либо новый уровень устойчив,
    # либо без закрепления чередуются исходный и уменьшенный уровни.
    for a, b, k, m in product(range(6), range(6), range(1, 5), range(1, 5)):
        if a < k or b < m:
            yield f"stable 1 1 {a+b}"
        elif a - 2 >= k:
            yield f"stable 2 1 {a+b-2}"
        else:
            yield f"candidate 2 2 2 {a+b-2}"


PROBE = """
fun main() {
    for (a in 0..5) for (b in 0..5) for (k in 1..4) for (m in 1..4) {
        println(retryCycle(listOf(a, b), listOf(Arc(0, 1, k, m, -2, 0)), setOf(0)))
    }
}
"""


def experiment(compiler, out=None):
    if out is not None and (out.exists() or out.is_symlink()):
        raise FileExistsError(out)
    archives = {}
    expected = list(reference())
    with tempfile.TemporaryDirectory(dir=HERE) as tmp:
        work = Path(tmp)
        for size in SIZES:
            original = sources(size)
            parts, rules, tool = package(original)
            row = measure(size, original, parts, rules, tool)
            if row["pin"] != PINS[size]:
                raise ValueError("Исходники не соответствуют редакции R05")
            folder = work / str(size)
            restored = deploy(parts | rules | tool, folder, row["pin"])
            if restored != original:
                raise RuntimeError("Разошлись исходники")
            check = isolated(folder, SMOKE, str(size))
            if check.returncode or check.stdout.splitlines() != expected:
                raise RuntimeError("Ошибка Python", check.stderr)
            if out is not None:
                archives[f"{size:02d}-original.tar.xz"] = archive(original)
                archives[f"{size:02d}-full.tar.xz"] = archive(parts | rules | tool)
            print(json.dumps(dict(**row, python=len(expected))), flush=True)
        # Повреждения максимального набора. Ещё до выдачи или исполнения.
        changed = dict(parts)
        name = "Feedback.kt.part"
        changed[name] = parts[name].replace(b"limit: Int = 32", b"limit: Int = 31")
        deploy(changed | rules | tool, work / "changed", row["pin"], "целостность")
        bad = {"rules.bin": b"\xff" + rules["rules.bin"][1:]}
        deploy(parts | bad | tool, work / "unknown", row["pin"], "неизвестная операция")
        # Kotlin одинаков во всех наборах. Компилируем одну проверенную копию.
        home = verify.kotlin_home(compiler, work)
        probe = work / "Probe.kt"
        probe.write_text(PROBE, encoding="utf-8")
        cmd = verify.compile_sources(home, work, [folder / "construction/Feedback.kt", probe])
        result = subprocess.check_output([*cmd, "ProbeKt"], text=True, timeout=60)
        if result.splitlines() != expected:
            raise RuntimeError("Ошибка Kotlin")
        print(json.dumps(dict(kotlin=len(expected), rejected=2)))
    if out is not None:
        out.mkdir()
        for name, data in archives.items():
            with (out / name).open("xb") as stream:
                stream.write(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--compiler", required=True, type=Path)
    parser.add_argument("--out", type=Path, help="Сохранить проверенные архивы в новую папку")
    args = parser.parse_args()
    experiment(args.compiler, args.out)
