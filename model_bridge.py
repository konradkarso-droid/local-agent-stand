#!/usr/bin/env python3
"""Локальный текстовый мост к GGUF в закреплённой Песочнице."""

import argparse
from contextlib import ExitStack
from functools import partial
import hashlib
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import os
from pathlib import Path
import secrets
from subprocess import CalledProcessError
import sys
import tempfile
import time
from urllib.parse import unquote, urlsplit

import start
from journal import Journal
from reply_profile import DESKTOP

MODEL_ID = "sandbox-gguf"
MAX_BODY = 48 * 1024
MAX_TEXT = 24 * 1024
MAX_TOKENS = DESKTOP.ceiling
MAX_RESULT = 10 * 1024


def normalize(request):
    if not isinstance(request, dict) or request.get("model") != MODEL_ID:
        raise ValueError(f"Выберите модель {MODEL_ID}.")
    if request.get("tool_choice") not in (None, "auto", "none"):
        raise ValueError("Этот профиль поддерживает только текстовые ответы.")
    if request.get("n", 1) != 1:
        raise ValueError("Поддерживается один ответ на запрос.")
    source = request.get("messages")
    if not isinstance(source, list) or not 1 <= len(source) <= 64:
        raise ValueError("Нужен список из 1–64 сообщений.")
    messages = []
    for row in source:
        if not isinstance(row, dict) or row.get("role") not in ("system", "user", "assistant"):
            raise ValueError("Допускаются только текстовые роли system, user и assistant.")
        content = row.get("content")
        if isinstance(content, list) and all(
            isinstance(part, dict) and part.get("type") == "text" and isinstance(part.get("text"), str)
            for part in content
        ):
            content = "\n".join(part["text"] for part in content)
        if not isinstance(content, str) or row.get("tool_calls"):
            raise ValueError("Мост принимает только текстовые сообщения.")
        messages.append({"role": row["role"], "content": content})
    tokens = request.get("max_tokens", request.get("max_completion_tokens", MAX_TOKENS))
    wire = json.dumps({"messages": messages, "max_tokens": DESKTOP.limit(tokens)}, ensure_ascii=False).encode()
    if len(wire) > MAX_TEXT:
        raise ValueError("Контекст больше 24 КиБ. Откройте новый чат или сократите текст.")
    return wire


