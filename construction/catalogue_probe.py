"""Совместимость планов Кузницы с каталогом Windows. Только на доверенных учебных заданиях."""
import argparse
from dataclasses import dataclass
from itertools import product
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import windows_catalogue
from construction import engine, nested_study, process_study as lab, study, verify


def substitute(tree, slots):
    if type(tree) is int:
        return slots[tree]
    op, a, b = tree
    return op, substitute(a, slots), substitute(b, slots)


@dataclass(frozen=True)
class Binding:
    rule: str
    slots: tuple
    join: tuple = ()

    def kind(self, tree, n):
        if self.join:
            return "split"
        if len(self.slots) > n:
            return "repeat"
        return "direct" if windows_catalogue.postfix(tree) == self.rule else "equivalent"


def index(forge, n):
    if n not in (3, 4):
        raise ValueError("Нужны три или четыре входа")
    plain = tuple(range(n))
    choices = [plain]
    if n == 3:
        # Четвёртый слот получает значение уже известного входа.
        choices.extend((*plain, j) for j in plain)
    bindings = {}
    for slots in choices:
        for tree in forge.rules(len(slots)):
            signature = engine.signature(substitute(tree, slots))
            bindings.setdefault(signature, Binding(windows_catalogue.postfix(tree), slots))
    return bindings


def leaves(tree):
    if type(tree) is int:
        return (tree,)
    return leaves(tree[1]) + leaves(tree[2])


def split_once(forge, tree, n):
    """Пять листьев в одном расчёте. В каталог передаются только исходные входы."""
    if (n != 4 or len(leaves(tree)) != 5 or set(leaves(tree)) != set(range(n))
            or engine.bound(tree, 100) + 4 >= 2**31):
        return None
    op, left, right = tree
    large_left = len(leaves(left)) > len(leaves(right))
    large, small = (left, right) if large_left else (right, left)
    slots = leaves(large)
    key = engine.signature(large)
    for candidate in forge.rules(len(slots)):
        if engine.signature(substitute(candidate, slots)) == key:
            # Малая ветвь содержит один вход или операцию над двумя входами.
            term = (small,) if type(small) is int else small
            join = ("left" if large_left else "right", op, *term)
            return Binding(windows_catalogue.postfix(candidate), slots, join)
    return None


def check(command, binding, plan, n, base, expected, *, rows=None):
    if (plan.low, plan.high) != (0, -4) or plan.axis is None:
        raise ValueError("Проба поддерживает только два условия с единственной скидкой 4")
    op, a, b = plan.piece
    args = [binding.rule, "".join(map(str, binding.slots)), op, a, b, plan.outer, plan.axis, plan.inner]
    args.extend(binding.join)
    if rows is None:
        rows = list(product(lab.samples.GRID, repeat=n))
    # В Windows java.exe может раскрыть аргумент "*" в имена файлов.
    # Формула и обе операции передаются вместе с числами по stdin.
    header = " ".join(map(str, args)) + "\n"
    data = header + "".join(" ".join(map(str, x)) + "\n" for x in rows)
    out = subprocess.check_output(command, input=data, text=True, timeout=60)
    for x, line in zip(rows, out.splitlines(), strict=True):
        if line != f"{base(*x)} {expected(*x)}":
            raise ValueError(f"Расхождение на входе {x}")
    return len(rows)


def run(src, compiler):
    forge = study.load_forge(src)
    ws = nested_study.workshop_set(forge)
    refs = nested_study.references(ws)
    bindings = {n: index(forge, n) for n in (3, 4)}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        windows_catalogue.build(src, work / "catalogue.jar")
        home = verify.kotlin_home(compiler, work)
        command = verify.compile_sources(home, work, [
            work / "CompiledRules.kt", Path(__file__).with_name("CatalogueProbe.kt")])
        total = 0
        for i, (n, expected) in enumerate(lab.samples.TASKS, 1):
            result, verdict, _ = lab.attempt(ws, refs, i, 42, 30, 0, "result")
            if verdict != "right":
                raise ValueError(f"План {i} не прошёл контроль")
            plan = result["plan"]
            binding = bindings[n].get(engine.signature(plan.root))
            if binding is None:
                binding = split_once(forge, plan.root, n)
            if binding is None:
                raise ValueError(f"Нет представления для учебного задания {i}")
            _, base = lab.samples.tasks.examples.TASKS[i - 1]
            count = check([*command, "probe.CatalogueProbeKt"], binding, plan, n, base, expected)
            print(i, binding.kind(plan.root, n), binding.rule, binding.slots, binding.join, count, flush=True)
            total += count
        print("rows", total)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--compiler", type=Path, required=True)
    args = parser.parse_args()
    run(args.forge.resolve(), args.compiler)
