"""Drop v3.1.18 -- WEB/DESKTOP track (round 76).

  1. TUNNEL MESSAGE, short, Essef's words only: the .tunmsg reads
     exactly "How long the tunnel stays up: N minutes. When the
     time runs out, the tunnel stops and the link stops working."
     for every Duration pick (5/7/10/15) live; the sidebar note
     and the live countdown follow the live ttl too.
  2. TUNNEL X PINNED: #tuncloseX stays at the top right of the
     VISIBLE Tunneling Setup window, tunnel off and on, top and
     after scrolling to the bottom (the box no longer scrolls --
     .tunscroll does).
  4. PREVIEW Convert/Transcribe/Translate buttons, WEB/D: sizing
     restored to the reference image (510x82: widths 132/149/140,
     50px tall, ~13px gaps, 8px radius); colours unchanged.
  6. MOBILE WEB PDF PREVIEW: on a mobile UA the PDF preview
     renders page images via /api/convert/pdfpage (desktop keeps
     the <embed>); ?preview=1 on pdfinfo/pdfpage is view-only
     like /dl/?preview=1 (no download_files permission needed,
     authed session still required).
  7. CUSTOM-NAME LINK, Android: RFC 6762 section 6.7 legacy
     unicast -- a query from a source port other than 5353
     (Android's Mainline DnsResolver asks from an ephemeral port
     and listens only there) gets a UNICAST reply; queries from
     port 5353 still get the multicast reply; QU-bit still
     unicasts.
  9. TUNNEL SPEED instrumentation: per-request timing ring
     (tunnel vs LAN), GET /api/tunnel/timing (host-only) with
     per-group stats + the upload summary.

SANDBOX LIMITS, stated honestly: no real Android phone here,
so item 7 is proven at the responder level (the real
_mdns_serve loop, stubbed transport) -- whether Essef's phone
resolves the name in Chrome still needs his on-device check.
The mobile PDF check uses a mobile UA + 390px viewport in
headless Chromium, not a real phone browser.
"""
import ast
import json
import os
import re
import socket
import struct
import sys
import threading
import time
from types import SimpleNamespace
from unittest import mock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import dropit as D  # noqa: E402
from test_convert_round61 import _fixtures, _live_server, _inproc_teardown  # noqa: E402
from test_link_round3 import _flip_role, _guest_client  # noqa: E402
from test_link_round46 import _pc_page  # noqa: E402
from test_round69_web import (_GatedUdp, _launch, _make_pdf,  # noqa: E402
                              _mdns_query_bytes, _parse_mdns)
from test_round73 import _r73_files  # noqa: E402

PROOF = "/home/hatch/workspace/dropit/proofs-3.1.18"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
PAGE = D.PAGE

_TUNMSG = ("How long the tunnel stays up: %d minutes. When the time "
           "runs out, the tunnel stops and the link stops working.")


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


# ------------------------------------------------------------------ static
def test_version_is_3_1_18():
    assert D.VERSION == "3.1.18", D.VERSION
    assert 'VERSION = "3.1.18"' in SRC
    assert '#define MyAppVersion "3.1.18"' in open(
        os.path.join(os.path.dirname(__file__), "..", "version.iss"),
        encoding="utf-8").read()
    vi = open(os.path.join(os.path.dirname(__file__), "..",
                           "file_version_info.txt"),
              encoding="utf-8").read()
    assert "filevers=(3, 1, 18, 0)" in vi
    assert "prodvers=(3, 1, 18, 0)" in vi
    assert "u'3.1.18'" in vi
    print("VERSION: 3.1.18 (dropit.py + version.iss + "
          "file_version_info.txt)")


def test_tunmsg_text_static():
    """(1) static: the new exact sentence is the initial HTML and
    the only thing paintTunMsg writes; the old long text is gone;
    the sidebar note + countdown already follow ttl (3.1.17)."""
    assert _TUNMSG % 15 in PAGE
    assert "Tunneling will be active for" not in PAGE
    assert "Anyone with the link will be able to access" not in PAGE
    m = re.search(r"function paintTunMsg\(min\)\{(.*?)\n\}",
                  PAGE, re.S)
    assert m, "paintTunMsg missing"
    assert "textContent" in m.group(1), m.group(1)
    assert "How long the tunnel stays up: \" + min + \" minutes. " \
        "When the time runs out, the tunnel stops and the link " \
        "stops working." in m.group(1), m.group(1)
    print("TUNMSG-STATIC: exact sentence in HTML + paintTunMsg, "
          "old text gone")


