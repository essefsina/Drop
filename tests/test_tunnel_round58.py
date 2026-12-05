"""v3.1 item 1 -- tunneling (Essef Nov 15, 2026 voice call).

Proves, item by item:
  1. #sblock is the tunnel icon (globe SVG, same 36x36 button) and
     opens the 'Set Up Tunneling' window -- never the old lock action.
  2. The window holds ONLY open/closed address, folder, current
     address, the 6 permissions, the 15-minute message and the
     on-banner -- NO password / new-address / new-password fields.
  3. Tunnel manager: start/stop, 15-minute server-side deadline
     (shortened-TTL unit test), download of cloudflared, death
     with the server (parent-death signal).
  4. Dynamic link: /api/authstate connect_url is the tunnel URL
     while on, the LAN URL when off; the copied link has no :8000.
  5. Countdown element sits right of the UPLOAD tab and ticks.
  6. Tunnel-on pop-up appears once on start, with the link + Got it.
  7. Permissions are live per link over the tunnel: Download /
     Upload denied when unchecked, allowed when checked -- and a
     tunnel guest is NEVER host (loopback demotion, _via_tunnel).

SANDBOX LIMIT, stated honestly: this VM's egress goes through an
HTTP proxy and direct TCP is blocked (curl --noproxy fails, exit
35). cloudflared's quick-tunnel API call goes DIRECT (strace:
connect to 198.18.120.192:443, never to the proxy port), so a REAL
trycloudflare.com tunnel cannot be established from here -- the
real binary fails with "tls: first record does not look like a
TLS handshake". That failure path is tested for real (the manager
must surface it, not hang). Everything Drop-side is proven with
(a) a stub binary that honours cloudflared's exact CLI/output
contract (prints "Your quick Tunnel has been created!
https://<name>.trycloudflare.com" on stderr, then runs until
killed), and (b) a tunnel-shaped request shim: requests forwarded
with Host: <name>.trycloudflare.com + CF-Connecting-IP / CF-Ray
from 127.0.0.1 -- exactly what the Cloudflare edge does to a
request. The Cloudflare edge hop itself needs a real network and
is flagged UNVERIFIED here.
"""
import ast
import http.client
import json
import os
import re
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dropit as D  # noqa: E402
from test_link_round2 import _raw  # noqa: E402
from test_link_folders import _free_port  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round58"
os.makedirs(PROOF, exist_ok=True)
PAGE = D.PAGE
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()

STUB_URL = "https://stub-abc123.trycloudflare.com"
STUB_HOST = "stub-abc123.trycloudflare.com"

STUB_SRC = '''#!/usr/bin/env python3
"""Stub cloudflared: honours the real binary's CLI/output contract
for `cloudflared tunnel --url <local>`: prints the created-tunnel
line on stderr, then runs until killed. Records its pid so tests
can prove it dies with the server."""
import os
import sys
import time

pidfile = os.environ.get("STUB_PID_FILE", "")
if pidfile:
    with open(pidfile, "w") as f:
        f.write(str(os.getpid()))
sys.stderr.write(
    "2026-11-15T00:00:00Z INF Thank you for trying Cloudflare Tunnel.\\n")
sys.stderr.write(
    "2026-11-15T00:00:00Z INF Your quick Tunnel has been created! "
    "https://stub-abc123.trycloudflare.com\\n")
sys.stderr.flush()
try:
    time.sleep(3600)
except KeyboardInterrupt:
    pass
'''


def _write_stub(path):
    with open(path, "w", encoding="utf-8") as f:
        f.write(STUB_SRC)
    os.chmod(path, 0o755)
    return path


def _proc_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def _pid_in_file(path):
    try:
        return int(open(path).read().strip())
    except (OSError, ValueError):
        return None


# ---------------------------------------------------------------- static

def test_version_is_3_1():
    # v3.1.4: version pin follows the bump (was 3.1.2).
    assert D.VERSION == "3.1.4", D.VERSION


