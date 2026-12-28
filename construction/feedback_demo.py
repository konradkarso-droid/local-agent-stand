"""Выпуск проверенного графа с обратными связями на Python и Kotlin."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from construction import composition_demo, feedback_study as lab, nested_study, shared_demo, study


def graph(result):
    if result["status"] != "candidate" or "arcs" not in result:
        raise ValueError("Не проверены направления поправок")
    data = shared_demo.graph(result)
    for charge in data.pop("adjustments"):
        del data["steps"][charge]
    data["operations"] = {name: op for name, op in data["operations"].items() if op["subtotal"]}
    # Номера входов правил — индексы в totals, отсчёт с нуля.
    data["feedback"] = result["arcs"]
    return data


def demo(forge, out):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    ws = nested_study.workshop_set(forge)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "programs"
        for index, spec in enumerate(lab.examples.DEMO, 1):
            static = lab.prepare(ws, spec)
            result, _ = lab.attempt(ws, spec, static)
            data = graph(result)
            for name, source in composition_demo.emit(forge, data).items():
                path = folder / f"{index:02d}" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8", newline="\n")
            print(json.dumps(dict(program=index, inputs=len(data["inputs"]),
                                  questions=len(static["questions"]), routing=result["routing"],
                                  totals=len(data["totals"]), rules=len(data["feedback"]))))
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    demo(study.load_forge(args.forge), args.out)
