"""Построить 16 учебных программ с условием, без запуска исходников."""
import argparse
import json
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import branch_examples
from construction import branches, branch_study, study


def demo(forge, out):
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    workshops = {n: branches.Workshop(forge, n) for n in (3, 4)}
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp) / "programs"
        for index, (n, target) in enumerate(branch_examples.TASKS, 1):
            opening = (11, 13, 17, 19)[:n]
            history = []

            def answer(x):
                y = target(*x)
                history.append((x, y))
                return y

            def control(guess, used):
                return [(x, target(*x)) for x in branch_study.checks(n, guess, used)]

            result = workshops[n].build((opening, answer(opening)), answer, control,
                                        hints=branches.mentions(branch_study.TEXT))
            if result["status"] != "candidate":
                raise ValueError((index, result["status"]))
            for name, source in result["files"].items():
                path = folder / f"{index:02d}" / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(source, encoding="utf-8", newline="\n")
            print(json.dumps(dict(program=index, examples=history, guard=result["guard"].expression(),
                                  change=result["change"])), flush=True)
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        folder.rename(out)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--forge", type=Path, required=True)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    demo(study.load_forge(args.forge), args.out)
