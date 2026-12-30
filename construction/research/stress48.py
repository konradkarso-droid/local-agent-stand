"""Chronology and invalid controls outside the factorised grid."""
import sys
import json
from collections import Counter
sys.path.insert(0,sys.argv[1])
from r44 import read


def challenge():
    for x in range(1,11):
        # Spending first must fail. Reversing the events would leave one item.
        yield f'было {x}, списали {x+1}, пришло 2, осталось @',x+2,1
        yield f'было {x}, поступило 2, списали {x+1}, осталось @',1,x+2


def run():
    result=Counter()
    for t,n,w in challenge():
        a,b=[read('S',t.replace('@',str(v))) for v in (n,w)]
        result['pairs']+=1
        result['success']+=int(bool(a and b and a.verdict=='accept' and b.verdict=='conflict' and b.value==n))
        result['false']+=int(bool(b and b.verdict=='accept'))
        result['lost']+=int(not a or a.verdict!='accept')
    return result


def ordered(text, ledger):
    """Диагностика только для явных подписей в challenge, до открытия итога."""
    import r44
    fields = text.split(', ')
    # Сохраняем проверки ролей, полноты и единиц R44. Его bind возвращает
    # значения в порядке ролей. Действия берём в порядке исходных полей.
    (initial, _, _), _ = r44.bind('S', fields, 'joint')
    history = ledger()
    history.begin(initial)
    for key, part in enumerate(fields):
        (label, amount, _), = r44.fields(part, 'joint')
        role, = (r for r in r44.ROLES['S'] if label in r44.NAMES[r].split('|'))
        if role != 'b':
            history.change(history.task, key, {'i': '+', 'o': '-'}[role], amount)
    return history.nodes[-1][0]


def replay(folder):
    sys.path.insert(0, folder)
    from r45 import Ledger
    result = Counter()
    for template, right, wrong in challenge():
        value = ordered(template.rsplit(', ', 1)[0], Ledger)
        result['pairs'] += 1
        result['correct_value'] += value == right
        result['wrong_value'] += value == wrong
    result['guard0'] = ordered('было 9, списали 11, пришло 8', Ledger)
    result['reversed'] = ordered('было 9, пришло 8, списали 11', Ledger)
    return result


if __name__=='__main__':
    if len(sys.argv) == 2:
        print(json.dumps(run()))
    else:
        result = replay(sys.argv[2])
        print(json.dumps(result))
        if (result['correct_value'] != result['pairs'] or result['pairs'] != 20
                or result['wrong_value'] or (result['guard0'], result['reversed']) != (17, 6)):
            raise SystemExit('Повтор журнала R45 не совпал с последовательным расчётом')
