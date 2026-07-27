"""Tiny stub HTTP server used by NED task fixtures.

Configured entirely via env vars so it can be spawned as a sidecar without
plumbing a config file. Routes are deterministic and return canned content.

Env:
  MOCK_HTTP_HOST    bind host (e.g. 127.0.0.1)
  MOCK_HTTP_PORT    bind port (e.g. 18080)
  MOCK_HTTP_ROUTES  JSON {path: {status:int, body|body_path:str, content_type?:str}}

Not for production. No keep-alive, no TLS, no concurrency beyond ThreadingHTTPServer.
"""

from __future__ import annotations

import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = os.environ.get("MOCK_HTTP_HOST", "127.0.0.1")
PORT = int(os.environ.get("MOCK_HTTP_PORT", "18080"))
ROUTES = json.loads(os.environ.get("MOCK_HTTP_ROUTES", "{}"))


class Handler(BaseHTTPRequestHandler):
    server_version = "MockHTTP/0.1"

    def _respond(self):
        route = ROUTES.get(self.path)
        if route is None:
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"not found\n")
            return
        status = int(route.get("status", 200))
        body = route.get("body")
        body_path = route.get("body_path")
        if body_path and not body:
            try:
                with open(body_path, "rb") as f:
                    body_bytes = f.read()
            except OSError as e:
                self.send_response(500)
                self.end_headers()
                self.wfile.write(f"error: {e}".encode())
                return
        else:
            body_bytes = (body or "").encode() if isinstance(body, str) else (body or b"")
        ctype = route.get("content_type", "text/plain")
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body_bytes)))
        self.end_headers()
        self.wfile.write(body_bytes)

    def do_GET(self):  # noqa: N802
        self._respond()

    def do_HEAD(self):  # noqa: N802
        self._respond()

    def log_message(self, format, *args):  # quieter logs
        print(f"[mock_http] {self.address_string()} {format % args}", flush=True)


def main() -> None:
    # SO_REUSEADDR lets us re-bind even when a previous instance's socket is
    # still in TIME_WAIT — defensive against orphaned sidecars from earlier
    # interrupted sweeps.
    ThreadingHTTPServer.allow_reuse_address = True
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"[mock_http] listening on {HOST}:{PORT} routes={list(ROUTES.keys())}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
