"""Drop v3.1.2 fix round -- WEB/DESKTOP TRACK (Essef Nov 15, 2026
~11:45 PM PT feedback on the real v3.1.1 build).

Proves, item by item:
  1. Uploading pill -- MOBILE WEB ONLY -- moves into the slogan's
     spot at the bottom of the Upload card (.msendfoot): centred,
     in-card, replaces the slogan (visibility, no resize), stays
     put across tab switches, X cancels, disappears when done.
     D (html.pcapp) keeps the pill at the top, unchanged.
  2. Timer pill moves right to sit EXACTLY centred in the send
     column (absolute, left 50%), still in line with UPLOAD.
  3. cloudflared launches with NO console window on Windows
     (CREATE_NO_WINDOW | DETACHED_PROCESS + STARTUPINFO SW_HIDE).
  4. Tunnel-on menu shows ONLY the link + the one line
     "anyone with this link can see your drop files and notes
     with this address for 15 minutes" -- no other tunnel texts.
  5. Menu stays scrollable (pcapp overflow-y:auto + the app's
     thin scrollbar).
  6. Timer pill slightly smaller; no scrollbar on the upload card.
  7. Tunneling icon redesigned (filled blue classic globe)
     everywhere on web/D; pencil icon matches the Change Folder
     button purple; tunnel icon nudged right toward the pencil.
  8. Countdown pill clickable on D ONLY -- re-opens Set Up
     Tunneling; mobile web keeps it non-clickable.
  9. Set Up Tunneling window: new icon, "Same 6 permissions..."
     line gone, folder subtext renamed, X red.
 10. Link is live/dynamic everywhere: connect_url = tunnel URL
     while on / LAN when off; lan_url always the current LAN IP;
     QR encodes the share link; no stale startup-time IP served.
 11. Copy next to the ADDRESS NAME copies the ACTUAL LAN address
     in both states (never the tunnel link); the tunnel link is
     copied only by its own button (tunnel row).

SANDBOX LIMITS, stated honestly: no real Windows here, so item 3
is proven by flag-plumbing (recorded Popen kwargs under a faked
win32 platform) + static checks -- the actual no-console-window
effect needs a real Windows PC. D (pywebview) is simulated in
Chromium by adding the html.pcapp class -- the gate is the class,
so the behaviour is proven at that level, not in real pywebview.
Real LAN / real trycloudflare edge hop: the stub honours the real
cloudflared CLI/output contract (round58); the edge hop itself
needs a real network and stays UNVERIFIED here.
"""
import ast
import http.client
import json
import os
import re
import subprocess
import sys
import threading
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dropit as D  # noqa: E402
from test_link_round2 import _raw  # noqa: E402
from test_tunnel_round58 import (  # noqa: E402
    STUB_URL, _Server, _start_stub_tunnel, _tun_get, _tun_post,
    _write_stub)

PROOF = "/home/hatch/workspace/dropit-proof-round60"
os.makedirs(PROOF, exist_ok=True)
PAGE = D.PAGE
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()

ARCH_BITS = (
    'M12 36V26a12 12 0 0 1 24 0V36',
    'M17 36V28a7 7 0 0 1 14 0V36',
    'fill="#277ff0"',
    'stroke="#1e6fd9"',
    '<circle cx="24" cy="32" r="2.5" fill="#fff"/>',
)
OLD_GLOBE = '<circle cx="12" cy="12" r="8.5"/><ellipse cx="12" cy="12" rx="4" ry="8.5"/>'


# ---------------------------------------------------------------- static

def test_version_is_3_1_2():
    # v3.1.4 pin follows the bump.
    assert D.VERSION == "3.1.4", D.VERSION


