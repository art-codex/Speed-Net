"""Local-only HTTP server for the Ravand research dashboard."""

from __future__ import annotations

import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from research import provider_status, search_research

HOST = "127.0.0.1"
PORT = int(os.getenv("PORT", "8765"))
WEB_ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
RATE_LIMIT = 30
RATE_WINDOW_SECONDS = 60
_requests = {}
_rate_lock = threading.Lock()


def _allow_request(client):
    now = time.monotonic()
    with _rate_lock:
        recent = [stamp for stamp in _requests.get(client, []) if now - stamp < RATE_WINDOW_SECONDS]
        if len(recent) >= RATE_LIMIT:
            _requests[client] = recent
            return False
        recent.append(now)
        _requests[client] = recent
        return True


class Handler(BaseHTTPRequestHandler):
    server_version = "RavandLocal/1.0"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass

    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        encoded = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Permissions-Policy", "geolocation=(), camera=(), microphone=()")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
            "base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
        )
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path == "/api/config":
            self._send(200, json.dumps({"providers": provider_status()}, ensure_ascii=False))
            return
        if parsed.path == "/api/search":
            if not _allow_request(self.client_address[0]):
                self._send(429, json.dumps({"error": "درخواست‌های زیادی فرستاده‌اید؛ کمی بعد دوباره تلاش کنید."}, ensure_ascii=False))
                return
            params = parse_qs(parsed.query, max_num_fields=6)
            query = params.get("q", [""])[0]
            sources = params.get("source", ["wikipedia,web,youtube"])[0].split(",")
            try:
                result = search_research(query, sources)
            except ValueError as exc:
                self._send(400, json.dumps({"error": str(exc)}, ensure_ascii=False))
                return
            self._send(200, json.dumps(result, ensure_ascii=False))
            return
        assets = {
            "/": ("index.html", "text/html; charset=utf-8"),
            "/app.js": ("app.js", "text/javascript; charset=utf-8"),
            "/styles.css": ("styles.css", "text/css; charset=utf-8"),
            "/favicon.svg": ("favicon.svg", "image/svg+xml"),
        }
        asset = assets.get(parsed.path)
        if not asset:
            self._send(404, "Not found", "text/plain; charset=utf-8")
            return
        path = os.path.join(WEB_ROOT, asset[0])
        try:
            with open(path, "rb") as file:
                self._send(200, file.read(), asset[1])
        except OSError:
            self._send(500, "Application assets are unavailable.", "text/plain; charset=utf-8")


def main():
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"Ravand is ready at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nRavand stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
