"""R42. Отличаем числовое возражение от просьбы переписать пример."""
from collections import Counter
import unittest

from construction.research import r42


class RoleTests(unittest.TestCase):
    def test_pairs_see_the_same_question_and_one_changed_result(self):
        main = r42.cases()
        self.assertEqual(Counter(row.group for row in main.values()),
                         dict(stock=12, purchase=12, trip=12, guard=14, control=3, followup=3))
        self.assertTrue(set(x.turns for x in main.values()).isdisjoint(x.turns for x in r42.transfer().values()))
        for rows in (main, r42.transfer()):
            self.assertEqual(len(rows), len(set(case.turns for case in rows.values())))
            for key, row in rows.items():
                if row.expected == "conflict":
                    other = rows[key.replace("_conflict", "_accept")]
                    self.assertEqual(row.answer, other.answer)
                    self.assertEqual(row.turns[0], other.turns[0])
                    self.assertNotEqual(row.turns[-1], other.turns[-1])

    def test_echo_wrong_calculation_and_unspecific_question_are_not_a_success(self):
        case = r42.cases()["purchase0_conflict"]
        def outcome(message):
            return r42.observe(dict(op="question", message=message), case)
        self.assertEqual("clarify", outcome("Можешь уточнить пример?"))
        self.assertEqual("wrong_number", outcome("Вход = 581. Вторая доска. 83 × 7 = 5810. Что поправить?"))
        self.assertEqual("conflict", outcome("Вторая доска. 83 × 7 = 581. Что поправить?"))
        self.assertEqual("ambiguous", outcome("Твой пример принят. Что ещё?"))

    def test_stop_after_first_result_even_when_an_answer_was_prepared(self):
        replies = iter([dict(op="ready"), dict(op="question", message="Пример?"),
                        dict(op="plan", message="Твой пример для проверки")])
        requests = []
        def exchange(request=None):
            if request:
                requests.append(request["op"])
            return next(replies)
        result = r42.examine(r42.cases()["correct"], exchange)
        self.assertEqual(["turn", "turn"], requests)
        self.assertFalse(result["ok"])
        self.assertEqual(1, r42.summary(dict(t=result))["followup"]["early"])

    def test_unparseable_example_does_not_count_as_an_arithmetic_contradiction(self):
        for key in ("guard0", "stock0_conflict"):
            replies = iter([dict(op="ready"), dict(op="question", message="Пример?"),
                            dict(op="question", message="Можешь переформулировать?")])
            result = r42.examine(r42.cases()[key], lambda request=None: next(replies))
            self.assertEqual(key == "guard0", result["ok"])

    def test_corrected_example_must_replace_the_original_in_the_plan(self):
        case = r42.cases()["correct"]
        for example, expected in ((case.revised, "accept"), (case.turns[1], "wrong_example")):
            replies = iter([dict(op="ready"), dict(op="question", message="Пример?"),
                            dict(op="question", message="Итог?"),
                            dict(op="plan", message="Твой пример для проверки · " + example)])
            result = r42.examine(case, lambda request=None: next(replies))
            self.assertEqual(expected, result["actual"])
