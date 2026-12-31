"""R56–61. Отдельно проверяем контрольную подсказку и открытое уточнение."""
import argparse
from collections import Counter
import json
from pathlib import Path
from random import Random
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction import engine, study
from construction.research import r55


def starts(n):
    rows = r55.openings(n)
    used = {x[:n] for x in study.HELD} | set().union(*rows.values())
    rng = Random(5601)
    signed = []
    while len(signed) < 8:
        x = tuple(rng.sample(range(-19, 20), n))
        if x not in used:
            signed.append(x)
            used.add(x)
    return dict(rows, signed=signed)


def neighbours(row):
    for i, v in enumerate(row):
        for delta in (-1, 1):
            yield row[:i] + (v + delta,) + row[i+1:]


def contrast(value, simple, rivals, pair, cost):
    """Только координаты и прогнозы. Сравнение с прежней подсказкой."""
    def ties(x, stage):
        cost[stage] += 1
        y = value(simple, x)
        for t in rivals:
            cost[stage] += 1
            yield value(t, x) == y

    first, second = map(tuple, pair)
    a = sum(ties(first, "pair"))
    if not a:
        return first, first
    b = sum(ties(second, "pair"))
    best = first if a <= b else second
    if b:
        cost["both_weak"] += 1
        for x in neighbours(best):
            cost["neighbours"] += 1
            if not any(ties(x, "extra")):
                return best, x
        cost["fallback"] += 1
    return best, best


def question(value, simple, rivals, original, pair, cost, mode="trial"):
    """R57. Вопрос уже необходим, ни одной дополнительной ветви для простых."""
    if not rivals:
        return original

    def choices():
        for x in dict.fromkeys((original, *map(tuple, pair))):
            yield x, False
        if mode in ("extended", "guard"):
            for row in pair:
                for x in neighbours(tuple(row)):
                    yield x, True

    protected = None
    for x, near in choices():
        answers = set()
        for t in simple:
            cost["checks"] += 1
            y = value(t, x)
            if y in answers:
                break
            answers.add(y)
        else:
            for t in rivals:
                cost["checks"] += 1
                if value(t, x) in answers:
                    break
            else:
                if near and mode == "guard":
                    if protected is None:
                        previous = {t: value(t, original) for t in (*simple, *rivals)}
                        cost["checks"] += len(previous)
                        counts = Counter(previous.values())
                        protected = [t for t in rivals if counts[previous[t]] == 1]
                    if protected:
                        now = {t: value(t, x) for t in rivals}
                        cost["checks"] += len(now)
                        counts = Counter(now.values())
                        if any(counts[now[t]] != 1 for t in protected):
                            cost["refused"] += 1
                            continue
                cost["near"] += int(near)
                cost["changed"] += int(x != original)
                return x
    cost["unchanged_weak"] += 1
    return original


def guarded(value, previous, group, old, new):
    """R39. Сравнение сроков отдельных целей, даже когда суммарный счёт лучше."""
    if old == new:
        return new
    prior = Counter(value(t, old) for t in previous)
    current = Counter(value(t, new) for t in group)
    if any(prior[value(t, old)] == 1 and current[value(t, new)] != 1 for t in group):
        return old
    return new


def nearby(value, group, pair, protected, stats):
    def unique(x):
        answers = set()
        for t in group:
            y = value(t, x)
            stats["forecasts"] += 1
            if y in answers:
                return False
            answers.add(y)
        return True
    if not unique(protected):
        stats["attempts"] += 1
        for row in pair:
            for x in neighbours(tuple(row)):
                stats["tried"] += 1
                if unique(x):
                    stats["improved"] += 1
                    return x
    return protected


