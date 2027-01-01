"""R97–99. Восстановление значения в известном конечном каталоге."""
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

from construction.research.inside95 import observe, rollback


@dataclass(frozen=True)
class Bit:
    kind: str
    left: int
    right: int

    def read(self, row):
        return row[self.left] > (row[self.right] if self.kind == "link" else self.right)

    def touches(self, pos):
        return self.left == pos or (self.kind == "link" and self.right == pos)


def columns(rows):
    return tuple(i for i in range(len(rows[0])) if i % 4 != 3)


def varying(rows):
    return tuple(i for i in columns(rows) if len({r[i] for r in rows}) > 1)


def questions(rows, positions):
    # Никаких данных о конкретном верном пути. Пороги по всему словарю.
    thresholds = tuple(Bit("cut", i, t) for i in positions
                       for t in sorted({r[i] for r in rows})[:-1])
    links = tuple(Bit("link", i, j) for i in positions for j in positions if i % 4 != j % 4)
    return thresholds + links


def baseline(rows, split):
    report = observe(rows)
    positions = columns(rows)
    bits = questions(rows, positions)
    pools = {
        "output": [Bit("cut", i, 100) for i in range(3, len(rows[0]), 4)],
        "fixed": [Bit("cut", i, t) for i in positions for t in (0, 100)],
        "cut": [q for q in bits if q.kind == "cut"],
        "link": [q for q in bits if q.kind == "link"],
    }
    for name, pool in pools.items():
        predictions = {i: tuple(q.read(row) for q in pool) for i, row in enumerate(rows)}
        parts, _, total = split(tuple(predictions), predictions, range(len(pool)))
        best = max(map(len, parts.values()), default=0)
        report[name + ".split"] = int(best > 0)
        report[name + ".full"] = int(best == total)
    return report


def group_by(ids, key):
    groups = {}
    for i in ids:
        groups.setdefault(key(i), []).append(i)
    return {k: tuple(g) for k, g in groups.items()}


def possible(rows, ids, pos):
    return {rows[i][pos] for i in ids}


def useful(rows, ids, pool):
    # В пределах одного набора живых путей совпадающие разбиения равноценны.
    seen = set()
    for bit in pool:
        groups = group_by(ids, lambda i: bit.read(rows[i]))
        if len(groups) == 2 and groups[bit.read(rows[ids[0]])] not in seen:
            seen.add(groups[bit.read(rows[ids[0]])])
            yield bit, groups


@dataclass(frozen=True)
class Plan:
    ids: tuple
    solved: int
    reads: int
    bit: Bit | None = None
    children: tuple = ()


def plan(rows, pos, schedule, saved=None):
    # При полной потере узла нельзя спросить даже его отношение к соседу.
    pool = questions(rows, [i for i in columns(rows) if i != pos])

    if saved is not None:
        if saved.kind != "cut" or saved.left != pos:
            raise ValueError("Разрешён только сохранённый порог самой точки")
        pool += (saved,)

    @lru_cache(None)
    def visit(ids, slots):
        if len(possible(rows, ids, pos)) == 1:
            return Plan(ids, len(ids), 0)
        if not slots:
            return Plan(ids, 0, 0)
        eligible = (q for q in pool if slots[0] in ("any", q.kind))
        choices = []
        for bit, groups in useful(rows, ids, eligible):
            children = tuple(visit(groups[v], slots[1:]) for v in (False, True))
            choices.append(Plan(ids, sum(c.solved for c in children),
                                len(ids) + sum(c.reads for c in children), bit, children))
        choices.append(visit(ids, slots[1:]))
        return max(choices, key=lambda p: (p.solved, -p.reads))

    return visit(tuple(range(len(rows))), schedule)


def trace(tree, world, pos, saved=None, code=None):
    yield tree.ids
    while tree.bit:
        if tree.bit.touches(pos):
            if tree.bit != saved or type(code) is not bool:
                raise ValueError("Подсмотрено утраченное значение")
            answer = code
        else:
            answer = tree.bit.read(world)
        tree = tree.children[answer]
        yield tree.ids


def check_tree(rows, pos, tree):
    """В журнале R15 учитываем каждый возможный переход ровно один раз."""
    if not tree.bit:
        return Counter()
    before = sum(1 << i for i in tree.ids)
    groups = {v: sum(1 << i for i in child.ids) for v, child in enumerate(tree.children)}
    result = Counter(undo=2, byte_count=rollback(before, groups))
    for child in tree.children:
        result.update(check_tree(rows, pos, child))
    return result


def measure(rows, pos, tree):
    result = check_tree(rows, pos, tree)
    for i, world in enumerate(rows):
        history = list(trace(tree, world, pos))
        sizes = [len(possible(rows, ids, pos)) for ids in history]
        if i not in history[-1] or sizes != sorted(sizes, reverse=True):
            raise ValueError("Потерян путь или выросла неопределённость")
        for j in range(3):
            result[f"left{j}"] += sizes[min(j, len(sizes) - 1)]
        result["reads"] += len(history) - 1
        result["ok"] += sizes[-1] == 1
        result["several_paths"] += sizes[-1] == 1 and len(history[-1]) > 1
    if (result["ok"], result["reads"]) != (tree.solved, tree.reads):
        raise ValueError("Расхождение плана и повтора")
    result["full"] = int(tree.solved == len(rows))
    return result


def exact(rows, pos):
    others = [j for j in columns(rows) if j != pos]
    groups = group_by(range(len(rows)), lambda i: tuple(rows[i][j] for j in others))
    solved = sum(len(g) for g in groups.values() if len(possible(rows, g, pos)) == 1)
    return Counter(ok=solved, full=int(solved == len(rows)))


def archive(rows, targets, kind, pack, limit=2):
    """Одни и те же вопросы записываются до выбора пути и места потери."""
    ids = tuple(range(len(rows)))
    pool = (q for q in questions(rows, columns(rows)) if kind in ("any", q.kind))
    bits = [q for q, _ in useful(rows, ids, pool)]
    best = None
    for size in range(limit + 1):
        for chosen in combinations(bits, size):
            groups = group_by(ids, lambda i: pack(q.read(rows[i]) for q in chosen))
            solved = [sum(len(g) for g in groups.values() if len(possible(rows, g, j)) == 1)
                      for j in targets]
            score = (solved.count(len(rows)), sum(solved), -size)
            if best is None or score > best[0]:
                best = score, chosen
    (full, ok, _), chosen = best
    # Формат для оценки цены, не файловый контейнер. Один байт типа и
    # один индекса, затем Int32 порога или ещё один индекс. Длина отдельно.
    description = 1 + sum(6 if q.kind == "cut" else 3 for q in chosen)
    return Counter(full=full, ok=ok, bits=len(chosen), descriptor=description,
                   links=sum(q.kind == "link" for q in chosen))
