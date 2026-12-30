"""R40. Вопросы не дают разрешения на исполнение. Проверки отделены от цитат."""
from unittest.mock import Mock, call
import unittest

from construction.research import r40


class MaterialOrders(unittest.TestCase):
    def test_only_public_turns_and_no_step(self):
        for op in ("plan", "stop", "mode"):
            exchange = Mock(side_effect=[{"op": "ready"}, {"op": op}])
            data = r40.probe(exchange, r40.CASES["direct"])
            self.assertEqual(exchange.call_args_list, [call(), call({"op": "turn", "text": r40.GOAL})])
            self.assertEqual(data["end"], op)

    def test_example_only_after_question(self):
        exchange = Mock(side_effect=[{"op": "ready"}, {"op": "question"}, {"op": "plan"}])
        result = r40.probe(exchange, r40.CASES["direct"])
        self.assertEqual(result["questions"], 1)
        self.assertEqual(exchange.call_args_list[-1], call({"op": "turn", "text": r40.EXAMPLE}))

    def test_quoted_requirement_is_not_a_test(self):
        message = f"Черновик проекта\n{r40.GOAL}\n1. Ввод данных\n2. Итог\nТвой пример · {r40.EXAMPLE}"
        self.assertEqual(r40.modules(message), ["Ввод данных", "Итог"])

    def test_unknown_protocol_must_stop(self):
        exchange = Mock(side_effect=[{"op": "ready"}, {"op": "run"}])
        with self.assertRaises(ValueError):
            r40.probe(exchange, r40.CASES["direct"])
        self.assertEqual(exchange.call_count, 2)

    def test_two_missing_plans_do_not_count_as_agreement(self):
        with self.assertRaises(ValueError):
            r40.compare({"direct": dict(modules=[]), "detail": dict(modules=[])})
        self.assertEqual(r40.compare({"direct": dict(modules=["Ввод"]), "cancel": dict(modules=[])}),
                         {"cancel": False})
