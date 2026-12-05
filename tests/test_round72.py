"""Drop v3.1.14 -- WEB/DESKTOP track (round 72).

  1. D PREVIEWER -- ONE ROW: the v3.1.13 (11) wrap fix stacked
     Convert / Transcribe / Translate top-to-bottom on narrow
     boxes; Essef never approved that layout change. The row is
     one row again (flex:1 1 0, min-width:0, label ellipsises,
     smaller font/padding below 480px) -- loaded AND loading
     (spinner) states, still inside the box at every width.
     Cancel button unchanged.
  2. D/WEB PDF EDITOR REDESIGN per Essef's HTML mockup
     (~/workspace/user/files/pdf_editor_ui_redesign.html):
     smaller header title with a PDF icon, Undo + Redo inline
     on the TOP-RIGHT of the same header row (no separate row),
     'Save edit' renamed 'Add text', page + zoom as the COMPACT
     FLOATING PILL above the footer (Prev | Page X of N | Next |
     Zoom - | 100% | Zoom +), dark AND light compatible, 7 fonts
     kept, bold 400/800 kept, 5 mode tabs / text strip / footer
     / auto-save kept. D/web only.
  3. WEB OPEN ADDRESSES SKIP THE LOGIN PAGE (reproduced):
     root cause is server-side + client-side together --
     _profile() reports authed=true with NO session for any
     tokenless caller on an open address (/api/authstate
     sessionless_open), and checkAuth() minted a session and
     routed straight to the main page on first load. Fix is
     client-side (web PAGE): on first load a sessionless guest
     that has NOT manually connected this page session stays on
     the login page (remembered address still PREFILLS -- that
     was never the bug). The gate is passed only by the three
     manual guest-connect paths. Locked addresses untouched
     (their sessionless_open is false by definition); a guest
     holding a real session cookie from an earlier manual
     connect keeps the session (same as locked addresses).
"""
import ast
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import dropit as D  # noqa: E402
import dropit_convert as CV  # noqa: E402
from test_convert_round61 import _fixtures, _live_server, _inproc_teardown  # noqa: E402
from test_round69_web import (  # noqa: E402
    _canvas_box, _inproc_server, _launch, _make_pdf, _make_png,
    _open_editor)
from test_link_round34 import _Fwd  # noqa: E402
from test_link_round46 import _pc_page  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round72"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
PAGE = D.PAGE

CANON = ["Helvetica", "Arial", "Times New Roman", "Georgia",
         "Verdana", "Trebuchet MS", "Courier New"]


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


# ---------------------------------------------------------------- static

def test_version_is_3_1_14():
    assert D.VERSION == "3.1.14", D.VERSION
    assert 'VERSION = "3.1.14"' in SRC
    assert '#define MyAppVersion "3.1.14"' in open(
        os.path.join(os.path.dirname(__file__), "..", "version.iss"),
        encoding="utf-8").read()
    assert "filevers=(3, 1, 14, 0)" in open(
        os.path.join(os.path.dirname(__file__), "..",
                     "file_version_info.txt"),
        encoding="utf-8").read()
    print("VERSION: 3.1.14 (dropit.py + version.iss + "
          "file_version_info.txt)")