def retry(forge, keys, pair, previous, branches, used, stats):
    """R58. Два явных решения владельца на одном и том же противоречии."""
    def next_row(group):
        def score(x):
            sizes = Counter(forge.value(t, x) for t in group).values()
            return len(sizes) == 1, sum(k for k in sizes if k > 1)
        return tuple(min(pair, key=score))

    def solve(group, remaining, taken, turns, protect=0):
        if len(group) == 1:
            for t in remaining:
                if group[0] != t:
                    raise ValueError("Ложная выдача при возврате")
                yield t, turns
            return
        if turns >= 4:
            raise ValueError("За два дополнительных вопроса пара обязана разделить")
        x = next_row(group)
        if protect == 2:
            alternative = nearby(forge.value, group, pair, x, stats)
            if alternative != x:
                x = alternative
                protect = 0
        if protect:
            x = guarded(forge.value, previous, group, original, x)
        if x in taken or x in {p[:len(x)] for p in study.HELD}:
            raise ValueError("Повтор принятого или раскрытие контроля")
        buckets = study.split(forge, group, x)
        targets = {}
        for t in remaining:
            targets.setdefault(study.evaluate(keys[t], x), []).append(t)
        for y, part in targets.items():
            yield from solve(buckets[y], part, taken + (x,), turns+1)

    turns = len(used)-1
    targets = [t for part in branches for t in part]
    original = next_row(previous)
    old = dict(solve(previous, targets, used[:-1], turns))
    plain = {t: count for part in branches for t, count in solve(part, part, used, turns)}
    new = {t: count for part in branches for t, count in solve(part, part, used, turns, 1)}
    final = {t: count for part in branches for t, count in solve(part, part, used, turns, 2)}
    if final.keys() != new.keys() or old.keys() != new.keys() or len(new) != len(targets):
        raise ValueError("Потеряны задания при возврате")
    for t, count in new.items():
        stats["approvals"] += 1
        stats["on_second"] += int(turns == 2 and final[t] > 2)
        stats["plain"] += int(plain[t] <= 2)
        stats["plain_lost"] += int(plain[t] > 2 >= old[t])
        stats["final"] += int(final[t] <= 2)
        stats["final_extra"] += final[t]-turns
        stats["final_later"] += int(final[t] > count)
        stats["before"] += int(old[t] <= 2)
        stats["after"] += int(count <= 2)
        stats["old_extra"] += old[t]-turns
        stats["new_extra"] += count-turns
        stats["lost"] += int(count > 2 >= old[t])
        stats["later"] += int(count > old[t])
    return final