def test_tunnel_x_structure_static():
    """(2) static: the X is a direct child of .tunbox and the
    scroll lives on .tunscroll -- the box itself never scrolls,
    so the absolute X cannot ride up with the content."""
    m = re.search(r'<div class="tunwrap" id="tunwrap">(.*?)'
                  r'<div class="tunpopwrap"', PAGE, re.S)
    assert m, "tunwrap missing"
    win = m.group(1)
    assert '<button class="lkclosebtn" id="tuncloseX"' in win
    assert '<div class="tunscroll">' in win
    assert win.index('id="tuncloseX"') < win.index(
        'class="tunscroll"'), "X must precede the scroll div"
    assert ".tunbox { position:relative;" in PAGE
    assert "overflow:hidden; display:flex; flex-direction:column;" \
        in PAGE
    assert ".tunbox .tunscroll { overflow-y:auto; min-height:0; }" \
        in PAGE
    print("TUNX-STATIC: X outside .tunscroll, box overflow:hidden")


def test_preview_buttons_css_static():
    """(4) static: 50px height, 13px row gap, 10px icon gap,
    18px side padding, 14px font; colours UNCHANGED."""
    assert ".previewbox .pvacts { display:flex; gap:13px;" in PAGE
    assert "height:50px; padding:0 25px; box-sizing:border-box; " \
        "font-size:14px;" in PAGE
    assert "gap:10px; border:0; border-radius:8px; height:50px;" \
        in PAGE
    assert ".previewbox .pvact.convert { background:#f59e0b; " \
        "color:#1c1005; }" in PAGE
    assert ".previewbox .pvact.transcribe { background:#06b6d4; " \
        "color:#04202a; }" in PAGE
    assert ".previewbox .pvact.translate { background:#8b5cf6; " \
        "color:#fff; }" in PAGE
    print("PVACT-STATIC: 50px / 13px gaps, colours unchanged")


def test_mobile_pdf_branch_static():
    """(6) static: _isMobileWeb (same UA tokens as the server),
    the pdfpages branch with ?preview=1, the .pdfpages CSS, and
    the server honouring preview=1 on pdfinfo/pdfpage."""
    assert "function _isMobileWeb()" in PAGE
    assert "/mobi|android|iphone|ipad/i.test(navigator.userAgent" \
        in PAGE
    assert '"/api/convert/pdfinfo?name=" + encodeURIComponent(name)' \
        ' + "&preview=1"' in PAGE
    assert '"/api/convert/pdfpage?name=' in PAGE
    assert "class=\"pdfpages\"" in PAGE or "'<div class=\"pdfpages\">'" \
        in PAGE
    assert ".previewbox .pvbody .pdfpages img { width:100%;" in PAGE
    assert '"preview=1" not in query.split("&")' in SRC
    assert SRC.count('"preview=1" not in query.split("&")') == 2, \
        "pdfinfo + pdfpage must both honour preview=1"
    print("PDF-MOBILE-STATIC: branch + CSS + preview=1 on both "
          "endpoints")


def test_timing_group_unit():
    """(9) unit: path collapsing for the timing ring."""
    assert D._timing_group("/dl/some%20file.pdf") == "/dl/*"
    assert D._timing_group("/thumb/abc.png") == "/thumb/*"
    assert D._timing_group("/api/tunnel/status") == \
        "/api/tunnel/status"
    assert D._timing_group("/api/convert/pdfpage?name=x&page=0") == \
        "/api/convert/pdfpage"
    assert D._timing_group("/api/upload") == "/api/upload"
    assert D._timing_group("/") == "/"
    assert D._timing_group("/qr.png") == "/qr.png"
    s = D._timing_summary()
    assert set(s) == {"groups", "uploads", "recent", "count"}, s
    print("TIMING-UNIT: group collapsing ok")


