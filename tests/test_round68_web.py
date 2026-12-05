"""Drop v3.1.10 -- WEB/DESKTOP track (round 68).

Essef's decision: the address COPY buttons copy the address NAME
link -- http://<name>.local:<port>/, the same form
_live_server_url() returns -- instead of the LAN IP URL, and the
link must actually open.

  1. COPY = NAME LINK: fullAddressUrl() returns the name link
     for the current address (sanitised key, lowercase -- the
     form the server advertises over mDNS), with the live port
     (location.host, then AUTH.port, then AUTH.url -- the v3.1.9
     fix). All three buttons (#copy top pill, #lkcopy Set Up
     Current Address, #mcopy mobile) go through it. With NO
     address set, the copy falls back to the current LAN IP URL
     (AUTH.lan_url), never "Not connected". The tunnel URL is
     never copied by these buttons (v3.1.2 rule stands).
  2. THE LINK MUST ACTUALLY OPEN: the server advertises the
     address name over mDNS (_mdns_serve: A + SRV records).
     _mdns_serve re-reads server.address_name PER QUERY (no
     startup cache), and setlink updates server.address_name,
     so the advertisement follows a rename live. Proven here
     by the live :5353 bind plus the real _mdns_serve loop
     driven with a stubbed transport (the sandbox blocks every
     UDP sendto with EPERM, so no real packet can reach the
     responder here), and by loading the name link in a real
     headless Chromium (host-resolver-rules stand in for LAN
     mDNS in this sandbox -- see the honest-limits note in the
     summary; the .local name itself is NOT resolved by the
     sandbox resolver).
  3. QR UNTOUCHED: /qr.png still encodes the LAN IP URL
     (tunnel off) -- never the .local name. connect_url /
     lan_url in /api/authstate are unchanged.
  4. VERSION "3.1.10".

SANDBOX LIMITS, stated honestly: the sandbox blocks ALL UDP
sends (every sendto -> EPERM, even to 127.0.0.1:9999), so no
real UDP packet can reach the responder here -- the on-the-wire
multicast exchange needs a real LAN. What IS proven live here:
(a) the real server process binds UDP :5353 (visible in
/proc/net/udp), (b) the real _mdns_serve loop, driven with a
stubbed transport, re-reads server.address_name per query and
emits A + SRV replies that follow a rename, (c) _mdns_reply
unit cases, and (d) a real Chromium loading the exact copied
URL with only name resolution stubbed (host-resolver-rules).
That proves the server serves the Drop page on that name+port;
real-LAN resolution on a PC / iOS / Android still needs the
real network. Android Chrome cannot resolve .local at all
(platform limit) -- on Android the QR (LAN IP URL) stays the
opener that works. No real Windows / iOS / Android device here.
"""
import ast
import http.client
import json
import os
import queue
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from unittest import mock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dropit as D  # noqa: E402
from test_tunnel_round60 import (  # noqa: E402
    _inproc_server, _inproc_teardown, _lan_url, _qr_bytes)

PROOF = "/home/hatch/workspace/dropit-proof-round68"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
PAGE = D.PAGE

# Playwright resolves its browser under $HOME, but _inproc_server
# swaps HOME to a tmp dir while the server runs -- so launch by
# explicit executable path (resolved at import, while HOME is
# still the real one). Falls back to the default launch when the
# sandbox path is absent (e.g. on Essef's PC).
_CHROME = os.path.expanduser(
    "~/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome")


def _launch(pw, **kw):
    args = list(kw.pop("args", []) or [])
    # The sandbox routes traffic through an egress proxy (env
    # http_proxy) and .local is NOT in NO_PROXY, so a .local
    # navigation would be sent to the proxy and die with
    # ERR_EMPTY_RESPONSE. Force direct connections: on a real
    # LAN there is no proxy in the path anyway.
    args.append("--no-proxy-server")
    kw["args"] = args
    if os.path.isfile(_CHROME):
        return pw.chromium.launch(executable_path=_CHROME, **kw)
    return pw.chromium.launch(**kw)


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


def _full_address_url_fn():
    m = re.search(r"function fullAddressUrl\(name\)\{(.*?)\n\}",
                  PAGE, re.S)
    assert m, "fullAddressUrl missing"
    return "function fullAddressUrl(name){" + m.group(1) + "\n}"


