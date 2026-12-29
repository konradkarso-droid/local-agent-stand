"""R20. Точный предварительный отсев развилок для планов R19."""
from collections import Counter

from construction.research import requirements as req


def price_masks(rules, questions, cost):
    """Две шкалы по 20 значений. По одному пересечению на вопрос."""
    amounts, radii = [0] * 21, [0] * 21
    for i, (n, km) in enumerate(rules):
        if not (1 <= n <= 20 and 1 <= km <= 20):
            raise ValueError("Заказ вне сетки R03")
        amounts[n] |= 1 << i
        radii[km] |= 1 << i
    for value in range(1, 20):
        amounts[value+1] |= amounts[value]
        radii[20-value] |= radii[21-value]
    cost.update(deposits=2*len(rules), unions=38, intersections=len(questions))
    return [amounts[q.units or 20] & radii[q.km or 1] for q in questions]


def restrict(group, parent, cost):
    """Константы и направленные повторы останутся такими во всех потомках."""
    kept = []
    seen = set()
    for i, mask in parent:
        cost["splits"] += 1
        yes = group & mask
        if not yes or yes == group:
            continue
        if yes not in seen:
            seen.add(yes)
            kept.append((i, yes))
    cost["filtered"] += len(parent) - len(kept)
    return kept


def plan(rules, questions, deadlines, reference, *, mark, cap, target=None,
         inherit=True, scales=True):
    """Вход и правила выбора R19. Сравнение по всему фронту, без подсказки заказа."""
    if not 1 <= mark <= cap <= 12 or not rules or len(set(rules)) != len(rules):
        raise ValueError("Неверные пределы или набор правил")
    if set(reference) != set(rules) or set(deadlines) != set(rules):
        raise ValueError("Нужны сроки всех версий")
    if any(type(x) is not int or x < 0 for x in deadlines.values()):
        raise ValueError("Неверный срок")
    cost = Counter(predictions=0, splits=0, pairs=0)
    if scales:
        masks = price_masks(rules, questions, cost)
    else:
        masks = [sum(q.predicts_yes(rule) << i for i, rule in enumerate(rules))
                 for q in questions]
        cost["predictions"] = len(questions) * len(rules)
    common = set(req.POLICIES["joint"][0])
    outside = [int(q not in common) for q in questions]
    cuts = tuple(enumerate(masks))

    # Доля пути каждого заказа в единицах листьев последнего уровня.
    due = [0] * (cap+1)
    for i, rule in enumerate(rules):
        due[min(deadlines[rule], cap)] |= 1 << i
    weights = [(mask, (1 << (cap-d))-1) for d, mask in enumerate(due[:cap]) if mask]
    cache = {}

    def load(group):
        total = group.bit_count()
        for mask, extra in weights:
            total += (group & mask).bit_count() * extra
        return total

    def search(group, depth, need, parent):
        key = group, depth
        if key in cache:
            cost["reuse"] += 1
            return cache[key]
        if group.bit_count() == 1:
            late = depth > reference[rules[group.bit_length()-1]]
            cache[key] = {int(depth <= mark): (depth, int(late), 0, depth)}
            return cache[key]
        best = {}
        # Невместимое сейчас разбиение может пригодиться ниже. Детям передаём
        # весь список distinct до отсечения по срокам, в исходном порядке.
        active = restrict(group, parent if inherit else cuts, cost)
        cost.update(bounds=len(active), weight_terms=len(active)*len(weights),
                    inherited=len(cuts)-(len(parent) if inherit else len(cuts)))
        half = 1 << (cap-depth-1)
        for i, yes in active:
            right_need = load(yes)
            if not need-half <= right_need <= half:
                cost["pruned"] += 1
                continue
            left = search(group ^ yes, depth+1, need-right_need, active)
            if not left:
                continue
            right = search(yes, depth+1, right_need, active)
            for x, a in left.items():
                for y, b in right.items():
                    cost["pairs"] += 1
                    score = (a[0]+b[0], a[1]+b[1], a[2]+b[2]+outside[i], max(a[3], b[3]), i, x, y)
                    if x+y not in best or score < best[x+y]:
                        best[x+y] = score
        cache[key] = best
        return best

    root = (1 << len(rules))-1
    need = load(root)
    cost.update(bounds=1, weight_terms=len(weights))
    choices = search(root, 0, need, cuts) if need <= 1 << cap else {}
    if target is None and choices:
        target = max(choices)
    if target not in choices:
        raise ValueError("Нет дерева с заданными сроками и числом решений")
    use = []

    def restore(group, depth, count):
        n = group.bit_count()
        if n == 1:
            return req.Node("candidate", n, rule=rules[group.bit_length()-1])
        i, x, y = cache[group, depth][count][4:]
        q, yes = questions[i], group & masks[i]
        if outside[i]:
            use.append(dict(question=vars(q), step=depth+1, cases=n))
        return req.Node("ask", n, question=q, branches=(
            restore(group ^ yes, depth+1, x), restore(yes, depth+1, y)))

    tree = restore(root, 0, target)
    cost["states"] = len(cache)
    cache.clear()
    return tree, {k: v[:4] for k, v in sorted(choices.items())}, use, cost
