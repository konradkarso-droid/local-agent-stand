"""Versioned event chain. Each proof cites its predecessor and local revision."""
from itertools import product
from collections import Counter
import json


class Ledger:
    def __init__(self, incremental=True):
        self.incremental=incremental
        self.task=0
        self.work=0

    def begin(self,initial):
        if initial<0:
            raise ValueError
        self.task+=1
        self.initial=initial
        self.events={}
        self.nodes=[]
        self.receipts=set()

    def change(self,task,key,op,n=0):
        if task!=self.task or op not in ('+','-','withdraw') or n<0:
            raise ValueError
        old=self.events.get(key)
        if not old and op=='withdraw':
            raise KeyError
        if old and old[:2]==(op,n):
            return False
        self.events[key]=(op,n,1+old[2] if old else 1)
        keys=list(self.events)
        start=keys.index(key) if self.incremental else 0
        self.nodes=self.nodes[:start]
        self.receipts.intersection_update(node[2] for node in self.nodes)
        balance,_,proof=self.nodes[-1] if start else (self.initial,None,(task,self.initial))
        for k in keys[start:]:
            sign,amount,rev=self.events[k]
            status='ok'
            if sign=='withdraw':
                status='withdrawn'
            elif sign=='+':
                balance+=amount
            elif amount>balance:
                status='refused'
            else:
                balance-=amount
            proof=(proof,k,rev,sign,amount)
            self.nodes.append((balance,status,proof))
            self.work+=1
        return True

    def certify(self):
        self.receipts.update(node[2] for node in self.nodes)


def oracle(initial,events):
    items=[1]*initial
    result=[]
    for op,n in events:
        status='ok'
        if op=='+':
            items.extend([1]*n)
        elif op=='withdraw':
            status='withdrawn'
        elif len(items)<n:
            status='refused'
        else:
            for _ in range(n):
                items.pop()
        result.append((len(items),status))
    return result


def run():
    c=Counter()
    for b,x,y,z in product(range(5),repeat=4):
        for signs in product('+-',repeat=3):
            events=list(zip(signs,(x,y,z)))
            a,h=Ledger(False),Ledger()
            for g in (a,h):
                g.begin(b)
            c['stories']+=1
            for key,op,n in [(i,*e) for i,e in enumerate(events)]+[(1,signs[1],(y+1)%5),
                                                                 (1,signs[1],(y+1)%5),(0,'withdraw',0)]:
                prev=h.nodes.copy()
                for g in (a,h):
                    g.certify()
                    changed=g.change(1,key,op,n)
                events[key]=(op,n)
                cut=key if changed else len(prev)
                assert a.nodes==h.nodes
                assert h.receipts=={r[2] for r in prev[:cut]}
                assert [r[:2] for r in h.nodes]==oracle(b,events[:len(h.nodes)])
                c['checks']+=1
                c['refusals_in_snapshots']+=sum(s=='refused' for _,s,_ in h.nodes)
            for g in (a,h):
                g.begin(0)
                assert not g.nodes and not g.receipts
                try:
                    g.change(1,0,'+',1)
                except ValueError:
                    pass
                else:
                    raise AssertionError
                g.change(2,0,'-',1)
                assert g.nodes[0][:2]==(0,'refused')
            c['full']+=a.work
            c['local']+=h.work
    return c


if __name__=='__main__':
    print(json.dumps(run()))