def run(forge, n, trees, pair, openings):
    basic = set(forge.rules(n))
    keys = {t: engine.signature(t) for t in trees}
    if not basic <= keys.keys() or len(set(keys.values())) != len(trees):
        raise ValueError("Нарушена полнота или различимость каталога")
    held = {x[:n] for x in study.HELD}
    probes = r55.probes(n)
    report = {"base": Counter(), "trial": Counter(), "diff": Counter(), "retry": Counter(), "misses": []}

    report.update(extended=Counter(), extra_retry=Counter(), guard=Counter(), guard_retry=Counter())

    def replay(groups, start, mode):
        stats = report[mode]
        trial = mode != "base"
        deadlines = {}
        results = {}

        def visit(live, used, wide):
            rules = live if wide else [t for t in live if t in basic]
            rivals = [] if wide else [t for t in live if t not in basic]
            if len(rules) > 1 and len(used) < 3:
                def score(x):
                    sizes = Counter(forge.value(t, x) for t in rules).values()
                    if wide:
                        return len(sizes) == 1, sum(k for k in sizes if k > 1)
                    return max(sizes), sum(k*k for k in sizes)
                x = tuple(min(pair if wide else probes, key=score))
                if trial and not wide:
                    x = question(forge.value, rules, rivals, x, pair, stats, mode)
                if x in used or x in held:
                    raise ValueError("Повтор или открытие контроля")
                rejected = []
                for y, part in study.split(forge, live, x).items():
                    if not all(study.evaluate(keys[t], x) == y for t in part):
                        raise ValueError("Независимый ответ не совпал")
                    if trial and not wide and not any(t in basic for t in part):
                        rejected.append(part)
                    visit(part, used + (x,), wide)
                if rejected:
                    log = report[{"trial": "retry", "extended": "extra_retry", "guard": "guard_retry"}[mode]]
                    deadlines.update(retry(forge, keys, pair, live, rejected, used + (x,), log))
                return
            winner = rules[0] if len(rules) == 1 else None
            if winner and rivals:
                stats["hints"] += 1
                old, new = contrast(forge.value, winner, rivals, pair, stats)
                if any(x in used or x in held for x in (old, new)):
                    raise ValueError("Негодная подсказка")
            for t in live:
                status = "open" if not winner else "right" if winner == t else "wrong"
                stats[status] += 1
                stats["questions"] += len(used)-1
                results[t] = status, len(used)-1
                if status == "wrong":
                    if t not in rivals:
                        raise ValueError("Неучтённый соперник")
                    def missed(x):
                        return study.evaluate(keys[t], x) == study.evaluate(keys[winner], x)
                    if missed(old):
                        stats["old_missed"] += 1
                        if not trial:
                            report["misses"].append([used, winner, t, old, new])
                    if missed(new):
                        stats["new_missed"] += 1
                        if not missed(old):
                            raise ValueError("Новый пропуск")
        for group in groups:
            visit(group, (start,), not any(t in basic for t in group))
        if results.keys() != keys.keys():
            raise ValueError("Потеряны задания")
        return results, deadlines

    for start in openings:
        if start in held:
            raise ValueError("Открыт контроль")
        groups = study.split(forge, trees, start)
        for y, group in groups.items():
            if not all(study.evaluate(keys[t], start) == y for t in group):
                raise ValueError("Независимый первый ответ не совпал")
        before, _ = replay(groups.values(), start, "base")
        after, deadlines = replay(groups.values(), start, "trial")
        change = report["diff"]
        for mode, prefix in (("extended", "extra"), ("guard", "guard")):
            proposed, actual = replay(groups.values(), start, mode)
            for t, deadline in deadlines.items():
                change[prefix + "_delay"] += int(actual.get(t, 99) > deadline)
                change[prefix + "_lost"] += int(actual.get(t, 99) > 2 >= deadline)
            for t, (state, length) in after.items():
                status, turns = proposed[t]
                change[prefix + "_error"] += int(state != "wrong" and status == "wrong")
                change[prefix + "_right_lost"] += int(state == "right" and (status != "right" or turns > length))
        for t, (state, length) in before.items():
            new, count = after[t]
            change["delayed"] += int(state == "right" and count > length)
            change["lost"] += int(state == "right" and new != "right")
            change["introduced"] += int(state != "wrong" and new == "wrong")
            change["blocked"] += int(state == "wrong" and new == "open")
            change["faster"] += int(state == new == "right" and count < length)
    return report


def compare(records, window):
    """И пропуски строк, и отклонения в любом счётчике бракуют сверку."""
    expect = {(n, label) for n in (3, 4) for label in starts(n)}
    pending = {}
    total = 0
    for r in records:
        key = r["n"], r["label"]
        if key not in expect or key in pending:
            raise ValueError("Неверная серия расчёта")
        choice, retry_stats = r["guard"], r["guard_retry"]
        pending[key] = (choice["right"], choice["wrong"], choice["open"], choice["questions"],
                        choice.get("new_missed", 0), retry_stats["final"], retry_stats["final_extra"])
        total += sum(pending[key][:3])
    if pending.keys() != expect:
        raise ValueError("Неполный расчёт")
    for line in window:
        n, label, *values = line.split()
        if pending.pop((int(n), label), None) != tuple(map(int, values)):
            raise ValueError(f"{n} {label} — расхождение с окном")
    if pending:
        raise ValueError("Неполный протокол окна")
    return total


def main():
    parser = argparse.ArgumentParser()
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--forge", type=Path)
    group.add_argument("--starts", action="store_true")
    group.add_argument("--compare", type=Path, nargs=2, metavar=("RESULTS", "WINDOW"))
    args = parser.parse_args()
    if args.compare:
        data, window = (file.read_text(encoding="utf-8").splitlines() for file in args.compare)
        print(compare(map(json.loads, data), window))
        return
    forge = study.load_forge(args.forge) if args.forge else None
    for n in (3, 4):
        if forge:
            trees = engine.catalogue(forge, n)
            pair = engine.prepare_pair(forge, n, trees, positive_examples=True).inputs
        for label, rows in starts(n).items():
            if forge:
                print(json.dumps(dict(n=n, label=label, **run(forge, n, trees, pair, rows))), flush=True)
            else:
                print(n, label, *(",".join(map(str, row)) for row in rows))


if __name__ == "__main__":
    main()
