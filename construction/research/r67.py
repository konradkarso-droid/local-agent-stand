"""Размеры ответов после отказа. Срок и независимый контроль прежние."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import engine, study
from construction.research import r55, r56, r64


def starts(n):
    rows = r64.starts(n)
    rng = Random(6701)
    occupied = set().union(*rows.values(), (x[:n] for x in study.HELD))
    fresh = []
    while len(fresh) < 8:
        x = tuple(rng.randint(-6, 6) for _ in range(n))
        if x not in occupied:
            fresh.append(x)
            occupied.add(x)
    return dict(rows, scale=fresh)


def alternatives(n):
    small = r55.probes(n)[1 << n:]
    for row in small:
        yield from r56.neighbours(row)
    for row in small:
        yield tuple(2*v+1 for v in row)


def improve(value, live, candidates, reserved, baseline, stats, protect):
    """Отвечать на больший по модулю вопрос при защите не придётся."""
    row, predictions = baseline
    if row is None or max(row) <= 7:
        return baseline
    if not protect:
        x, other = r64.choose(value, live, candidates, reserved, stats)
        return baseline if x is None else (x, other)
    bounds = {rule: abs(y) for y, rule in predictions.items()}
    for x in candidates:
        if x in reserved or max(x) > max(row):
            continue
        stats["rows"] += 1
        answers = {}
        for rule in live:
            y = value(rule, x)
            stats["forecasts"] += 1
            if y in answers or abs(y) > bounds[rule]:
                break
            answers[y] = rule
        else:
            return x, answers
    return baseline


def run(forge, n, trees, pair, openings):
    keys = {t: engine.signature(t) for t in trees}
    current = tuple(dict.fromkeys(r64.probes(n, pair, True)))
    extra = tuple(dict.fromkeys(alternatives(n)))
    held = {x[:n] for x in study.HELD}
    stats = {label: Counter() for label in ("baseline", "first", "guard")}
    example = None
    for simple, rivals, used in r64.collisions(forge, trees, n, pair, openings):
        live = [simple] + rivals
        _, control = r56.contrast(forge.value, simple, rivals, pair, Counter())
        reserved = {control, *used}
        old = r64.choose(forge.value, live, current, reserved, stats["baseline"])
        for label, log in stats.items():
            x, answers = old if label == "baseline" else improve(
                forge.value, live, extra, reserved, old, log, label == "guard")
            if x is None:
                log["stopped"] += len(rivals)
                continue
            if x in reserved or x in held:
                raise ValueError("Повтор или утечка контроля")
            if answers.get(study.evaluate(keys[simple], x)) != simple:
                raise ValueError("Снято исходное правило")
            for t in rivals:
                if study.evaluate(keys[t], control) == study.evaluate(keys[simple], control):
                    log["missed"] += 1
                    continue
                prev = abs(study.evaluate(keys[t], old[0]))
                value = study.evaluate(keys[t], x)
                if answers.get(value) != t:
                    raise ValueError("Неверное решение")
                log["solved"] += 1
                log["smaller"] += int(abs(value) < prev)
                log["larger"] += int(abs(value) > prev)
                log["sum"] += abs(value)
                log["small"] += int(max(x) <= 7)
                log["peak"] = max(abs(value), log["peak"])
                log["max_input"] = max(max(x), log["max_input"])
                if example is None and abs(value) > prev:
                    example = [used, t, old[0], x, prev, abs(value)]
    return dict(**stats, example=example)


def compare(results, costs, window):
    """Сверка раздельных серий, без компенсации одной ошибки другой."""
    starts67 = {(n, name) for n in (3, 4) for name in starts(n)}
    starts64 = {key for key in starts67 if key[1] != "scale"}

    def reports(lines, required):
        data = {}
        for record in map(json.loads, lines):
            key = record["n"], record["label"]
            if key not in required or key in data:
                raise ValueError("Лишняя или повторная серия")
            data[key] = record
        if data.keys() != required:
            raise ValueError("Неполный протокол")
        return data

    base = reports(results, starts64)
    measured = reports(costs, starts67)
    total = Counter()
    for line in window:
        n, name, groups, reused, *values = line.split()
        key = int(n), name
        if key not in measured:
            raise ValueError("Лишняя строка окна")
        stats = Counter(measured.pop(key)["guard"])
        wanted = [stats[k] for k in ("solved", "small", "sum", "peak", "max_input")]
        if list(map(int, values)) != wanted or stats["stopped"] or stats["missed"] or stats["larger"]:
            raise ValueError("Не совпали результаты окна или нарушена защита")
        if key in base:
            old = base[key]["totals"]
            if [int(groups), int(reused), stats["solved"]] != [old["groups"], old["first_reused"], old["wrong"]]:
                raise ValueError("Изменились исходные развилки")
        total.update(groups=int(groups), reused=int(reused), solved=stats["solved"], small=stats["small"])
    if measured:
        raise ValueError("Не хватает строк окна")
    return dict(total)


def main():
    parser = argparse.ArgumentParser()
    args = parser.add_mutually_exclusive_group(required=True)
    args.add_argument("--starts", action="store_true")
    args.add_argument("--forge", type=Path)
    args.add_argument("--compare", type=Path, nargs=3, metavar=("R64", "R67", "WINDOW"))
    options = parser.parse_args()
    if options.compare:
        print(compare(*(p.read_text(encoding="utf-8").splitlines() for p in options.compare)))
        return
    forge = study.load_forge(options.forge) if options.forge else None
    for n in (3, 4):
        if forge:
            trees = engine.catalogue(forge, n)
            prepared = engine.prepare_pair(forge, n, trees, positive_examples=True)
            pair = tuple(map(tuple, prepared.inputs))
        for label, rows in starts(n).items():
            if forge:
                print(json.dumps(dict(n=n, label=label, **run(forge, n, trees, pair, rows))), flush=True)
            else:
                print(n, label, *(",".join(map(str, row)) for row in rows))


if __name__ == "__main__":
    main()
