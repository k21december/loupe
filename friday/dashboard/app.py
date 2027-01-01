"""The dashboard web server: standard library only, on 127.0.0.1 and optionally the Tailscale address.

The Mac itself needs no login. Over Tailscale a device opens /?k=<token> once and gets a cookie.
Host names are checked (DNS rebinding) and every change needs a header other sites can't send (CSRF).
"""
import argparse
import hmac
import io
import json
import mimetypes
import os
import re
import secrets
import shutil
import subprocess
import sys
import threading
import time
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlsplit

from .. import chat, events, export, highres, launcher, pair, relabel, store
from . import data, sample

STATIC = Path(__file__).with_name("static")
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
         ".css": "text/css; charset=utf-8", ".ttf": "font/ttf", ".svg": "image/svg+xml"}
INLINE = (".jpg", ".jpeg", ".png", ".webp", ".pdf")
MAX_UPLOAD = 25 * 1024 * 1024
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
       "object-src 'none'; base-uri 'none'; frame-ancestors 'none'")


def save_photo(root, name, filename, blob):
    """A photo dropped on the page. It must really be an image."""
    from PIL import Image
    base = data.project_dir(root, name)
    suffix = Path(filename).suffix.lower()
    if suffix not in export.IMAGES:
        raise ValueError("photos must be jpg, png or webp")
    try:
        with Image.open(io.BytesIO(blob)) as im:
            im.verify()
    except Exception:
        raise ValueError("that file isn't a readable image") from None
    folder = base / "photos"
    if folder.is_symlink():
        raise ValueError("the photos folder is a link")
    folder.mkdir(exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_-]", "", Path(filename).stem)[:40] or "photo"
    path = folder / f"{store.now().replace(':', '').replace(' ', '_')}-{stem}-{secrets.token_hex(2)}{suffix}"
    path.write_bytes(blob)
    return path.name


