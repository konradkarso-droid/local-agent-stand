"""Новые библиотеки R101. Набор входов, контроль и условия отбора из R96."""
from construction.research.panel82 import source
from construction.research.transfer96 import transfer

SEEDS = (101, 102, 103, 104, 105)


def fresh(seed):
    if seed not in SEEDS:
        raise ValueError("Библиотека вне плана")
    template = transfer()
    old = source(96)
    new = source(seed)
    marker = "    val lo = Int.MIN_VALUE"
    prefix, end = old.split(marker)
    changed, same = new.split(marker)
    if end != same or not template.startswith(prefix + marker):
        raise ValueError("Изменилось что-то кроме библиотек R82")
    return (changed + template[len(prefix):]).replace("PanelPart82", f"PanelPart{seed}")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed", type=int, choices=SEEDS)
    print(fresh(parser.parse_args().seed), end="")