def test_page_valid():
    """Interpreted PAGE: scripts node-check, zero lone
    surrogates, UTF-8 encodes (AGENTS.md guardrail)."""
    page = _interpreted_page()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    for i, s in enumerate(scripts):
        open("/tmp/r72_script_%d.js" % i, "w",
             encoding="utf-8").write(s)
        r = subprocess.run(["node", "--check",
                            "/tmp/r72_script_%d.js" % i],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")
    print("PAGE-VALID: %d script blocks node-clean, no surrogates"
          % len(scripts))


def test_preview_onerow_static():
    """(1) static: the action row never wraps; buttons share
    one row and shrink (flex:1 1 0, min-width:0); the v3.1.13
    wrap + 150px basis are gone. Loading buttons are the same
    .pvact class, so the rule covers both states. Cancel kept."""
    m = re.search(r"\.previewbox \.pvacts \{(.*?)\}", PAGE, re.S)
    assert m and "flex-wrap:nowrap" in m.group(1), m
    assert "flex-wrap:wrap" not in m.group(1), m
    m2 = re.search(r"\.previewbox \.pvact \{(.*?)\}", PAGE, re.S)
    assert m2 and "flex:1 1 0" in m2.group(1), m2.group(1)
    assert "flex:1 1 150px" not in m2.group(1), m2.group(1)
    assert "min-width:0" in m2.group(1), m2.group(1)
    assert ".pvact span:not(.aiload)" in PAGE
    # loading state reuses the same class (addLoading)
    assert 'b.className = "pvact " + cls' in PAGE
    assert 'b.dataset.loading = "1"' in PAGE
    # Cancel untouched
    assert 'id="previewcancel"' in PAGE
    assert ".pvcancel" in PAGE
    # v3.1.14 (1) drive-by: a slow verdict for a closed preview
    # must not resolve against the next preview's shared row
    assert "let _pvCloseFn = null, _pvPushed = false, _pvGen = 0" \
        in PAGE
    assert "const _myGen = ++_pvGen" in PAGE
    assert PAGE.count("if(_myGen !== _pvGen) return;") >= 3
    assert "if(_myGen === _pvGen) _actsSettled();" in PAGE
    print("PREVIEW-ONEROW-STATIC: .pvacts nowrap, .pvact "
          "flex:1 1 0 min-width:0, loading reuses .pvact, "
          "Cancel kept")


def test_editor_redesign_static():
    """(2) static: header title + icon + inline Undo/Redo,
    'Add text', floating pill, 7 fonts, light mode, bold kept."""
    # header: title span with icon + undo/redo on the same row
    assert 'class="peheadtitle"' in PAGE
    assert 'class="peheadundo"' in PAGE
    assert 'class="pehbtn" id="peundo"' in PAGE
    assert 'class="pehbtn" id="peredo"' in PAGE
    assert ".pehead .peheadtitle" in PAGE
    assert ".pehead #peundo" in PAGE and ".pehead #peredo" in PAGE
    # the mockup icon: a document svg wired into the title
    assert "_tic.pdfdoc" in PAGE
    assert 'class="peheadtitle">' in PAGE
    # header title is smaller (text-sm / ~17px), not the old 15px/800
    m = re.search(r"\.pebox \.pehead \{(.*?)\}", PAGE, re.S)
    assert m and "font-size:14px" in m.group(1), m
    assert "font-weight:700" in m.group(1), m
    # Undo/Redo are GONE from the toolbar grid (no row 2)
    assert ".petoolsgrid #peundo" not in PAGE
    assert ".petoolsgrid #peredo" not in PAGE
    assert ".pepagezoom" not in PAGE
    # rename: no 'Save edit' left anywhere in the served page
    assert "Save edit" not in PAGE
    assert 'id="petextadd" type="button">Add text</button>' in PAGE
    assert PAGE.count('textContent = "Add text"') >= 5
    # floating pill: one pill, all six controls, above footer
    assert 'class="pefloatpill"' in PAGE
    assert ".pefloatpill" in PAGE
    for _id in ("peprev", "pepagelbl", "penext",
                "pezoomout", "pezoomlbl", "pezoomin"):
        assert 'id="%s"' % _id in PAGE, _id
    assert 'class="pepillbtn" id="peprev"' in PAGE
    assert 'class="pepillbtn" id="pezoomin"' in PAGE
    assert '<span class="pepillsep"></span>' in PAGE
    # pill is absolutely positioned above the footer, and the
    # viewport keeps bottom padding so content never hides
    mp = re.search(r"\.pefloatpill \{(.*?)\}", PAGE, re.S)
    assert mp and "position:absolute" in mp.group(1), mp
    assert "bottom:12px" in mp.group(1), mp.group(1)
    assert "backdrop-filter:blur(8px)" in mp.group(1), mp.group(1)
    mpp = re.search(r"\.pepage \{(.*?)\}", PAGE, re.S)
    assert mpp and "padding:20px 24px 76px" in mpp.group(1), mpp
    # light mode exists for the pill (mockup was dark-only)
    assert "html.light .pefloatpill" in PAGE
    assert "rgba(255,255,255,.92)" in PAGE
    # 7 canonical fonts still in the dropdown
    mfo = re.search(r'id="petextfont".*?</select>', PAGE, re.S)
    assert mfo, "font dropdown not found"
    for f in CANON:
        assert ">%s</option>" % f in mfo.group(0), f
    # bold 400/800 NOT regressed
    mb = re.search(r"\.peannot \{(.*?)\}", PAGE, re.S)
    assert mb and "font-weight:400" in mb.group(1), mb
    assert 'if(a.bold) d.style.fontWeight = "800"' in PAGE
    # the 5 mode tabs + footer survive
    for t in ("text", "highlight", "draw", "erase"):
        assert 'data-tool="%s"' % t in PAGE, t
    assert 'id="peeditpages"' in PAGE
    assert 'id="peclear"' in PAGE and 'id="pecancel"' in PAGE
    assert 'id="peapply"' in PAGE
    print("EDITOR-STATIC: header title+icon+inline Undo/Redo, "
          "'Add text', floating pill, 7 fonts, light pill, "
          "bold 400/800, 5 tabs + footer kept")


def test_login_gate_static():
    """(3) static: first-load gate for sessionless open guests
    (mint + routing both gated on a manual connect in this
    page session); prefill untouched; locked flow untouched."""
    # gate flag set in exactly the three manual guest-connect
    # paths (page-1 Connect, mobile Connect, lock-card Connect)
    assert PAGE.count("window._guestLoginGatePassed = true") == 3, \
        PAGE.count("window._guestLoginGatePassed = true")
    # the mint requires the gate
    mm = re.search(
        r"if\(st\.sessionless_open && st\.address_name(.*?)\{",
        PAGE, re.S)
    assert mm and "window._guestLoginGatePassed" in mm.group(1), mm
    # routing: sessionless + no manual connect -> login page
    assert "if(!st.host && st.sessionless_open && " \
        "!window._guestLoginGatePassed){ showGuestLogin(); }" in PAGE
    # prefill still happens on the login page
    assert "mostUsedAddress()" in PAGE
    assert "if(lk && !lk.value){ const mu = mostUsedAddress(); " \
        "if(mu) lk.value = mu; }" in PAGE
    # locked addresses: sessionless_open is false by definition
    # (server) -- the gate never fires for them
    assert '"sessionless_open": bool(' in SRC
    assert "not _address_locked(cfg)" in SRC
    # disconnect behaviour kept: _userDisconnected still routes
    # to the login page right after the gate branch
    assert "else if(window._userDisconnected && !st.host)" in PAGE
    print("LOGIN-GATE-STATIC: mint + routing gated on manual "
          "connect (3 sites); prefill kept; locked untouched")


# ---------------------------------------------------------------- live: 1

def test_preview_onerow_live(tmp_path):
    """(1) live: MID-LOADING (spinners) on a NARROW portrait
    preview and LOADED on a PDF preview -- Convert /
    Transcribe (/ Translate) sit on ONE row (equal tops),
    inside the box. Same slow-verdict trick as round 71."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    import dropit_ai
    _orig_eligible = dropit_ai.ai_eligible

    def _slow_eligible(*a, **k):
        import time as _t
        _t.sleep(2.5)
        return _orig_eligible(*a, **k)

    dropit_ai.ai_eligible = _slow_eligible
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _make_png(os.path.join(folder, "portrait.png"),
                  color=(30, 120, 200), size=(400, 1000))
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_selector(
                    "#files .frow[data-frow='portrait.png']",
                    timeout=10000)

                def _measure():
                    return pg.evaluate("""() => {
                      const box = document.querySelector(
                        '.previewbox').getBoundingClientRect();
                      const rows = [];
                      document.querySelectorAll(
                        '#previewacts .pvact').forEach(b => {
                        const r = b.getBoundingClientRect();
                        rows.push({cls: b.className,
                          top: Math.round(r.top),
                          left: Math.round(r.left - box.left),
                          right: Math.round(box.right - r.right),
                          w: Math.round(r.width)});
                      });
                      return {boxW: Math.round(box.width),
                        btns: rows};
                    }""")

                def _spinners():
                    return pg.evaluate("""() => {
                      const row = document.querySelector(
                        '#previewacts');
                      return row ? row.querySelectorAll(
                        '.aiload').length : -1;
                    }""")

                pg.click("#files .frow[data-frow='portrait.png'] "
                         ".fname")
                pg.wait_for_selector("#previewacts .pvact",
                                     timeout=5000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector("
                    "'#previewbody img'); return i && i.complete "
                    "&& i.naturalWidth > 0; }", timeout=10000)
                pg.wait_for_timeout(300)
                loading = _spinners()
                assert loading >= 2, \
                    "expected loading spinners mid-load, got %s" % loading
                m = _measure()
                assert m["boxW"] < 420, m  # narrow fit box: the bug case
                assert len(m["btns"]) == 3, m
                tops = {b["top"] for b in m["btns"]}
                assert len(tops) == 1, \
                    "loading buttons must share one row: %s" % (m,)
                for b in m["btns"]:
                    assert b["left"] >= -1 and b["right"] >= -1, (m, b)
                pg.screenshot(path=os.path.join(
                    PROOF, "01-preview-loading-portrait-onerow.png"))
                print("PREVIEW-LOADING: box %d wide, 3 buttons one "
                      "row (top %s), %d spinners"
                      % (m["boxW"], tops, loading))
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(600)
                # PDF preview, verdict settled: loaded state, one row
                pg.click("#files .frow[data-frow='doc.pdf'] .fname")
                pg.wait_for_selector("#previewacts .pvact",
                                     timeout=5000)
                pg.wait_for_function(
                    "() => !document.querySelector("
                    "'#previewacts .aiload')", timeout=15000)
                pg.wait_for_timeout(400)
                m2 = _measure()
                assert len(m2["btns"]) >= 2, m2
                tops2 = {b["top"] for b in m2["btns"]}
                assert len(tops2) == 1, \
                    "loaded buttons must share one row: %s" % (m2,)
                for b in m2["btns"]:
                    assert b["left"] >= -1 and b["right"] >= -1, (m2, b)
                pg.screenshot(path=os.path.join(
                    PROOF, "02-preview-loaded-pdf-onerow.png"))
                print("PREVIEW-LOADED: box %d wide, %d buttons one "
                      "row (top %s)"
                      % (m2["boxW"], len(m2["btns"]), tops2))
            finally:
                browser.close()
    finally:
        dropit_ai.ai_eligible = _orig_eligible
        _inproc_teardown(client, srv, old_home)


# ---------------------------------------------------------------- live: 2

def test_editor_redesign_live(tmp_path):
    """(2) live: redesigned editor -- header (small title +
    icon + Undo/Redo on the same row), 'Add text', floating
    pill centred above the footer, pill controls work, 7
    fonts, dark AND light mode."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r72edit"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "r72edit")
        os.makedirs(folder, exist_ok=True)
        _fixtures(folder)
        _make_pdf(folder, "fourpages.pdf", 4, "EDIT PAGE")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = _launch(pw)
            try:
                ctx = browser.new_context(
                    viewport={"width": 1280, "height": 900})
                pg = ctx.new_page()
                _open_editor(pg, port)

                def _layout():
                    return pg.evaluate("""() => {
                      const q = (s) => document.querySelector(s);
                      const r = (el) => { const b = el.getBoundingClientRect();
                        return {top: Math.round(b.top), left: Math.round(b.left),
                          right: Math.round(b.right), bottom: Math.round(b.bottom),
                          w: Math.round(b.width), h: Math.round(b.height)}; };
                      const head = q('.pehead'), title = q('.peheadtitle'),
                        undo = q('#peundo'), redo = q('#peredo'),
                        pill = q('.pefloatpill'), foot = q('.pefoot'),
                        box = q('.pebox'), add = q('#petextadd');
                      const cs = getComputedStyle(title);
                      return {
                        titleFont: cs.fontSize, titleWeight: cs.fontWeight,
                        titleText: title.textContent.trim(),
                        titleIcon: !!title.querySelector('svg'),
                        head: r(head), titleBox: r(title),
                        undo: r(undo), redo: r(redo),
                        undoDisabled: undo.disabled, redoDisabled: redo.disabled,
                        addText: add.textContent.trim(),
                        pill: r(pill), pillBg: getComputedStyle(pill).backgroundColor,
                        footTop: Math.round(foot.getBoundingClientRect().top),
                        boxW: Math.round(box.getBoundingClientRect().width),
                        boxLeft: Math.round(box.getBoundingClientRect().left),
                        pillLabel: q('#pepagelbl').textContent,
                        zoomLabel: q('#pezoomlbl').textContent,
                        fonts: [...q('#petextfont').options].map(o => o.textContent),
                        tools: [...document.querySelectorAll('.petool[data-tool]')].map(b => b.textContent.trim()),
                        editPages: (q('#peeditpages') || {}).textContent ? q('#peeditpages').textContent.trim() : null,
                        pillInTools: !!q('.petools .pefloatpill'),
                        undoInTools: !!q('.petools #peundo'),
                      };
                    }""")

                lay = _layout()
                # header: title ~14-17px bold, icon, Undo/Redo same row
                assert lay["titleFont"] in ("14px", "17px"), lay
                assert int(lay["titleWeight"]) >= 700, lay
                assert lay["titleIcon"], lay
                assert lay["titleText"].startswith("Edit PDF"), lay
                assert abs(lay["undo"]["top"] - lay["titleBox"]["top"]) <= 8, lay
                assert abs(lay["redo"]["top"] - lay["titleBox"]["top"]) <= 8, lay
                assert lay["redo"]["left"] > lay["undo"]["right"], lay
                assert lay["undo"]["right"] <= lay["head"]["right"] + 1, lay
                assert lay["undoDisabled"] and lay["redoDisabled"], lay
                assert not lay["undoInTools"], lay
                # Add text
                assert lay["addText"] == "Add text", lay
                # pill: centred, above the footer, inside the box
                assert not lay["pillInTools"], lay
                assert lay["pillLabel"] == "Page 1 of 4", lay
                assert lay["zoomLabel"] == "100%", lay
                assert lay["pill"]["bottom"] <= lay["footTop"] + 1, lay
                assert lay["pill"]["bottom"] > lay["footTop"] - 60, lay
                pill_cx = (lay["pill"]["left"] + lay["pill"]["right"]) / 2
                assert abs(pill_cx - (lay["boxLeft"] + lay["boxW"] / 2)) <= 30, lay
                assert lay["fonts"] == CANON, lay
                assert lay["tools"] == ["Text", "Highlight", "Draw",
                                        "Erase"], lay
                assert lay["editPages"] == "Edit Pages", lay
                # pill controls work: Next + Zoom +
                pg.click("#penext")
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl')"
                    ".textContent === 'Page 2 of 4'", timeout=5000)
                pg.click("#pezoomin")
                pg.wait_for_function(
                    "() => document.querySelector('#pezoomlbl')"
                    ".textContent === '125%'", timeout=5000)
                pg.click("#peprev")
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl')"
                    ".textContent === 'Page 1 of 4'", timeout=5000)
                pg.screenshot(path=os.path.join(
                    PROOF, "03-editor-dark.png"))
                print("EDITOR-DARK: title %s/%s icon=%s, Undo/Redo "
                      "header row, Add text, pill %s above footer, "
                      "Next/Zoom work, fonts=%d"
                      % (lay["titleFont"], lay["titleWeight"],
                         lay["titleIcon"], lay["pillBg"],
                         len(lay["fonts"])))
                # light mode: same layout, light pill
                pg.evaluate("() => document.documentElement.classList"
                            ".add('light')")
                pg.wait_for_timeout(400)
                lay_l = _layout()
                assert lay_l["addText"] == "Add text", lay_l
                assert lay_l["pillLabel"] == "Page 1 of 4", lay_l
                assert "255, 255, 255" in lay_l["pillBg"], lay_l
                assert lay_l["pill"]["bottom"] <= lay_l["footTop"] + 1, lay_l
                pg.screenshot(path=os.path.join(
                    PROOF, "04-editor-light.png"))
                print("EDITOR-LIGHT: pill bg %s, layout holds, "
                      "Add text + Page 1 of 4 kept"
                      % lay_l["pillBg"])
                ctx.close()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


