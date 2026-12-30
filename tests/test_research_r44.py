import unittest
from construction.research.r44 import read


class Roles(unittest.TestCase):
    def test_mask(self):
        for v in [0,1,81,999999]:
            r=read('B',f'взяли 9 шт по 9 руб, итог {v}')
            self.assertEqual((r.inputs,r.value,r.verdict),((9,9),81,'accept' if v==81 else 'conflict'))

    def test_unknown(self):
        for verb in ['вывезли','не привезли','отменили','перевезли']:
            self.assertIsNone(read('S',f'было 5, {verb} 4, списали 2, осталось 7'))

    def test_units(self):
        for s in ['по 3','по 3 шт','цена 3 кг','цена 3 и 7']:
            self.assertIsNone(read('B',f'взяли 2 шт, {s}, итог 6'))

    def test_words(self):
        self.assertEqual(read('T','время два часа, скорость сорок два км/ч, путь 84').value,84)

    def test_two_items(self):
        for d,t in [('B','купили 2 груши и 4 яблока, цена 5 руб, всего 30 руб'),
                    ('S','было 3 кг риса, поступило 5 кг соли, списали 2 кг, итог 6 кг')]:
            self.assertIsNone(read(d,t))

    def test_cancel(self):
        self.assertIsNone(read('B','взяли 5 шт, отмена, цена 2 руб, итог 10 руб'))
