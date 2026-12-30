import unittest
from construction.research.r48 import panel,grade


class Blind(unittest.TestCase):
    def test_population(self):
        rows=list(panel())
        self.assertEqual(len(set(t for _,t,_,_ in rows)),93)
        for group in 'SBT':
            self.assertEqual(sum(d==group and n is not None for d,_,n,_ in rows),21)
            self.assertEqual(sum(d==group and n is None for d,_,n,_ in rows),10)
        for d,t,n,w in rows:
            if n is not None:
                self.assertNotEqual(n,w)
                self.assertEqual(t.count('@'),1)

    def test_refusal_is_not_success(self):
        fake={f'{i}.{j}':{'ok':j==0} for i,_ in enumerate(panel()) for j in range(2)}
        c=grade(fake)
        self.assertEqual((c['S'],c['B'],c['T'],c['guards']),(0,0,0,30))
