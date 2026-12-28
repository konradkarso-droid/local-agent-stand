"""Снять чертёж доверенного чистого дерева. Не нужен при восстановлении."""
import argparse
from collections import Counter
import hashlib
import json
import lzma
from pathlib import Path
import re
import struct
import tempfile

from rebuild import ROOTS, SEEDS, safe_path, decide, recipe, tree_hash, module

# Различаем идентификатор, целое и пунктуацию. Внутренние ссылки на
# одинаковую переменную сохраняются. Никаких замен по смысловой близости.
WORD = re.compile(rb"[A-Za-z_][A-Za-z_0-9]*|[0-9]+")
FIXED = set(b"as assert break catch class const continue data def do else enum except false final "
            b"finally for from fun if import in interface internal is lambda new not null object "
            b"or override package pass private public raise return sealed static super this true try "
            b"type val var void when while with yield".split())
MAX_LINE = 512
MIN_LINE = 12

TARGET = "WindowsRules.kt"
SIGNATURES = (b"        fun value(x: List<Int>): Int",
              b"        fun fits(x: List<Int>, goal: Long): Boolean")
HOLES = (b"@term-value@\n", b"@term-fits@\n")
BLOCK_HEADS = SIGNATURES + (b"        fun format(names: List<String>): String",
                            b"        private fun parse(id: String, n: Int): Formula")
BLOCK_HOLES = HOLES + (b"@term-format@\n", b"@formula-parse@\n")


def remove_bodies(source, *, formula=False):
    """Keep declarations. Erase before counting forms, building templates or deduplicating."""
    heads = BLOCK_HEADS if formula else SIGNATURES
    ends = (SIGNATURES[1], b"        fun format(names:")
    if formula:
        ends += (b"    }\n\n    fun value(x: List<Int>)", b"        private val catalogue by lazy")
    for head, after, hole in zip(heads, ends, BLOCK_HOLES):
        if source.count(head) != 1 or source.count(b"\n" + after) != 1 or hole in source:
            raise ValueError("Изменился контракт Term")
        begin = source.index(head) + len(head)
        end = source.index(b"\n" + after, begin)
        # A marker owns the LF of the erased body. Keep any blank separator.
        if after.startswith(b"    }"):
            end += 1
        if not source[begin:end].strip():
            raise ValueError("Нет тела функции")
        source = source[:begin] + hole + source[end:]
    return source


def shape(line):
    if not MIN_LINE <= len(line) <= MAX_LINE or line.lstrip().startswith((b"*", b"//", b"#", b"/*")):
        return None
    values, fields, pieces, pos = {}, [], [], 0
    for hit in WORD.finditer(line):
        word = hit.group()
        if word in FIXED:
            continue
        slot = values.setdefault(word, len(values))
        if slot >= 16:
            return None
        pieces.append(line[pos:hit.start()])
        fields.append((slot, word.isdigit()))
        pos = hit.end()
    if not fields or len(fields) > 48:
        return None
    return (tuple(pieces + [line[pos:]]), tuple(fields)), tuple(values)


def block(buf, data):
    buf.extend(struct.pack(">I", len(data)))
    buf.extend(data)


def number(buf, value):
    buf.extend(struct.pack(">I", value))


def skeleton(core, spec):
    text = core.decode()
    for name, head, following in (
            ("effect", "            return ", "\n        }\n    }\n\n    enum class Decision"),
            ("selection", "            val decision = ", "\n            return Selection(decision,")):
        start = text.index(head + "when {") + len(head)
        stop = text.index(following, start)
        if text[start:stop] != decide(name, spec[name]):
            raise ValueError(f"Другая редакция {name}. Требуется пересмотреть условия.")
        text = text[:start] + f"@{name}@" + text[stop:]
    return text.encode()


