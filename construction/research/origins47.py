"""Контроль R47. Выбор источника и аудит квитанций из опыта D02."""
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research.r47 import FACTS, execute, oracle, synthesize, tokens


def check(sc, domain, event, plan, received, recorded, graph, read):
    """Квитанции исходных полей проверяем до чтения второго пути."""
    traces = []
    for role, value, reported in zip(FACTS[domain][0], recorded, received, strict=True):
        scope = sc.Scope(domain, "1", (event, role))
        trace = sc.Trace(scope, "plan", f"{event}/{role}/a")
        status = sc.audit(trace, sc.Receipt(trace, value), reported)
        if status != "same":
            return status
        traces.append(trace)
    # Повторный замер тех же фактов, без права заменить независимую
    # контрольную пробу на другом входе. У всех полей один источник записи.
    for original in traces:
        candidate = sc.Trace(original.scope, "items", original.packet + "/b")
        if sc.select(original.scope, [original], [candidate], graph, replay=True) is None:
            return "open"
    other = read()
    if received != other:
        return "different_input"
    return "agree" if execute(plan, received) == tokens(domain, other) else "different_output"


def run(sc):
    # Оба пути ведут к одному предку через разные промежуточные записи.
    shared = {"plan": ("a",), "items": ("b",), "a": ("source",),
              "b": ("source",), "source": ()}
    unknown = {k: v for k, v in shared.items() if k != "source"}
    separate = {"plan": ("a",), "items": ("b",), "a": (), "b": ()}
    counts = {}
    for domain, facts in FACTS.items():
        plan = synthesize(facts)
        for event, row in enumerate(product(range(1, 7), repeat=len(facts[0]))):
            swapped = (row[1], row[0], *row[2:])
            if swapped == row:
                continue
            # Условия задаются до расчётов. Эталон доступен только измерителю.
            cases = (
                ("shared", swapped, swapped, shared, swapped),
                ("unknown", swapped, swapped, unknown, swapped),
                ("hidden", swapped, swapped, separate, swapped),
                ("independent", swapped, swapped, separate, row),
                ("in_transit", swapped, row, separate, swapped),
                ("clean", row, row, separate, row),
                ("clean_shared", row, row, shared, row),
            )
            for name, received, recorded, graph, witness in cases:
                count = counts.setdefault(name, Counter())

                def read():
                    count["reads"] += 1
                    return witness

                status = check(sc, domain, event, plan, received, recorded, graph, read)
                count[status] += 1
                if status == "agree" and execute(plan, received) != oracle(domain, row):
                    count["false"] += 1
    return counts


def load(desktop):
    path = Path(desktop).resolve() / "source_check.py"
    if sha256(path.read_bytes()).hexdigest() != "7b73aeab081ec92c98436411df7b632e840497a99350f9afece4c6a61e3c9d6b":
        raise ValueError("Для повтора нужна редакция source_check.py из agent-mobile 034df41")
    sys.path.insert(0, str(path.parent))
    import source_check
    if Path(source_check.__file__).resolve() != path:
        raise ValueError("Загружена другая копия source_check")
    return source_check


if __name__ == "__main__":
    print(json.dumps(run(load(sys.argv[1])), indent=2))
