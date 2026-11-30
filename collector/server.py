#!/usr/bin/env python3
"""Minimal results collector for the human word game.

Listens on 127.0.0.1:PORT (forward with cloudflared quick tunnel), accepts
POST /log with the same result object the game page sends, validates it, and
appends one JSONL line to the data directory (daily file + master file).

Usage: WORDLE_COLLECT_PORT=8770 python3 collector/server.py [data_dir]
"""
import json
import os
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "data")
os.makedirs(DATA_DIR, exist_ok=True)
MASTER = os.path.join(DATA_DIR, "human-results.jsonl")
LOCK = threading.Lock()

ORIGIN_ALLOW = [
    "https://m4t1ss.github.io",
    "http://localhost",
    "http://127.0.0.1",
]


def cors(origin):
    ok = any(origin == a or origin.startswith("http://localhost") or origin.startswith("http://127.0.0.1")
             for a in ORIGIN_ALLOW)
    return origin if ok else "null"


class H(BaseHTTPRequestHandler):
    def _cors(self, origin):
        self.send_header("Access-Control-Allow-Origin", cors(origin))
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors(self.headers.get("Origin", ""))
        self.end_headers()

    def _send(self, code, obj, origin):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self._cors(origin)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"ok": True}, self.headers.get("Origin", ""))
        else:
            self._send(404, {"error": "not found"}, self.headers.get("Origin", ""))

    def do_POST(self):
        origin = self.headers.get("Origin", "")
        if self.path != "/log":
            self._send(404, {"error": "not found"}, origin)
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
        except ValueError:
            n = 0
        if n > 10 * 1024:
            self._send(413, {"error": "too large"}, origin)
            return
        try:
            r = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            self._send(400, {"error": "invalid json"}, origin)
            return
        if (
            not isinstance(r, dict)
            or not isinstance(r.get("lang"), str)
            or not isinstance(r.get("target_word"), str)
            or not isinstance(r.get("guess_count"), int)
            or not isinstance(r.get("guesses"), list)
            or len(r.get("guesses", [])) > 6
        ):
            self._send(400, {"error": "bad payload"}, origin)
            return
        try:
            ts = datetime.fromisoformat(r.get("timestamp", "") or "")
        except Exception:
            ts = datetime.now(timezone.utc)
        day = ts.strftime("%Y-%m-%d")
        with LOCK:
            with open(os.path.join(DATA_DIR, day + ".jsonl"), "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            with open(MASTER, "a", encoding="utf-8") as f:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        self._send(200, {"status": "ok"}, origin)

    def log_message(self, fmt, *args):
        sys.stderr.write("%s %s\n" % (datetime.now().isoformat(), fmt % args))


if __name__ == "__main__":
    port = int(os.environ.get("WORDLE_COLLECT_PORT", "8770"))
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    print(f"collector on 127.0.0.1:{port}, data -> {DATA_DIR}", flush=True)
    srv.serve_forever()
