"""Run from the pinned baseline, passing studies root and verified core."""
import json
from pathlib import Path
import sys


def samples(r):
    for i, (goal, text, n) in enumerate((
        (r.STOCK, 'было 43, поступило 59, выдали 15, осталось {}', 87),
        (r.STOCK, 'было 43, на склад поступило 59, выдали 15, осталось {}', 87),
        (r.STOCK, 'поступило 59, было 43, выдали 15, осталось {}', 87),
        (r.STOCK, 'было 43, поступили 59, выдали 15, осталось {}', 87),
        (r.BUY, 'взяли 15 штук, цена 34 рубля, итог {} рублей', 510),
        (r.BUY, 'взяли 15 штук, цена 34 рубля, получилось {} рублей', 510),
        (r.BUY, 'взяли 15 штук по 34 рубля, итог {} рублей', 510),
        (r.BUY, '15 штук, цена 34 рубля, итог {} рублей', 510),
        (r.TRIP, 'время 11 часов, скорость 24 км/ч, проехали {} км', 264),
        (r.TRIP, 'ехали 11 часов, скорость 24 км/ч, проехали {} км', 264),
        (r.TRIP, 'время 11 часов, со скоростью 24 км/ч, проехали {} км', 264),
        (r.TRIP, 'ехали 11 часов со скоростью 24 км/ч, проехали {} км', 264),
    )):
        for k, expected in enumerate(('accept', 'conflict')):
            yield f'{i}.{k}', r.Case(str(i), (goal, 'Например, '+text.format(n+k)), expected, n)
    for i, (goal, text) in enumerate((
        (r.STOCK, 'было 43, не поступило 59, выдали 15, осталось 87'),
        (r.BUY, 'взяли 15 штук по 34 штуки, итог 510 рублей'),
        (r.TRIP, 'ехали 11 минут со скоростью 24 км/ч, проехали 264 км'),
    )):
        yield f'guard{i}', r.Case('guard', (goal, 'Например, '+text), 'clarify')


def count(rows):
    return [i for i in range(12) if all(rows[f'{i}.{k}']['ok'] for k in range(2))]


if __name__ == '__main__':
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
    from construction.research import r42
    result = r42.run(Path(sys.argv[2]).resolve(), dict(samples(r42)))
    result['pairs'] = count(result['reports'])
    print(json.dumps(result, ensure_ascii=False))
