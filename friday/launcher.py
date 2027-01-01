"""Loupe's start button on the Mac: a tiny HTTP service the iPhone Shortcut calls over Tailscale.

POST /start (with the token) runs Loupe's start.sh inside tmux, if it is not already running.
It runs that one command and nothing from the request. It never answers Claude Code's prompts for you.
Listens on 127.0.0.1 and the Tailscale address only.
"""
import hmac
import ipaddress
import json
import os
import secrets
import shlex
import shutil
import subprocess
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SESSION = "loupe"
TAILNET = ipaddress.ip_network("100.64.0.0/10")


def config_dir():
    return Path(os.environ.get("LOUPE_CONFIG", "~/.config/loupe")).expanduser()


def token():
    """Made on first use, readable only by you."""
    path = config_dir() / "token"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(32))
    return path.read_text().strip()


def tailscale_ip():
    mac = "/Applications/Tailscale.app/Contents/MacOS/Tailscale"
    cli = shutil.which("tailscale") or (mac if os.path.exists(mac) else None)
    if not cli:
        return None
    try:
        out = subprocess.run([cli, "ip", "-4"], capture_output=True, text=True, timeout=5).stdout.split()
        return out[0] if out and ipaddress.ip_address(out[0]) in TAILNET else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def channel_up():
    """Is VisionClaude's channel server answering? (port 18790)"""
    url = os.environ.get("LOUPE_CHANNEL_HEALTH", "http://127.0.0.1:18790/health")
    try:
        with urllib.request.urlopen(url, timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def tmux(*args):
    return subprocess.run(["tmux", *args], capture_output=True, text=True, timeout=10)


def status():
    running = tmux("has-session", "-t", SESSION).returncode == 0
    if channel_up():
        return {"ready": True, "say": "Loupe is ready."}
    if running:
        return {"ready": False, "say": "Starting. If this stays, look at the Mac: tmux attach -t loupe"}
    return {"ready": False, "say": "Loupe is not running."}


def start(fork):
    if channel_up() or tmux("has-session", "-t", SESSION).returncode == 0:
        return status()
    script = Path(fork) / "start.sh"
    if not script.is_file():
        return {"ready": False, "say": f"I can't find start.sh in {fork}."}
    done = tmux("new-session", "-d", "-s", SESSION, shlex.quote(str(script)))
    if done.returncode:
        return {"ready": False, "say": "The Mac could not start the session."}
    return {"ready": False, "say": "Starting Loupe on the Mac."}


def make_handler(fork, secret):
    lock = threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _reply(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _allowed(self):
            given = self.headers.get("Authorization", "").encode()
            if hmac.compare_digest(given, f"Bearer {secret}".encode()):
                return True
            self._reply(401, {"say": "Wrong or missing token."})
            return False

        def _run(self, path, action):
            if not self._allowed():
                return
            if self.path != path:
                return self._reply(404, {"say": "Not found."})
            try:
                with lock:
                    self._reply(200, action())
            except (OSError, subprocess.SubprocessError) as e:
                self._reply(500, {"say": f"The Mac hit a problem: {type(e).__name__}. Is tmux installed?"})

        def do_GET(self):
            self._run("/status", status)

        def do_POST(self):
            self._run("/start", lambda: start(fork))

    return Handler


def main():
    fork = os.environ.get("LOUPE_FORK")
    if not fork:
        raise SystemExit("Set LOUPE_FORK to the Loupe folder (the one with start.sh).")
    port = int(os.environ.get("LOUPE_START_PORT", "8766"))
    handler = make_handler(fork, token())
    ip = tailscale_ip()
    if not ip:
        # launchd restarts us, so this retries until Tailscale is up.
        print("Loupe: Tailscale is not up; only this Mac can reach the start button.")
    local = ThreadingHTTPServer(("127.0.0.1", port), handler)
    if ip:
        remote = ThreadingHTTPServer((ip, port), handler)
        threading.Thread(target=remote.serve_forever, daemon=True).start()
        print(f"Loupe: start button on http://{ip}:{port}/start")
    local.serve_forever()


if __name__ == "__main__":
    main()
