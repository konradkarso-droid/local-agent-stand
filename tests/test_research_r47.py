import unittest
from construction.research.r47 import synthesize,FACTS,checks,tokens,run


class Plans(unittest.TestCase):
    def test_deficit(self):
        self.assertEqual(tokens('gear',(2,3,1)),(2,0,(True,True)))

    def test_edges(self):
        probes=checks(synthesize(FACTS['pack']),(11,4))
        self.assertTrue({(3,4),(4,4),(5,4)}<=set(probes))

    def test_ambiguity(self):
        with self.assertRaises(ValueError):
            synthesize((('x','y'),(((1,0),(1,0,())),)))

    def test_independent(self):
        for row in run().values():
            for c in row['counts'].values():
                self.assertEqual(c['repeat_miss'],c['bad'])
                self.assertEqual(c['independent_miss']+c['independent_stop'],0)
