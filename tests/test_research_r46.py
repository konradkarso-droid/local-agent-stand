import unittest
from construction.research.r46 import BOARDS,build,solve,run


class Questions(unittest.TestCase):
    def test_partition(self):
        tree,_=build(BOARDS[0],'split',1)
        self.assertEqual(tree[0],1)
        self.assertIsNone(solve(tree,lambda q:3)[0])
        self.assertEqual(solve(tree,lambda q:7)[0],(4,7,2))

    def test_unknown(self):
        tree,_=build(BOARDS[1],'first',2)
        self.assertEqual(solve(tree,lambda q:100)[2],'missing')

    def test_budget(self):
        for k,r in run().items():
            self.assertLessEqual(r['questions'],int(k[0])*r['pairs'])
            self.assertFalse(r['false'] or r['cycles'] or r['wrong_role'])

    def test_prior_deadlines(self):
        counts = run(('protected',))
        for budget, solved, questions in [(0, 3, 0), (1, 13, 45), (2, 29, 69)]:
            row = counts[f'{budget}-protected']
            self.assertEqual((row['ok'], row['questions']), (solved, questions))
            for label in ('deadline', 'false', 'wrong_role', 'cycles', 'early'):
                self.assertEqual(row[label], 0, label)