# ---------------------------------------------------------------- live: 3

def _guest_page(pw, port, seed_link=None):
    """Fresh guest browser via the 127.0.0.3 forwarder (server
    sees a non-loopback source, i.e. a real guest, not the
    loopback host). Optionally seeds the remembered-address
    history so the login field prefills."""
    fwd = _Fwd(port)
    browser = _launch(pw)
    ctx = browser.new_context(viewport={"width": 1280, "height": 800})
    if seed_link:
        ctx.add_init_script(
            "try { localStorage.setItem('drop_link_use', "
            "JSON.stringify({'%s': 5})); } catch(e){}" % seed_link)
    pg = ctx.new_page()
    return browser, ctx, pg, fwd


def test_open_address_login_live(tmp_path):
    """(3) live, REPRO + FIX: fresh guest on an OPEN address
    sees the login page (address prefilled, NOT auto-entered)
    and no /api/connect is issued before the guest taps
    Connect; tapping Connect then enters the main page."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r72open"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "r72open")
        os.makedirs(folder, exist_ok=True)
        _fixtures(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, ctx, pg, fwd = _guest_page(pw, port, "r72open")
            try:
                connects = {"n": 0}

                def _on_req(req):
                    if req.method == "POST" \
                            and req.url.endswith("/api/connect"):
                        connects["n"] += 1

                pg.on("request", _on_req)
                pg.goto("http://127.0.0.3:%d/" % fwd.port)
                pg.wait_for_selector("#guestlogin.open", timeout=10000)
                pg.wait_for_timeout(2500)
                state = pg.evaluate("""() => ({
                  loginOpen: document.querySelector('#guestlogin').classList.contains('open'),
                  boardHidden: getComputedStyle(document.querySelector('.board')).display === 'none',
                  linkVal: document.querySelector('#gloginlink').value,
                  pwDisabled: document.querySelector('#gloginpw').disabled,
                  pwNote: document.querySelector('#gloginpwstate').textContent,
                  authed: (typeof AUTH !== 'undefined') ? !!AUTH.authed : null,
                  sessionless: (typeof AUTH !== 'undefined') ? !!AUTH.sessionless_open : null,
                  gatePassed: !!window._guestLoginGatePassed,
                })""")
                assert state["loginOpen"], state
                assert state["boardHidden"], state
                assert state["linkVal"] == "r72open", state  # prefill kept
                assert state["pwDisabled"], state  # open: no password
                assert "No password set for this address" in \
                    state["pwNote"], state
                assert connects["n"] == 0, \
                    "no /api/connect before the guest acts, got %d" \
                    % connects["n"]
                assert state["gatePassed"] is False, state
                pg.screenshot(path=os.path.join(
                    PROOF, "05-login-open-prefilled.png"))
                print("LOGIN-OPEN: login shown, address prefilled "
                      "'%s', pw disabled + open note, %d connects "
                      "pre-click, gatePassed=%s"
                      % (state["linkVal"], connects["n"],
                         state["gatePassed"]))
                # manual Connect enters the main page
                pg.click("#gloginbtn")
                pg.wait_for_function(
                    "() => !document.querySelector('#guestlogin')"
                    ".classList.contains('open')", timeout=10000)
                pg.wait_for_timeout(800)
                assert connects["n"] == 1, connects
                assert pg.evaluate(
                    "() => getComputedStyle(document.querySelector"
                    "('.board')).display") != "none"
                pg.screenshot(path=os.path.join(
                    PROOF, "06-login-open-after-connect.png"))
                print("LOGIN-OPEN-CONNECT: Connect tapped -> main "
                      "page, %d /api/connect total" % connects["n"])
                ctx.close()
            finally:
                browser.close()
                fwd.stop.set()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_locked_address_login_live(tmp_path):
    """(3) locked flow UNCHANGED: fresh guest on a locked
    address sees the login page with the password field
    ENABLED; a wrong password fails, the right one connects."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r72locked",
                                 "password": "pw123456"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "r72locked")
        os.makedirs(folder, exist_ok=True)
        _fixtures(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, ctx, pg, fwd = _guest_page(pw, port, "r72locked")
            try:
                pg.goto("http://127.0.0.3:%d/" % fwd.port)
                pg.wait_for_selector("#guestlogin.open", timeout=10000)
                pg.wait_for_timeout(2000)
                state = pg.evaluate("""() => ({
                  linkVal: document.querySelector('#gloginlink').value,
                  pwDisabled: document.querySelector('#gloginpw').disabled,
                })""")
                assert state["linkVal"] == "r72locked", state
                assert state["pwDisabled"] is False, state  # locked: pw asked
                pg.screenshot(path=os.path.join(
                    PROOF, "07-login-locked.png"))
                # wrong password: stays on the login page, with
                # the failure popup up (it stays until closed)
                pg.fill("#gloginpw", "wrongpw")
                pg.click("#gloginbtn")
                pg.wait_for_selector("#connpop.open", timeout=10000)
                pg.wait_for_timeout(500)
                assert pg.query_selector("#guestlogin.open"), \
                    "wrong password must not enter"
                assert "Incorrect password" in \
                    pg.inner_text("#gloginerr"), pg.inner_text("#gloginerr")
                pg.click("#connclose")
                pg.wait_for_function(
                    "() => !document.querySelector('#connpop.open')",
                    timeout=5000)
                # right password: enters
                pg.fill("#gloginpw", "pw123456")
                pg.click("#gloginbtn")
                pg.wait_for_function(
                    "() => !document.querySelector('#guestlogin')"
                    ".classList.contains('open')", timeout=10000)
                print("LOGIN-LOCKED: prefilled, pw enabled, wrong "
                      "pw refused, right pw entered")
                ctx.close()
            finally:
                browser.close()
                fwd.stop.set()
    finally:
        _inproc_teardown(client, srv, old_home)
