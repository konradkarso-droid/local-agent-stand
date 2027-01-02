import os
import unittest

from construction.research import origins47, receipt181


@unittest.skipUnless(os.environ.get("R47_DESKTOP"), "нужна проверка источников R47")
class Receipt181(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = origins47.load(os.environ["R47_DESKTOP"])

    def pick(self, mode, used=(4, 5), held=7, revision="v3"):
        return receipt181.select_route(self.source, mode, "goal", revision, "score", used, held)

    def test_selects_second_path_before_reading(self):
        self.assertEqual(self.pick("first"), "mirror")
        self.assertEqual(self.pick("copy"), "none")
        self.assertEqual(self.pick("absent"), "none")
        self.assertEqual(self.pick("both"), "reference")

    def test_no_open_reference_or_repeated_control(self):
        self.assertEqual(self.pick("both", used=()), "none")
        self.assertEqual(self.pick("both", held=5), "none")
        self.assertEqual(self.pick("both", revision=""), "none")

    def test_undeclared_common_error_is_invisible(self):
        self.assertEqual(self.pick("common"), "sameMistake")