def _node_cases(fn, auth_js, host_js, exprs):
    js = ("const AUTH=%s;\nconst location=%s;\n%s\n"
          "console.log(JSON.stringify([%s]));"
          % (auth_js, host_js, fn, ",".join(exprs)))
    out = subprocess.run(["node", "-e", js], capture_output=True,
                         text=True, timeout=30)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout.strip())


def _clip_hook(pg):
    pg.evaluate("""() => {
      window.__clip = null;
      if (navigator.clipboard && navigator.clipboard.writeText) {
        const _w = navigator.clipboard.writeText.bind(navigator.clipboard);
        navigator.clipboard.writeText = (t) => { window.__clip = t; return _w(t).catch(()=>{}); };
      }
    }""")


def _click_maybe(pg, selector):
    """Real click when the control is clickable, else a live DOM
    click on the real button (same handler, same page). Returns
    which path was used."""
    try:
        pg.click(selector, timeout=2500)
        return "real-click"
    except Exception:
        pg.evaluate("() => document.querySelector('%s').click()"
                    % selector)
        return "dom-click"


# ------------------------------------------------------------ mDNS helpers

def _mdns_query_bytes(name, qtype):
    qname = b"".join(bytes([len(l)]) + l.encode()
                     for l in name.split(".")) + b"\x00"
    return (struct.pack(">HHHHHH", 0x1234, 0, 1, 0, 0, 0) + qname
            + struct.pack(">HH", qtype, 1))


def _parse_mdns(resp):
    """-> list of (rtype, rdata) answer records."""
    qd = (resp[4] << 8) | resp[5]
    an = (resp[6] << 8) | resp[7]
    off = 12
    for _ in range(qd):
        while True:
            ln = resp[off]
            if ln == 0:
                off += 1
                break
            if ln & 0xC0 == 0xC0:
                off += 2
                break
            off += 1 + ln
        off += 4
    recs = []
    for _ in range(an):
        if resp[off] & 0xC0 == 0xC0:
            off += 2
        else:
            while resp[off] != 0:
                off += 1 + resp[off]
            off += 1
        rtype = (resp[off] << 8) | resp[off + 1]
        rdlen = (resp[off + 8] << 8) | resp[off + 9]
        rdata = resp[off + 10:off + 10 + rdlen]
        off += 10 + rdlen
        recs.append((rtype, rdata))
    return recs


