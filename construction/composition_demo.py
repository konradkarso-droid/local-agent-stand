"""Выдача функций, связей и проверяемых исходников на двух языках."""
import argparse
from itertools import permutations
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import composition as build, composition_study as lab, nested_demo, nested_study, study


def graph(result):
    if (result["status"] != "candidate" or result["mode"] == "ordered"
            or len(result["alternatives"]) != 1):
        raise ValueError("Для выпуска нужны проверенные однозначные границы")
    data = leaf_graph(result["calls"], list("abcdefghijkl"[:sum(len(c.slots) for c in result["calls"])]))
    link = result.get("link")
    data["joint"] = None if link is None else dict(first=link.first, second=link.second, amount=link.amount)
    return data


def leaf_graph(calls, inputs):
    if sorted(i for c in calls for i in c.slots) != list(range(len(inputs))):
        raise ValueError("Неполное разбиение")
    templates, functions, steps, rules = [], {}, [], {}
    for call in calls:
        match = None
        key = build.signature([call])
        # Номера входов, порядок записи и скобки могут различаться.
        # Для переноса нужны одинаковые многочлен и обе границы с поправками.
        for name, length, plan in templates:
            if length != len(call.slots):
                continue
            for slots in permutations(call.slots):
                if build.signature([build.Call(slots, plan)]) == key:
                    match = name, slots
                    break
            if match:
                break
        if not match:
            name = "calculate" if len(calls) == 1 else f"item{len(templates)+1}"
            plan = call.plan
            body = nested_demo.graph(plan, len(call.slots))
            if plan.axis is not None:
                rule = plan.outer, plan.inner, plan.low, plan.high
                body["helper"] = rules.setdefault(rule, f"adjustment{len(rules)+1}")
            templates.append((name, len(call.slots), plan))
            functions[name] = body
            match = name, call.slots
        name, slots = match
        steps.append(dict(function=name, args=[inputs[i] for i in slots]))
    helpers = {v: dict(outer=k, inner=m, low=a, high=b) for (k, m, a, b), v in rules.items()}
    return dict(inputs=inputs, sum=steps, functions=functions, helpers=helpers)


