"""Static first examples only, no simulation of later turns."""
import sys
import json
from collections import Counter
sys.path.insert(0,sys.argv[1])
sys.path.insert(0,sys.argv[2])
from construction.research import r41,r42
from r44 import read


def review():
    results={}
    for name,rows in [('r41',r41.cases()),('forms',r41.edges()),
                      ('r42',r42.cases()),('transfer',r42.transfer())]:
        c=Counter()
        errors=[]
        for key,row in rows.items():
            if len(row.turns)!=2 or row.expected not in ('accept','conflict','missing','incomplete','clarify'):
                c['excluded']+=1
                continue
            d={r42.BUY:'B',r42.TRIP:'T'}.get(row.turns[0],'S')
            a=read(d,row.turns[1])
            expected=row.expected if row.expected in ('accept','conflict') else 'clarify'
            actual=a.verdict if a else 'clarify'
            c['rows']+=1
            c['false']+=actual=='accept' and expected!='accept'
            n=getattr(row,'answer',None) if name in ('r42','transfer') else row.balance
            if name=='forms':
                n=48
            if name=='r41' and expected=='conflict':
                b,i,o=r41.INPUTS[int(key[-1])]
                n=b+i if key.startswith('zero') else b+i-o
            if actual==expected and (not a or a.value==n):
                c['ok']+=1
            else:
                errors.append(key)
        results[name]=[c,errors]
    return results


if __name__=='__main__':
    print(json.dumps(review()))