def scan(files, excluded):
    counts, literal, first, varies = Counter(), Counter(), {}, set()
    # Повтор всего файла уже описан одной ссылкой. Считать его строки
    # ещё раз означало бы пополнять библиотеку одноразовыми образцами.
    seen = set()
    for name, data in files.items():
        if data in seen:
            continue
        seen.add(data)
        if name in excluded or Path(name).suffix not in (".kt", ".java", ".py", ".cpp", ".h", ".kts"):
            continue
        for line in data.splitlines(keepends=True):
            if len(line) >= MIN_LINE:
                literal[line] += 1
            pair = shape(line)
            if pair:
                key, args = pair
                counts[key] += 1
                if first.setdefault(key, args) != args:
                    varies.add(key)
    return {k for k in varies if counts[k] >= 3}, {k for k, n in literal.items() if n >= 2}


def capture(source, dest, kind, measure=False, library=None, functions=False, formula=False):
    if functions and formula:
        raise ValueError("Выберите один режим синтеза")
    heads, holes = (BLOCK_HEADS, BLOCK_HOLES) if formula else (SIGNATURES, HOLES)
    if dest.exists() or dest.is_symlink() or dest.resolve().is_relative_to(source.resolve()):
        raise FileExistsError("Нужен новый каталог за пределами исходников")
    files, inventory = {}, []
    for path in sorted(source.rglob("*"), key=lambda p: p.relative_to(source).as_posix()):
        name = path.relative_to(source).as_posix()
        safe_path(name)
        if path.is_symlink() or (not path.is_dir() and not path.is_file()):
            raise ValueError(name)
        if path.is_file():
            if path.suffix.casefold() in {".keystore", ".p12", ".pem", ".key", ".sqlite", ".jks", ".gguf", ".db"}:
                raise ValueError(f"Вынесите ключи, базу и модель за пределы снимка: {name}")
            data = path.read_bytes()
            files[name] = data
            inventory.append([name, len(data), hashlib.sha256(data).hexdigest(), bool(path.stat().st_mode & 0o111)])
    if not files:
        raise ValueError("Нет исходников")
    prefix = ROOTS[kind]
    seeds = [prefix + path for path in SEEDS]
    promise = prefix + "memory/desk/Promises.kt"
    # Три начальных модуля и проверяемые условия восстанавливаем даже при
    # полном совпадении с телефоном. Их нельзя засчитать за работу библиотеки.
    references = []
    stats = Counter()
    if library is not None:
        if kind != "desktop":
            raise ValueError("Внешние ссылки поддерживает только настольный чертёж")
        for i, (name, size, _, _) in enumerate(inventory):
            if name in seeds or name == promise or not name.startswith(("inputs/core/", "inputs/forge/")):
                continue
            src = module(library, name)
            if src.is_file() and src.stat().st_size == size and src.read_bytes() == files[name]:
                references.append(i)
                stats["reference_bytes"] += size
                del files[name]
        stats["reference_files"] = len(references)
    if measure:
        # Control only. Include all original bodies for an equal, complete target.
        control = list(files.values())
    if functions or formula:
        if kind != "desktop" or TARGET not in files:
            raise ValueError("Нужно настольное дерево с WindowsRules.kt")
        original_size = len(files[TARGET])
        files[TARGET] = remove_bodies(files[TARGET], formula=formula)
        stats["function_bytes"] = original_size - len(files[TARGET]) + sum(map(len, holes))
    spec = recipe()
    seed_data = [skeleton(files[seeds[0]], spec), files[seeds[1]], files[seeds[2]]]
    shapes, common = scan(files, set(seeds))
    seen, index = {}, {}
    buffers = {key: bytearray() for key in ("book", "plan", "parts", "values")}
    book, plan, parts, values = buffers.values()
    for blob in seed_data:
        block(book, blob)
    raw = bytearray()

    def flush():
        if raw:
            plan.append(1)
            number(plan, len(raw))
            parts.extend(raw)
            raw.clear()

    def template(key, args, line):
        flush()
        pieces, fields = key
        if key not in index:
            index[key] = len(index)
            number(book, len(fields))
            for piece, (slot, numeric) in zip(pieces, fields):
                block(book, piece)
                book.extend((slot, numeric))
            block(book, pieces[-1])
        plan.append(2)
        number(plan, index[key])
        for arg in args:
            block(values, arg)
        label = "parameter" if fields else "exact"
        stats[label + "_uses"] += 1
        stats[label + "_bytes"] += len(line)
        stats["argument_bytes"] += sum(map(len, args))

    limits = {name.encode(): i for i, name in enumerate(spec["constants"])}
    found = set()
    for seq, (name, data) in enumerate(files.items()):
        if name in seeds:
            plan.extend((3, seeds.index(name)))
            stats["seed_source_bytes"] += len(data)
        elif data in seen:
            plan.append(4)
            number(plan, seen[data])
            stats["duplicate_bytes"] += len(data)
        elif Path(name).suffix in (".kt", ".py", ".java", ".cpp", ".h", ".kts"):
            for line in data.splitlines(keepends=True):
                if (functions or formula) and name == TARGET and line.endswith(holes):
                    i = next(i for i, marker in enumerate(holes) if line.endswith(marker))
                    if line != heads[i] + holes[i]:
                        raise ValueError("Изменилась строка объявления")
                    raw.extend(heads[i])
                    flush()
                    plan.extend((6, i))
                    continue
                if name == promise:
                    match = re.fullmatch(rb"    const val ([A-Z_]+) = (\d+)\n", line)
                    if match and match[1] in limits:
                        slot = match[1]
                        if slot in found or int(match[2]) != spec["constants"][slot.decode()][1]:
                            raise ValueError("Изменились условия обещаний")
                        found.add(slot)
                        flush()
                        plan.extend((5, limits[slot]))
                        stats["limit_bytes"] += len(line)
                        continue
                pair = shape(line)
                if line in common:
                    template(((line,), ()), (), line)
                elif pair and pair[0] in shapes:
                    template(*pair, line)
                else:
                    raw.extend(line)
            flush()
        else:
            raw.extend(data)
            flush()
        seen[data] = seq
        plan.append(0)
    if found != set(limits):
        raise ValueError("Неполная карта обещаний")
    stats["literal_bytes"] = len(parts)
    stats["files"] = len(inventory)
    stats["templates"] = len(index)
    stats["parametric_templates"] = sum(bool(k[1]) for k in index)
    stats["source_bytes"] = sum(row[1] for row in inventory)
    categories = ("seed_source", "parameter", "exact", "duplicate", "limit", "literal", "reference", "function")
    if sum(stats[k + "_bytes"] for k in categories) != stats["source_bytes"]:
        raise ValueError("Неполный учёт исходников")
    header = dict(kind=kind, version=1, book=len(index), files=inventory)
    if references:
        header.update(version=2, references=references)
    if functions:
        header.update(version=3)
    if formula:
        header.update(version=4)
    manifest = json.dumps(header, ensure_ascii=False, separators=(",", ":")).encode()
    buffers["inventory"] = manifest
    # Тот же список имён, сумм и прав. В контрольном архиве все тела подряд.
    if measure:
        stats["baseline_xz"] = len(lzma.compress(manifest + b"".join(control), preset=6))
        stats["baseline_unique_xz"] = len(lzma.compress(manifest + b"".join(dict.fromkeys(control)), preset=6))
    stats["tree_sha256"] = tree_hash(kind, inventory)
    with tempfile.TemporaryDirectory(dir=dest.parent) as temp:
        pack = Path(temp) / "data"
        pack.mkdir()
        for key, data in buffers.items():
            payload = lzma.compress(data, preset=6)
            stats[key + "_xz"] = len(payload)
            (pack / (key + ".xz")).write_bytes(payload)
        stats["total_xz"] = sum(stats[key + "_xz"] for key in buffers)
        pack.rename(dest)
    return dict(stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=ROOTS)
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--library", type=Path, help="Ссылаться на точные совпадения с мобильным деревом")
    parser.add_argument("--measure", action="store_true", help="Дополнительно сравнить с обычным сжатием")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--functions", action="store_true", help="Убрать тела Term.value и Term.fits")
    mode.add_argument("--formula", action="store_true", help="Убрать также Term.format и Formula.parse")
    args = parser.parse_args()
    print(json.dumps(capture(args.source, args.dest, args.kind, args.measure, args.library,
                             args.functions, args.formula), indent=2))
