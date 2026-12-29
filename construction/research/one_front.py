"""R21. Один широкий поиск. После него цель выбирают без новой оптимизации."""
from collections import Counter

from construction.research import cheap_forks, requirements as req


COMMON = frozenset(req.POLICIES["joint"][0])


class Unreachable(ValueError):
    """Данные верны, требуемого дерева нет."""


def validate(rules, questions, deadlines, reference, mark, cap):
    if type(mark) is not int or type(cap) is not int or not 1 <= mark <= cap <= 12:
        raise ValueError("Неверные пределы")
    if not rules or any(type(r) is not tuple or len(r) != 2 or
                        any(type(x) is not int or not 1 <= x <= 20 for x in r)
                        for r in rules) or len(set(rules)) != len(rules):
        raise ValueError("Неверный набор правил")
    if any(type(q) is not req.Question for q in questions):
        raise ValueError("Неверный набор вопросов")
    for data in deadlines, reference:
        if (set(data) != set(rules)
                or any(type(x) is not int or x < 0 for x in data.values())):
            raise ValueError("Нужны целые неотрицательные сроки всех правил")


class Frontier:
    """Порядок правил и вопросов фиксирован. Число ранних решений не входит в ключ."""

    def __init__(self, rules, questions, deadlines, reference, *, mark, cap, pairs=True):
        self.rules = tuple(rules)
        self.questions = tuple(questions)
        validate(self.rules, self.questions, deadlines, reference, mark, cap)
        self.mark, self.cap = mark, cap
        self._pairs = pairs
        self.cost = Counter()
        self._masks = cheap_forks.price_masks(self.rules, self.questions, self.cost)
        self._outside = tuple(int(q not in COMMON) for q in self.questions)
        self._root = (1 << len(self.rules)) - 1
        self._cache = {}
        self._compute(tuple(deadlines[r] for r in self.rules),
                      tuple(reference[r] for r in self.rules))

    def _compute(self, deadlines, reference):
        self._deadlines, self._reference = deadlines, reference
        cap, mark, cache, outside = self.cap, self.mark, self._cache, self._outside
        due = [0] * (cap+1)
        for i, d in enumerate(deadlines):
            due[min(d, cap)] |= 1 << i
        weights = [(mask, (1 << (cap-d))-1) for d, mask in enumerate(due[:cap]) if mask]
        splits = pairs = hits = pruned = shortcuts = 0
        bounds = 1

        def load(group):
            total = group.bit_count()
            for mask, extra in weights:
                total += (group & mask).bit_count() * extra
            return total

        def search(group, depth, need, parent):
            nonlocal splits, pairs, hits, pruned, shortcuts, bounds
            key = group, depth
            old = cache.get(key)
            if old is not None:  # В том числе доказанная невозможность.
                hits += 1
                return old
            size = group.bit_count()
            if size == 1:
                late = depth > reference[group.bit_length()-1]
                cache[key] = {int(depth <= mark): (depth, int(late), 0, depth)}
                return cache[key]
            best = {}
            cache[key] = best
            if size == 2 and self._pairs:
                # Обеим версиям нужен ровно один шаг. Направление и первый
                # представитель важны даже при перестановке словаря вопросов.
                shortcuts += 1
                first = {}
                for i, mask in parent:
                    splits += 1
                    yes = group & mask
                    if not yes or yes == group or yes in first:
                        continue
                    first[yes] = i
                    if not outside[i] or len(first) == 2:
                        break
                if first:
                    i = min(first.values(), key=lambda j: (outside[j], j))
                    step = depth+1
                    yes = group & self._masks[i]
                    late = (step > reference[yes.bit_length()-1]) + (
                        step > reference[(group ^ yes).bit_length()-1])
                    early = int(step <= mark)
                    best[2*early] = (2*step, late, outside[i], step, i, early, early)
                    pairs += 1
                return best

            # До фильтра по срокам. Порядок оставшихся вопросов прежний.
            active = []
            seen = set()
            splits += len(parent)
            for i, mask in parent:
                yes = group & mask
                if yes and yes != group and yes not in seen:
                    active.append((i, yes))
                    seen.add(yes)
            bounds += len(active)
            half = 1 << (cap-depth-1)
            for i, yes in active:
                right_need = load(yes)
                if not need-half <= right_need <= half:
                    pruned += 1
                    continue
                left = search(group ^ yes, depth+1, need-right_need, active)
                if not left:
                    continue
                right = search(yes, depth+1, right_need, active)
                pairs += len(left)*len(right)
                for x, a in left.items():
                    for y, b in right.items():
                        score = (a[0]+b[0], a[1]+b[1], a[2]+b[2]+outside[i],
                                 max(a[3], b[3]), i, x, y)
                        if x+y not in best or score < best[x+y]:
                            best[x+y] = score
            return best

        before = len(cache)
        need = load(self._root)
        root = search(self._root, 0, need, tuple(enumerate(self._masks))) if need <= 1 << cap else {}
        self._scores = {k: v[:4] for k, v in sorted(root.items())}
        self.cost.update(searches=1, states=len(cache)-before, reuse=hits, splits=splits,
                         pairs=pairs, bounds=bounds, weight_terms=bounds*len(weights),
                         pruned=pruned, shortcuts=shortcuts)
        # Не оставляем в циклическом замыкании ссылку на таблицу большого поиска.
        del search

    @property
    def scores(self):
        return self._scores.copy()

    def select(self, target=None):
        """Цена сборки и проверка цели учитываются даже при отсутствии решения."""
        self.cost["selections"] += 1
        if target is None and self._scores:
            target = max(self._scores)
        if target is not None and (type(target) is not int or target < 0):
            raise ValueError("Неверная цель")
        if target not in self._scores:
            raise Unreachable("Нет дерева с заданными сроками и числом решений")
        use = []

        def restore(group, depth, count):
            size = group.bit_count()
            if size == 1:
                return req.Node("candidate", size, rule=self.rules[group.bit_length()-1])
            i, x, y = self._cache[group, depth][count][4:]
            q, yes = self.questions[i], group & self._masks[i]
            if self._outside[i]:
                use.append(dict(question=vars(q).copy(), step=depth+1, cases=size))
            return req.Node("ask", size, question=q, branches=(
                restore(group ^ yes, depth+1, x), restore(yes, depth+1, y)))

        tree = restore(self._root, 0, target)
        del restore
        self.cost["nodes"] += 2*len(self.rules)-1
        return tree, self.scores, use


def plan(*args, target=None, **kw):
    front = Frontier(*args, **kw)
    return (*front.select(target), front.cost)
