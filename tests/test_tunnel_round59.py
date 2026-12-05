"""v3.1.1 -- tunnel countdown moves out of the bottom tab bar into
the Upload heading (Essef Nov 15, 2026 screenshot: yellow circle
right of the UPLOAD heading; his words: "Timer goes here on the
yellow mark for apk and mobile web. For D and D web it will be
also on the same spot.") + guest-safe redacted tunnel status so
the APK and guest phones can show the countdown at all.

Proves, item by item:
  1. VERSION is 3.1.1.
  2. #tunnelcount sits inside the send column's .colhead, right of
     the Upload <h2>; the tab bar holds ONLY the 4 tabs.
  3. The .tunnelcount CSS rules live in the BASE stylesheet (before
     the <=720px media block), so the countdown renders at ALL
     widths -- this also fixes the v3.1 caveat where it was hidden
     on a wide desktop window. Look identical: 17px bold amber
     tabular numerals, amber chip, cyan globe.
  4. /api/tunnel/status: host gets the full payload; an authed
     guest gets ONLY {ok, on, seconds_left, ttl_minutes} -- never
     url, downloading, starting, or error (v3.1.17 (11) added
     ttl_minutes, the picked duration, to both payloads);
     unauthed callers still 401.
  5. pollTunnel() polls for ANY authed session (AUTH.authed), not
     just the host -- and applyTunnelState already copes with a
     missing url (sidebar link row stays hidden).
  6. Click tests (FULL screenshots, not crops): mobile ~390px and
     desktop 1280x800 -- timer in the circled spot right of the
     UPLOAD heading, tab bar clean; countdown ticks live (two
     screenshots ~5s apart, different values).

Reuses the round58 live-server harness (stub cloudflared honours
the real binary's CLI/output contract) and its PROOF dir pattern.
"""
import ast
import json
import os
import re
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dropit as D  # noqa: E402
from test_link_round2 import _raw  # noqa: E402
from test_tunnel_round58 import (  # noqa: E402
    _Server, _start_stub_tunnel, _tun_get, _tun_post)

PROOF = "/home/hatch/workspace/dropit-proof-round59"
os.makedirs(PROOF, exist_ok=True)
PAGE = D.PAGE
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()


# ---------------------------------------------------------------- static

def test_version_is_3_1_1():
    # v3.1.4 pin follows the bump.
    assert D.VERSION == "3.1.4", D.VERSION


def test_countdown_in_send_colhead_not_tabbar():
    """The span (same id, same markup) is inside the send column's
    .colhead immediately right of <h2>Upload</h2>; the tab bar has
    exactly 4 tabs and no countdown."""
    m = re.search(r'<div class="col" data-col="send">.*?<div class="colhead">(.*?)</div>',
                  PAGE, re.S)
    assert m, "send colhead missing"
    head = m.group(1)
    assert head.index("Upload</h2>") < head.index('id="tunnelcount"')
    assert '<span id="tunnelcounttime">15:00</span> <span class="cunit">left</span>' in head
    # v3.1.4: the countdown chip carries the approved tunnel-arch
    # icon (was the v3.1.2 globe, fill="url(#tungCt)").
    assert 'M12 36V26a12 12 0 0 1 24 0V36' in head
    assert 'fill="url(#tungCt)"' not in head
    nav = re.search(r'<nav class="mtabs">(.*?)</nav>', PAGE, re.S)
    assert nav, "mtabs missing"
    assert "tunnelcount" not in nav.group(1)
    assert nav.group(1).count('class="mtab') == 4
    for tab in ("send", "notes", "files", "ask"):
        assert 'data-tab="%s"' % tab in nav.group(1), tab


