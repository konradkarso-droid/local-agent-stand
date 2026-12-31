"""Сверка файловой реализации с предметным эталоном R45. Нужны kotlinc и JDK 17."""
from itertools import product
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from construction.research.r45 import oracle


def main():
    cases, expected = [], []
    for initial in range(5):
        for moves in product((-4, -3, -2, -1, 1, 2, 3, 4), repeat=3):
            events = [("+" if n > 0 else "-", abs(n)) for n in moves]
            cases.append(" ".join(map(str, (initial, *moves))))
            expected.append(" ".join(f"{n}/{status}" for n, status in oracle(initial, events)))
    with tempfile.TemporaryDirectory() as work:
        jar = Path(work) / "history.jar"
        subprocess.run(["kotlinc", ROOT / "StockJournal.kt", ROOT / "tests/StockHistory.kt",
                        "-include-runtime", "-d", jar], check=True, timeout=120)
        out = subprocess.run(["java", "-Xmx128m", "-jar", jar, work],
                             input="\n".join(cases) + "\n", text=True, stdout=subprocess.PIPE,
                             check=True, timeout=360)
    for case, want, seen in zip(cases, expected, out.stdout.splitlines(), strict=True):
        if seen != want:
            raise ValueError((case, want, seen))
    print(len(cases), "историй,", 3 * len(cases), "движений, отказов",
          sum(row.count("refused") for row in expected), "— совпали с R45")


if __name__ == "__main__":
    main()
