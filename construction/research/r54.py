"""One stock field at a time, keeping the sequence of movements intact."""
from collections import Counter
import json
import subprocess
import sys


def fresh():
    for b in (0, 1, 21, 33, 54, 127):
        for x in (4, 17, 26):
            start = list(range(b))
            items = start.copy()
            items.extend(range(x))
            after = len(items)
            for _ in range(b + 1):
                items.pop()
            end = len(items)
            yield f'{b} шт было, {x} шт получили, {b+1} шт выдали, итог @ шт', end
            yield f'в наличии {b} кг, {x} кг привезли, {b+1} кг списали, итог @ кг', end
            yield f'сначала было {b} шт, попытались списать {b+1} шт, {x} шт получили, итог @ шт', after
            yield f'{b} шт было, {x} шт получили, попытались списать {b+1} шт, итог @ шт', end
            yield f'{b} шт было, {b} шт выдали, {x} шт получили, итог @ шт', x
            yield f'{b} шт было, {x} шт получили, затем {x} шт привезли, {b} шт списали, итог @ шт', x+x


def controls():
    for b in (0, 3, 10, 47, 150, 203):
        for item in (f'{b} шт не было', f'в наличии {b} ящиков', f'в наличии уже {b} шт',
                     f'сначала было {b} шт было', f'было {b} шт было', f'{b} было'):
            yield f'{item}, 7 шт получили, списали 0 шт, итог {b+7} шт'
        for item in ('7 кг получили', '7 шт не получили', 'со склада 7 шт получили',
                     'на склад со склада 7 шт получили', '7 шт получили или 7', '7 шт получили, 7 шт получили'):
            yield f'{b} шт было, {item}, списали 0 шт, итог {b+7} шт'
        for item in (f'в наличии {b} шт', f'сначала было {b} шт'):
            yield f'7 шт получили, {item}, списали 0 шт, итог {b+7} шт'
        for n in (6, b+7):
            yield f'{b} шт было, {b+1} шт выдали, 7 шт получили, итог {n} шт'


def measure(cp):
    cases = list(fresh())
    bad = list(controls())
    rows = [t.replace('@', str(v)) for t, n in cases for v in (n, n+1)] + bad
    reply = subprocess.run(['java', '-Xmx384m', '-cp', cp, 'com.uroboros.will.forge.Stock49Kt'],
                           input='\n'.join(rows)+'\n', text=True, capture_output=True, timeout=100, check=True)
    # First column is ApplicationPlan.design. The R49 prototype is not a judge.
    answers = [line.split('\t')[0] for line in reply.stdout.splitlines()]
    if len(answers) != len(rows):
        raise ValueError('incomplete')
    c = Counter()
    for i, (_, n) in enumerate(cases):
        a, b = answers[2*i:2*i+2]
        c['pairs'] += 1
        c['ok'] += a == 'accept' and b == f'conflict {n}'
        c['false'] += b == 'accept'
        c['lost'] += a != 'accept'
    for a in answers[2*len(cases):]:
        c['controls'] += 1
        c['open'] += a == 'clarify'
        c['false_controls'] += a == 'accept'
    return c


if __name__ == '__main__':
    print(json.dumps({label: measure(cp) for label, cp in zip(('before', 'after'), sys.argv[1:], strict=True)}))