def test_page_valid():
    """Interpreted PAGE: scripts node --check clean, zero lone
    surrogates, UTF-8 clean."""
    tree = ast.parse(SRC)
    page = None
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "PAGE"
                for t in node.targets):
            page = ast.literal_eval(node.value)
    assert page is not None
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts, "no <script> in PAGE"
    for i, s in enumerate(scripts):
        p = "/tmp/r58_script%d.js" % i
        with open(p, "w", encoding="utf-8") as f:
            f.write(s)
        r = subprocess.run(["node", "--check", p],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:500]


def test_sblock_is_tunnel_icon_not_lock():
    """Same button, same spot, same 36x36: v3.1.4 classic tunnel
    arch SVG (solid Drop-blue disc, two nested white arches --
    the v3.1.2 globe is REJECTED), title is the tunnel title,
    and its click opens the tunnel window -- onLockIcon is no
    longer bound to #sblock."""
    assert 'id="sblock" class="sblockbtn" title="Share this address on the web (tunnel)"' in PAGE
    assert 'M12 36V26a12 12 0 0 1 24 0V36' in PAGE
    assert 'fill="#277ff0"' in PAGE
    assert 'fill="url(#tungSb)"' not in PAGE
    assert '$("#sblock").onclick = openTunnelWin;' in PAGE
    assert '$("#sblock").onclick = onLockIcon;' not in PAGE
    # the top-bar lock keeps the padlock behaviour
    assert 'const _ll = $("#linklock"); if(_ll) _ll.onclick = onLockIcon;' in PAGE
    # on-state styling from the approved preview, verbatim colours
    assert "#sidebar .sblockbtn.tunnel-on { color:#38bdf8; border-color:#38bdf8; background:rgba(56,189,248,.14); box-shadow:0 0 0 1px rgba(56,189,248,.25), 0 0 12px rgba(56,189,248,.25); }" in PAGE
    # 36x36 size untouched (round52's menu assertion still holds)
    assert "#sidebar .sblockbtn { flex:none; width:36px; height:36px; border-radius:12px;" in PAGE


def test_tunnel_window_contents_only():
    """The 'Set Up Tunneling' window: exactly the listed contents,
    and NO password / new-address / new-password field anywhere
    inside it. Square corners (radius 0), smaller than Set Up."""
    m = re.search(r'<div class="tunwrap" id="tunwrap">(.*?)<div class="tunpopwrap"',
                  PAGE, re.S)
    assert m, "tunwrap missing"
    win = m.group(1)
    assert "Set Up Tunneling" in win
    assert "How long the tunnel stays up: 15 minutes. When the time runs out, the tunnel stops and the link stops working." in win
    assert 'id="tunaddr"' in win and 'id="tunfolder"' in win
    assert 'id="tuncur"' in win and 'id="tunpermgrid"' in win
    assert 'id="tunonbanner"' in win and 'id="tunbtn"' in win
    assert "Turn On Tunneling" in win
    assert win.count('data-perm=') == 6, win.count('data-perm=')
    for perm in ("download_files", "upload_files", "delete_files",
                 "add_notes", "delete_notes", "star_notes"):
        assert 'data-perm="%s"' % perm in win, perm
    assert "<input" not in win.replace(
        '<input type="checkbox" data-perm=', '@'), "non-permission input in tunnel window"
    low = win.lower()
    assert "password" not in low, "password field leaked into tunnel window"
    assert "new address" not in low, "new-address field leaked in"
    assert ".tunbox { position:relative; background:rgba(18,23,42,.97); border:1px solid rgba(51,65,85,.6); border-radius:0;" in PAGE