def open_in_excel(path):
    opener = "open" if sys.platform == "darwin" else shutil.which("xdg-open")
    if not opener:
        raise ValueError("I can't open files on this computer; use Download")
    subprocess.Popen([opener, str(path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def make_handler(root, secret, hosts):
    root = Path(root)
    talk = chat.Chat(root)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, code, body, kind="application/json", extra=()):
            if not isinstance(body, bytes):
                body = json.dumps(body, default=str).encode()
            self.send_response(code)
            for key, value in (("Content-Type", kind), ("Content-Length", str(len(body))),
                               ("Content-Security-Policy", CSP), ("X-Content-Type-Options", "nosniff"),
                               ("Referrer-Policy", "no-referrer"), ("Cache-Control", "no-store"), *extra):
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def _local(self):
            return self.client_address[0] == "127.0.0.1"

        def _allowed(self, query):
            """True if the request may go on; otherwise a reply has been sent."""
            host = urlsplit("//" + self.headers.get("Host", "")).hostname
            if host not in hosts:
                self._send(403, {"error": "Unknown host name."})
                return False
            if self._local():
                return True
            try:
                cookie = SimpleCookie(self.headers.get("Cookie", "")).get("loupe")
            except CookieError:
                cookie = None
            if cookie and hmac.compare_digest(cookie.value.encode(), secret.encode()):
                return True
            if hmac.compare_digest(query.get("k", [""])[0].encode(), secret.encode()):
                self._send(303, b"", extra=(("Location", "/"),
                           ("Set-Cookie", f"loupe={secret}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000")))
                return False
            self._send(401, {"error": "Open the link with your Loupe token once."})
            return False

        def _guard(self, fn):
            url = urlsplit(self.path)
            query = parse_qs(url.query)
            if not self._allowed(query):
                return
            try:
                fn(unquote(url.path), query)
            except (ValueError, KeyError, TypeError) as e:
                self._send(400, {"error": str(e)})
            except (BrokenPipeError, ConnectionResetError):
                pass
            except OSError as e:
                self._send(500, {"error": f"The computer hit a problem: {type(e).__name__}."})

        def do_GET(self):
            self._guard(self._get)

        def do_POST(self):
            self._guard(self._post)

        def _get(self, path, query):
            name = query.get("project", [""])[0]
            if path == "/":
                path = "/static/index.html"
            if path.startswith("/static/"):
                target = (STATIC / path[8:]).resolve()
                if not target.is_relative_to(STATIC.resolve()) or not target.is_file():
                    return self._send(404, {"error": "Not found."})
                return self._send(200, target.read_bytes(), TYPES.get(target.suffix, "text/plain"))
            if path == "/pair":  # the QR code holds the channel token, so it never leaves this computer
                if not self._local():
                    return self._send(403, {"error": "Open the pairing code on the Mac itself."})
                return self._send(200, pair.page().encode(), TYPES[".html"])
            if path == "/api/state":
                return self._send(200, {"projects": data.projects(root), "status": events.status(root),
                                        "local": self._local(), "changes": chat.feed(root),
                                        "highres": highres.on(root)})
            if path == "/api/settings":
                return self._send(200, highres.status(root))
            if path == "/api/project":
                return self._send(200, data.project(root, name))
            if path == "/api/chat":
                return self._send(200, talk.view())
            if path == "/api/events":
                return self._stream(name)
            if path == "/file":
                return self._file(name, query.get("path", [""])[0])
            self._send(404, {"error": "Not found."})

        def _file(self, name, rel):
            base = data.project_dir(root, name).resolve()
            target = (base / rel).resolve()
            if (not target.is_relative_to(base) or not target.is_file()
                    or any(p.startswith(".") for p in target.relative_to(base).parts)):
                return self._send(404, {"error": "Not found."})
            suffix = target.suffix.lower()
            how = "inline" if suffix in INLINE else "attachment"
            kind = (mimetypes.guess_type(target.name)[0] if suffix in INLINE else None) or "application/octet-stream"
            self._send(200, target.read_bytes(), kind,
                       (("Content-Disposition", f"{how}; filename*=UTF-8''{quote(target.name)}"),))

        def _stream(self, name):
            """Server-sent events: one "change" whenever the files behind the page change."""
            if name:
                data.project_dir(root, name)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            last, beat = None, 0
            while not self.server.closing.is_set():
                try:
                    mark = data.signature(root, name)
                except OSError:
                    mark = last
                if mark != last:
                    self.wfile.write(b"data: change\n\n")
                    last = mark
                elif time.monotonic() - beat > 15:
                    self.wfile.write(b": still here\n\n")
                    beat = time.monotonic()
                self.wfile.flush()
                self.server.closing.wait(1)

        def _chat(self, replies):
            """One JSON object per line, as Friday answers. A closed tab doesn't cut her off mid-change."""
            gone = False
            try:
                self.send_response(200)
                self.send_header("Content-Type", "application/x-ndjson")
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
            except OSError:
                gone = True
            for reply in replies:
                if gone:
                    continue
                try:
                    self.wfile.write(json.dumps(reply, default=str).encode() + b"\n")
                    self.wfile.flush()
                except OSError:
                    gone = True

        def _post(self, path, query):
            if self.headers.get("X-Loupe") != "1":
                return self._send(403, {"error": "Missing Loupe header."})
            length = int(self.headers.get("Content-Length") or 0)
            if not 0 <= length <= MAX_UPLOAD:
                return self._send(413, {"error": "That file is over 25 MB."})
            blob = self.rfile.read(length)
            name = query.get("project", [""])[0]
            if path == "/api/upload":
                return self._send(200, {"saved": save_photo(root, name, query.get("name", ["photo.jpg"])[0], blob)})
            body = json.loads(blob or b"{}")
            if path == "/api/settings":
                if body.get("folder") is not None and body["folder"] != highres.settings(root)["folder"] \
                        and not self._local():
                    return self._send(403, {"error": "The photo folder can only be changed on the computer itself."})
                highres.save_settings(root, body.get("highres"), body.get("folder"), body.get("any_camera"))
                return self._send(200, highres.status(root))
            if path == "/api/sample":
                return self._send(200, {"project": sample.load(root)})
            if path == "/api/sample/remove":
                sample.remove(root)
                return self._send(200, {})
            if path == "/api/chat":
                return self._chat(talk.send(body.get("message", ""), name or None))
            if path == "/api/chat/confirm":
                return self._send(200, chat.confirm(root, body.get("id")))
            if path == "/api/chat/cancel":
                return self._send(200, chat.cancel(root, body.get("id")))
            if path == "/api/chat/stop":
                talk.stop()
                return self._send(200, {})
            if path == "/api/chat/new":
                talk.reset()
                return self._send(200, {})
            if path == "/api/undo" and body.get("change"):
                return self._send(200, {"undone": chat.undo_change(root, body["change"])})
            data.project_dir(root, name)
            project = store.Project(root, name)
            if path == "/api/undo":
                chat.undo_row(project, body.get("sheet"), body.get("id"))
                return self._send(200, {})
            if path == "/api/export":
                made = export.export(project, body.get("include") or [])
                made["path"] = "exports/" + Path(made.pop("file")).name
                return self._send(200, made)
            if path == "/api/open":
                if not self._local():
                    return self._send(403, {"error": "Open in Excel only works on the computer itself."})
                if not project.path.is_file():
                    raise ValueError("there's no workbook yet")
                open_in_excel(project.path)
                return self._send(200, {})
            self._send(404, {"error": "Not found."})

    return Handler


def serve(root, host, port, secret, hosts):
    server = ThreadingHTTPServer((host, port), make_handler(root, secret, hosts))
    server.daemon_threads = True
    server.closing = threading.Event()
    return server


def main(argv=None):
    parser = argparse.ArgumentParser(prog="friday.dashboard", description="Loupe dashboard")
    parser.add_argument("--port", type=int, default=int(os.environ.get("LOUPE_DASH_PORT", "8767")))
    parser.add_argument("--tailscale", action="store_true", help="also listen on this Mac's Tailscale address")
    args = parser.parse_args(argv)
    root = Path(os.environ.get("FRIDAY_HOME", "~/Friday")).expanduser()
    root.mkdir(parents=True, exist_ok=True)
    for name, changes in relabel.relabel_all(root)[0].items():  # old R<n> entries get their EE labels
        print(f"Loupe: relabeled {name}: " + ", ".join(f"{a} -> {b}" for a, b in changes.items()))
    secret = launcher.token()
    hosts = {"127.0.0.1", "localhost"}
    local = serve(root, "127.0.0.1", args.port, secret, hosts)
    threading.Thread(target=highres.watch, args=(root, local.closing), daemon=True).start()
    print(f"Loupe: http://localhost:{args.port}/")
    if args.tailscale:
        ip = launcher.tailscale_ip()
        if ip:
            remote = serve(root, ip, args.port, secret, hosts | {ip})
            threading.Thread(target=remote.serve_forever, daemon=True).start()
            print(f"Loupe on your phone (Tailscale): http://{ip}:{args.port}/?k=<contents of "
                  f"{launcher.config_dir() / 'token'}>")
        else:
            print("Loupe: Tailscale is not up, so only this computer can open the dashboard.")
    local.serve_forever()
