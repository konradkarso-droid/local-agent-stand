"""Blind inputs for the product roles in the shared JVM and in R44."""
from collections import Counter
import json
from pathlib import Path
import subprocess
import sys

if __name__ == '__main__':
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from construction.research import r42, r44, r48

GOALS = {'B': r42.BUY, 'T': r42.TRIP}
PATTERNS = {
    'B': (
        'взяли {q} штук по {r} рубля, получилось @ рублей',
        'купили {q} шт по {r} ₽ → стоимость @ ₽',
        '{q} шт по {r} руб, сумма @ руб',
        '{q} штук взяли, {r} рублей за единицу, всего @ рублей',
        'получилось @ руб, взяли {q} шт по {r} руб',
        'цена {r} руб, количество {q} шт, итог @ руб',
        'количество {q} шт, по {r} руб, стоимость @ руб',
        '{r} руб за штуку, {q} шт купили, итого @ руб',
    ),
    'T': (
        'ехали {q} часов со скоростью {r} км/ч, проехали @ км',
        'время в пути {q} ч со скоростью {r} км/ч → путь @ км',
        '{q} ч со скоростью {r} км/ч, расстояние @ км',
        '{q} ч ехали, {r} км/ч скорость, итог @ км',
        'проехали @ км, ехали {q} ч со скоростью {r} км/ч',
        'скорость {r} км/ч, время {q} ч, путь @ км',
        'в пути {q} ч, со скоростью {r} км/ч, пройдено @ км',
        'с постоянной скоростью {r} км/ч, {q} ч, расстояние @ км',
    ),
}


def pairs():
    for d, templates in PATTERNS.items():
        for i, template in enumerate(templates):
            for q, r in ((0, 211), (7, 0), (1, 202), (13, 61), (29, 59), (38, 73), (107, 103)):
                n = sum(r for _ in range(q))
                yield d, template.format(q=q, r=r), r, q, n, n + 1 + i % 3


def controls():
    for q in (6, 14, 25, 117):
        for chunk in ('не взяли {} шт по 3 руб', 'взяли {} кг по 3 руб', '{} шт по 3',
                      'взяли {} шт по 3 руб за пару', '{} ч по 3 руб', 'купили {} шт не по 3 руб',
                      'взяли {} шт по 3 руб со скидкой', '{} шт по 3 руб по 1 руб',
                      'взяли {} шт по 3 руб, цена 3 руб', '{} шт по три или пять руб'):
            yield 'B', chunk.format(q) + f', получилось {q*3} руб'
        for chunk in ('не ехали {} ч со скоростью 3 км/ч', 'ехали {} мин со скоростью 3 км/ч',
                      '{} ч со скоростью 3 км', '{} ч со скоростью 3', '{} ч со скоростью 3 м/с',
                      'ехали {} ч не со скоростью 3 км/ч', '{} ч со скоростью до 3 км/ч',
                      '{} ч со скоростью 3 км/ч, время 1 ч', '{} ч со скоростью 3 км/ч с остановкой',
                      '{} ч со скоростью 3 км/ч или 4 км/ч'):
            yield 'T', chunk.format(q) + f', проехали {q*3} км'


def jvm(cp, inputs):
    payload = ''.join(f'{GOALS[d]}\t{t}\n' for d, t in inputs)
    proc = subprocess.run(['java', '-Xmx384m', '-cp', cp, 'com.uroboros.will.forge.Fields50Kt'],
                          input=payload, text=True, encoding='utf8', check=True, capture_output=True, timeout=120)
    return proc.stdout.splitlines()


def old(inputs):
    for d, text in inputs:
        a = r44.read(d, text)
        if a is None:
            yield 'clarify'
        elif a.verdict == 'accept':
            yield f'accept {a.inputs[0]}'
        else:
            yield f'conflict {a.inputs[0]} {a.inputs[1]} {a.value}'


def measure(read):
    tests, bad = list(pairs()), list(controls())
    rows = [(d, t.replace('@', str(v))) for d, t, _, _, n, w in tests for v in (n, w)]
    replay = [(d, t.replace('@', str(v))) for d, t, n, w in r48.panel() if d != 'S'
              for v in ((n, w) if n is not None else (None,))]
    inputs = rows + bad + replay
    results = list(read(inputs))
    if len(inputs) != len(results):
        raise ValueError('incomplete')
    counts = Counter()
    failures = []
    for i, (d, t, r, q, n, _) in enumerate(tests):
        first, second = results[2*i:2*i+2]
        counts['pairs'] += 1
        counts['lost'] += not first.startswith('accept ')
        counts['false'] += second.startswith('accept ')
        ok = first == f'accept {r}' and second == f'conflict {r} {q} {n}'
        counts['exact_'+d] += ok
        if not ok:
            failures.append([t, first, second])
    for (_, text), reply in zip(bad, results[len(rows):len(rows)+len(bad)], strict=True):
        counts['controls'] += 1
        counts['open'] += reply == 'clarify'
        counts['false_controls'] += reply.startswith('accept ')
        if reply != 'clarify':
            failures.append([text, reply])
    legacy = iter(results[len(rows)+len(bad):])
    for d, _, n, w in r48.panel():
        if d == 'S':
            continue
        a = next(legacy)
        if n is None:
            counts['r48_open'] += a == 'clarify'
            counts['r48_false'] += a.startswith('accept ')
        else:
            b = next(legacy)
            counts['r48_'+d] += a.startswith('accept ') and b.startswith('conflict ') and b.split()[-1] == str(n)
            counts['r48_false'] += b.startswith('accept ')
    return dict(counts=counts, examples=failures[:3])


if __name__ == '__main__':
    before, after = sys.argv[1:]
    print(json.dumps(dict(before=measure(lambda rows: jvm(before, rows)), r44=measure(old),
                          after=measure(lambda rows: jvm(after, rows))), ensure_ascii=False))
