"""Подсказки для пропущенного сравнения. Код читается как данные."""
import ast
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256


@dataclass(frozen=True)
class Site:
    # Только наблюдаемые признаки. У всех десяти операторов одно и то же место.
    left: str
    right: str
    role: str
    branch: str

    def keys(self):
        pair = (self.left, self.right)
        return (*pair, self.role, self.branch), (*pair, self.role), pair


@dataclass(frozen=True)
class Unit:
    shape: str
    sites: tuple
    answers: tuple


def form(node):
    if isinstance(node, ast.cmpop):
        return "Gap"
    if isinstance(node, ast.Constant):
        return type(node.value).__name__
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id in ("len", "type", "abs", "sum", "min", "max"):
            return "Call:" + node.func.id
    return type(node).__name__


def describe(node, parents):
    parent = parents[node]
    role = "direct"
    if isinstance(parent, ast.BoolOp):
        role = form(parent.op)
        while isinstance(parent, ast.BoolOp):
            parent = parents[parent]
    branch = form(parent)
    if isinstance(parent, ast.If):
        branch += ":" + form(parent.body[0])
    return Site(form(node.left), form(node.comparators[0]), role, branch)


def units(source):
    """Функции верхнего уровня и методы. Вложенное объявление учитываем один раз."""
    module = ast.parse(source)
    for top in module.body:
        for fn in top.body if isinstance(top, ast.ClassDef) else (top,):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            parents = {child: parent for parent in ast.walk(fn) for child in ast.iter_child_nodes(parent)}
            gaps = [node for node in ast.walk(fn) if isinstance(node, ast.Compare) and len(node.ops) == 1]
            if not gaps:
                continue
            # Имена, координаты, точные значения и сами знаки сравнения удалены.
            # Число дочерних узлов сохраняет границы поддеревьев.
            shape = " ".join(f"{form(n)}:{len(list(ast.iter_child_nodes(n)))}" for n in ast.walk(fn))
            yield Unit(sha256(shape.encode()).hexdigest(),
                       tuple(describe(node, parents) for node in gaps),
                       tuple(type(node.ops[0]).__name__ for node in gaps))


def leader(counts):
    best = counts.most_common(2)
    if not best or len(best) == 2 and best[0][1] == best[1][1]:
        return None
    return best[0][0]


class Library:
    """У одной формы функции не больше одного голоса за каждый знак на уровне."""
    def __init__(self):
        self.examples = defaultdict(dict)
        self.shapes = set()
        self.frequency = Counter()
        self.seen = set()

    def learn(self, unit):
        key = unit.shape, unit.answers
        if key in self.seen:
            return
        self.seen.add(key)
        self.shapes.add(unit.shape)
        for site, answer in zip(unit.sites, unit.answers, strict=True):
            self.frequency[answer] += 1
            for context in site.keys():
                self.examples[context].setdefault(unit.shape, set()).add(answer)

    def predict(self, site, mode, costs=None):
        if mode == "frequent":
            return leader(self.frequency)
        return leader(self.evidence(site, mode, costs))

    def evidence(self, site, mode, costs=None):
        if mode not in ("exact", "cascade", "checked"):
            raise ValueError(mode)
        dissent = set()
        for context in site.keys():
            votes = self.examples.get(context, {})
            counts = Counter(label for labels in votes.values() for label in labels)
            if costs is not None:
                costs["lookups"] += 1
                costs["votes"] += counts.total()
            dissent.update(counts)
            if len(votes) >= 2:
                if mode == "checked" and len(dissent) != 1:
                    return Counter()
                return counts
            if mode == "exact":
                break
        return Counter()
