#!/usr/bin/env python3
"""la.playa dev preview server (cloudzy preview environment).

Stdlib-only static server for the built player dist, following the
trackist preview pattern (renoise-tracker/docs/preview-environment.md):

- root-shaped on the per-project vhost tunes.preview.casuconsulto.click
  (the player uses absolute paths everywhere, so no base-href games);
- prefixed paths (/tunes/*, /preview/tunes/*) 302 to the root path —
  on the shared preview.casuconsulto.click host, caddy redirects
  /tunes/* to the vhost instead;
- X-Robots-Tag: noindex, nofollow on every response;
- og:url in the built html already points at the production
  canonical (tunes.casuconsulto.click) and is left untouched;
- /api/* is NOT shimmed: the player api needs KV + secrets that do
  not live on this box, so it degrades honestly with 501 JSON
  instead of faking responses. static surfaces (library, expand,
  downloads ui, local files) work; listen ingest, command polling,
  playlists api etc. do not — that is what production is for.

Usage: preview-server.py --root /srv/preview/player/dist --port 8012
"""
import argparse
import json
import mimetypes
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

PREFIXES = ("/tunes", "/preview/tunes")


class Preview(BaseHTTPRequestHandler):
    root = "."

    def log_message(self, *a):
        pass

    def send_bytes(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache, must-revalidate")
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def redirect(self, location):
        self.send_response(302)
        self.send_header("Location", location)
        self.send_header("X-Robots-Tag", "noindex, nofollow")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_HEAD(self):
        self.do_GET()

    def do_POST(self):
        self.api_unavailable()

    def api_unavailable(self):
        body = json.dumps({
            "ok": False,
            "error": "api not available on preview (no kv/secrets on this box)",
        }).encode()
        self.send_bytes(501, body, "application/json")

    def do_GET(self):
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        for prefix in PREFIXES:
            if path == prefix or path.startswith(prefix + "/"):
                rest = path[len(prefix):] or "/"
                if parsed.query:
                    rest += "?" + parsed.query
                return self.redirect(rest)
        if path.startswith("/api/"):
            return self.api_unavailable()
        # static file, directory -> index.html; no traversal
        rel = path.lstrip("/")
        full = os.path.normpath(os.path.join(self.root, rel))
        if not full.startswith(os.path.abspath(self.root)):
            return self.send_bytes(404, b"not found", "text/plain")
        if os.path.isdir(full):
            full = os.path.join(full, "index.html")
        if not os.path.isfile(full):
            return self.send_bytes(404, b"not found", "text/plain")
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if full.endswith(".js"):
            ctype = "text/javascript"
        elif full.endswith(".json"):
            ctype = "application/json"
        elif full.endswith(".webmanifest"):
            ctype = "application/manifest+json"
        with open(full, "rb") as f:
            body = f.read()
        self.send_bytes(200, body, ctype)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True)
    ap.add_argument("--port", type=int, default=8012)
    args = ap.parse_args()
    Preview.root = os.path.abspath(args.root)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Preview)
    print(f"player preview on 127.0.0.1:{args.port} root={Preview.root}")
    server.serve_forever()


if __name__ == "__main__":
    main()