def test_tunnelcount_css_in_base_stylesheet():
    """The .tunnelcount rules sit in the base stylesheet, BEFORE the
    <=720px media block -- so the countdown renders at every width,
    desktop included (v3.1 hid it wide). v3.1.2: exactly centred
    (absolute, left 50%), slightly smaller -- 15px bold amber
    tabular numerals, amber chip, blue globe."""
    rule = (".tunnelcount { display:none; position:absolute; left:50%; "
            "top:50%; transform:translate(-50%,-50%); flex:none; "
            "align-items:center; gap:6px; font-size:15px; font-weight:700; "
            "font-variant-numeric:tabular-nums; color:#fbbf24; "
            "background:rgba(251,191,36,.10); "
            "border:1px solid rgba(251,191,36,.5); border-radius:9px; "
            "padding:5px 10px; white-space:nowrap; }")
    assert rule in PAGE
    assert ".tunnelcount svg { width:14px; height:14px; display:block; color:#38bdf8; }" in PAGE
    assert ".tunnelcount .cunit { font-size:11px; font-weight:600; color:#fcd34d; }" in PAGE
    # base, not media-query: the rule precedes the first <=720px block
    assert SRC.index("  .tunnelcount { display:none;") < \
        SRC.index("  @media (max-width:720px){")
    # ...and no .tunnelcount rule remains inside that media block
    media_start = SRC.index("  @media (max-width:720px){")
    assert ".tunnelcount" not in SRC[media_start:media_start + 4000]


def test_polltunnel_gate_is_authed_not_host():
    """pollTunnel runs for any authed session; applyTunnelState
    already handles a missing url (link row hidden, no crash)."""
    assert 'if(!(AUTH && AUTH.authed) || _tunnelPolling) return;' in SRC
    assert 'if(!(AUTH && AUTH.host) || _tunnelPolling) return;' not in SRC
    assert 'if(row) row.style.display = (on && st.url) ? "" : "none";' in SRC
    assert 'window.__tunnelUrl = st.url || "";' in SRC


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


def test_guest_status_redacted_host_full_unauthed_401(server):
    """(d) Live: guest gets on+seconds_left ONLY, no url key;
    host gets the full payload; unauthed still 401."""
    # tunnel OFF first: guest redacted, host full, both on:false
    s, raw = _tun_get(server.port, "/api/tunnel/status",
                      headers=server.tun_headers())
    assert s == 200, s
    guest = json.loads(raw.decode())
    # v3.1.17 (11): ttl_minutes rides along for guests too -- the
    # picked duration, so the sidebar note can follow it. It
    # reveals nothing new (seconds_left already ticks visibly);
    # url / downloading / starting / error stay redacted.
    assert set(guest.keys()) == {"ok", "on", "seconds_left",
                                 "ttl_minutes"}, guest
    assert guest["on"] is False and guest["seconds_left"] == 0, guest
    s, host = _raw(server.port, "GET", "/api/tunnel/status")
    assert s == 200
    assert set(host.keys()) == {"ok", "on", "starting", "url",
                                "seconds_left", "ttl_minutes",
                                "downloading",
                                "error"}, host
    assert host["on"] is False, host
    # tunnel ON: guest sees on + a live countdown, still no url
    st = _start_stub_tunnel(server)
    assert st["on"] and st["url"]
    s, raw = _tun_get(server.port, "/api/tunnel/status",
                      headers=server.tun_headers())
    assert s == 200, s
    guest = json.loads(raw.decode())
    assert set(guest.keys()) == {"ok", "on", "seconds_left",
                                 "ttl_minutes"}, guest
    assert guest["on"] is True, guest
    assert 0 < guest["seconds_left"] <= 900, guest
    assert "url" not in guest and "downloading" not in guest \
        and "starting" not in guest and "error" not in guest, guest
    s, host = _raw(server.port, "GET", "/api/tunnel/status")
    assert s == 200 and host["on"] is True, (s, host)
    assert host["url"] == st["url"] and host["seconds_left"] > 0, host
    # unauthed still 401: set a password, tokenless tunnel-shaped
    # call must 401 (the do_GET gate), then clear the password.
    s, j = _raw(server.port, "POST", "/api/setlinkpassword",
                {"password": "r59secret"})
    assert s == 200 and j["ok"], (s, j)
    try:
        s, raw = _tun_get(server.port, "/api/tunnel/status",
                          headers=server.tun_headers())
        assert s == 401, s
        assert json.loads(raw.decode()).get("need_auth") is True, raw[:200]
    finally:
        s, j = _raw(server.port, "POST", "/api/setlinkpassword",
                    {"password": ""})
        assert s == 200 and j["ok"], (s, j)
    print("STATUS: guest off=%s on=%s; host full on=%s; unauthed 401 ok"
          % (guest, guest, host["url"]))


# ------------------------------------------------------------ click tests

def _pc_page(pw, port, width, height):
    browser = pw.chromium.launch()
    ctx = browser.new_context(viewport={"width": width, "height": height})
    pg = ctx.new_page()
    pg.goto("http://127.0.0.1:%d/" % port)
    pg.wait_for_timeout(1200)
    return browser, pg


