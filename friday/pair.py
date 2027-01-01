"""Show a QR code that pairs the iPhone app with this Mac. Run while the Loupe session is up.

  python -m friday.pair        in the terminal
  http://localhost:8767/pair   the same code in the dashboard, on this Mac only

Scan it with the iPhone's Camera app. It opens the app, which asks before saving anything.
The code holds your VisionClaude token: don't screenshot or share it.
"""
import html
import ipaddress
import json
import os
import socket
import string
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlencode

from .launcher import tailscale_ip

PORT = 18790


def channel_token(port=PORT):
    """VisionClaude gives its token to this computer only."""
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/token", timeout=3) as r:
        return json.load(r)["token"]


def lan_ip():
    """This Mac's home-network address. Connecting a UDP socket sends nothing."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))
            ip = ipaddress.ip_address(s.getsockname()[0])
        except OSError:
            return None
    return str(ip) if ip.is_private and not ip.is_loopback else None


def link(token, home, away=None, port=PORT):
    if not (home or away):
        raise ValueError("this Mac has no home-network or Tailscale address")
    fields = {"host": home or away, "port": port, "token": token}
    if home and away:
        fields["away"] = away
    return "claudevision://pair?" + urlencode(fields, quote_via=quote)


def make_code():
    """(QR code, home address, away address), or a RuntimeError that says what to do."""
    try:
        import segno
    except ImportError:
        raise RuntimeError("The QR library is missing: .venv/bin/python -m pip install segno") from None
    try:
        home, away = lan_ip(), tailscale_ip()
        return segno.make(link(channel_token(), home, away), error="m"), home, away
    except (OSError, ValueError, KeyError) as e:
        raise RuntimeError(f"Can't pair: {e}. Is the Loupe session running? (tmux attach -t loupe)") from None


def page():
    """The dashboard's pairing page. The token is only in the QR code: never in the text, the address or a file."""
    try:
        code, home, away = make_code()
    except RuntimeError as e:
        title = "Not ready to pair"
        body = f'<div class="problem"><p>{html.escape(str(e))}</p><a href="/pair">Try again</a></div>'
    else:
        title = "Pair your phone"
        where = " &nbsp; ".join(f"{name} {ip}" for name, ip in (("Home", home), ("Away", away)) if ip)
        body = f"""<div class="pair">
    <div class="code">{code.svg_inline(scale=8, border=3, dark="#0a0a0a", light="#ece7dc", omitsize=True)}
      <svg class="corners" viewBox="0 0 360 360" aria-hidden="true"><path pathLength="1" d="M2 40V2H40M320 2H358V40M358 320V358H320M40 358H2V320"/></svg></div>
    <div><ol><li>Open the Camera on your iPhone.</li><li>Point it at the code and tap the link.</li>
      <li>In the Loupe app, tap Pair.</li></ol>
      <p class="warn">This code holds your Loupe token. Don't screenshot or share it.</p></div>
  </div>
  <p class="where">{where}</p>"""
    template = Path(__file__).with_name("dashboard") / "pair.html"
    return string.Template(template.read_text(encoding="utf-8")).substitute(title=title, body=body)


def main():
    try:
        code = make_code()[0]
    except RuntimeError as e:
        raise SystemExit(str(e))
    code.terminal(compact=True)
    print("Scan with the iPhone Camera, then tap Pair. Don't share this code.")
    print(f"Bigger, on this Mac only: http://localhost:{os.environ.get('LOUPE_DASH_PORT', '8767')}/pair")


if __name__ == "__main__":
    main()