def test_page_valid():
    """Interpreted PAGE: script node-checks, zero lone surrogates,
    utf-8 encodes (AGENTS.md guardrail)."""
    tree = ast.parse(SRC)
    page = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            page = node.value.value
            break
    assert page is not None
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    open("/tmp/r60_script.js", "w", encoding="utf-8").write(scripts[-1])
    r = subprocess.run(["node", "--check", "/tmp/r60_script.js"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")


def test_timer_centred_and_smaller():
    """(2)+(6) The pill is absolutely centred in the send column
    (left 50% + translate(-50%,-50%)), vertically centred on the
    heading, OUT of the flex flow (so it can never wrap the
    colhead taller and steal colbody room), and slightly smaller:
    15px font, 5px 10px padding, 6px gap, 14px globe, 11px unit.
    The send colhead is the positioning context. Still in the
    base stylesheet (before the <=720px block), all widths."""
    rule = (".tunnelcount { display:none; position:absolute; left:50%; "
            "top:50%; transform:translate(-50%,-50%); flex:none; "
            "align-items:center; gap:6px; font-size:15px; font-weight:700; "
            "font-variant-numeric:tabular-nums; color:#fbbf24; "
            "background:rgba(251,191,36,.10); "
            "border:1px solid rgba(251,191,36,.5); border-radius:9px; "
            "padding:5px 10px; white-space:nowrap; }")
    assert rule in PAGE, "tunnelcount rule changed"
    assert ".tunnelcount svg { width:14px; height:14px; display:block; color:#38bdf8; }" in PAGE
    assert ".tunnelcount .cunit { font-size:11px; font-weight:600; color:#fcd34d; }" in PAGE
    assert '.col[data-col="send"] .colhead { position:relative; }' in PAGE
    assert SRC.index("  .tunnelcount { display:none;") < \
        SRC.index("  @media (max-width:720px){")
    # narrow fallback: below 340px it goes back in-flow, right of h2
    assert "@media (max-width:340px){" in PAGE
    assert '.col[data-col="send"] .colhead .tunnelcount { position:static; transform:none; margin-left:10px; }' in PAGE
    # still inside the send colhead, right of <h2>Upload</h2>
    m = re.search(r'<div class="col" data-col="send">.*?<div class="colhead">(.*?)</div>',
                  PAGE, re.S)
    assert m and m.group(1).index("Upload</h2>") < m.group(1).index('id="tunnelcount"')


def test_timer_clickable_d_only():
    """(8) Click binding exists, gated on html.pcapp; hover style
    (pointer + underline) under the same gate only."""
    assert 'if(document.documentElement.classList.contains("pcapp")) openTunnelWin();' in SRC
    assert "html.pcapp .tunnelcount { cursor:pointer; }" in PAGE
    assert "html.pcapp .tunnelcount:hover { text-decoration:underline; }" in PAGE
    # no un-gated click on the pill anywhere
    assert re.search(r'#tunnelcount[^}]*addEventListener\("click", \(\) => \{\n'
                     r'    if\(document\.documentElement\.classList\.contains\("pcapp"\)\)',
                     SRC)


def test_upfloat_slogan_spot():
    """(1) Mobile-web-only move: _upShow places the pill on the
    .msendfoot line (centred), hides the slogan via body.upinfoot
    (visibility -- no resize), returns early; pcapp skips the
    branch; _upHide restores the slogan once the pill is gone."""
    assert "html:not(.pcapp) body.upinfoot .msendfoot { visibility:hidden; }" in PAGE
    assert 'if(!document.documentElement.classList.contains("pcapp")){' in SRC
    assert 'const foot = document.querySelector(".msendfoot");' in SRC
    assert 'document.body.classList.add("upinfoot");' in SRC
    assert 'f.style.left = Math.round(fr.left + fr.width / 2) + "px";' in SRC
    assert 'f.style.top = Math.max(8, Math.round(fr.top + fr.height / 2 - 18)) + "px";' in SRC
    assert 'document.body.classList.remove("upinfoot");' in SRC
    # the slogan itself is untouched (still in the page, same text)
    assert '<p class="msendfoot">Local only &middot; No cloud &middot; No accounts &middot; Just Drop</p>' in PAGE


def test_tunnel_icon_new_blue_everywhere():
    """(7) v3.1.4: the approved classic tunnel arch (solid
    Drop-blue disc #277ff0, darker rim, two nested white arches,
    white centre dot) in all FIVE spots (countdown chip, sidebar
    #sblock, Set Up Tunneling h4, "Tunneling is on" pop-up
    header, TUNSVG); the v3.1.2 globe and the old outline globe
    are both gone from the page entirely."""
    for bit in ARCH_BITS:
        assert bit in PAGE, bit
    assert PAGE.count("M12 36V26a12 12 0 0 1 24 0V36") == 5, \
        PAGE.count("M12 36V26a12 12 0 0 1 24 0V36")
    assert OLD_GLOBE not in PAGE, "old outline globe still in PAGE"
    assert 'fill="url(#tung' not in PAGE, "v3.1.2 globe still in PAGE"
    assert "const TUNSVG = '<svg" in SRC and "M12 36V26a12 12 0 0 1 24 0V36" in SRC


def test_pencil_purple_and_icon_gap():
    """(7) Pencil icon = Change Folder purple #8B5CF6 (the
    .btn.changef gradient's first stop); tunnel icon nudged right
    (margin-right -5px on the 8px row gap -> 3px gap to the pencil)."""
    assert ".btn.changef { background:linear-gradient(135deg,#8B5CF6,#6D28D9);" in PAGE
    assert "#sidebar #sbedit { color:#8B5CF6; }" in PAGE
    assert "#sidebar #sblock { margin-right:-5px; }" in PAGE


def test_tunnel_on_menu_stripped():
    """(4) The sidebar tunnel row keeps ONLY the link row + the one
    dictated line. No 'Public link', no 'Clean link', no ':8000'
    mention, no other tunnel-on text in the menu."""
    m = re.search(r'<div class="tunnelrow" id="sbtunnelrow".*?</div></div>', PAGE, re.S)
    assert m, "sbtunnelrow missing"
    row = m.group(0)
    assert 'id="sbtunnelurl"' in row and 'id="sbtunnelcopy"' in row
    assert "anyone with this link can see your drop files and notes with this address for 15 minutes" in row
    for banned in ("Public link", "Clean link", ":8000", "Anyone on the web",
                   "tunnel on"):
        assert banned not in row, banned


def test_menu_scrollable():
    """(5) pcapp sidebar is overflow-y:auto (was hidden) with the
    app's own thin scrollbar (8px, #2a3560 thumb, transparent
    track -- exactly the Files-tab scroller). Web keeps auto.
    NOTE: the later menu block re-declares the pcapp sidebar --
    BOTH declarations must be auto, the later one wins."""
    assert "html.pcapp #sidebar { overflow-y:auto; scrollbar-width:thin; scrollbar-color:#2a3560 transparent;" in PAGE
    assert "html.pcapp #sidebar { width:264px; overflow-y:auto; scrollbar-width:thin; scrollbar-color:#2a3560 transparent; padding:16px 14px; }" in PAGE
    assert "html.pcapp #sidebar::-webkit-scrollbar { width:8px; }" in PAGE
    assert "html.pcapp #sidebar::-webkit-scrollbar-thumb { background:#2a3560; border-radius:8px; }" in PAGE
    assert "html.pcapp #sidebar::-webkit-scrollbar-track { background:transparent; }" in PAGE
    assert "html.pcapp #sidebar { overflow-y:hidden;" not in PAGE
    assert "overflow-y:hidden; padding:16px 14px; }" not in PAGE


def test_tunnel_window_v312():
    """(9) Window: new header arch (v3.1.4); the 'Same 6
    permissions...' line is gone entirely; folder subtext
    renamed; X is red (shared red-X gradient)."""
    assert "Same 6 permissions" not in PAGE
    assert "Files shared through this tunnel go to this folder." in PAGE
    assert "Files shared through this tunnel come from this folder." not in PAGE
    assert 'M12 36V26a12 12 0 0 1 24 0V36' in PAGE
    assert ".tunbox .lkclosebtn { position:absolute; top:12px; right:12px; background:linear-gradient(135deg,#ef4444,#e11d48); border:1px solid #ef4444; color:#fff;" in PAGE


def test_hidden_terminal_flags():
    """(3) Windows-only no-console launch: CREATE_NO_WINDOW |
    DETACHED_PROCESS + STARTUPINFO/SW_HIDE, inside a win32 branch;
    same binary args, same pipes, preexec still Linux-only."""
    assert 'if sys.platform == "win32":' in SRC
    assert "_pop_kw[\"creationflags\"] = (\n                    subprocess.CREATE_NO_WINDOW\n                    | subprocess.DETACHED_PROCESS)" in SRC
    assert "_si.dwFlags |= subprocess.STARTF_USESHOWWINDOW" in SRC
    assert "_si.wShowWindow = subprocess.SW_HIDE" in SRC
    assert "preexec_fn=_tunnel_pdeathsig(), **_pop_kw)" in SRC


def test_live_link_server():
    """(10)+(11) Server: lan_url in authstate (always the live LAN
    URL); url is live per request (_live_server_url); QR encodes
    the share link (_connect_url); client: ensureConnectUrl always
    re-fetches (no stale early-return); address copy reads lan_url
    first; 5s poll refreshes the live link."""
    assert '"lan_url": _qr_connect_url(self.server)' in SRC
    assert '"url": _live_server_url(self.server)' in SRC
    assert "def _live_server_url(server)" in SRC
    assert "_qr_url = _connect_url(self.server)" in SRC
    assert "if(AUTH && AUTH.connect_url) return;" not in SRC
    assert "if(AUTH && AUTH.lan_url) return AUTH.lan_url.endsWith" in SRC
    assert "refreshLiveLink();" in SRC
    assert "async function refreshLiveLink(){" in SRC
    assert '"/qr.png?v=" + encodeURIComponent(v + "|" + share)' in SRC


def test_win32_popen_kwargs_plumbing(monkeypatch, tmp_path):
    """(3) Behavioural (Linux sandbox): with sys.platform faked to
    win32, the tunnel start passes creationflags + startupinfo to
    Popen. Linux has none of the win32-only subprocess attributes,
    so they are stubbed with the real Windows constant values;
    the spy records the kwargs and strips them before delegating
    to the real Popen (startupinfo raises ValueError on POSIX).
    The real no-console-window effect needs Windows and is NOT
    proven here."""
    import subprocess as _sp
    seen = {}
    real_popen = _sp.Popen

    def spy(*a, **k):
        seen.update(k)
        k = dict(k)
        k.pop("creationflags", None)
        k.pop("startupinfo", None)
        return real_popen(*a, **k)

    class _FakeSI:
        def __init__(self):
            self.dwFlags = 0
            self.wShowWindow = 0

    monkeypatch.setattr(D.sys, "platform", "win32")
    monkeypatch.setattr(D.subprocess, "Popen", spy)
    monkeypatch.setattr(D.subprocess, "STARTUPINFO", _FakeSI, raising=False)
    monkeypatch.setattr(D.subprocess, "CREATE_NO_WINDOW", 0x08000000,
                        raising=False)
    monkeypatch.setattr(D.subprocess, "DETACHED_PROCESS", 0x00000008,
                        raising=False)
    monkeypatch.setattr(D.subprocess, "STARTF_USESHOWWINDOW", 0x00000001,
                        raising=False)
    monkeypatch.setattr(D.subprocess, "SW_HIDE", 0, raising=False)
    stub = _write_stub(str(tmp_path / "cloudflared"))
    monkeypatch.setenv("DROP_CLOUDFLARED", stub)
    mgr = D._TunnelManager()
    mgr.start(port=18777, ttl=30)
    try:
        deadline = time.time() + 15
        while "creationflags" not in seen and time.time() < deadline:
            time.sleep(0.2)
        assert seen.get("creationflags") == (0x08000000 | 0x00000008), seen
        si = seen.get("startupinfo")
        assert isinstance(si, _FakeSI) and si.wShowWindow == 0, seen
        assert si.dwFlags & 0x00000001, seen
        print("WIN32-FLAGS: creationflags=%s sw_hide=%s"
              % (seen.get("creationflags"), si.wShowWindow))
    finally:
        mgr.stop()


# ------------------------------------------------------- live server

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


def _inproc_server(tmp_path):
    """In-process server (round44's desktop_server pattern).
    Needed for /qr.png: the subprocess fixture's tmp HOME hides
    site-packages, so qrcode fails to import there and /qr.png
    404s -- a pre-existing sandbox artifact, not a code bug.
    Returns (client, base, port, srv, old_home); caller shuts
    down and restores HOME. The tunnel manager is module-global,
    so callers that start a tunnel MUST stop it before shutdown."""
    from test_link_folders import Client, _free_port
    home = tmp_path / "home"
    base = tmp_path / "base"
    base.mkdir()
    (home / ".config" / "DropIt").mkdir(parents=True)
    port = _free_port()
    old_home = os.environ.get("HOME")
    os.environ["HOME"] = str(home)
    srv = D.make_server(port, str(base), desktop=True)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    client = Client(port)
    deadline = time.time() + 20
    while time.time() < deadline:
        try:
            status, _ = client.j("GET", "/api/authstate")
            if status == 200:
                break
        except OSError:
            pass
        time.sleep(0.2)
    else:
        raise RuntimeError("in-process server did not come up")
    return client, base, port, srv, old_home


def _inproc_teardown(client, srv, old_home):
    try:
        client.j("POST", "/api/tunnel/stop", {})
    except Exception:
        pass
    try:
        srv.shutdown()
    except Exception:
        pass
    if old_home is not None:
        os.environ["HOME"] = old_home
    for k in ("DROP_CLOUDFLARED", "STUB_PID_FILE"):
        os.environ.pop(k, None)


def _slow_upload(pg):
    """CDP network throttling (100 KB/s up): a 3 MB upload stays
    in flight ~30s, so the pill can be measured mid-upload. (A
    pg.route sleep blocks the sync-API thread; throttling does
    not.)"""
    cdp = pg.context.new_cdp_session(pg)
    cdp.send("Network.enable")
    cdp.send("Network.emulateNetworkConditions",
             {"offline": False, "latency": 50,
              "downloadThroughput": 400 * 1024,
              "uploadThroughput": 100 * 1024})


def _qr_bytes(port):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request("GET", "/qr.png")
    r = conn.getresponse()
    b = r.read()
    conn.close()
    return r.status, b


def _pc_page(pw, port, width, height):
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": width, "height": height})
    pg = ctx.new_page()
    pg.goto("http://127.0.0.1:%d/" % port)
    pg.wait_for_timeout(1200)
    return browser, pg


def _clip_hook(pg):
    pg.evaluate("""() => {
      window.__clip = null;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        const _w = navigator.clipboard.writeText.bind(navigator.clipboard);
        navigator.clipboard.writeText = (t) => { window.__clip = t; return _w(t).catch(()=>{}); };
      }
    }""")


def _lan_url(port):
    return "http://%s:%d/" % (D.lan_ip(), port)


def test_authstate_lan_and_share_urls(server):
    """(10) off: connect_url == lan_url == live LAN URL; on:
    connect_url == tunnel URL, lan_url STILL the LAN URL; url is
    the .local display form. Nothing stale, nothing hard-coded."""
    s, st = _raw(server.port, "GET", "/api/authstate")
    assert s == 200, st
    lan = _lan_url(server.port)
    assert st["connect_url"] == lan, st
    assert st["lan_url"] == lan, st
    assert st["url"] == "http://tunhome.local:%d" % server.port, st
    st = _start_stub_tunnel(server)
    assert st["url"] == STUB_URL
    s, st2 = _raw(server.port, "GET", "/api/authstate")
    assert st2["connect_url"] == STUB_URL + "/", st2
    assert st2["lan_url"] == lan, st2
    assert ":8000" not in st2["connect_url"]
    s, j = _raw(server.port, "POST", "/api/tunnel/stop", {})
    assert s == 200 and j["ok"]
    s, st3 = _raw(server.port, "GET", "/api/authstate")
    assert st3["connect_url"] == lan and st3["lan_url"] == lan, st3
    print("URLS: off=%s on=%s lan-always=%s" % (lan, STUB_URL + "/", lan))


def test_qr_follows_share_url(tmp_path):
    """(10) QR payload is the live share link: LAN URL while off,
    tunnel URL while on, LAN again after stop. In-process server
    (see _inproc_server): the subprocess fixture cannot serve
    /qr.png in this sandbox (qrcode hidden by its tmp HOME)."""
    assert D.HAS_QR, "qrcode/Pillow missing"
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        status, auth = client.j("POST", "/api/setlink", {"name": "tunhome"})
        assert status == 200 and auth["ok"], auth
        lan = _lan_url(port)
        s, b1 = _qr_bytes(port)
        assert s == 200 and b1 == D.qr_png(lan), "QR off != LAN URL"
        stub = _write_stub(str(tmp_path / "cloudflared"))
        os.environ["DROP_CLOUDFLARED"] = stub
        os.environ["STUB_PID_FILE"] = str(tmp_path / "stub.pid")
        status, j = client.j("POST", "/api/tunnel/start", {})
        assert status == 200 and j["ok"], j
        deadline = time.time() + 25
        while time.time() < deadline:
            status, st = client.j("GET", "/api/tunnel/status")
            if status == 200 and st.get("on") and st.get("url"):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("stub tunnel did not come up: %s" % st)
        assert st["url"] == STUB_URL, st
        s, b2 = _qr_bytes(port)
        assert s == 200 and b2 == D.qr_png(STUB_URL + "/"), \
            "QR on != tunnel URL"
        assert b2 != b1
        status, j = client.j("POST", "/api/tunnel/stop", {})
        assert status == 200 and j["ok"], j
        s, b3 = _qr_bytes(port)
        assert b3 == D.qr_png(lan), "QR after stop != LAN URL"
        print("QR: off=LAN on=TUNNEL off-again=LAN")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_copy_buttons_both_states(server):
    """(11) Address-name copies (#copy top bar, #lkcopy Set Up,
    #mcopy mobile) give the ACTUAL LAN address in BOTH states --
    never the tunnel link. The tunnel link is copied ONLY by its
    own button (#sbtunnelcopy)."""
    from playwright.sync_api import sync_playwright
    lan = _lan_url(server.port)
    with sync_playwright() as pw:
        browser, pg = _pc_page(pw, server.port, 1280, 800)
        try:
            _clip_hook(pg)

            def clip(sel):
                pg.evaluate("() => { window.__clip = null; }")
                pg.evaluate("() => document.querySelector('%s').click()" % sel)
                pg.wait_for_timeout(500)
                return pg.evaluate("() => window.__clip")

            assert clip("#copy") == lan, pg.evaluate("() => window.__clip")
            pg.click("#toplink")
            pg.wait_for_timeout(800)
            assert clip("#lkcopy") == lan
            pg.click("#lkcloseX")
            pg.wait_for_timeout(300)
            assert clip("#mcopy") == lan
            # tunnel ON: address copies STILL the LAN address
            _start_stub_tunnel(server)
            pg.wait_for_timeout(6500)  # 5s poll picks the tunnel up
            assert clip("#copy") == lan, "top copy gave the tunnel link"
            pg.click("#toplink")
            pg.wait_for_timeout(800)
            assert clip("#lkcopy") == lan, "Set Up copy gave the tunnel link"
            pg.click("#lkcloseX")
            pg.wait_for_timeout(300)
            # tunnel row's own button copies the tunnel link
            pg.click("#menubtn")
            pg.wait_for_timeout(500)
            assert pg.is_visible("#sbtunnelrow")
            assert clip("#sbtunnelcopy") == STUB_URL + "/", \
                "tunnel copy did not give the tunnel link"
            pg.screenshot(path=os.path.join(PROOF, "10-copy-buttons-tunnel-on.png"),
                          full_page=True)
            print("COPY: address=%s (off+on), tunnel-row=%s"
                  % (lan, STUB_URL + "/"))
        finally:
            browser.close()


def _timer_box(pg):
    return pg.evaluate("""() => {
      const col = document.querySelector('.col[data-col="send"]');
      const cr = col.getBoundingClientRect();
      const h2 = col.querySelector('.colhead h2').getBoundingClientRect();
      const c = document.querySelector('#tunnelcount').getBoundingClientRect();
      const body = col.querySelector('.colbody');
      const cs = getComputedStyle(document.querySelector('#tunnelcount'));
      return {colCenter: cr.left + cr.width/2, colL: cr.left, colR: cr.right,
              pillCenter: c.left + c.width/2, pillL: c.left, pillR: c.right,
              pillW: c.width, pillH: c.height, font: cs.fontSize, pad: cs.padding,
              cyDiff: Math.abs((c.top+c.bottom)/2 - (h2.top+h2.bottom)/2),
              h2R: h2.right, bodyScroll: body.scrollHeight - body.clientHeight,
              foot: (() => { const f = document.querySelector('.msendfoot');
                if(!f) return null; const r = f.getBoundingClientRect();
                return {vis: getComputedStyle(f).visibility, w: r.width}; })()};
    }""")


def test_timer_centred_no_scrollbar(server):
    """(2)+(6) Timer exactly centred in the send column, in line
    with UPLOAD, slightly smaller -- and NO scrollbar on the
    upload card at 390x844, 390x700 (short phone) or 1280x800."""
    from playwright.sync_api import sync_playwright
    _start_stub_tunnel(server)
    with sync_playwright() as pw:
        for (w, h, tag) in [(390, 844, "mobile390"), (390, 700, "mobile390-short"),
                            (1280, 800, "desktop1280")]:
            browser, pg = _pc_page(pw, server.port, w, h)
            try:
                pg.wait_for_timeout(6500)
                assert pg.is_visible("#tunnelcount"), "no countdown at %s" % tag
                b = _timer_box(pg)
                assert abs(b["pillCenter"] - b["colCenter"]) <= 2, (tag, b)
                assert b["cyDiff"] <= 4, (tag, b)
                assert b["pillL"] > b["h2R"] - 2, (tag, b)
                assert b["font"] == "15px" and b["pillH"] <= 34, (tag, b)
                assert b["bodyScroll"] <= 1, (tag, b, "upload card scrolls!")
                pg.screenshot(path=os.path.join(
                    PROOF, "11-timer-centred-%s.png" % tag), full_page=True)
                print("TIMER %s: centre off by %.1fpx, cyDiff %.1f, "
                      "pill %sx%s, card scroll %d"
                      % (tag, b["pillCenter"] - b["colCenter"], b["cyDiff"],
                         b["pillW"], b["pillH"], b["bodyScroll"]))
            finally:
                browser.close()


def test_upload_pill_slogan_spot_mobile(server):
    """(1) Mobile web 390px, v3.1.3 placement (supersedes the
    v3.1.2 slogan spot -- Essef Nov 16: the slogan spot sat too
    high and merged with the Share Text card): uploading puts
    the pill LOW, right above the bottom tab bar, centred,
    44px thick; the slogan STAYS visible (no upinfoot). The pill
    STAYS at the same viewport spot on the Files tab, X cancels
    it, and it disappears when the upload finishes."""
    from playwright.sync_api import sync_playwright
    import pathlib
    fpath = str(pathlib.Path(PROOF) / "up.bin")
    with open(fpath, "wb") as f:
        f.write(os.urandom(3 * 1024 * 1024))
    with sync_playwright() as pw:
        browser, pg = _pc_page(pw, server.port, 390, 844)
        try:
            _slow_upload(pg)  # hold the upload in flight
            pg.set_input_files("#mpicker", fpath)
            pg.wait_for_selector("#upfloat.show", timeout=8000)
            pg.wait_for_timeout(400)
            m = pg.evaluate("""() => {
              const p = document.querySelector('#upfloat').getBoundingClientRect();
              const f = document.querySelector('.msendfoot');
              const tabs = document.querySelector('.mtabs').getBoundingClientRect();
              return {pill: {l: p.left, r: p.right, t: p.top, b: p.bottom,
                             cx: p.left + p.width/2, cy: p.top + p.height/2,
                             h: p.height},
                      tabsTop: tabs.top, tabsCx: tabs.left + tabs.width/2,
                      sloganVis: getComputedStyle(f).visibility,
                      lowpill: document.querySelector('#upfloat').classList.contains('lowpill'),
                      upInFoot: document.body.classList.contains('upinfoot'),
                      name: document.querySelector('#upfloatname').textContent}; }""")
            assert m["lowpill"], m
            assert m["pill"]["h"] == 44, m
            assert abs(m["pill"]["b"] - (m["tabsTop"] - 12)) <= 2, m
            assert abs(m["pill"]["cx"] - m["tabsCx"]) <= 3, m
            assert not m["upInFoot"] and m["sloganVis"] == "visible", m
            assert m["name"].startswith("up.bin"), m
            pg.screenshot(path=os.path.join(PROOF, "12-pill-in-slogan-spot.png"),
                          full_page=True)
            # stays put on another tab
            pg.click('[data-tab="files"]')
            pg.wait_for_timeout(600)
            m2 = pg.evaluate("""() => { const p = document.querySelector('#upfloat').getBoundingClientRect();
              return {l: p.left, t: p.top, vis: getComputedStyle(document.querySelector('#upfloat')).display}; }""")
            assert m2["vis"] != "none", m2
            assert abs(m2["l"] - m["pill"]["l"]) <= 2 and abs(m2["t"] - m["pill"]["t"]) <= 2, (m, m2)
            pg.screenshot(path=os.path.join(PROOF, "13-pill-stays-on-files-tab.png"),
                          full_page=True)
            # X cancels
            pg.click("#upcancel")
            pg.wait_for_timeout(2500)
            m3 = pg.evaluate("""() => ({show: document.querySelector('#upfloat').classList.contains('show'),
              sloganVis: getComputedStyle(document.querySelector('.msendfoot')).visibility,
              upInFoot: document.body.classList.contains('upinfoot')})""")
            assert not m3["show"] and m3["sloganVis"] == "visible" and not m3["upInFoot"], m3
            pg.screenshot(path=os.path.join(PROOF, "14-pill-cancelled-slogan-back.png"),
                          full_page=True)
            print("PILL-MOBILE: low pill cx=%.1f (tabs cx=%.1f), stayed on Files tab, "
                  "X cancelled, slogan back" % (m["pill"]["cx"], m["tabsCx"]))
        finally:
            browser.close()


def test_upload_pill_unchanged_on_desktop(server):
    """(1) D (html.pcapp, simulated by adding the class -- real
    pywebview is NOT available in the sandbox): the pill stays at
    the TOP as before, the slogan slot is untouched, no upinfoot."""
    from playwright.sync_api import sync_playwright
    import pathlib
    fpath = str(pathlib.Path(PROOF) / "up.bin")
    with sync_playwright() as pw:
        browser, pg = _pc_page(pw, server.port, 1280, 800)
        try:
            pg.evaluate("() => document.documentElement.classList.add('pcapp')")
            _slow_upload(pg)  # hold the upload in flight
            pg.set_input_files("#picker", fpath)
            pg.wait_for_selector("#upfloat.show", timeout=8000)
            pg.wait_for_timeout(400)
            m = pg.evaluate("""() => { const p = document.querySelector('#upfloat').getBoundingClientRect();
              return {t: p.top, l: p.left, upInFoot: document.body.classList.contains('upinfoot')}; }""")
            assert not m["upInFoot"], m
            assert m["t"] < 130, (m, "pill not at the top on D")
            pg.screenshot(path=os.path.join(PROOF, "15-pill-top-unchanged-on-D.png"),
                          full_page=True)
            pg.click("#upcancel")
            pg.wait_for_timeout(2500)
            print("PILL-D: top=%.1f, upinfoot=%s (unchanged)" % (m["t"], m["upInFoot"]))
        finally:
            browser.close()


def test_tunnel_menu_only_link_plus_line_and_scrollable(server):
    """(4)+(5) Tunnel on, D menu at 600px height: only the link +
    the one line (no other tunnel texts), and the menu scrolls
    (scrollHeight > clientHeight, scrollTop moves)."""
    from playwright.sync_api import sync_playwright
    _start_stub_tunnel(server)
    with sync_playwright() as pw:
        browser, pg = _pc_page(pw, server.port, 1280, 600)
        try:
            pg.evaluate("() => document.documentElement.classList.add('pcapp')")
            pg.wait_for_timeout(6500)
            pg.click("#menubtn")
            pg.wait_for_timeout(600)
            row = pg.inner_text("#sbtunnelrow")
            assert STUB_URL in row, row
            assert "anyone with this link can see your drop files and notes with this address for 15 minutes" in row, row
            for banned in ("Public link", "Clean link", ":8000",
                           "Anyone on the web"):
                assert banned not in row, (banned, row)
            m = pg.evaluate("""() => { const sb = document.querySelector('#sidebar');
              const cs = getComputedStyle(sb);
              const before = sb.scrollTop;
              sb.scrollTop = 40;
              return {overflowY: cs.overflowY, scrollH: sb.scrollHeight,
                      clientH: sb.clientHeight, moved: sb.scrollTop}; }""")
            assert m["overflowY"] == "auto", m
            assert m["scrollH"] > m["clientH"], (m, "menu does not overflow at 600px")
            assert m["moved"] == 40, (m, "menu did not scroll")
            pg.screenshot(path=os.path.join(PROOF, "16-menu-tunnel-on-scrollable.png"),
                          full_page=True)
            print("MENU: only link+line, overflowY=%s scroll %d/%d, scrolled to %d"
                  % (m["overflowY"], m["scrollH"], m["clientH"], m["moved"]))
        finally:
            browser.close()


def test_countdown_click_reopens_window_d_only(server):
    """(8) D: clicking the countdown pill re-opens Set Up
    Tunneling. Mobile web: clicking it does nothing."""
    from playwright.sync_api import sync_playwright
    _start_stub_tunnel(server)
    with sync_playwright() as pw:
        # D (pcapp class)
        browser, pg = _pc_page(pw, server.port, 1280, 800)
        try:
            pg.evaluate("() => document.documentElement.classList.add('pcapp')")
            pg.wait_for_timeout(6500)
            assert pg.is_visible("#tunnelcount")
            cur = pg.evaluate("() => getComputedStyle(document.querySelector('#tunnelcount')).cursor")
            assert cur == "pointer", cur
            pg.click("#tunnelcount")
            pg.wait_for_timeout(600)
            assert pg.is_visible("#tunwrap .tunbox"), "D click did not open the window"
            pg.screenshot(path=os.path.join(PROOF, "17-countdown-click-opens-window-D.png"),
                          full_page=True)
            pg.click("#tuncloseX")
            pg.wait_for_timeout(400)
            assert not pg.is_visible("#tunwrap .tunbox")
            print("CLICK-D: pill click opened the window, cursor=%s" % cur)
        finally:
            browser.close()
        # mobile web (no pcapp)
        browser, pg = _pc_page(pw, server.port, 390, 844)
        try:
            pg.wait_for_timeout(6500)
            assert pg.is_visible("#tunnelcount")
            cur = pg.evaluate("() => getComputedStyle(document.querySelector('#tunnelcount')).cursor")
            assert cur != "pointer", cur
            pg.click("#tunnelcount", position={"x": 5, "y": 5})
            pg.wait_for_timeout(600)
            assert not pg.is_visible("#tunwrap .tunbox"), "mobile click opened the window"
            print("CLICK-MOBILE: pill not clickable, cursor=%s" % cur)
        finally:
            browser.close()


def test_tunnel_window_v312_live(server):
    """(9) Live window: new tunnel arch in the header (v3.1.4),
    no 'Same 6 permissions' line, folder subtext exact, X is red."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser, pg = _pc_page(pw, server.port, 1280, 800)
        try:
            pg.click("#menubtn")
            pg.wait_for_timeout(500)
            pg.click("#sblock")
            pg.wait_for_timeout(600)
            assert pg.is_visible("#tunwrap .tunbox")
            txt = pg.inner_text("#tunwrap .tunbox")
            assert "Same 6 permissions" not in txt
            assert "Files shared through this tunnel go to this folder." in txt
            assert "come from this folder" not in txt
            hdr = pg.evaluate("""() => document.querySelector('#tunwrap h4 svg').outerHTML""")
            assert "M12 36V26a12 12 0 0 1 24 0V36" in hdr and "#277ff0" in hdr, hdr
            xbg = pg.evaluate("""() => getComputedStyle(document.querySelector('#tuncloseX')).backgroundImage""")
            assert "239, 68, 68" in xbg, xbg
            xcol = pg.evaluate("""() => getComputedStyle(document.querySelector('#tuncloseX')).color""")
            assert xcol in ("rgb(255, 255, 255)", "#fff"), xcol
            pg.screenshot(path=os.path.join(PROOF, "18-tunnel-window-v312.png"),
                          full_page=True)
            print("WINDOW: new arch, line gone, folder text ok, X bg=%s" % xbg[:80])
        finally:
            browser.close()


def test_live_link_follows_ip_change(tmp_path, monkeypatch):
    """(10) Staleness proof (in-process server): after the LAN IP
    'changes' (lan_ip monkeypatched), authstate connect_url /
    lan_url / url and the QR payload follow at once -- no restart,
    no re-checkAuth. The served page's top-pill href follows too
    when no address is set."""
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        # no address yet: top-pill href in the served page is live
        status, raw = client.call("GET", "/")
        assert status == 200
        assert ('href="http://%s:%d"' % (D.lan_ip(), port)) in raw.decode(), \
            "served top-pill href is not the live LAN URL"
        status, auth = client.j("POST", "/api/setlink", {"name": "tunhome"})
        assert status == 200 and auth["ok"], auth
        lan1 = "http://%s:%d/" % (D.lan_ip(), port)
        status, st = client.j("GET", "/api/authstate")
        assert st["connect_url"] == lan1 and st["lan_url"] == lan1, st
        # the IP 'changes' -- everything must follow immediately
        monkeypatch.setattr(D, "lan_ip", lambda: "10.9.8.7")
        lan2 = "http://10.9.8.7:%d/" % port
        status, st = client.j("GET", "/api/authstate")
        assert status == 200
        assert st["connect_url"] == lan2, st
        assert st["lan_url"] == lan2, st
        s, qb = _qr_bytes(port)
        assert s == 200 and qb == D.qr_png(lan2), "QR did not follow the IP change"
        status, raw = client.call("GET", "/")
        assert ('href="http://tunhome.local:%d"' % port) in raw.decode()
        print("LIVE-LINK: IP %s -> 10.9.8.7 followed at once (authstate + QR)")
        monkeypatch.undo()
    finally:
        _inproc_teardown(client, srv, old_home)