def test_countdown_spot_and_popup():
    """v3.1.1 (Essef Nov 15, 2026 screenshot): the countdown moved
    OUT of the mobile tab bar into the send column's .colhead,
    immediately right of the UPLOAD heading -- the spot he circled
    in yellow. The tab bar holds only the 4 tabs now. Pop-up:
    panel E wording + link + Got it."""
    m = re.search(r'<div class="col" data-col="send">.*?<div class="colhead">(.*?)</div>',
                  PAGE, re.S)
    assert m, "send colhead missing"
    head = m.group(1)
    h2_i = head.index("Upload</h2>")
    count_i = head.index('id="tunnelcount"')
    assert h2_i < count_i, "countdown must sit right of the UPLOAD heading"
    assert '<span id="tunnelcounttime">15:00</span> <span class="cunit">left</span>' in head
    nav = re.search(r'<nav class="mtabs">(.*?)</nav>', PAGE, re.S)
    assert nav, "mtabs missing"
    assert "tunnelcount" not in nav.group(1), "countdown must NOT be in the tab bar"
    assert nav.group(1).count('class="mtab') == 4, "tab bar must hold exactly 4 tabs"
    assert ".tunnelcount { display:none; position:absolute; left:50%; top:50%; transform:translate(-50%,-50%); flex:none; align-items:center; gap:6px; font-size:15px; font-weight:700; font-variant-numeric:tabular-nums; color:#fbbf24;" in PAGE
    assert "Anyone with this link can access your localhost and files on this PC." in PAGE
    assert 'id="tunpopgotit">Got it</button>' in PAGE
    assert 'id="tunpopurl"' in PAGE


def test_tunnel_endpoints_and_demotions_present():
    assert '"/api/tunnel/status"' in SRC
    assert '"/api/tunnel/start"' in SRC
    assert '"/api/tunnel/stop"' in SRC
    assert "def _via_tunnel" in SRC
    assert 'host.endswith(".trycloudflare.com")' in SRC
    assert 'self.headers.get("CF-Connecting-IP")' in SRC
    assert '"connect_url": _connect_url(self.server)' in SRC
    assert "def _connect_url" in SRC
    assert "_TUNNEL_TTL = 15 * 60" in SRC


# ---------------------------------------------------------------- manager

def test_manager_short_deadline_and_stop(tmp_path, monkeypatch):
    """Shortened-deadline unit test of the manager: stub tunnel
    comes up, URL parsed, watchdog stops it at the deadline by
    itself; a second start + explicit stop kills the proc."""
    stub = _write_stub(str(tmp_path / "cloudflared"))
    monkeypatch.setenv("DROP_CLOUDFLARED", stub)
    mgr = D._TunnelManager()
    try:
        st = mgr.start(18731, ttl=3)
        deadline = time.time() + 15
        while time.time() < deadline:
            st = mgr.status()
            if st["on"]:
                break
            assert not st["error"], st
            time.sleep(0.2)
        assert st["on"] and st["url"] == STUB_URL, st
        assert ":8000" not in st["url"]
        assert 0 < st["seconds_left"] <= 3, st
        # watchdog stops it at 0:00 without any stop() call
        deadline = time.time() + 10
        while time.time() < deadline:
            if not mgr.status()["on"]:
                break
            time.sleep(0.2)
        assert not mgr.status()["on"], mgr.status()
        # start again, then stop explicitly: proc is reaped
        st = mgr.start(18731, ttl=900)
        deadline = time.time() + 15
        while time.time() < deadline and not mgr.status()["on"]:
            time.sleep(0.2)
        assert mgr.status()["on"], mgr.status()
        proc = mgr._proc
        mgr.stop()
        assert not mgr.status()["on"]
        proc.wait(timeout=10)
        assert proc.poll() is not None
        print("MANAGER: up, URL parsed, auto-stopped at 3s deadline, "
              "restart + explicit stop reaped proc")
    finally:
        mgr.stop()


def test_manager_real_cloudflared_download(tmp_path):
    """The fetch path is real: downloads the actual cloudflared
    release binary from GitHub into a temp dir (GitHub IS
    reachable from this sandbox)."""
    dest = str(tmp_path / "cloudflared")
    got = D._download_cloudflared(dest)
    assert got == dest and os.path.isfile(dest)
    assert os.access(dest, os.X_OK)
    r = subprocess.run([dest, "--version"], capture_output=True,
                       text=True, timeout=30)
    assert r.returncode == 0 and "cloudflared version" in r.stdout, r.stdout[:200]
    print("DOWNLOAD: real cloudflared fetched:", r.stdout.strip())
    assert D._tunnel_asset() == "cloudflared-linux-amd64"


