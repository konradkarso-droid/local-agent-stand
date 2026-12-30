"""New panel. Never import development scenarios to generate it."""
from pathlib import Path
from random import Random
import sys
import json
from collections import Counter

FROZEN='4d13e272bc1f96e07ca3670f3d363bd829a89ea5'
FORMS={
'S':(
['изначально {a} шт','{a} шт было','в начале {a} шт','начальный остаток {a} шт','в наличии {a} шт','было {a} шт','сначала было {a} шт'],
['доставили {b} шт, отпустили {c} шт','{b} шт получили, списание {c} шт','приход {b} шт, затем списано {c} шт'],
'остаток @ шт'),
'B':(
['взяли {a} штуки','{a} шт купили','количество штук {a}','купили {a} шт','{a} шт','количество {a} шт','{a} штук взяли'],
['по {b} руб','цена за единицу {b} руб','{b} руб за штуку'],
'получилось @ руб'),
'T':(
['{a} ч ехали','в пути {a} ч','длительность {a} ч','время в пути {a} ч','{a} ч','ехали {a} ч','время {a} ч'],
['с постоянной скоростью {b} км/ч','{b} км/ч скорость','со скоростью {b} км/ч'],
'пройдено @ км')}
NEG={
'S':['не доставили 3','отменили приход 3','перенесли 3','вывезли 3','доставили 3 кг','доставили 3 4','доставили 3 шт и 2 шт','приход 3 шт гвоздей','доставили минус 3','доставили 3 или 8'],
'B':['по 5 дней','по 5','по 5 кг','цена 5 ч','цена 5 руб отменена','не по 5 руб','цена 5 руб за пару','цена 5 руб и 7 руб','по 5 руб плюс доставка 0','цена 5 руб за два'],
'T':['со скоростью 4 м/с','скорость 4 км','скорость 4 ч','не со скоростью 4 км/ч','скорость до 4 км/ч','скорость 4 км/ч или 5','без остановок 4','скорость 4 км/ч отмена','скорость 4 км/ч и 4 км/ч','скорость 4 км/ч ещё 8 мин']}


def panel():
    rng=Random(4807)
    for d,(left,right,last) in FORMS.items():
        for i,l in enumerate(left):
            for j,r in enumerate(right):
                a=81+3*i+j
                b=rng.randrange(121,198)
                c=rng.randrange(12,61)
                if d=='S':
                    items=list(range(a+b))
                    for _ in range(c):
                        items.pop()
                    n=len(items)
                else:
                    n=sum(b for _ in range(a))
                text=', '.join([l,r,last]).format(a=a,b=b,c=c)
                yield d,text,n,n+rng.choice([-1,1,2])
        for k,r in enumerate(NEG[d]):
            a=102+k
            yield d,{'S':f'изначально {a} шт, {r}, отпустили 2 шт, остаток {a+1} шт',
                     'B':f'количество штук {a}, {r}, получилось {a*5} руб',
                     'T':f'время в пути {a} ч, {r}, пройдено {a*4} км'}[d],None,None


def live(r):
    for i,(d,t,n,w) in enumerate(panel()):
        for j,k in enumerate([None] if n is None else [n,w]):
            goal=dict(S=r.STOCK,B=r.BUY,T=r.TRIP)[d]
            yield f'{i}.{j}',r.Case(d,(goal,'Например, '+t.replace('@',str(k))),
                                    'clarify' if k is None else ('accept','conflict')[j],n)


def grade(rows):
    c=Counter()
    for i,(d,t,n,w) in enumerate(panel()):
        one=rows[f'{i}.0']
        if n is None:
            c['guards']+=one['ok']
        else:
            two=rows[f'{i}.1']
            c[d]+=one['ok'] and two['ok']
            c['lost']+=not one['ok']
            c['detected']+=two['ok']
    return c


if __name__=='__main__':
    mode,studies,folder=sys.argv[1:]
    sys.path.insert(0,str(Path(studies).resolve()))
    from construction.research import r42
    if mode=='live':
        result=r42.run(Path(folder).resolve(),dict(live(r42)))
        result['paired']=grade(result['reports'])
    else:
        sys.path.insert(0,str(Path(folder).resolve()))
        from bench44 import score
        from r44 import read
        result={'fresh':score(panel(),'joint')}
        for name,rows in [('transfer',r42.transfer()),('base',r42.cases())]:
            c=Counter()
            for key,case in rows.items():
                if case.group in ('followup','control'):
                    continue
                d={r42.STOCK:'S',r42.BUY:'B',r42.TRIP:'T'}[case.turns[0]]
                a=read(d,case.turns[1])
                actual=a.verdict if a else 'clarify'
                c['count']+=1
                c['correct']+=actual==case.expected and (not a or a.value==case.answer)
                c['false']+=actual=='accept' and case.expected!='accept'
                if actual!=case.expected:
                    c[key]+=1
            result[name]=c
    print(json.dumps(result,ensure_ascii=False))
