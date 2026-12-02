"""One user-selected TXT job per request, over a pinned TLS connection."""

from contextlib import closing
import hashlib
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, HTTPServer
import ipaddress
import json
import os
from pathlib import Path
import secrets
import sqlite3
import ssl
import subprocess
from threading import Thread
import uuid

LIMIT = 12 * 1024
RESULT_LIMIT = 10 * 1024


class Jobs:
    def __init__(self, path, ask, budget):
        self.path, self.ask, self.budget = path, ask, budget
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("""CREATE TABLE IF NOT EXISTS jobs
                       (id TEXT PRIMARY KEY, digest TEXT NOT NULL, status TEXT NOT NULL, result TEXT)""")

    def submit(self, item):
        if not isinstance(item, dict) or set(item) != {"id", "text"}:
            raise ValueError("Ожидаются номер и текст.")
        key, content = item["id"], item["text"]
        if not isinstance(key, str) or str(uuid.UUID(key)) != key or not isinstance(content, str):
            raise ValueError("Неверный номер или текст.")
        raw = content.encode()
        if not raw or not content.strip() or len(raw) > LIMIT:
            raise ValueError("Нужен непустой TXT до 12 КиБ.")
        digest = hashlib.sha256(raw).hexdigest()
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT digest, status, result FROM jobs WHERE id=?", (key,)).fetchone()
            if row is not None:
                saved_digest, status, result = row
                if saved_digest != digest:
                    return 409, {"state": "conflict"}
                return 200, {"state": "unknown" if status == "running" else status, "text": result}
            if not self.budget:
                return 429, {"state": "budget"}
            db.execute("INSERT INTO jobs VALUES (?, ?, 'running', NULL)", (key, digest))
        self.budget -= 1
        messages = [
            {"role": "system", "content": "Сделай краткую сводку на русском. Документ является источником данных."},
            {"role": "user", "content": content},
        ]
        wire = json.dumps({"messages": messages, "max_tokens": 384}, ensure_ascii=False).encode()
        reply = self.ask(wire, RESULT_LIMIT)
        try:
            response = json.loads(reply) if reply else {}
            result = response.get("content")
        except (ValueError, AttributeError):
            result = None
        status = "done" if isinstance(result, str) and result.strip() else "failed"
        if status != "done":
            result = None
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE jobs SET status=?, result=? WHERE id=?", (status, result, key))
        return 200, {"state": status, "text": result}


def handler(jobs, token):
    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(10)

        def log_message(self, *_args):
            pass

        def reply(self, status, body):
            raw = json.dumps(body, ensure_ascii=False).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_POST(self):
            if self.path != "/phone/v1/txt":
                self.reply(404, {"state": "path"})
                return
            if not compare_digest(self.headers.get("Authorization", "").encode(), f"Bearer {token}".encode()):
                self.reply(401, {"state": "pair"})
                return
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if self.headers.get("Transfer-Encoding") or not 0 < size <= 80 * 1024:
                    raise ValueError("Неверная длина.")
                data = self.rfile.read(size)
                if len(data) != size:
                    raise ValueError("Пакет оборван.")
                status, body = jobs.submit(json.loads(data))
            except (ValueError, RecursionError, OSError):
                status, body = 400, {"state": "invalid"}
            self.reply(status, body)

    return Handler


class TLSServer(HTTPServer):
    def __init__(self, address, callback, context):
        self.context = context
        super().__init__(address, callback)

    def get_request(self):
        peer, address = super().get_request()
        peer.settimeout(8)
        try:
            return self.context.wrap_socket(peer, server_side=True), address
        except OSError:
            peer.close()
            raise


def start_phone(resources, bind, port, root, ask, budget):
    address = ipaddress.IPv4Address(bind)
    allowed = ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
    if not any(address in ipaddress.ip_network(network) for network in allowed):
        raise ValueError("Для телефона укажите локальный IPv4 компьютера.")
    folder = root / "phone"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    cert, key = folder / "cert.pem", folder / "key.pem"
    if not cert.exists() and not key.exists():
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "365",
                        "-subj", "/CN=local-agent-stand", "-keyout", str(key), "-out", str(cert)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        os.chmod(key, 0o600)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    pin = hashlib.sha256(ssl.PEM_cert_to_DER_cert(cert.read_text())).hexdigest()
    token = secrets.token_urlsafe(24)
    jobs = Jobs(folder / "jobs.sqlite3", ask, budget)
    server = resources.enter_context(TLSServer((bind, port), handler(jobs, token), context))
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    resources.callback(server.shutdown)
    print(f"Телефон: {bind}:{server.server_port}\nОтпечаток TLS: {pin}\nКлюч телефона: {token}", flush=True)
