import os
import unittest
from construction.research.r47 import synthesize,FACTS,checks,tokens,run
from construction.research import origins47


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

    @unittest.skipUnless(os.environ.get('R47_DESKTOP'), 'requires agent-mobile 034df41 tools/forge/desktop')
    def test_provenance(self):
        counts = origins47.run(origins47.load(os.environ['R47_DESKTOP']))
        for case in ('shared', 'unknown', 'clean_shared'):
            self.assertEqual(dict(counts[case]), {'open': 210})
        self.assertEqual(dict(counts['in_transit']), {'changed': 210})
        self.assertEqual(dict(counts['independent']), {'reads': 210, 'different_input': 210})
        self.assertEqual(dict(counts['clean']), {'reads': 210, 'agree': 210})
        self.assertEqual(dict(counts['hidden']), {'reads': 210, 'agree': 210, 'false': 210})