def render(data, python):
    """Формируем граф без промежуточного исполнения произвольного текста."""
    def function(name, params, body):
        args = ", ".join(f"{p}: {'int' if python else 'Int'}" for p in params)
        report = name == "calculate" and "feedback" in data
        header = (f"def {name}({args}) -> {'str' if report else 'int'}:" if python
                  else f"fun {name}({args}): {'String' if report else 'Int'} {{")
        return "\n".join([header, *("    " + line for line in body)]) + ("\n" if python else "\n}\n")

    def guard(test, value):
        return (f"if {test}:\n        return {value}" if python else f"if ({test}) return {value}")

    def assign(name, expr):
        return f"{'' if python else 'val '}{name} = {expr}"

    helpers, imports, main = [], [], None
    for name, rule in data["helpers"].items():
        body = [guard(f"part < {rule['outer']}", 0),
                guard(f"value >= {rule['inner']}", rule["high"]), f"return {rule['low']}"]
        helpers.append(function(name, ["part", "value"], body))
    for name, fn in data["functions"].items():
        body = []
        for step in fn["calculations"]:
            a, b = step["inputs"]
            body.append(assign(step["id"], f"{a} {step['op']} {b}"))
        if "helper" in fn:
            helper = fn["helper"]
            axis = fn["conditions"][1]["input"]
            body.append(f"return base + {helper}(part, {axis})")
        else:
            if fn["conditions"]:
                test, = fn["conditions"]
                body.append(guard(f"part >= {test['threshold']}", f"base + ({test['above']})"))
            body.append("return base")
        code = function(name, fn["inputs"], body)
        if name == "calculate":
            main = code
            if "helper" in fn:
                imports.append(fn["helper"])
        else:
            imports.append(name)
            helpers.append(code)
    if "steps" in data:
        both = "and" if python else "&&"
        for name, rule in data["operations"].items():
            test = f"left >= {rule['first']} {both} right >= {rule['second']}"
            if rule["subtotal"]:
                body = [assign("total", "left + right"),
                        guard(test, f"total + ({rule['amount']})"), "return total"]
            else:
                body = [guard(test, rule["amount"]), "return 0"]
            helpers.append(function(name, ["left", "right"], body))
            imports.append(name)
        body = []
        for name, step in data["steps"].items():
            body.append(assign(name, f"{step['function']}({', '.join(step['args'])})"))
        if "feedback" in data:
            template = "feedback_runtime.py" if python else "Feedback.kt"
            helpers.insert(0, Path(__file__).with_name(template).read_text(encoding="utf-8"))
            values = ", ".join(data["totals"])
            snapshot = data.get("snapshot", [])
            if any(type(i) is not int or not 0 <= i < len(data["feedback"]) for i in snapshot):
                raise ValueError("Неверный номер правила")
            packed = ",\n        ".join(("" if python else "Arc") + "(" + ", ".join(map(str, arc)) + ")"
                                        for arc in data["feedback"])
            if python:
                imports.append("finish")
                extra = f", snapshot={snapshot}" if snapshot else ""
                body.append(f"return finish([{values}], [\n        {packed}\n    ]{extra})")
            elif snapshot:
                args = f"listOf({values}), listOf(\n        {packed}\n    )"
                body.append(f"return retryCycle({args}, setOf({', '.join(map(str, snapshot))}))")
            else:
                body.append(f"return Feedback(listOf({values}), listOf(\n        {packed}\n    )).finish()")
        else:
            body.append("return " + " + ".join(data["totals"] + data["adjustments"]))
        main = function("calculate", data["inputs"], body)
    if "modules" in data:
        imports.clear()
        both = "and" if python else "&&"
        for name, info in data["modules"].items():
            body = []
            for side in ("left", "right"):
                step = info[side]
                body.append(assign(side, f"{step['function']}({', '.join(step['args'])})"))
            rule = info["rule"]
            test = f"left >= {rule['first']} {both} right >= {rule['second']}"
            body.extend([assign("total", "left + right"),
                         guard(test, f"total + ({rule['amount']})"), "return total"])
            code = function(name, info["inputs"], body)
            if name == "calculate":
                main = code
                imports.extend(dict.fromkeys(info[s]["function"] for s in ("left", "right")))
            else:
                helpers.append(code)
    if main is None:
        body, names = [], []
        for i, step in enumerate(data["sum"], 1):
            names.append(f"value{i}")
            body.append(assign(names[-1], f"{step['function']}({', '.join(step['args'])})"))
        if data["joint"]:
            rule = data["joint"]
            both = "and" if python else "&&"
            test = f"left >= {rule['first']} {both} right >= {rule['second']}"
            helpers.append(function("joint", ["left", "right"],
                                    [guard(test, rule["amount"]), "return 0"]))
            imports.append("joint")
            names.append("joint(value1, value2)")
        body.append("return " + " + ".join(names))
        main = function("calculate", data["inputs"], body)
    if python and imports:
        main = "from parts import " + ", ".join(imports) + "\n\n" + main
    return main, "\n".join(helpers)


def programs(forge, result):
    return emit(forge, graph(result))


def emit(forge, data):
    files = forge.launchers(len(data["inputs"]))
    if len(data["inputs"]) > 4:
        files = {path: text.replace("целых числа от", "целых чисел от") for path, text in files.items()}
    for py, names in ((True, ("python/calculation.py", "python/parts.py")),
                      (False, ("kotlin/Calculation.kt", "kotlin/Parts.kt"))):
        files.update(zip(names, render(data, py), strict=True))
    files["map.json"] = json.dumps(data, indent=2) + "\n"
    return files


def demo(forge, out, linked=False):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    ws = nested_study.workshop_set(forge)
    if linked:
        import linked_examples as examples
    else:
        examples = lab.tests
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "programs"
        for index, spec in enumerate(examples.DEMO, 1):
            if linked:
                result, checks = lab.attempt(ws, examples.TASKS[index-1], mode="linked")
                answers = []
            else:
                result, checks, answers = lab.trial(ws, spec, "sketch")
            files = programs(forge, result)
            for name, source in files.items():
                path = folder / f"{index:02d}" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8", newline="\n")
            graph_data = json.loads(files["map.json"])
            print(json.dumps(dict(program=index, questions=len(result["questions"]),
                                  hints=answers, checks=checks, costs=result["costs"],
                                  calls=len(graph_data["sum"]), functions=len(graph_data["functions"]),
                                  helpers=len(graph_data["helpers"]))))
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("--linked", action="store_true", help="Общее условие по итогам двух функций")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    demo(study.load_forge(args.forge), args.out, args.linked)
