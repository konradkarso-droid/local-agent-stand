import unittest
from construction.research.r45 import Ledger,oracle,run


class History(unittest.TestCase):
    def test_order(self):
        events=[('-',4),('+',2)]
        self.assertEqual(oracle(3,events)[-1][0],5)
        self.assertEqual(oracle(3,events[::-1])[-1][0],1)

    def test_revision(self):
        g=Ledger()
        g.begin(1)
        g.change(1,'id','-',2)
        g.certify()
        old=g.nodes[-1]
        g.change(1,'id','-',3)
        self.assertEqual(old[:2],g.nodes[-1][:2])
        self.assertNotEqual(old,g.nodes[-1])
        self.assertFalse(g.receipts)

    def test_all(self):
        self.assertEqual(run()['stories'],5000)