def test_manager_real_cloudflared_failure_is_reported(tmp_path, monkeypatch):
    """REAL failure path in this sandbox: the genuine binary cannot
    create a quick tunnel here (direct egress blocked -- see module
    docstring). The manager must surface the error in status and
    never hang, not crash the server."""
    dest = str(tmp_path / "cloudflared")
    D._download_cloudflared(dest)
    monkeypatch.setenv("DROP_CLOUDFLARED", dest)
    mgr = D._TunnelManager()
    try:
        mgr.start(18732, ttl=900)
        deadline = time.time() + 40
        err = ""
        while time.time() < deadline:
            st = mgr.status()
            if st["error"]:
                err = st["error"]
                break
            time.sleep(0.5)
        assert err, "expected the real binary to fail here, got: %s" % st
        assert not st["on"] and not st["url"]
        print("REAL-FAILURE: manager reported:", err[:200])
    finally:
        mgr.stop()


# ------------------------------------------------------- live server harness

class _Server:
    def __init__(self, tmp_path, stub=True):
        self.tmp = tmp_path
        self.home = tmp_path / "home"
        self.base = tmp_path / "base"
        self.base.mkdir()
        (self.home / ".config" / "DropIt").mkdir(parents=True)
        self.port = _free_port()
        self.pidfile = str(tmp_path / "stub.pid")
        env = dict(os.environ, HOME=str(self.home))
        if stub:
            self.stub = _write_stub(str(tmp_path / "cloudflared"))
            env["DROP_CLOUDFLARED"] = self.stub
            env["STUB_PID_FILE"] = self.pidfile
        self.proc = subprocess.Popen(
            [sys.executable, "dropit.py", "--port", str(self.port),
             "--dir", str(self.base)],
            cwd=os.path.join(os.path.dirname(__file__), ".."),
            env=env, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL)
        try:
            deadline = time.time() + 20
            while time.time() < deadline:
                try:
                    s, _ = _raw(self.port, "GET", "/api/authstate")
                    if s == 200:
                        break
                except OSError:
                    pass
                time.sleep(0.2)
            else:
                raise RuntimeError("server did not come up")
        except Exception:
            self.proc.terminate()
            raise

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()

    def tun_headers(self):
        """Exactly what the Cloudflare edge does to a request:
        trycloudflare Host + CF headers, from loopback."""
        return {"Host": STUB_HOST, "CF-Connecting-IP": "203.0.113.7",
                "CF-Ray": "test-ray-1", "X-Drop-Link": "tunhome"}


@pytest.fixture()
def server(tmp_path):
    srv = _Server(tmp_path, stub=True)
    try:
        s, j = _raw(srv.port, "POST", "/api/setlink",
                    {"name": "tunhome"})
        assert s == 200 and j["ok"], j
        yield srv
    finally:
        srv.stop()