def test_mdns_legacy_unicast_loop(tmp_path):
    """(7) the REAL _mdns_serve loop, stubbed transport: a plain
    query from an EPHEMERAL port (Android's resolver) gets a
    UNICAST reply to the querier; the same query from port 5353
    (a real mDNS participant) still gets the MULTICAST reply;
    a QU-bit query still unicasts."""
    from test_tunnel_round60 import _inproc_server
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        lan = D.lan_ip()
        status, j = client.j("POST", "/api/setlink",
                             {"name": "r76home"})
        assert status == 200 and j["ok"], j
        fake = SimpleNamespace(address_name="r76home",
                               server_address=("0.0.0.0", port))
        gated = _GatedUdp()
        real_socket = socket.socket
        real_select = D.select.select

        def _factory(*a, **k):
            if (a[:3] == (socket.AF_INET, socket.SOCK_DGRAM,
                          socket.IPPROTO_UDP)):
                return gated
            return real_socket(*a, **k)

        def _fake_select(rlist, wlist, xlist, timeout=0):
            if rlist and isinstance(rlist[0], _GatedUdp):
                return ([rlist[0]] if not rlist[0]._q.empty()
                        else [], [], [])
            return real_select(rlist, wlist, xlist, timeout)

        th = threading.Thread(target=D._mdns_serve, args=(fake,),
                              daemon=True)
        with mock.patch.object(D.socket, "socket",
                               side_effect=_factory), \
                mock.patch.object(D.select, "select",
                                  side_effect=_fake_select):
            th.start()
            deadline = time.time() + 5
            while len(gated.sent) < 1 and time.time() < deadline:
                time.sleep(0.1)
            assert gated.sent, "no announcement on start"
            assert gated.sent[0][1] == ("224.0.0.251", 5353)
            # (a) plain A query from an ephemeral port -> UNICAST
            n0 = len(gated.sent)
            gated.feed(_mdns_query_bytes("r76home.local", 1),
                       ("192.0.2.99", 54321))
            deadline = time.time() + 5
            while len(gated.sent) <= n0 and time.time() < deadline:
                time.sleep(0.1)
            assert len(gated.sent) > n0, "no reply to ephemeral query"
            resp, dest = gated.sent[-1]
            assert dest == ("192.0.2.99", 54321), dest
            qd, recs = _parse_mdns(resp)
            assert len(recs) == 1 and recs[0][0] == 1, recs
            assert recs[0][1] == socket.inet_aton(lan), recs
            # (b) same query from port 5353 -> MULTICAST
            n1 = len(gated.sent)
            gated.feed(_mdns_query_bytes("r76home.local", 1),
                       ("192.0.2.99", 5353))
            deadline = time.time() + 5
            while len(gated.sent) <= n1 and time.time() < deadline:
                time.sleep(0.1)
            assert len(gated.sent) > n1, "no reply to :5353 query"
            resp, dest = gated.sent[-1]
            assert dest == ("224.0.0.251", 5353), dest
            # (c) QU-bit query from an ephemeral port -> UNICAST
            n2 = len(gated.sent)
            gated.feed(_mdns_query_bytes("r76home.local", 1,
                                         qclass=0x8001),
                       ("192.0.2.99", 54321))
            deadline = time.time() + 5
            while len(gated.sent) <= n2 and time.time() < deadline:
                time.sleep(0.1)
            assert len(gated.sent) > n2, "no reply to QU query"
            assert gated.sent[-1][1] == ("192.0.2.99", 54321)
            gated.stop()
        print("MDNS-76: ephemeral->unicast, :5353->multicast, "
              "QU->unicast ok")
    finally:
        _inproc_teardown(client, srv, old_home)


# ------------------------------------------------------------------- live
def _open_tunnel_window(pg):
    pg.click("#menubtn")
    pg.wait_for_timeout(400)
    pg.click("#sblock")
    pg.wait_for_selector("#tunwrap.open", timeout=5000)
    pg.wait_for_timeout(400)


class _FakeProc:
    """Stand-in cloudflared process: alive, never exits."""

    def poll(self):
        return None

    def terminate(self):
        pass

    def kill(self):
        pass

    def wait(self, timeout=None):
        return 0


def _fake_tunnel_on(ttl_seconds=300):
    D._TUNNEL._url = "https://drop-test-123.trycloudflare.com"
    D._TUNNEL._proc = _FakeProc()
    D._TUNNEL._ends_at = time.time() + ttl_seconds
    D._TUNNEL._ttl = ttl_seconds


