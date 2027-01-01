"""Два направления сверки. Гипотеза из каталога не равна приёмке."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

from construction.research.bridge107 import SEEDS
from construction.research.monitor100 import missing
from construction.research.observe108 import BATCH, observe
from construction.research.rebuild109 import cases, neighbours, rebuild, verify
from construction.research.recovery97 import columns, questions, varying

COUNTS = (98, 54, 111, 126, 163, 131, 94)


def reserve(rows, forecasts):
    """После просмотра всех соседей и выходов неопределённость может
    остаться только внутри одинаковых классов наблюдения."""
    unresolved = []
    for pos in varying(rows):
        groups = defaultdict(list)
        for i, row in enumerate(rows):
            key = tuple(row[j] for j in columns(rows) if j != pos), forecasts[i]
            groups[key].append(i)
        for group in groups.values():
            if len({rows[i][pos] for i in group}) > 1:
                unresolved.append((pos, group))
    total = sum(len(group) for _, group in unresolved)
    best, choice = 0, None
    for bit in questions(rows, sorted({pos for pos, _ in unresolved})):
        if bit.kind != "cut":
            continue
        solved = 0
        for pos, group in unresolved:
            if pos == bit.left:
                for value in (False, True):
                    values = [rows[i][pos] for i in group if bit.read(rows[i]) == value]
                    if len(set(values)) == 1:
                        solved += len(values)
        if solved > best:
            best, choice = solved, bit
    return choice, total, best


def examine(case, measured, stats):
    paths, rows = rebuild(case.pool, case.inputs, case.outputs)
    if rows != case.rows:
        raise ValueError("Повторный перебор не совпал с исходной таблицей")
    targets = varying(rows)
    stats["scope"].update(tasks=1, triples=len(case.pool)**3, candidates=len(paths),
                          gaps=len(targets), worlds=len(rows)*len(targets),
                          predictions=len(rows)*len(case.tests))
    forecast = case.forecast
    saved, count, gain = reserve(rows, forecast)
    stats["reserve"].update(before=count, expected=gain, stored=int(saved is not None))
    # По одному биту до потери, место потери ещё неизвестно.
    codes = tuple(saved.read(row) for row in rows) if saved else ()
    all_ids = tuple(range(len(rows)))
    for pos in targets:
        complete = Counter()
        for i, (guess, truth, _) in enumerate(missing(rows, pos)):
            masked = rows[i][:pos] + (None,) + rows[i][pos+1:]
            ids = neighbours(rows, pos, masked)
            if i not in ids:
                raise ValueError("Потерян допустимый мир")
            # Для старого режима физически исключаем строку с ответом.
            short = tuple(j for j in ids if i != j)
            if guess is None:
                stats["old"]["open"] += 1
            elif not short:
                stats["old"]["stop"] += 1
            else:
                status = "right" if truth == guess else "wrong"
                stats["old"][status] += 1
                for mode in ("first", "select", "all"):
                    (result, value), used = verify(rows, forecast, short, pos, measured[i].__getitem__, mode)
                    if result != "conflict" and value != guess:
                        raise ValueError("Нарушена вложенность проверок")
                    stats["old." + mode][status + "." + result] += 1
                    stats["old." + mode]["reads"] += len(used)
            # Во встречном опыте внешний ответ подменяется одним из других
            # возможных на том же входе. Никаких остальных ответов не даём.
            for k, actual in enumerate(measured[i]):
                alternatives = {p[k] for p in forecast} - {actual}
                supported = {forecast[j][k] for j in ids}
                if actual not in supported:
                    raise ValueError("Отказ на исправном результате")
                stats["reverse"].update(clean=1, tried=len(alternatives),
                                        missed=len(alternatives & supported),
                                        detected=len(alternatives - supported))
            for mode in ("none", "first", "select", "all", "external", "reserved"):
                candidates = all_ids if mode == "external" else ids
                strategy = "all" if mode in ("external", "reserved") else mode
                if mode == "reserved" and saved:
                    candidates = tuple(j for j in ids if saved.read(rows[j]) == codes[i])
                (status, found), used = verify(rows, forecast, candidates, pos,
                                               measured[i].__getitem__, strategy)
                if status == "conflict" or (found is not None and found != truth):
                    raise ValueError("Ошибочное восстановление в полном каталоге")
                stats[mode][status] += 1
                stats[mode]["reads"] += len(used)
                if status == "one":
                    complete[mode] += 1
                if guess is not None and short:
                    old = "lost" if guess != truth else "correct"
                    stats[mode][old + "." + status] += 1
        for mode, solved in complete.items():
            stats[mode]["full"] += int(solved == len(rows))


def execute(path, expected):
    series = list(cases(path, expected))
    jobs = {}
    for case in series:
        paths, rows = rebuild(case.pool, case.inputs, case.outputs)
        if rows != case.rows:
            raise ValueError("Проверить библиотеку")
        for chain, profile in zip(paths, case.forecast, strict=True):
            for x, y in zip(case.tests, profile, strict=True):
                if jobs.setdefault((chain, x), y) != y:
                    raise ValueError("Неодинаковые прогнозы на одном входе")
    # За границу уходит только ключ (три действия, x). Ожидания остаются здесь.
    results = observe(tuple(jobs))
    if results != jobs:
        raise ValueError("Выходы вычислителей не совпали")
    report = defaultdict(Counter)
    report["execution"].update(calls=len(results), batches=(len(results)+BATCH-1)//BATCH)
    for case in series:
        paths, _ = rebuild(case.pool, case.inputs, case.outputs)
        measurements = tuple(tuple(results[p, x] for x in case.tests) for p in paths)
        examine(case, measurements, report)
    if (report["reserve"]["before"] != report["all"]["open"] or
            report["reserve"]["expected"] != report["reserved"]["one"] - report["all"]["one"]):
        raise ValueError("Цена резерва не воспроизвелась")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    totals = defaultdict(lambda: defaultdict(Counter))
    for seed, count in zip(SEEDS, COUNTS, strict=True):
        report = execute(folder / f"{seed}.log", count)
        print(seed, dict(report["scope"]), dict(report["execution"]), flush=True)
        for name, result in report.items():
            totals["old" if seed <= 105 else "new"][name].update(result)
    if totals["old"]["old"]["wrong"] != 155 or totals["old"]["old"]["right"] != 654:
        raise ValueError("Не воспроизведены результаты R103")
    for group, stats in totals.items():
        for name, result in stats.items():
            print(group, name, dict(result))


if __name__ == "__main__":
    main()
