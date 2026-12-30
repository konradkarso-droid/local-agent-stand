"""Supply tables and ungraded strings only on stdin."""
from pathlib import Path
import sys
import subprocess
from r48 import panel
sys.path.insert(0,sys.argv[1])
sys.path.insert(0,sys.argv[2])
import r44 as p
from bench44 import panel as dev
from construction.research import r41,r42


def examples():
    for source in (panel,dev):
        for d,t,n,w in source():
            for v in ([n,w] if n is not None else [None]):
                yield d,t.replace('@',str(v))
    for group in (r42.cases(),r42.transfer()):
        for c in group.values():
            if c.group not in ('control','followup'):
                yield {r42.STOCK:'S',r42.BUY:'B',r42.TRIP:'T'}[c.turns[0]],c.turns[1]
    for c in list(r41.edges().values())+list(r41.cases().values()):
        if c.turns[0]==r41.GOAL:
            yield 'S',c.turns[1]
    for a in range(10):
        for b in range(10):
            for c in range(21):
                for v in (a+b-c if c<=a+b else a+b,999):
                    yield 'S',f'было {a}, пришло {b}, списали {c}, итог {v}'
    for a in range(30):
        for b in range(30):
            for v in (a*b,a*b+1):
                yield 'B',f'цена {a}, количество {b}, итог {v}'
                yield 'T',f'время {a}, скорость {b}, итог {v}'


def compare(jar):
    inputs=list(examples())
    lines=[]
    tables={'word':p.WORDS,'context':p.CONTEXT,'dim':p.DIM,
            'name':{s:k for k,v in p.NAMES.items() for s in v.split('|')},
            'unit':{s:k for k,v in p.UNIT.items() for s in v.split()}}
    for d,labels in p.END.items():
        tables['end'+d]={s:d for s in labels.split('|')}
    for k,m in tables.items():
        lines.extend(f'{k}\t{s}\t{v}' for s,v in m.items())
    lines.extend(f'case\t{d}\t{t}' for d,t in inputs)
    output=subprocess.run(['java','-jar',jar],input='\n'.join(lines)+'\n',text=True,
                          stdout=subprocess.PIPE,check=True).stdout.splitlines()
    errors=[]
    for (d,t),actual in zip(inputs,output,strict=True):
        a=p.read(d,t)
        expected=','.join(map(str,a.inputs))+f'|{a.value}|{a.verdict}' if a else '?'
        if actual!=expected:
            errors.append((d,t,expected,actual))
    print(len(inputs),len(errors),errors[:5])
    assert not errors


if __name__=='__main__':
    compare(sys.argv[3])
