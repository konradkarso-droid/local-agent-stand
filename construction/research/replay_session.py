"""R27. Ровно одна редакция правил, ограниченное число публичных снимков."""
from collections import Counter, OrderedDict
from dataclasses import dataclass

from construction.research import catalogue_dialogue as cd, one_front as of


@dataclass(frozen=True)
class Snapshot:
    revision: int
    case: cd.Case
    answers: tuple = ()
    delay: int | None = 1

    def validate(self):
        cd.validate(self.case)
        if type(self.revision) is not int or self.revision < 1:
            raise ValueError("Неверная редакция")
        if self.delay is not None and (type(self.delay) is not int or self.delay not in (0, 1)):
            raise ValueError("Неверная защита")
        for point, value in self.answers:
            if len(point) != 2 or any(type(v) is not int or not -99 <= v <= 100 for v in point):
                raise ValueError("Неверный порог")
            if type(value) is not bool:
                raise ValueError("Нужен явный ответ")


def restrict(snapshot):
    live = cd.possible(snapshot.case)
    for (x, y), value in snapshot.answers:
        live = {(a, b): codes for (a, b), codes in live.items()
                if ((a <= x and b <= y) == value)}
    return live


def physical(tree, mapping):
    """Проверяемое представление. Лист — физическая пара, узел — вопрос и две ветви."""
    inverted = {v: k for k, v in mapping.items()}
    axes = tuple({v[i]: k[i] for k, v in mapping.items()} for i in range(2))

    def convert(node):
        if len(node) == 2:
            return inverted[node]
        (x, y), left, right = node
        question = (100 if x == 100 else axes[0][x], 100 if y == 100 else axes[1][y])
        return question, convert(left), convert(right)

    return convert(tree)


class Board:
    def __init__(self, snapshot, cost):
        self.live = restrict(snapshot)
        self.front = None
        if not self.live:
            return
        self.mapping = cd.encode(self.live)
        rules = tuple(self.mapping.values())
        old, calls = cd.df.balanced(rules)
        mark = max(1, (len(rules)-1).bit_length()-1)
        args = cd.limits((rules, old, mark, max(old.values())+2), snapshot.delay)
        self.front = cd.df.transferred(*args)
        cost.update(forecasts=calls, **self.front.cost)

    def choose(self, target):
        if self.front is None:
            raise of.Unreachable("Противоречие")
        tree, scores, _ = self.front.select(target)
        return physical(cd.df.decode(tree), self.mapping), scores, tuple(self.live.items())


class Session:
    def __init__(self, capacity=4):
        if type(capacity) is not int or capacity <= 0:
            raise ValueError("Нет места для снимка")
        self.capacity = capacity
        self.version = 0
        self._cache = OrderedDict()
        self.cost = Counter()

    def cancel(self):
        self._cache.clear()
        self.cost["cancellations"] += 1

    def choose(self, snapshot, target=None):
        self.cost["requests"] += 1
        snapshot.validate()
        if snapshot.revision < self.version:
            raise ValueError("Устаревшая редакция")
        if snapshot.revision > self.version:
            self._cache.clear()
            self.version = snapshot.revision
            self.cost["versions"] += 1
        if snapshot in self._cache:
            self._cache.move_to_end(snapshot)
            self.cost["hits"] += 1
        else:
            board = Board(snapshot, self.cost)
            if len(self._cache) == self.capacity:
                self._cache.popitem(last=False)
                self.cost["evictions"] += 1
            self._cache[snapshot] = board
        self.cost["choices"] += 1
        value = self._cache[snapshot].choose(target)
        self.cost["nodes"] += 2*len(value[2])-1
        return value
