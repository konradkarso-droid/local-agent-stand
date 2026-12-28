
"""Сборка в новом каталоге. Без однозначной правки и сверки выпуск закрыт."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import repair_examples as examples
from construction import composition_demo, cycle_repair, feedback_demo, feedback_study
from construction import nested_study, study
from construction.feedback_runtime import finish, run


def diagnose(arcs, base, expected):
    probes = list(cycle_repair.isolate(len(base), arcs))
    groups = cycle_repair.requirements(arcs, [base, *probes])
    cases = groups["cycle"]
    if not cases or cases[0].base != base:
        raise ValueError("Исходный цикл не воспроизведён")
    open_plan = cycle_repair.search(arcs, cases, mode="guided")
    alternatives = []
    for patch in open_plan.alternatives:
        row = run(base, arcs, snapshot=patch).states[-1]
        alternatives.append(dict(snapshot=patch, final=row))
    # Численное требование — часть задания. Закрытая проверка не участвует.
    cases[0] = cycle_repair.Requirement(base, expected)
    plan = cycle_repair.search(arcs, cases, mode="guided")
    return plan, alternatives


def build(ws, index):
    spec = examples.DEMO[index]
    static = feedback_study.prepare(ws, spec)
    result, _ = feedback_study.attempt(ws, spec, static)
    data = feedback_demo.graph(result)
    order = feedback_study.check_graph(result, spec)
    arcs = data["feedback"]
    base = tuple(examples.START[index][i] for i in order)
    goal = tuple(examples.GOAL[index][i] for i in order)
    plan, alternatives = diagnose(arcs, base, goal)
    data["snapshot"] = plan.patch
    data["repair"] = dict(initial=base, expected=goal, alternatives=alternatives,
                          bound=cycle_repair.convergence_bound(len(base), arcs, plan.patch))
    validate(ws, result, data, examples, index)
    return data


def validate(ws, result, data, suite, index):
    # Последнее вето по заданию, включая контрольные входы с другим поведением.
    n, target = suite.TASKS[index]
    for x in suite.rows(n, index+1):
        values = tuple(node.value(ws[3].forge, x) for node in result["root"].roots)
        if finish(values, data["feedback"], data["snapshot"]) != target(*x):
            raise ValueError("Контроль отклонил правку")


def demo(forge, out, *, builder=build, count=len(examples.DEMO)):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    ws = nested_study.workshop_set(forge)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "programs"
        for index in range(count):
            data = builder(ws, index)
            for name, source in composition_demo.emit(forge, data).items():
                path = folder / f"{index+1:02d}" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8", newline="\n")
            print(json.dumps(dict(program=index+1, inputs=len(data["inputs"]),
                                  snapshot=data["snapshot"], **data["repair"])))
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    demo(study.load_forge(args.forge), args.out)
