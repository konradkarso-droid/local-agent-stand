"""Карта расчёта и два комплекта консольных исходников по одному плану."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import nested_study as lab, parts, study


def graph(plan, n):
    """У одинаковых узлов один идентификатор. Порядок уже топологический."""
    names = "abcd"[:n]
    nodes, refs = [], {}

    def add(tree):
        if type(tree) is int:
            return names[tree]
        if tree not in refs:
            op, a, b = tree
            pair = [add(a), add(b)]
            name = "part" if tree == plan.piece else "base" if tree == plan.root else f"step{len(nodes)+1}"
            refs[tree] = name
            nodes.append(dict(id=name, op=op, inputs=pair))
        return refs[tree]

    if plan.piece is not None:
        add(plan.piece)
    if add(plan.root) != "base" or (plan.piece is not None and
                                   not any("part" in node["inputs"] for node in nodes)):
        raise ValueError("Нет связи между промежуточным и итоговым расчётом")
    branches = []
    if plan.piece is not None:
        branches.append(dict(id="outer", input="part", threshold=plan.outer,
                             interval=parts.interval(plan.piece, plan.outer), below=0, above=plan.low))
        if plan.axis is not None:
            branches[0]["above"] = "inner"
            branches.append(dict(id="inner", input=names[plan.axis], threshold=plan.inner,
                                 interval=(plan.inner, plan.inner), below=plan.low, above=plan.high))
    return dict(inputs=list(names), calculations=nodes, conditions=branches, result="base")


def render(data, python):
    names = data["inputs"]
    params = ", ".join(f"{key}: {'int' if python else 'Int'}" for key in names)
    calls = {"+": "add", "-": "subtract", "*": "multiply"}
    ops = sorted({calls[node["op"]] for node in data["calculations"]})
    lines = ([f"from parts import {', '.join(ops)}", "", f"def calculate({params}) -> int:"]
             if python else [f"fun calculate({params}): Int {{"])
    for node in data["calculations"]:
        a, b = node["inputs"]
        expr = f'{calls[node["op"]]}({a}, {b})'
        lines.append(f'    {"" if python else "val "}{node["id"]} = {expr}')

    def output(value):
        return "return base" + (f" {'+' if value > 0 else '-'} {abs(value)}" if value else "")

    def branch(i, indent):
        test = data["conditions"][i]
        cond = f'{test["input"]} >= {test["threshold"]}'
        lines.append(indent + (f"if {cond}:" if python else f"if ({cond}) {{"))
        if test["above"] == "inner":
            branch(i + 1, indent + "    ")
        else:
            lines.append(indent + "    " + output(test["above"]))
        if not python:
            lines.append(indent + "}")
        lines.append(indent + output(test["below"]))

    if data["conditions"]:
        branch(0, "    ")
    else:
        lines.append("    return base")
    if not python:
        lines.append("}")
    return "\n".join(lines) + "\n"


def programs(workshop, outcome):
    if outcome["status"] != "candidate":
        raise ValueError("Поиск не пройден")
    plan = outcome["plan"]
    f, n = workshop.forge, workshop.n
    data = graph(plan, n)
    files = f.launchers(n)
    for lang in f.LANGUAGES:
        group = f.sources(plan.root, n, lang)
        group["calculation.py" if lang == "python" else "Calculation.kt"] = render(data, lang == "python")
        for path, code in group.items():
            files[lang + "/" + path] = code
    files["map.json"] = json.dumps(data, indent=2) + "\n"
    return files


def demo(forge, out):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    ws = lab.workshop_set(forge)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "programs"
        for index, task in enumerate(lab.tasks.TASKS, 1):
            result, held = lab.attempt(ws, task, budget=20)
            files = programs(ws[task[0]], result)
            for name, source in files.items():
                path = folder / f"{index:02d}" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8", newline="\n")
            rows = [(11, 13, 17, 19)[:task[0]], *result["questions"]]
            print(json.dumps(dict(program=index, examples=[(x, task[1](*x)) for x in rows],
                                  controls=held, forecasts=result["costs"])), flush=True)
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    demo(study.load_forge(args.forge), args.out)
