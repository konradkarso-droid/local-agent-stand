"""Теневой опыт с общим окном при нехватке истории. Только синтетика, без запуска агента."""
from collections import Counter
from itertools import combinations, product
import json
from random import Random

from app import forge_watch as fw
from experiments.watch_targets import FILES, MODES, inputs, step


def compare(counts, mode, steps):
    """Один режим, одна задача и не более семи наборов целей. Вытеснения нет."""
    watch = fw.Watch()
    shared, local = [], {}
    for i, (targets, reads) in enumerate(steps):
        rows = local.setdefault(targets, [])
        # Оба варианта рассчитываем до сообщения факта и только при прогреве.
        common = fw.predict(shared) if len(rows) < 3 else None
        cautious = common if len(rows) == 2 and rows == [common, common] else None
        before, after = step(watch, str(i), *inputs(mode, targets, FILES), reads)
        baseline = before["expected"]
        actual = bool(set(targets).intersection(reads))
        if before["samples"] != len(rows) or not after["verified"] or after["actual"] is not actual:
            raise AssertionError("не совпали размер истории или привязка факта")
        counts["sessions"] += 1
        counts["abstain" if baseline is None else "match" if baseline is actual else "miss"] += 1
        for key, candidate in (("common", common), ("cautious", cautious)):
            if candidate is None:
                continue
            if baseline is not None:
                raise AssertionError("теневой расчёт затронул уже выданный прогноз")
            counts[key + ("_match" if candidate is actual else "_miss")] += 1
        shared = (shared + [actual])[-12:]
        local[targets] = (rows + [actual])[-12:]


def run():
    totals = {name: Counter() for name in ("mixed", "uniform", "exhaustive")}
    # Те же перестановки, что в experiments.watch_targets.series.
    rng = Random(82)
    for mode in MODES:
        for name in FILES:
            order = [group for n in (1, 2, 3) for group in combinations(FILES, n)]
            steps = []
            for _ in range(16):
                rng.shuffle(order)
                steps.extend((group, (name,)) for group in order)
            compare(totals["mixed"], mode, steps)
            compare(totals["uniform"], mode, [(group, FILES) for group, _ in steps])

    # Меняется A, затем B, затем снова A. Перебираем все 2^12 последовательностей
    # обращения к изменённому файлу. Итоговый снимок в каждом сеансе одинаков.
    a, b = FILES[:1], FILES[1:2]
    targets = [a] * 4 + [b] * 4 + [a] * 4
    for facts in product((False, True), repeat=len(targets)):
        compare(totals["exhaustive"], "changed", [(group, group if value else ())
                                                  for group, value in zip(targets, facts)])
    return totals


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