def _heading_box(pg):
    return pg.evaluate("""() => {
      const h2 = document.querySelector('.col[data-col="send"] .colhead h2').getBoundingClientRect();
      const c = document.querySelector('#tunnelcount').getBoundingClientRect();
      const nav = document.querySelector('nav.mtabs');
      const cs = getComputedStyle(document.querySelector('#tunnelcount'));
      return {h2Right: h2.right, h2Top: h2.top, h2Bottom: h2.bottom,
              cLeft: c.left, cTop: c.top, cBottom: c.bottom,
              cVisible: cs.display !== 'none' && c.width > 0,
              tabs: nav.querySelectorAll('.mtab').length,
              countInNav: !!nav.querySelector('#tunnelcount')};
    }""")


def test_click_countdown_heading_mobile_and_ticks(server):
    """(a)+(c) Mobile ~390px, FULL page: timer right of the UPLOAD
    heading (the circled spot), tab bar clean (4 tabs only), and
    ticking live -- two screenshots ~5s apart, different values."""
    from playwright.sync_api import sync_playwright
    _start_stub_tunnel(server)
    with sync_playwright() as pw:
        browser, pg = _pc_page(pw, server.port, 390, 844)
        try:
            pg.wait_for_timeout(6500)  # let the 5s poll pick the tunnel up
            assert pg.is_visible("#tunnelcount"), "countdown not visible at 390px"
            box = _heading_box(pg)
            assert box["cVisible"] and box["cLeft"] > box["h2Right"] - 2, box
            # "in line with it" = vertically CENTRED on the heading:
            # the chip (17px font + padding) is taller than the 12px
            # h2, so it cannot sit INSIDE the h2's box -- its centre
            # must match the heading's centre instead.
            c_cy = (box["cTop"] + box["cBottom"]) / 2
            h_cy = (box["h2Top"] + box["h2Bottom"]) / 2
            assert abs(c_cy - h_cy) <= 4, (box, c_cy, h_cy)
            assert box["tabs"] == 4 and not box["countInNav"], box
            t1 = pg.inner_text("#tunnelcounttime")
            pg.screenshot(path=os.path.join(PROOF, "01-mobile-390-timer-heading.png"),
                          full_page=True)
            pg.wait_for_timeout(5200)
            t2 = pg.inner_text("#tunnelcounttime")
            assert re.match(r"^\d+:\d\d$", t1) and re.match(r"^\d+:\d\d$", t2), (t1, t2)
            assert t1 != t2, "countdown did not tick: %s -> %s" % (t1, t2)
            pg.screenshot(path=os.path.join(PROOF, "02-mobile-390-timer-ticked.png"),
                          full_page=True)
            print("MOBILE-390: timer %s -> %s right of UPLOAD heading, "
                  "tab bar 4 tabs, box=%s" % (t1, t2, box))
        finally:
            browser.close()


def test_click_countdown_heading_desktop_wide(server):
    """(b) Desktop 1280x800, FULL page: the SAME spot right of the
    UPLOAD heading -- this is the v3.1 wide-desktop hidden caveat,
    fixed: the countdown renders at desktop width now."""
    from playwright.sync_api import sync_playwright
    _start_stub_tunnel(server)
    with sync_playwright() as pw:
        browser, pg = _pc_page(pw, server.port, 1280, 800)
        try:
            pg.wait_for_timeout(6500)
            assert pg.is_visible("#tunnelcount"), \
                "countdown not visible at 1280px (v3.1 wide-desktop caveat)"
            box = _heading_box(pg)
            assert box["cVisible"] and box["cLeft"] > box["h2Right"] - 2, box
            c_cy = (box["cTop"] + box["cBottom"]) / 2
            h_cy = (box["h2Top"] + box["h2Bottom"]) / 2
            assert abs(c_cy - h_cy) <= 4, (box, c_cy, h_cy)
            assert not box["countInNav"], box
            t = pg.inner_text("#tunnelcounttime")
            assert re.match(r"^\d+:\d\d$", t), t
            pg.screenshot(path=os.path.join(PROOF, "03-desktop-1280-timer-heading.png"),
                          full_page=True)
            print("DESKTOP-1280: timer %s right of UPLOAD heading, box=%s"
                  % (t, box))
        finally:
            browser.close()
