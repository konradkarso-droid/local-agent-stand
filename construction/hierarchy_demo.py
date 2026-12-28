"""Формирование модулей в порядке от отдельных расчётов к общей программе."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import composition, composition_demo, hierarchy_study, nested_study, study


def graph(result):
    if result["status"] != "candidate":
        raise ValueError("Дерево не прошло контроль")
    calls = result["calls"]
    inputs = [f"x{i+1}" for i in range(sum(len(call.slots) for call in calls))]
    data = composition_demo.leaf_graph(calls, inputs)
    by_slots = {call.slots: step for call, step in zip(calls, data.pop("sum"), strict=True)}
    modules = {}

    def add(node):
        if isinstance(node, composition.Call):
            return by_slots[node.slots]
        left, right = add(node.left), add(node.right)
        args = sorted(left["args"] + right["args"], key=inputs.index)
        link = node.rule
        name = "calculate" if node is result["root"] else f"module{len(modules)+1}"
        modules[name] = dict(inputs=args, left=left, right=right,
                             rule=dict(first=link.first, second=link.second, amount=link.amount))
        return dict(function=name, args=args)

    root = add(result["root"])
    if root["args"] != inputs or len(modules) != len(calls) - 1:
        raise ValueError("Неполная карта вызовов")
    data["modules"] = modules
    return data


def demo(forge, out):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    ws = nested_study.workshop_set(forge)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "programs"
        for index, spec in enumerate(hierarchy_study.tests.DEMO, 1):
            result, checks = hierarchy_study.attempt(ws, spec)
            data = graph(result)
            for name, source in composition_demo.emit(forge, data).items():
                path = folder / f"{index:02d}" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8", newline="\n")
            print(json.dumps(dict(program=index, inputs=len(data["inputs"]),
                                  questions=len(result["questions"]), costs=result["costs"],
                                  checks=len(checks), modules=len(data["modules"]),
                                  leaf_functions=len(data["functions"]))))
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    demo(study.load_forge(args.forge), args.out)