def make_handler(token, ask, calls, journal):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, *_args):
            pass

        def json_response(self, status, value):
            body = json.dumps(value, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def error(self, status, message):
            self.json_response(status, {"error": {"type": "stand_error", "message": message}})

        def authorized(self):
            if not compare_digest(
                self.headers.get("Authorization", "").encode(), f"Bearer {token}".encode(),
            ):
                self.error(401, "Нужен ключ моста.")
                return False
            return True

        def do_GET(self):
            if not self.authorized():
                return
            if urlsplit(self.path).path != "/v1/models":
                self.error(404, "Неизвестный путь.")
                return
            self.json_response(200, {"object": "list", "data": [
                {"id": MODEL_ID, "object": "model", "created": 0, "owned_by": "local-stand"},
            ]})

        def do_POST(self):
            nonlocal calls
            if not self.authorized():
                return
            if self.path != "/v1/chat/completions":
                self.error(404, "Неизвестный путь.")
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if self.headers.get("Transfer-Encoding") or not 1 <= size <= MAX_BODY:
                    raise ValueError("Нужен JSON-запрос до 48 КиБ.")
                request = json.loads(self.rfile.read(size))
                wire = normalize(request)
            except (ValueError, RecursionError, OSError) as exc:
                self.error(400, str(exc))
                return
            if not calls:
                self.error(429, "Исчерпан предел вызовов моста. Перезапустите его для нового прогона.")
                return

            calls -= 1
            print(f"Запрос к GGUF. Осталось вызовов: {calls}.", flush=True)
            key = "chatcmpl-" + secrets.token_hex(12)
            with journal.transaction() as db:
                db.execute("INSERT INTO journal VALUES (?, 'local-chat', ?, 'running', NULL)",
                           (key, hashlib.sha256(wire).hexdigest()))
            limit = json.loads(wire)["max_tokens"]
            started = time.monotonic_ns()

            def report(usage=None, reason=None):
                elapsed_ms = (time.monotonic_ns() - started) // 1_000_000
                print(DESKTOP.report(usage, reason, limit, elapsed_ms, bool(request.get("tools"))), flush=True)

            try:
                raw = ask(wire, MAX_RESULT)
                response = json.loads(raw) if raw else {}
                content = response.get("content")
                reason = response.get("finish_reason")
                usage = response.get("usage")
                if not isinstance(content, str) or not content.strip() or reason not in ("stop", "length"):
                    raise ValueError(response.get("error", "Движок GGUF не вернул текст."))
            except (ValueError, AttributeError, OSError, RuntimeError) as exc:
                report()
                journal.finish(key, "failed", None)
                self.error(502, str(exc))
                return

            report(usage, reason)
            journal.finish(key, "done", content)
            meta = {"id": key, "created": int(time.time()), "model": MODEL_ID}
            if request.get("stream") is True:
                self.stream(meta, content, reason, usage, request.get("stream_options"))
                return
            self.json_response(200, {**meta, "object": "chat.completion", "usage": usage,
                                    "choices": [{"index": 0, "finish_reason": reason,
                                                 "message": {"role": "assistant", "content": content}}]})

        def stream(self, meta, content, reason, usage, options):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            envelope = {**meta, "object": "chat.completion.chunk"}
            chunks = [
                {**envelope, "choices": [{"index": 0, "delta": {"role": "assistant", "content": content},
                                          "finish_reason": None}]},
                {**envelope, "choices": [{"index": 0, "delta": {}, "finish_reason": reason}]},
            ]
            if isinstance(options, dict) and options.get("include_usage") and isinstance(usage, dict):
                chunks.append({**envelope, "choices": [], "usage": usage})
            for chunk in chunks:
                self.wfile.write(b"data: " + json.dumps(chunk, ensure_ascii=False).encode() + b"\n\n")
            self.wfile.write(b"data: [DONE]\n\n")

    return Handler


def sandbox_command(boundary, model, worker):
    # Reuse the original namespace, mount and resource rules. The only extra file
    # mounted read-only is the text worker, at the usual Sandbox entrypoint.
    argv = boundary.command(model)
    index = argv.index(str(boundary.SERVE))
    if argv[index - 1] != "--ro-bind" or argv[index + 1] != "/model/serve.py":
        raise RuntimeError("Не совпадает закреплённый формат команды Sandbox.")
    argv[index] = str(worker.resolve(strict=True))
    return argv


def channels(link):
    # Один процесс GGUF на оба канала. Режим ожидания принадлежит вызову.
    return partial(link.ask, wait_for_reply=True), partial(link.ask, include_queue=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("link", help="Публичная ссылка Hugging Face, использованная при загрузке GGUF")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--calls", type=int, choices=range(1, 101), metavar="1–100", default=20)
    parser.add_argument("--phone-bind", metavar="IP", help="включить канал TXT на локальном IPv4")
    parser.add_argument("--phone-port", type=int, default=8766)
    args = parser.parse_args()
    if not (1024 <= args.port <= 65535 and 1024 <= args.phone_port <= 65535):
        parser.error("Порт должен быть от 1024 до 65535.")
    try:
        source = start.prepare()
        python = source / ".venv/bin/python3"
        if not python.is_file():
            raise RuntimeError("Сначала запустите python3 start.py для установки движка.")
        if Path(sys.prefix).resolve() != python.parent.parent:
            os.execv(str(python), [str(python), str(Path(__file__).resolve()), *sys.argv[1:]])
        sys.path.insert(0, str(source))
        from app import model_sandbox, stand_hf, weights
        from sandbox.model9 import ModelLink

        if not model_sandbox.engine_available():
            raise RuntimeError("Сначала завершите установку GGUF через python3 start.py.")
        if error := model_sandbox.check():
            raise RuntimeError(f"Не удалось создать изоляцию GGUF: {error}")
        resolved = stand_hf.public_reference(args.link)
        if resolved is None:
            raise RuntimeError("Для этого прогона нужна публичная ссылка Hugging Face.")
        url, reference = resolved
        filename = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
        model = source / "models" / filename
        if not model.is_file():
            raise RuntimeError("Скачайте этот GGUF в окне Sandbox перед запуском моста.")
        with ExitStack() as resources:
            staging = Path(resources.enter_context(tempfile.TemporaryDirectory(prefix="local-gguf-")))
            verified = weights.stage_local(model, staging, reference)
            worker = Path(__file__).with_name("model_worker.py")
            link = ModelLink(sandbox_command(model_sandbox, verified, worker), timeout=DESKTOP.transport_timeout,
                             isolated=True, sandboxed=True)
            def close_model():
                if not link.dead:
                    link.close(force=True)

            resources.callback(close_model)
            local_ask, phone_ask = channels(link)
            key = secrets.token_urlsafe(24)
            journal = Journal(start.STATE / "journal.sqlite3")
            server = resources.enter_context(HTTPServer(("127.0.0.1", args.port),
                                                         make_handler(key, local_ask, args.calls, journal)))
            print(f"Адрес OpenAI Chat: http://127.0.0.1:{args.port}/v1\n"
                  f"Модель: {MODEL_ID}\nКлюч: {key}\nОстановить: Ctrl+C", flush=True)
            if args.phone_bind:
                from phone_bridge import start_phone
                start_phone(resources, args.phone_bind, args.phone_port, start.STATE, phone_ask, args.calls)
                resources.callback(close_model)
            server.serve_forever()
    except KeyboardInterrupt:
        return 0
    except (OSError, RuntimeError, ValueError, CalledProcessError) as exc:
        print(f"Текстовый мост — {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
