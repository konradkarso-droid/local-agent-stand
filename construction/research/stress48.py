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


if __name__=='__main__':
    print(json.dumps(run()))