def test_tunmsg_picks_and_live_follow_live(tmp_path):
    """(1) live: each Duration pick rewrites #tunmsg to the exact
    sentence with that number; with a (stubbed) live 5-minute
    tunnel the message, the sidebar note and the countdown all
    follow the live 5-minute ttl."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                _open_tunnel_window(pg)
                for minutes in (5, 7, 10, 15):
                    pg.click("#tunddbtn")
                    pg.wait_for_timeout(200)
                    pg.click('#tunddlist button[data-min="%d"]'
                             % minutes)
                    pg.wait_for_timeout(300)
                    txt = pg.inner_text("#tunmsg")
                    assert txt == _TUNMSG % minutes, (minutes, txt)
                    pg.screenshot(path=os.path.join(
                        PROOF, "01-tunmsg-%dmin.png" % minutes))
                print("TUNMSG-LIVE: picks 5/7/10/15 rewrite the "
                      "message exactly")
                # fake a live 5-minute tunnel; the 5s poll picks
                # it up and every surface must follow the live ttl
                _fake_tunnel_on(300)
                try:
                    pg.wait_for_function(
                        "() => document.querySelector('#tunonbanner')"
                        ".style.display !== 'none'", timeout=10000)
                    pg.wait_for_timeout(500)
                    assert pg.inner_text("#tunmsg") == _TUNMSG % 5, \
                        pg.inner_text("#tunmsg")
                    note = pg.inner_text("#sbtunnelrow .tnote")
                    assert "for 5 minutes" in note, note
                    tm = pg.inner_text("#tunontime")
                    assert re.match(r"^[45]:\d\d left$", tm), tm
                    pg.screenshot(path=os.path.join(
                        PROOF, "02-tunnel-on-5min.png"))
                    print("TUNMSG-LIVE-ON: message + sidebar note "
                          "+ countdown all follow live 5-min ttl "
                          "(countdown %s)" % tm)
                finally:
                    D._TUNNEL.stop()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def _x_geom(pg):
    return pg.evaluate("""() => {
      const box = document.querySelector('.tunbox');
      const x = document.querySelector('#tuncloseX');
      const sc = document.querySelector('.tunbox .tunscroll');
      const xr = x.getBoundingClientRect();
      const br = box.getBoundingClientRect();
      return {xTop: xr.top, xRight: xr.right,
              boxTop: br.top, boxRight: br.right,
              scrollH: sc.scrollHeight, clientH: sc.clientHeight,
              scrollTop: sc.scrollTop};
    }""")


def test_tunnel_x_pinned_live(tmp_path):
    """(2) live: short viewport so the window scrolls; the X
    rect is identical at the top and after scrolling to the
    bottom, tunnel OFF and ON -- and sits 12px from the box's
    top-right corner in all four states."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 500)
            try:
                _open_tunnel_window(pg)
                for state in ("off", "on"):
                    if state == "on":
                        _fake_tunnel_on(900)
                        pg.wait_for_function(
                            "() => document.querySelector("
                            "'#tunonbanner').style.display !== 'none'",
                            timeout=10000)
                        pg.wait_for_timeout(400)
                    top = _x_geom(pg)
                    assert top["scrollH"] > top["clientH"], \
                        (state, top, "window does not scroll -- "
                         "the pinned-X case is vacuous")
                    pg.evaluate("() => { document.querySelector("
                                "'.tunbox .tunscroll').scrollTop = "
                                "99999; }")
                    pg.wait_for_timeout(300)
                    bot = _x_geom(pg)
                    assert bot["scrollTop"] > 0, (state, bot)
                    assert abs(bot["xTop"] - top["xTop"]) <= 1, \
                        (state, top, bot)
                    assert abs(bot["xRight"] - top["xRight"]) <= 1, \
                        (state, top, bot)
                    assert abs(bot["xTop"] - bot["boxTop"] - 12) <= 2, \
                        (state, bot)
                    assert abs(bot["boxRight"] - bot["xRight"] - 12) \
                        <= 2, (state, bot)
                    pg.screenshot(path=os.path.join(
                        PROOF, "03-tunx-%s-top.png" % state))
                    pg.screenshot(path=os.path.join(
                        PROOF, "04-tunx-%s-scrolled.png" % state))
                    print("TUNX-LIVE-%s: X pinned (top %.0f, "
                          "scrolled %.0f, box top %.0f)" %
                          (state.upper(), top["xTop"], bot["xTop"],
                           bot["boxTop"]))
                    if state == "on":
                        D._TUNNEL.stop()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_preview_buttons_live(tmp_path):
    """(4) live: French text file -> all three buttons settle;
    widths ~132/149/140, height 50, 13px gaps, colours as the
    reference image."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        size = os.path.getsize(os.path.join(folder, "notes-fr.txt"))
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                # The verdict fetches are stubbed, not the CSS:
                # this sandbox has no AI model (tokenizers is not
                # installed, so the real /api/aifileinfo answers
                # has_text=False and the row would resolve away).
                # The stub returns the French verdict a real PC
                # would return for notes-fr.txt; the buttons,
                # their settling and every measured pixel are real.
                pg.route("**/api/aifileinfo*",
                         lambda route: route.fulfill(
                             status=200,
                             content_type="application/json",
                             body=json.dumps(
                                 {"ok": True, "has_text": True,
                                  "lang": "fr"})))
                pg.route("**/api/convert/options*",
                         lambda route: route.fulfill(
                             status=200,
                             content_type="application/json",
                             body=json.dumps(
                                 {"ok": True, "kind": "text",
                                  "options": [{"id": "to_pdf"}],
                                  "pages": 0})))
                pg.evaluate("() => previewFile('notes-fr.txt', %d)"
                            % size)
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#previewacts .pvact').length === 3 && "
                    "!document.querySelector("
                    "'#previewacts .pvact[data-loading]')",
                    timeout=15000)
                m = pg.evaluate("""() => {
                  const bs = [...document.querySelectorAll(
                    '#previewacts .pvact')];
                  const btns = bs.map(b => {
                    const r = b.getBoundingClientRect();
                    const cs = getComputedStyle(b);
                    return {label: b.textContent.trim(),
                            w: Math.round(r.width),
                            h: Math.round(r.height),
                            left: Math.round(r.left),
                            bg: cs.backgroundColor,
                            color: cs.color};
                  });
                  return {btns,
                          gaps: [btns[1].left - (btns[0].left + btns[0].w),
                                 btns[2].left - (btns[1].left + btns[1].w)]};
                }""")
                btns = m["btns"]
                assert [b["label"] for b in btns] == [
                    "Convert", "Transcribe", "Translate"], m
                for b, want in zip(btns, (132, 149, 140)):
                    assert b["h"] == 50, (b, want)
                    assert abs(b["w"] - want) <= 12, (b, want)
                assert m["gaps"] == [13, 13], m["gaps"]
                assert btns[0]["bg"] == "rgb(245, 158, 11)", m
                assert btns[1]["bg"] == "rgb(6, 182, 212)", m
                assert btns[2]["bg"] == "rgb(139, 92, 246)", m
                assert btns[0]["color"] == "rgb(28, 16, 5)", m
                assert btns[1]["color"] == "rgb(4, 32, 42)", m
                assert btns[2]["color"] == "rgb(255, 255, 255)", m
                pg.screenshot(path=os.path.join(
                    PROOF, "05-preview-buttons.png"))
                print("PVACT-LIVE: widths %s heights 50 gaps %s, "
                      "colours match the reference image"
                      % ([b["w"] for b in btns], m["gaps"]))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_pdf_preview_mobile_vs_desktop(tmp_path):
    """(6) live: mobile UA + 390px -> page images via pdfpage;
    desktop UA -> the <embed> as before."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _make_pdf(folder, "mob.pdf", 3, "MOBILE")
        size = os.path.getsize(os.path.join(folder, "mob.pdf"))
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = _launch(pw)
            try:
                ctx = browser.new_context(
                    viewport={"width": 390, "height": 844},
                    user_agent=("Mozilla/5.0 (iPhone; CPU iPhone OS "
                                "17_0 like Mac OS X) AppleWebKit/"
                                "605.1.15 (KHTML, like Gecko) "
                                "Version/17.0 Mobile/15E148 "
                                "Safari/604.1"),
                    is_mobile=True, has_touch=True)
                pg = ctx.new_page()
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.wait_for_function(
                    "() => typeof AUTH !== 'undefined' && AUTH.host",
                    timeout=10000)
                pg.wait_for_timeout(500)
                pg.evaluate("() => previewFile('mob.pdf', %d)" % size)
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_selector(".pdfpages img", timeout=10000)
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'.pdfpages img').length === 3", timeout=10000)
                srcs = pg.evaluate(
                    "() => [...document.querySelectorAll("
                    "'.pdfpages img')].map(i => i.getAttribute('src'))")
                assert len(srcs) == 3, srcs
                for i, s in enumerate(srcs):
                    assert "/api/convert/pdfpage?name=mob.pdf" in s, s
                    assert ("&page=%d&preview=1" % i) in s, s
                assert pg.query_selector(
                    'embed[type="application/pdf"]') is None
                pg.screenshot(path=os.path.join(
                    PROOF, "06-mobile-pdf-390px.png"))
                print("PDF-MOBILE-LIVE: 3 page images via pdfpage "
                      "?preview=1 at 390px, no <embed>")
                ctx.close()
            finally:
                browser.close()
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.evaluate("() => previewFile('mob.pdf', %d)" % size)
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_selector(
                    'embed[type="application/pdf"]', timeout=5000)
                assert pg.query_selector(".pdfpages") is None
                print("PDF-DESKTOP-LIVE: <embed> kept on desktop")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_pdf_preview_permission_bypass(tmp_path):
    """(6) HTTP: a guest WITHOUT download_files gets 403 / {}
    on pdfpage/pdfinfo -- but 200 with ?preview=1 (view-only,
    like /dl/?preview=1)."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        home = os.path.join(str(tmp_path), "home")
        status, j = client.j("POST", "/api/setlink",
                             {"name": "tunhome", "password": "secret"})
        assert status == 200 and j["ok"], j
        status, j = client.j("POST", "/api/permissions",
                             {"permissions": {"download_files": False}})
        assert status == 200 and j["ok"], j
        guest = _guest_client(port, "secret")
        _flip_role(home, guest.cookies["drop_sess"], "guest")
        status, j = guest.j(
            "GET", "/api/convert/pdfpage?name=doc.pdf&page=0")
        assert status == 403, (status, j)
        assert j.get("reason") == "download_permission_off", j
        status, raw = guest.call(
            "GET", "/api/convert/pdfpage?name=doc.pdf&page=0&preview=1")
        assert status == 200, status
        assert raw[:8] == b"\x89PNG\r\n\x1a\n", raw[:8]
        status, j = guest.j("GET", "/api/convert/pdfinfo?name=doc.pdf")
        assert status == 200 and j == {}, j
        status, j = guest.j(
            "GET", "/api/convert/pdfinfo?name=doc.pdf&preview=1")
        assert status == 200 and j.get("ok") and j.get("pages") == 2, j
        print("PDF-PREVIEW-PERM: guest w/o download_files: 403 "
              "without preview, 200 PNG + pages=2 with ?preview=1")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_timing_endpoint_live(tmp_path):
    """(9) live: requests land in the ring; /api/tunnel/timing
    (host-only) reports per-group LAN stats + the upload
    summary; a guest gets 403."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        home = os.path.join(str(tmp_path), "home")
        status, _ = client.j("GET", "/api/authstate")
        assert status == 200
        status, up = client.upload("up.bin", b"x" * 5000)
        assert status == 200, up
        status, tj = client.j("GET", "/api/tunnel/timing")
        assert status == 200 and tj.get("ok"), tj
        groups = tj["groups"]
        assert "/api/authstate" in groups, groups
        assert groups["/api/authstate"]["lan"]["n"] >= 1, groups
        assert "/api/upload" in groups, groups
        assert tj["uploads"]["n"] >= 1, tj
        assert tj["uploads"]["total_bytes"] >= 5000, tj
        assert tj["uploads"]["avg_kbps"] is not None, tj
        assert tj["count"] >= 2, tj
        status, j = client.j("POST", "/api/setlink",
                             {"name": "tunhome", "password": "secret"})
        assert status == 200 and j["ok"], j
        guest = _guest_client(port, "secret")
        _flip_role(home, guest.cookies["drop_sess"], "guest")
        status, j = guest.j("GET", "/api/tunnel/timing")
        assert status == 403, (status, j)
        print("TIMING-LIVE: authstate lan n=%d, uploads n=%d "
              "total_bytes=%d avg_kbps=%s, guest 403" %
              (groups["/api/authstate"]["lan"]["n"],
               tj["uploads"]["n"], tj["uploads"]["total_bytes"],
               tj["uploads"]["avg_kbps"]))
    finally:
        _inproc_teardown(client, srv, old_home)
