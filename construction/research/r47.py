"""Small program synthesis over a closed DSL, separate token simulator."""
from itertools import product
from collections import Counter
import json

# Public facts. First component is a resource, others are operands in order.
# Output is a pair plus the sequence of refusals.
FACTS={
    'gear': (('free','issue','return'), (
        ((5,2,1),(4,1,(False,False))), ((2,3,0),(2,0,(True,False))),
        ((4,4,0),(0,4,(False,False))), ((4,2,3),(2,2,(False,True))))),
    'pack': (('items','capacity'), (
        ((9,4),(2,1,())), ((3,3),(1,0,())), ((2,5),(0,2,()))))
}
OPS=('out','back','divide','add','drop')


def execute(plan,x,fault=''):
    left,*args=x
    right=0
    flags=[]
    if fault=='role':
        args[-1],left=left,args[-1]
    for op,k in plan:
        n=args[k]
        if op=='divide':
            if not n:
                return None
            left,right=divmod(left,n)
            if fault=='boundary' and not right and left:
                left,right=left-1,n
        elif op in ('out','back'):
            limit=left if op=='out' else right
            reject=n>limit or (fault=='boundary' and n==limit)
            flags.append(reject)
            if not reject:
                amount=n if op=='out' else -n
                left-=amount
                right+=amount
        elif op=='add':
            left+=n
        else:
            left-=n
    return left+(fault=='common'),right,tuple(flags)


def synthesize(facts):
    names,examples=facts
    steps=list(product(OPS,range(len(names)-1)))
    for length in range(1,5):
        matches=[p for p in product(steps,repeat=length)
                 if all(execute(p,x)==y for x,y in examples)]
        if matches:
            if len(matches)!=1:
                raise ValueError('ambiguous')
            return matches[0]
    raise ValueError('insufficient')


def checks(plan,x):
    # Derive edge probes from the inferred instruction, not the held-out answer.
    probes=[x]
    for pos,(op,k) in enumerate(plan):
        if op=='divide':
            edge=x[k+1]
            slot=0
        else:
            state=execute(plan[:pos],x)
            edge=state[int(op=='back')]
            slot=k+1
        for n in (edge-1,edge,edge+1):
            if n>=0:
                row=list(x)
                row[slot]=n
                probes.append(tuple(row))
    return list(dict.fromkeys(probes))


def tokens(domain,x):
    # Independent specification: physical objects only, no plan access.
    if domain=='pack':
        stock,capacity=x
        boxes=[]
        for _ in range(stock):
            if not boxes or len(boxes[-1])==capacity:
                boxes.append([])
            boxes[-1].append(1)
        full=sum(len(box)==capacity for box in boxes)
        return full,sum(len(box) for box in boxes if len(box)<capacity),()
    free=list(range(x[0]))
    held=[]
    refused=[]
    for src,dst,n in ((free,held,x[1]),(held,free,x[2])):
        refused.append(len(src)<n)
        if len(src)>=n:
            for _ in range(n):
                dst.append(src.pop())
    return len(free),len(held),tuple(refused)


def oracle(domain,x):
    # Grader only, conservation equations.
    if domain=='pack':
        n,c=x
        q=max(i for i in range(n+1) if i*c<=n)
        return q,n-q*c,()
    n,a,b=x
    out=a if a<=n else 0
    net=out-b if b<=out else out
    return n-net,net,(a>n,b>out)


def run():
    report={}
    for domain,facts in FACTS.items():
        plan=synthesize(facts)
        cases=product(range(7),range(1,7)) if domain=='pack' else product(range(7),repeat=3)
        counts={}
        examples={}
        for x in cases:
            if x in dict(facts[1]):
                continue
            probes=checks(plan,x)
            expected=[oracle(domain,p) for p in probes]
            second=[tokens(domain,p) for p in probes]
            assert second==expected
            for fault in ('clean','common','boundary','role','echo'):
                c=counts.setdefault(fault,Counter())
                kind='common' if fault=='echo' else fault
                proposed=[execute(plan,p,kind) for p in probes]
                repeated=proposed.copy() if fault=='echo' else [execute(plan,p,kind) for p in probes]
                bad=proposed!=expected
                c['sets']+=1
                c['probes']+=len(probes)
                c['bad']+=bad
                for name,check in [('repeat',repeated),('independent',second)]:
                    c[name+'_miss']+=bad and check==proposed
                    c[name+'_stop']+=not bad and check!=proposed
                if bad and fault not in examples:
                    i=next(i for i,a in enumerate(proposed) if a!=expected[i])
                    examples[fault]=[probes[i],proposed[i],expected[i]]
        report[domain]=dict(plan=plan,counts=counts,examples=examples)
    return report


if __name__=='__main__':
    print(json.dumps(run(),indent=2))
