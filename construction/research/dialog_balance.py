"""R19. Поиск дерева вопросов с индивидуальными сроками, до первого ответа."""
from collections import Counter
from functools import lru_cache

from construction.research import requirements as req


def plan(rules, questions, deadlines, reference, *, mark, cap, target=None):
    """Для каждого числа решений к mark храним самый дешёвый план.

    Сроки и цена опоздания известны для всех возможных заказов.
    Заказ конкретного человека и его будущие ответы в планировщик не входят.
    """
    if not 1 <= mark <= cap <= 12 or not rules or len(set(rules)) != len(rules):
        raise ValueError("Неверные пределы или набор правил")
    if set(reference) != set(rules) or set(deadlines) != set(rules):
        raise ValueError("Нужны сроки всех версий")
    if any(type(x) is not int or x < 0 for x in deadlines.values()):
        raise ValueError("Неверный срок")
    cost = Counter()
    root = (1 << len(rules)) - 1
    common = set(req.POLICIES["joint"][0])
    cuts = [(q, sum(q.predicts_yes(rule) << i for i, rule in enumerate(rules)),
             int(q not in common)) for q in questions]
    cost["predictions"] = len(cuts) * len(rules)
    due = [0] * (cap + 1)
    for i, rule in enumerate(rules):
        due[min(deadlines[rule], cap)] |= 1 << i
    expired = [0]
    for group in due:
        expired.append(expired[-1] | group)
    # На уровне mark ранние окончания занимают по несколько путей,
    # остальные версии разрешается разделять вплоть до cap.
    early = [(mask, (1 << (mark - d)) - 1) for d, mask in enumerate(due[:mark]) if mask]
    protected = expired[mark + 1]

    def fits(group, depth):
        n = group.bit_count()
        if group & expired[depth] or n > 1 << (cap - depth):
            return False
        if n == 1:
            return True
        if group & due[depth]:
            return False
        if depth >= mark:
            return True
        fixed = (group & protected).bit_count()
        slots = (1 << (mark - depth)) - fixed
        for mask, extra in early:
            slots -= (group & mask).bit_count() * extra
        return n - fixed <= slots << (cap - mark)

    @lru_cache(maxsize=None)
    def search(group, depth):
        if group.bit_count() == 1:
            late = depth > reference[rules[group.bit_length() - 1]]
            return {int(depth <= mark): (depth, int(late), 0, depth)}
        best = {}
        seen = set()
        for i, (_, mask, outside) in enumerate(cuts):
            cost["splits"] += 1
            yes = group & mask
            no = group ^ yes
            if not yes or not no or yes in seen:
                continue
            seen.add(yes)
            if not fits(no, depth + 1) or not fits(yes, depth + 1):
                cost["pruned"] += 1
                continue
            left = search(no, depth + 1)
            if not left:
                continue
            right = search(yes, depth + 1)
            for x, a in left.items():
                for y, b in right.items():
                    cost["pairs"] += 1
                    # Сумма вопросов, число замедлений, расширенные узлы, максимум.
                    score = (a[0]+b[0], a[1]+b[1], a[2]+b[2]+outside, max(a[3], b[3]), i, x, y)
                    if x + y not in best or score < best[x + y]:
                        best[x + y] = score
        return best

    choices = search(root, 0) if fits(root, 0) else {}
    if target is None and choices:
        target = max(choices)
    if target not in choices:
        search.cache_clear()
        raise ValueError("Нет дерева с заданными сроками и числом решений")
    use = []

    def restore(group, depth, count):
        n = group.bit_count()
        if n == 1:
            return req.Node("candidate", n, rule=rules[group.bit_length() - 1])
        i, x, y = search(group, depth)[count][4:]
        q, mask, outside = cuts[i]
        yes = group & mask
        if outside:
            use.append(dict(question=vars(q), step=depth + 1, cases=n))
        return req.Node("ask", n, question=q, branches=(
            restore(group ^ yes, depth + 1, x), restore(yes, depth + 1, y)))

    tree = restore(root, 0, target)
    cost.update(states=search.cache_info().misses, reuse=search.cache_info().hits)
    search.cache_clear()
    return tree, {k: v[:4] for k, v in sorted(choices.items())}, use, cost