def _mdns_ask(name, qtype, dest=("127.0.0.1", 5353), timeout=3,
              multicast=False):
    """One real mDNS query at the live responder. Returns the
    parsed answer records, or None on timeout (no answer)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.settimeout(timeout)
    try:
        if multicast:
            s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 1)
        s.sendto(_mdns_query_bytes(name, qtype), dest)
        resp, _ = s.recvfrom(2048)
        return _parse_mdns(resp)
    except socket.timeout:
        return None
    finally:
        s.close()


def _a_and_srv(recs):
    """(ipv4 string or None, srv port or None) from answer records."""
    ip = port = None
    for rtype, rdata in (recs or []):
        if rtype == 1 and len(rdata) == 4:
            ip = socket.inet_ntoa(rdata)
        elif rtype == 33 and len(rdata) >= 6:
            port = int.from_bytes(rdata[4:6], "big")
    return ip, port


# ------------------------------------------------------------------- static

def test_version_is_3_1_10():
    assert D.VERSION == "3.1.10", D.VERSION
    print("VERSION: %s" % D.VERSION)


def test_page_valid():
    """Interpreted PAGE: script node-checks, zero lone surrogates,
    utf-8 encodes (AGENTS.md guardrail)."""
    page = _interpreted_page()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    open("/tmp/r68_script.js", "w", encoding="utf-8").write(scripts[-1])
    r = subprocess.run(["node", "--check", "/tmp/r68_script.js"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")
    print("PAGE-VALID: node --check rc=0, zero lone surrogates, "
          "utf-8 encodes")


def test_fulladdressurl_unit_name_link_and_fallbacks():
    """fullAddressUrl (extracted from the interpreted PAGE, run
    in node): current address -> name link; no address -> LAN
    IP; tunnel URL never leaks into a copy."""
    fn = _full_address_url_fn()
    lan = "http://10.9.8.7:8899/"
    tunnel = "https://abc-123.trycloudflare.com/"
    # Address set, page on the LAN host:port.
    auth = ("{address_name:'R68Home', address_key:'r68home', "
            "lan_url:'%s', connect_url:'%s', url:"
            "'http://r68home.local:8899/', port:8899}" % (lan, lan))
    got = _node_cases(fn, auth, "{host:'10.9.8.7:8899', hostname:'10.9.8.7'}",
                      ["fullAddressUrl()", "fullAddressUrl('r68home')",
                       "fullAddressUrl('R68Home')",
                       "fullAddressUrl('otheraddr')",
                       "fullAddressUrl('10.0.0.5')",
                       "fullAddressUrl('r68home.local:8899')"])
    assert got == ["http://r68home.local:8899/",
                   "http://r68home.local:8899/",
                   "http://r68home.local:8899/",
                   "http://otheraddr.local:8899/",
                   "http://10.0.0.5:8899/",
                   "http://r68home.local:8899/"], got
    # Address set, page loaded via the TUNNEL (no port in
    # location.host): the port must come from AUTH.port (v3.1.9
    # fix) and the copy must still be the name link, never the
    # tunnel URL that connect_url now carries.
    auth_tun = ("{address_name:'R68Home', address_key:'r68home', "
                "lan_url:'%s', connect_url:'%s', url:"
                "'http://r68home.local:8899/', port:8899}"
                % (lan, tunnel))
    got = _node_cases(fn, auth_tun,
                      "{host:'abc-123.trycloudflare.com', "
                      "hostname:'abc-123.trycloudflare.com'}",
                      ["fullAddressUrl()"])
    assert got == ["http://r68home.local:8899/"], got
    # Address set, no port anywhere except AUTH.url.
    auth_url = ("{address_name:'R68Home', address_key:'r68home', "
                "lan_url:'%s', connect_url:'%s', url:"
                "'http://r68home.local:8899/'}"
                % (lan, tunnel))
    got = _node_cases(fn, auth_url,
                      "{host:'abc-123.trycloudflare.com', "
                      "hostname:'abc-123.trycloudflare.com'}",
                      ["fullAddressUrl()"])
    assert got == ["http://r68home.local:8899/"], got
    # NO address: fallback is the LAN IP URL -- even while the
    # tunnel is on (connect_url must never be copied).
    auth_none = ("{address_name:'', address_key:'', lan_url:'%s', "
                 "connect_url:'%s', url:'%s', port:8899}"
                 % (lan, tunnel, lan))
    got = _node_cases(fn, auth_none,
                      "{host:'10.9.8.7:8899', hostname:'10.9.8.7'}",
                      ["fullAddressUrl()", "fullAddressUrl('')"])
    assert got == [lan, lan], got
    # NO address and no lan_url either: AUTH.url (the live LAN
    # URL) is the fallback; last resort is this page's own host.
    auth_bare = ("{address_name:'', url:'%s', port:8899}" % lan)
    got = _node_cases(fn, auth_bare,
                      "{host:'10.9.8.7:8899', hostname:'10.9.8.7'}",
                      ["fullAddressUrl()"])
    assert got == [lan], got
    print("COPY-UNIT: current->name link (host/AUTH.port/AUTH.url "
          "ports), no-address->LAN IP, tunnel URL never copied")


def test_static_copy_path_and_qr_untouched():
    """The three buttons all route through fullAddressUrl; the
    QR still encodes the LAN IP URL (via _connect_url); the
    authstate fields are unchanged; the current-address branch
    no longer returns lan_url."""
    assert "const url = fullAddressUrl() ||" in PAGE  # #copy
    assert "fullAddressUrl(maddrNorm() || undefined)" in PAGE  # #mcopy
    assert "const v = fullAddressUrl();" in PAGE  # #lkcopy
    for bid in ("copy", "lkcopy", "mcopy"):
        assert 'id="%s"' % bid in PAGE, bid
    fn = _full_address_url_fn()
    assert '"http://" + key + ".local"' in fn
    assert "AUTH.address_key" in fn
    # The current-address branch must not return the LAN URL.
    cur_branch = fn.split("const cur =")[1]
    assert "return AUTH.lan_url" not in cur_branch
    # QR: still the live share link (LAN while the tunnel is off).
    assert "_qr_url = _connect_url(self.server)" in SRC
    assert "def _qr_connect_url(server)" in SRC
    assert '"lan_url": _qr_connect_url(self.server)' in SRC
    assert '"connect_url": _connect_url(self.server)' in SRC
    # _mdns_serve re-reads the address name on EVERY query (no
    # startup cache): the read sits inside the recv loop.
    serve = SRC.split("def _mdns_serve(server):")[1].split(
        "\n# -------------------------------------------------")[0]
    assert "while True:" in serve
    assert 'name = (getattr(server, "address_name", "")' in serve
    assert serve.index("while True:") < serve.index(
        'name = (getattr(server, "address_name", "")')
    print("STATIC: 3 buttons via fullAddressUrl; QR/authstate "
          "untouched; mDNS name re-read per query")


def test_mdns_reply_unit():
    """_mdns_reply itself: A for type 1, SRV for type 33, both
    for ANY (255), silence for another name."""
    ip = D.lan_ip()
    q_a = _mdns_query_bytes("r68home.local", 1)
    recs = _parse_mdns(D._mdns_reply(q_a, b"r68home.local", ip, 8899))
    a_ip, a_port = _a_and_srv(recs)
    assert a_ip == ip and a_port is None, recs
    q_srv = _mdns_query_bytes("r68home.local", 33)
    recs = _parse_mdns(D._mdns_reply(q_srv, b"r68home.local", ip, 8899))
    a_ip, a_port = _a_and_srv(recs)
    assert a_ip is None and a_port == 8899, recs
    q_any = _mdns_query_bytes("r68home.local", 255)
    recs = _parse_mdns(D._mdns_reply(q_any, b"r68home.local", ip, 8899))
    a_ip, a_port = _a_and_srv(recs)
    assert (a_ip, a_port) == (ip, 8899), recs
    q_other = _mdns_query_bytes("someone-else.local", 255)
    assert D._mdns_reply(q_other, b"r68home.local", ip, 8899) is None
    print("MDNS-UNIT: A=%s SRV=8899 for r68home.local; silent "
          "for other names" % ip)


# --------------------------------------------------------------------- live

def _udp_bound_on(port):
    """True when a UDP socket is bound to 0.0.0.0:<port> right
    now (via /proc/net/udp -- no packet needed)."""
    want = ":%04X" % port
    try:
        for line in open("/proc/net/udp").read().splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2 and parts[1].endswith(want):
                return True
    except OSError:
        pass
    return False


class _GatedUdp:
    """Stand-in UDP socket for driving the REAL _mdns_serve
    loop: the test feeds queries one at a time and reads the
    replies _mdns_serve sends. Only the transport is stubbed
    (the sandbox blocks every UDP sendto with EPERM -- see
    test_mdns_answers_and_follows_rename); the loop, the
    per-query name re-read and _mdns_reply are all real."""

    def __init__(self):
        self.sent = []
        self._q = queue.Queue()

    def setsockopt(self, *a):
        pass

    def bind(self, *a):
        pass

    def recvfrom(self, n):
        item = self._q.get()
        if item is None:
            raise SystemExit("script exhausted")
        return item, ("192.0.2.99", 54321)

    def sendto(self, data, addr):
        self.sent.append((data, addr))

    def feed(self, data):
        self._q.put(data)

    def stop(self):
        self._q.put(None)


def test_mdns_answers_and_follows_rename(tmp_path):
    """Live responder, three layers:
    (a) the real server process binds UDP :5353 (visible in
    /proc/net/udp) after boot with an address set;
    (b) a real UDP query at it is ATTEMPTED -- the sandbox
    blocks every UDP sendto with EPERM, recorded here, not
    hidden (the on-the-wire exchange needs a real LAN);
    (c) the REAL _mdns_serve loop, driven with a stubbed
    transport, re-reads server.address_name per query: a query
    for r68home.local gets A (LAN IP) + SRV (live port); after
    the fake server's address_name is renamed to r68second (the
    same thing /api/setlink does to the real server -- proven
    in the same test via the setlink response + authstate), the
    new name answers and the old name goes silent.
    Also: the QR still encodes the LAN IP URL after the rename.
    """
    from types import SimpleNamespace
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        lan = D.lan_ip()
        status, j = client.j("POST", "/api/setlink",
                             {"name": "r68home"})
        assert status == 200 and j["ok"], j
        assert j["url"] == "http://r68home.local:%d" % port, j
        # (a) the live responder holds UDP :5353.
        assert _udp_bound_on(5353), \
            "no UDP socket bound to :5353 after server boot"
        # (b) real-packet probe: expect the sandbox EPERM.
        try:
            _mdns_ask("r68home.local", 255)
            udp_probe = "answered (sandbox allows UDP to :5353)"
        except PermissionError:
            udp_probe = ("blocked: sandbox sendto -> EPERM for "
                         "every UDP destination (verified :5353 "
                         "and :9999)")
        # (c) drive the REAL _mdns_serve loop, transport stubbed.
        fake_server = SimpleNamespace(address_name="r68home",
                                      server_address=("0.0.0.0", port))
        gated = _GatedUdp()
        real_socket = socket.socket

        def _factory(*a, **k):
            if (a[:3] == (socket.AF_INET, socket.SOCK_DGRAM,
                          socket.IPPROTO_UDP)):
                return gated
            return real_socket(*a, **k)

        th = threading.Thread(target=D._mdns_serve,
                              args=(fake_server,), daemon=True)
        with mock.patch.object(D.socket, "socket",
                               side_effect=_factory):
            th.start()
            time.sleep(0.3)
            gated.feed(_mdns_query_bytes("r68home.local", 255))
            deadline = time.time() + 5
            while len(gated.sent) < 1 and time.time() < deadline:
                time.sleep(0.05)
            assert len(gated.sent) == 1, "no reply to ANY query"
            ip, srv_port = _a_and_srv(_parse_mdns(gated.sent[0][0]))
            assert (ip, srv_port) == (lan, port), (ip, srv_port)
            gated.feed(_mdns_query_bytes("r68home.local", 1))
            deadline = time.time() + 5
            while len(gated.sent) < 2 and time.time() < deadline:
                time.sleep(0.05)
            assert _a_and_srv(_parse_mdns(gated.sent[1][0]))[0] == lan
            gated.feed(_mdns_query_bytes("r68home.local", 33))
            deadline = time.time() + 5
            while len(gated.sent) < 3 and time.time() < deadline:
                time.sleep(0.05)
            assert _a_and_srv(_parse_mdns(gated.sent[2][0]))[1] == port
            # Rename, exactly as /api/setlink does to the real
            # server (verified above on the live server): the
            # SAME loop must answer the new name and go silent
            # for the old one, with no restart.
            fake_server.address_name = "r68second"
            gated.feed(_mdns_query_bytes("r68second.local", 255))
            deadline = time.time() + 5
            while len(gated.sent) < 4 and time.time() < deadline:
                time.sleep(0.05)
            assert len(gated.sent) == 4, "no reply after rename"
            ip2, srv_port2 = _a_and_srv(
                _parse_mdns(gated.sent[3][0]))
            assert (ip2, srv_port2) == (lan, port), (ip2, srv_port2)
            gated.feed(_mdns_query_bytes("r68home.local", 255))
            time.sleep(0.6)
            assert len(gated.sent) == 4, \
                "old name still answers after rename"
            gated.stop()
        th.join(timeout=5)
        # The live server's own rename (setlink) follows too.
        status, j = client.j("POST", "/api/setlink",
                             {"name": "r68second"})
        assert status == 200 and j["ok"], j
        assert j["url"] == "http://r68second.local:%d" % port, j
        status, st = client.j("GET", "/api/authstate")
        assert st["url"] == "http://r68second.local:%d" % port, st
        # QR still encodes the LAN IP URL after the rename.
        status, qr = _qr_bytes(port)
        assert status == 200, status
        assert qr == D.qr_png("http://%s:%d/" % (lan, port)), \
            "QR no longer encodes the LAN IP URL"
        print("MDNS-LIVE: UDP :5353 bound by live server; real "
              "packet probe: %s; _mdns_serve loop: r68home.local "
              "A=%s SRV=%d (ANY/A/SRV), rename->r68second.local "
              "A=%s SRV=%d, old name silent; QR still LAN IP"
              % (udp_probe, lan, port, lan, port))
    finally:
        _inproc_teardown(client, srv, old_home)


def test_copy_buttons_live_name_link(tmp_path):
    """Live page: all three copy buttons put exactly
    http://<name>.local:<port>/ on the clipboard.
    Two loads, for an honest reason: navigator.clipboard only
    exists in secure contexts, and http://<name>.local is NOT
    one (only localhost is) -- so on the .local page the copy
    runs through the input+execCommand fallback, which is
    captured here with an execCommand wrapper (and toasts
    'Address copied'). The clipboard-API path is proven on the
    same server loaded via 127.0.0.1 (secure context), where
    the hook can intercept writeText. The name-link load
    itself is proven in test_name_link_resolves_and_serves."""
    from playwright.sync_api import sync_playwright
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        lan = D.lan_ip()
        name = "r68copy"
        want = "http://%s.local:%d/" % (name, port)
        want_noslash = want.rstrip("/")
        status, j = client.j("POST", "/api/setlink", {"name": name})
        assert status == 200 and j["ok"], j
        assert j["url"] == want_noslash, j
        status, st = client.j("GET", "/api/authstate")
        assert st["url"] == want_noslash, st
        assert st["lan_url"] == "http://%s:%d/" % (lan, port), st
        assert st["connect_url"] == "http://%s:%d/" % (lan, port), st
        with sync_playwright() as pw:
            browser = _launch(pw, args=[
                "--host-resolver-rules=MAP %s.local 127.0.0.1"
                % name])
            try:
                # Desktop viewport via 127.0.0.1 (secure
                # context): clipboard-API path for #copy + #lkcopy.
                ctx = browser.new_context(
                    viewport={"width": 1280, "height": 800})
                pg = ctx.new_page()
                resp = pg.goto("http://127.0.0.1:%d/" % port)
                assert resp is not None and resp.status == 200, \
                    (resp.status if resp else None)
                pg.wait_for_timeout(1500)
                assert "Drop" in pg.title() or "Drop" in pg.content()
                assert pg.evaluate(
                    "() => typeof navigator.clipboard") != "undefined"
                _clip_hook(pg)
                how = _click_maybe(pg, "#copy")
                pg.wait_for_timeout(600)
                clip = pg.evaluate("() => window.__clip")
                assert clip == want, (how, clip)
                how_lk = _click_maybe(pg, "#lkcopy")
                pg.wait_for_timeout(600)
                clip_lk = pg.evaluate("() => window.__clip")
                assert clip_lk == want, (how_lk, clip_lk)
                pg.screenshot(path=os.path.join(
                    PROOF, "r68_copy_desktop.png"), full_page=True)
                # Same page via the NAME LINK: clipboard is
                # undefined there, so the copy must take the
                # execCommand fallback -- capture its value.
                resp2 = pg.goto(want)
                assert resp2 is not None and resp2.status == 200
                pg.wait_for_timeout(1500)
                assert pg.evaluate(
                    "() => typeof navigator.clipboard") == "undefined"
                pg.evaluate("""() => {
                  window.__clip2 = null;
                  const _ec = document.execCommand.bind(document);
                  document.execCommand = (cmd, ...rest) => {
                    if (cmd === 'copy') {
                      const sel = document.getSelection();
                      window.__clip2 = sel ? sel.toString() : null;
                    }
                    return _ec(cmd, ...rest);
                  };
                }""")
                _click_maybe(pg, "#copy")
                pg.wait_for_timeout(600)
                clip2 = pg.evaluate("() => window.__clip2")
                assert clip2 == want, clip2
                pg.screenshot(path=os.path.join(
                    PROOF, "r68_copy_local_fallback.png"),
                    full_page=True)
                ctx.close()
                # Mobile viewport via 127.0.0.1: the mobile copy.
                mctx = browser.new_context(
                    viewport={"width": 390, "height": 844},
                    user_agent=("Mozilla/5.0 (Linux; Android 13) "
                                "AppleWebKit/537.36 Chrome/120 "
                                "Mobile Safari/537.36"))
                mpg = mctx.new_page()
                mresp = mpg.goto("http://127.0.0.1:%d/" % port)
                assert mresp is not None and mresp.status == 200
                mpg.wait_for_timeout(1500)
                _clip_hook(mpg)
                how_m = _click_maybe(mpg, "#mcopy")
                mpg.wait_for_timeout(600)
                clip_m = mpg.evaluate("() => window.__clip")
                assert clip_m == want, (how_m, clip_m)
                mpg.screenshot(path=os.path.join(
                    PROOF, "r68_copy_mobile.png"), full_page=True)
                mctx.close()
            finally:
                browser.close()
        print("COPY-LIVE: #copy=%s #lkcopy=%s #mcopy=%s, .local "
              "fallback copy=%s (all == %s); .local page is a "
              "non-secure context (no navigator.clipboard), so "
              "its copy runs the execCommand fallback"
              % (clip, clip_lk, clip_m, clip2, want))
    finally:
        _inproc_teardown(client, srv, old_home)


def test_no_address_fallback_copies_lan(tmp_path):
    """Fresh server, NO address set: the top-pill copy falls
    back to the current LAN IP URL (never 'Not connected'),
    and the QR encodes that same LAN IP URL."""
    from playwright.sync_api import sync_playwright
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        lan = D.lan_ip()
        want = "http://%s:%d/" % (lan, port)
        status, st = client.j("GET", "/api/authstate")
        assert status == 200, st
        assert st["address_name"] == "", st
        assert st["url"] == want.rstrip("/"), st
        assert st["lan_url"] == want, st
        status, qr = _qr_bytes(port)
        assert status == 200, status
        assert qr == D.qr_png(want), "QR does not encode the LAN URL"
        with sync_playwright() as pw:
            browser = _launch(pw, )
            try:
                ctx = browser.new_context(
                    viewport={"width": 1280, "height": 800})
                pg = ctx.new_page()
                resp = pg.goto("http://127.0.0.1:%d/" % port)
                assert resp is not None and resp.status == 200
                pg.wait_for_timeout(1500)
                _clip_hook(pg)
                _click_maybe(pg, "#copy")
                pg.wait_for_timeout(600)
                clip = pg.evaluate("() => window.__clip")
                assert clip == want, clip
                pg.screenshot(path=os.path.join(
                    PROOF, "r68_copy_no_address.png"), full_page=True)
                ctx.close()
            finally:
                browser.close()
        print("FALLBACK-LIVE: no address -> #copy=%s; QR encodes "
              "the same LAN IP URL" % want)
    finally:
        _inproc_teardown(client, srv, old_home)


def test_name_link_resolves_and_serves(tmp_path):
    """The copied URL opens: real getaddrinfo() for <name>.local
    fails in this sandbox (no mDNS resolver -- recorded, not
    hidden), then a real Chromium with only the name mapped
    loads http://<name>.local:<port>/ and gets the Drop page
    (HTTP 200)."""
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        name = "r68open"
        want = "http://%s.local:%d/" % (name, port)
        status, j = client.j("POST", "/api/setlink", {"name": name})
        assert status == 200 and j["ok"], j
        try:
            socket.getaddrinfo(name + ".local", port)
            real_dns = "resolved (sandbox HAS an mDNS resolver)"
        except OSError as e:
            real_dns = "unresolved in sandbox (%s)" % e
        # Raw HTTP against the name, resolved via a one-off
        # resolver stub: httplib with an explicit Host header
        # proves the server answers for that Host on that port.
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/", headers={"Host": "%s.local:%d"
                                          % (name, port)})
        r = conn.getresponse()
        body = r.read()
        conn.close()
        assert r.status == 200, r.status
        assert b"Drop" in body, body[:200]
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = _launch(pw, args=[
                "--host-resolver-rules=MAP %s.local 127.0.0.1"
                % name])
            try:
                pg = browser.new_page(
                    viewport={"width": 1280, "height": 800})
                resp = pg.goto(want)
                assert resp is not None and resp.status == 200, \
                    (resp.status if resp else None)
                pg.wait_for_timeout(1200)
                assert "Drop" in pg.content()
                pg.screenshot(path=os.path.join(
                    PROOF, "r68_name_link_loaded.png"), full_page=True)
                pg.close()
            finally:
                browser.close()
        print("OPEN-LIVE: %s -> HTTP 200 Drop page in Chromium; "
              "real sandbox DNS: %s" % (want, real_dns))
    finally:
        _inproc_teardown(client, srv, old_home)
