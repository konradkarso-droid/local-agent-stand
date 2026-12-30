"""Замер доступного ответа. Текст, ключи и идентификаторы в замер не входят."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ReplyProfile:
    context: int = 8192
    ceiling: int = 512
    transport_timeout: int = 300  # Передача запроса и поручения телефона.

    def limit(self, requested):
        if type(requested) is not int or requested < 1:
            raise ValueError("Неверный предел токенов.")
        return min(self.ceiling, requested)

    def report(self, usage, reason, limit, elapsed_ms, tools=False):
        """Сколько места действительно было после применения шаблона.
        Считаем по отчёту исполнителя. Один токен оставляем до края окна.
        Расчёт для сравнения, на разрешение вызовов и выдачу не влияет.
        """
        state = reason if reason in ("stop", "length") else "ошибка"
        line = f"ПК · {state} · {elapsed_ms} мс · предел {limit}"
        if tools:
            line += " · запрошены инструменты, передан только текст"
        if not isinstance(usage, dict):
            return line + " · нет замера"
        prompt, answer = usage.get("prompt_tokens"), usage.get("completion_tokens")
        if (type(prompt) is not int or not 0 < prompt < self.context
                or type(answer) is not int or not 0 <= answer <= limit
                or prompt + answer > self.context):
            return line + " · нет замера"
        room = self.context - prompt - 1
        reserve = min(room, limit)
        return (line + f" · запрос {prompt} · ответ {answer} · свободно до ответа {room}"
                f" · пробный резерв {reserve} · измерение без смены лимита")


DESKTOP = ReplyProfile()
