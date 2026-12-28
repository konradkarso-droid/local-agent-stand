"""Выпуск программы с вычислением каждого промежуточного итога один раз."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import composition, composition_demo, nested_study, shared_study, study


def graph(result):
    if result["status"] != "candidate":
        raise ValueError("Граф не прошёл контроль")
    calls, network = result["calls"], result["root"]
    inputs = [f"x{i+1}" for i in range(sum(len(call.slots) for call in calls))]
    data = composition_demo.leaf_graph(calls, inputs)
    steps = {f"value{i}": step for i, step in enumerate(data.pop("sum"), 1)}
    by_slots = {call.slots: name for call, name in zip(calls, steps, strict=True)}
    operations, templates = {}, {}

    def add(name, left, right, rule, subtotal):
        # Совпадение формул позволяет переиспользовать функцию. Итоги
        # двух вызовов с разными аргументами всё равно храним раздельно.
        key = (subtotal, rule)
        if key not in templates:
            function = "compute_" + name
            templates[key] = function
            operations[function] = dict(subtotal=subtotal, first=rule.first,
                                        second=rule.second, amount=rule.amount)
        steps[name] = dict(function=templates[key], args=[left, right])
        return name

    def build(node):
        if isinstance(node, composition.Call):
            return by_slots.pop(node.slots)
        left = build(node.left)
        right = build(node.right)
        return add(f"module{len(steps)-len(calls)+1}", left, right, node.rule, True)

    roots = [build(node) for node in network.roots]
    if by_slots:
        raise ValueError("Неполная карта вызовов")
    charges = [add(f"rule{i}", roots[e.left], roots[e.right], e.rule, False)
               for i, e in enumerate(network.edges, 1)]
    data.update(steps=steps, operations=operations, totals=roots, adjustments=charges,
                equivalent_roots=result["costs"].get("equivalent_roots", 0))
    return data


def expanded_steps(data):
    """Модель цены без переиспользования. Разворачиваем каждое чтение
    локального значения в отдельное вычисление всего поддерева."""
    sizes = dict.fromkeys(data["inputs"], 0)
    for name, step in data["steps"].items():
        sizes[name] = 1 + sum(sizes[arg] for arg in step["args"])
    return sum(sizes[name] for name in data["totals"] + data["adjustments"])


def demo(forge, out):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    ws = nested_study.workshop_set(forge)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "programs"
        for index, spec in enumerate(shared_study.tests.DEMO, 1):
            result, checks = shared_study.attempt(ws, spec)
            data = graph(result)
            for name, source in composition_demo.emit(forge, data).items():
                path = folder / f"{index:02d}" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8", newline="\n")
            print(json.dumps(dict(program=index, inputs=len(data["inputs"]),
                                  questions=len(result["questions"]), costs=result["costs"],
                                  checks=len(checks), totals=len(data["totals"]),
                                  rules=len(data["adjustments"]), steps=len(data["steps"]),
                                  expanded=expanded_steps(data),
                                  operations=len(data["operations"]))))
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    demo(study.load_forge(args.forge), args.out)