def _tun_get(port, path, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    hdrs = dict(headers or {})
    conn.request("GET", path, headers=hdrs)
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    return resp.status, raw


def _tun_post(port, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    conn.request("POST", path, body=data, headers=hdrs)
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    try:
        return resp.status, json.loads(raw.decode() or "{}")
    except ValueError:
        return resp.status, {}


def _start_stub_tunnel(srv):
    s, j = _raw(srv.port, "POST", "/api/tunnel/start", {})
    assert s == 200 and j["ok"], (s, j)
    deadline = time.time() + 20
    while time.time() < deadline:
        s, st = _raw(srv.port, "GET", "/api/tunnel/status")
        assert s == 200, s
        if st.get("on") and st.get("url"):
            return st
        assert not st.get("error"), st
        time.sleep(0.2)
    raise AssertionError("stub tunnel did not come up: %s" % st)


def test_status_host_only_and_guest_is_never_host(server):
    """Tunnel CONTROL is host-only, and a tunnel-shaped request
    (trycloudflare Host + CF headers from loopback) is a GUEST:
    authstate says host:false, start/stop 403. v3.1.1: /api/tunnel/
    status itself is NO LONGER 403 for a guest -- an authed guest
    gets a REDACTED status (on + seconds_left only, no url), so
    the APK and guest phones can show the countdown."""
    s, st = _raw(server.port, "GET", "/api/tunnel/status")
    assert s == 200 and st["on"] is False, (s, st)
    # guest-shaped: Host override + CF headers
    s, j = _tun_post(server.port, "/api/tunnel/start", {},
                     headers=server.tun_headers())
    assert s == 403, (s, j)
    s, j = _tun_post(server.port, "/api/tunnel/stop", {},
                     headers=server.tun_headers())
    assert s == 403, (s, j)
    s, raw = _tun_get(server.port, "/api/tunnel/status",
                      headers=server.tun_headers())
    assert s == 200, s  # v3.1.1: redacted, not 403
    st = json.loads(raw.decode())
    # v3.1.17 (11): ttl_minutes rides along for guests too -- the
    # picked duration, so the sidebar note can follow it. It
    # reveals nothing new (seconds_left already ticks visibly);
    # url / downloading / starting / error stay redacted.
    assert set(st.keys()) == {"ok", "on", "seconds_left",
                              "ttl_minutes"}, st
    assert st["on"] is False and st["seconds_left"] == 0, st
    s, raw = _tun_get(server.port, "/api/authstate",
                      headers=server.tun_headers())
    assert s == 200
    st = json.loads(raw.decode())
    assert st["host"] is False, st
    # (role is None for any tokenless caller, LAN or tunnel -- the
    # proof that matters is host:false above plus the 403s, and
    # the permission flip test below, which proves _can_perm
    # gates tunnel traffic by the per-link set, never by host.)
    print("DEMOTION: tunnel-shaped request is guest, host:false, "
          "tunnel control 403")


def test_dynamic_link_and_page_over_tunnel_shape(server):
    """connect_url is the tunnel URL while on (no :8000), the LAN
    URL when off; the Drop page loads for a tunnel-shaped request."""
    s, st = _raw(server.port, "GET", "/api/authstate")
    assert s == 200
    lan_url = st["connect_url"]
    assert re.match(r"^http://\d+\.\d+\.\d+\.\d+:\d+/$", lan_url), lan_url
    st = _start_stub_tunnel(server)
    assert st["url"] == STUB_URL and ":8000" not in st["url"]
    s, st2 = _raw(server.port, "GET", "/api/authstate")
    assert st2["connect_url"] == STUB_URL + "/", st2
    # the page itself loads over the tunnel-shaped hop
    s, raw = _tun_get(server.port, "/", headers=server.tun_headers())
    assert s == 200, s
    assert b"Drop" in raw and b"tunnelcount" in raw
    # stop: link flips back to the LAN URL at once
    s, j = _raw(server.port, "POST", "/api/tunnel/stop", {})
    assert s == 200 and j["ok"] and j["on"] is False, (s, j)
    s, st3 = _raw(server.port, "GET", "/api/authstate")
    assert st3["connect_url"] == lan_url, (st3, lan_url)
    print("DYNAMIC-LINK: off=%s on=%s off-again=%s"
          % (lan_url, STUB_URL + "/", st3["connect_url"]))


def test_permissions_live_over_tunnel(server):
    """Download + Upload flip: deny when unchecked, allow when
    checked, over the tunnel-shaped hop -- the live per-link set,
    re-read on every request."""
    # a file to download, via the host (loopback) upload
    conn = http.client.HTTPConnection("127.0.0.1", server.port, timeout=10)
    boundary = "----tunboundary"
    body = ("--%s\r\nContent-Disposition: form-data; name=\"file\"; "
            "filename=\"hello.txt\"\r\nContent-Type: text/plain\r\n\r\n"
            "hello-tunnel\r\n--%s--\r\n" % (boundary, boundary)).encode()
    conn.request("POST", "/api/upload", body=body,
                 headers={"Content-Type":
                          "multipart/form-data; boundary=" + boundary})
    resp = conn.getresponse()
    resp.read()
    conn.close()
    assert resp.status == 200, resp.status

    def tun_dl():
        return _tun_get(server.port, "/dl/hello.txt",
                        headers=server.tun_headers())

    def tun_ul(content=b"guest-up"):
        conn2 = http.client.HTTPConnection("127.0.0.1", server.port,
                                           timeout=10)
        b2 = ("--%s\r\nContent-Disposition: form-data; name=\"file\"; "
              "filename=\"guest.txt\"\r\nContent-Type: text/plain\r\n\r\n"
              % boundary).encode() + content + \
            ("\r\n--%s--\r\n" % boundary).encode()
        conn2.request("POST", "/api/upload", body=b2,
                      headers=dict(server.tun_headers(),
                                   **{"Content-Type":
                                      "multipart/form-data; boundary="
                                      + boundary}))
        r2 = conn2.getresponse()
        raw2 = r2.read()
        conn2.close()
        return r2.status, raw2

    st = _start_stub_tunnel(server)
    assert st["on"]
    # defaults: download + upload allowed
    s, raw = tun_dl()
    assert s == 200 and raw == b"hello-tunnel", (s, raw[:50])
    s, _ = tun_ul()
    assert s == 200, s
    # uncheck Download Files (host, live): tunnel download denies
    s, j = _raw(server.port, "POST", "/api/permissions",
                {"permissions": {"download_files": False}})
    assert s == 200 and j["ok"] and j["permissions"]["download_files"] is False, (s, j)
    s, raw = tun_dl()
    assert s == 403, (s, raw[:120])
    # uncheck Upload Files: tunnel upload denies
    s, j = _raw(server.port, "POST", "/api/permissions",
                {"permissions": {"upload_files": False}})
    assert s == 200 and j["ok"], (s, j)
    s, _ = tun_ul(b"guest-up-2")
    assert s == 403, s
    # re-check both: allowed again, immediately, no restart
    s, j = _raw(server.port, "POST", "/api/permissions",
                {"permissions": {"download_files": True,
                                 "upload_files": True}})
    assert s == 200 and j["ok"], (s, j)
    s, raw = tun_dl()
    assert s == 200 and raw == b"hello-tunnel", (s, raw[:50])
    s, _ = tun_ul(b"guest-up-3")
    assert s == 200, s
    print("PERMS-OVER-TUNNEL: download 200 -> 403 -> 200; "
          "upload 200 -> 403 -> 200")


def test_tunnel_dies_with_server(tmp_path):
    """The tunnel process dies with the server process (Linux
    parent-death signal): terminate the server, the stub pid is
    gone within seconds -- the public link cannot outlive Drop."""
    srv = _Server(tmp_path, stub=True)
    try:
        s, j = _raw(srv.port, "POST", "/api/setlink", {"name": "tunhome"})
        assert s == 200 and j["ok"], j
        st = _start_stub_tunnel(srv)
        assert st["on"]
        deadline = time.time() + 10
        pid = None
        while time.time() < deadline:
            pid = _pid_in_file(srv.pidfile)
            if pid:
                break
            time.sleep(0.2)
        assert pid and _proc_alive(pid), "stub never recorded a pid"
    finally:
        srv.stop()
    deadline = time.time() + 10
    while time.time() < deadline:
        if not _proc_alive(pid):
            break
        time.sleep(0.2)
    assert not _proc_alive(pid), "stub cloudflared survived server death"
    print("DIES-WITH-SERVER: stub pid %d gone after server terminate" % pid)


# ------------------------------------------------------------ click tests

def _pc_page(pw, port, width, height):
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": width, "height": height})
    pg = ctx.new_page()
    pg.goto("http://127.0.0.1:%d/" % port)
    pg.wait_for_timeout(1200)
    return browser, pg


def test_click_tunnel_window_and_start(server):
    """Click-test: menu -> tunnel icon -> window opens with exactly
    the listed contents and NO password/new-address fields; Turn On
    Tunneling -> one-time pop-up with the link; sidebar icon goes
    cyan + link row appears; v3.1.2: address copy is the LAN URL
    even while on, the tunnel link is copied by its own button."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser, pg = _pc_page(pw, server.port, 1280, 800)
        try:
            pg.evaluate("""() => {
              window.__clip = null;
              if (navigator.clipboard && navigator.clipboard.writeText) {
                const _w = navigator.clipboard.writeText.bind(navigator.clipboard);
                navigator.clipboard.writeText = (t) => { window.__clip = t; return _w(t).catch(()=>{}); };
              }
            }""")
            pg.click("#menubtn")
            pg.wait_for_timeout(500)
            pg.click("#sblock")
            pg.wait_for_timeout(500)
            assert pg.is_visible("#tunwrap .tunbox"), "tunnel window did not open"
            txt = pg.inner_text("#tunwrap .tunbox")
            low = txt.lower()
            for want in ("set up tunneling", "address", "folder",
                         "current address", "permissions",
                         "download files", "upload files", "delete files",
                         "add / edit notes", "delete notes", "star notes",
                         "how long the tunnel stays up: 15 minutes",
                         "when the time runs out, the tunnel stops and the link stops working",
                         "turn on tunneling"):
                assert want in low, want
            assert "password" not in low, txt
            assert pg.query_selector_all("#tunwrap input[type=password]") == []
            assert pg.query_selector_all("#tunwrap input[type=text]") == []
            assert len(pg.query_selector_all("#tunpermgrid input[data-perm]")) == 6
            pg.screenshot(path=os.path.join(PROOF, "01-tunnel-window.png"))
            # live permission flip from INSIDE the tunnel window:
            # uncheck Download Files here, Set Up must see it too.
            # (The real input is opacity:0 by design -- the label
            # is what a user taps -- so toggle it via a real DOM
            # click, which fires the same change handler.)
            pg.evaluate("() => document.querySelector('#tunpermgrid input[data-perm=\"download_files\"]').click()")
            pg.wait_for_timeout(800)
            s, j = _raw(server.port, "GET", "/api/permissions")
            assert j["permissions"]["download_files"] is False, j
            pg.evaluate("() => document.querySelector('#tunpermgrid input[data-perm=\"download_files\"]').click()")
            pg.wait_for_timeout(800)
            s, j = _raw(server.port, "GET", "/api/permissions")
            assert j["permissions"]["download_files"] is True, j
            # turn it on from the window
            pg.click("#tunbtn")
            pg.wait_for_timeout(4000)
            assert pg.is_visible("#tunpopwrap .tunpop"), "tunnel-on pop-up did not appear"
            pop = pg.inner_text("#tunpopwrap .tunpop")
            assert "Tunneling is on" in pop
            assert "Anyone with this link can access your localhost and files on this PC." in pop
            assert STUB_URL in pop
            pg.screenshot(path=os.path.join(PROOF, "02-tunnel-on-popup.png"))
            pg.click("#tunpopgotit")
            pg.wait_for_timeout(400)
            assert not pg.is_visible("#tunpopwrap .tunpop")
            # sidebar: cyan icon + public link row
            pg.click("#menubtn")
            pg.wait_for_timeout(500)
            assert pg.is_visible("#sbtunnelrow"), "sidebar link row hidden while on"
            assert STUB_URL in pg.inner_text("#sbtunnelurl")
            assert ":8000" not in pg.inner_text("#sbtunnelurl")
            cls = pg.get_attribute("#sblock", "class")
            assert "tunnel-on" in cls, cls
            pg.screenshot(path=os.path.join(PROOF, "03-sidebar-tunnel-on.png"))
            # v3.1.2: Copy Address copies the ACTUAL LAN address
            # even while the tunnel is on -- the tunnel link is
            # copied only by its own button (sidebar tunnel row).
            live = pg.evaluate("() => fullAddressUrl()")
            assert live.startswith("http://127.0.0.1:") or \
                re.match(r"^http://\d+\.\d+\.\d+\.\d+:\d+/$", live), live
            assert STUB_URL not in live, live
            tun_copy = pg.evaluate("() => { window.__clip = null; document.querySelector('#sbtunnelcopy').click(); return window.__clip; }")
            assert tun_copy == STUB_URL + "/", tun_copy
            # stop from the window; address copy stays the LAN URL
            pg.click("#sblock")
            pg.wait_for_timeout(400)
            assert "Stop Tunneling" in pg.inner_text("#tunwrap .tunbox")
            pg.click("#tunbtn")
            pg.wait_for_timeout(1500)
            live2 = pg.evaluate("() => fullAddressUrl()")
            assert live2.startswith("http://127.0.0.1:") or \
                re.match(r"^http://\d+\.\d+\.\d+\.\d+:\d+/$", live2), live2
            assert STUB_URL not in live2
            print("CLICK: window ok, live perm flip ok, pop-up ok, "
                  "sidebar cyan+link ok, address copy on=%s off=%s, "
                  "tunnel-row copy=%s"
                  % (live, live2, tun_copy))
        finally:
            browser.close()


def test_click_countdown_ticks_next_to_upload(server):
    """v3.1.1: narrow viewport (tab bar visible): start the tunnel,
    the countdown appears right of the UPLOAD heading in the send
    column's .colhead (NOT in the tab bar -- the tab bar holds only
    the 4 tabs) and ticks down second by second."""
    from playwright.sync_api import sync_playwright
    _start_stub_tunnel(server)
    with sync_playwright() as pw:
        browser, pg = _pc_page(pw, server.port, 480, 900)
        try:
            pg.wait_for_timeout(6500)  # let the 5s poll pick the tunnel up
            assert pg.is_visible("#tunnelcount"), "countdown not visible at 480px"
            box = pg.evaluate("""() => {
              const h2 = document.querySelector('.col[data-col="send"] .colhead h2').getBoundingClientRect();
              const c = document.querySelector('#tunnelcount').getBoundingClientRect();
              const nav = document.querySelector('nav.mtabs');
              return {h2Right: h2.right, h2Top: h2.top, h2Bottom: h2.bottom,
                      cLeft: c.left, cTop: c.top, cBottom: c.bottom,
                      tabs: nav.querySelectorAll('.mtab').length,
                      countInNav: !!nav.querySelector('#tunnelcount')};
            }""")
            assert box["cLeft"] > box["h2Right"] - 2, box  # right of UPLOAD heading
            # "in line with it" = vertically CENTRED on the heading:
            # the chip (17px font + padding) is taller than the 12px
            # h2, so it cannot sit INSIDE the h2's box -- its centre
            # must match the heading's centre instead.
            c_cy = (box["cTop"] + box["cBottom"]) / 2
            h_cy = (box["h2Top"] + box["h2Bottom"]) / 2
            assert abs(c_cy - h_cy) <= 4, (box, c_cy, h_cy)
            assert box["tabs"] == 4 and not box["countInNav"], box  # tab bar clean
            t1 = pg.inner_text("#tunnelcounttime")
            pg.wait_for_timeout(2500)
            t2 = pg.inner_text("#tunnelcounttime")
            assert re.match(r"^\d+:\d\d$", t1) and re.match(r"^\d+:\d\d$", t2), (t1, t2)
            assert t1 != t2, "countdown did not tick: %s -> %s" % (t1, t2)
            pg.screenshot(path=os.path.join(PROOF, "04-countdown-next-to-upload.png"))
            print("COUNTDOWN: %s -> %s, right of UPLOAD heading, in line: %s"
                  % (t1, t2, box))
        finally:
            browser.close()
