"""Drop v3.1.16 -- WEB/DESKTOP track (round 74).

THE ITEM -- narrow-image preview too wide: in 3.1.15 the fit
preview got min-width:min(1200px,94vw) + min-height
calc(92vh - 32px) (.fitpic/.fitvid .previewbox), so a narrow
portrait (Essef's screenshot: portrait.png, a thin blue strip)
sat in a huge empty window. FIX: the window sizes to the
CONTENT again. Sizing rule (implemented in JS, the layer that
already sized the box from the fit size; the CSS minimums
that fought it are gone):

  box width = max(media display width, action-row width)
              + 56px chrome, capped at min(1400px, 96vw)

so a narrow portrait gets a window just wide enough for its
image and its full-label buttons, and wide images keep their
fit size (the image display is unchanged; only the forced
1200px floor is gone). The buttons KEEP their full labels in
one row -- the window never shrinks below what the button
row needs (the loading row, spinners included, is the widest
state, and the width is re-fit once the verdicts settle, so
the loaded state hugs tighter still). The 3.1.15 opacity
increase and the format badge (beside the file size) are
UNTOUCHED. No tunneling touched.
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
from test_convert_round61 import _fixtures, _live_server, _inproc_teardown  # noqa: E402
from test_round69_web import _launch, _make_pdf, _make_png  # noqa: E402
from test_round73 import _r73_files  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round74"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
PAGE = D.PAGE


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


def _make_portrait_mp4(path):
    """Portrait video (480x640, 2s, with audio) for the fitvid
    hug check -- same ffmpeg pattern as _fixtures."""
    subprocess.run(["ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-i",
                    "testsrc=size=480x640:rate=30:duration=2",
                    "-f", "lavfi", "-i",
                    "sine=frequency=440:duration=2",
                    "-c:v", "libx264", "-crf", "18",
                    "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-shortest", path], check=True)
    return path


def _r74_files(folder):
    _r73_files(folder)
    _make_portrait_mp4(os.path.join(folder, "portrait.mp4"))


# ---------------------------------------------------------------- static

def test_version_is_3_1_16():
    assert D.VERSION == "3.1.16", D.VERSION
    assert 'VERSION = "3.1.16"' in SRC
    assert '#define MyAppVersion "3.1.16"' in open(
        os.path.join(os.path.dirname(__file__), "..", "version.iss"),
        encoding="utf-8").read()
    vi = open(os.path.join(os.path.dirname(__file__), "..",
                           "file_version_info.txt"),
              encoding="utf-8").read()
    assert "filevers=(3, 1, 16, 0)" in vi
    assert "prodvers=(3, 1, 16, 0)" in vi
    assert "u'3.1.16'" in vi
    print("VERSION: 3.1.16 (dropit.py + version.iss + "
          "file_version_info.txt)")


def test_page_valid():
    """Interpreted PAGE: scripts node-check, zero lone
    surrogates, UTF-8 encodes (AGENTS.md guardrail)."""
    page = _interpreted_page()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    for i, s in enumerate(scripts):
        open("/tmp/r74_script_%d.js" % i, "w",
             encoding="utf-8").write(s)
        r = subprocess.run(["node", "--check",
                            "/tmp/r74_script_%d.js" % i],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")
    print("PAGE-VALID: %d script blocks node-clean, no surrogates"
          % len(scripts))


def test_hug_static():
    """Static: the 3.1.15 forced-large minimums are GONE from
    the live fitpic/fitvid rules (and the frameless variant);
    the sizing rule lives in JS (_fitBoxW): max(media width,
    action-row width) + 56 chrome, capped at the current
    maximum; the image/video fit sizing itself is unchanged."""
    for cls in ("fitpic", "fitvid"):
        mb = re.search(r"\.previewpop\.%s \.previewbox \{(.*?)\}"
                       % cls, PAGE, re.S)
        assert mb, cls
        assert "min-width" not in mb.group(1), (cls, mb.group(1))
        assert "min-height" not in mb.group(1), (cls, mb.group(1))
        assert "width:auto" in mb.group(1), (cls, mb.group(1))
        assert "max-width:min(1400px,96vw)" in mb.group(1), \
            (cls, mb.group(1))
        # opacity untouched (3.1.15 values)
        assert "background:rgba(18,23,42,.97)" in mb.group(1), \
            (cls, mb.group(1))
        ml = re.search(r"html\.light \.previewpop\.%s "
                       r"\.previewbox \{(.*?)\}" % cls, PAGE, re.S)
        assert ml and "background:rgba(255,255,255,.98)" in \
            ml.group(1), (cls, ml)
        mo = re.search(r"\.previewpop\.%s \{(.*?)\}" % cls, PAGE,
                        re.S)
        assert mo and "background:rgba(3,5,10,.65)" in \
            mo.group(1), (cls, mo)
    # the old minimums survive NOWHERE as live CSS (only in
    # history comments, which use the no-colon wording)
    assert "min-height:calc(92vh - 32px)" not in PAGE
    assert "min-height:calc(92vh - 76px)" not in PAGE
    assert "min-width:min(1200px,94vw)" not in PAGE
    # JS sizing rule: max(media, row) + 56, capped at the max
    assert "const _fitBoxW = (mediaW) => {" in PAGE
    m = re.search(r"const _fitBoxW = \(mediaW\) => \{(.*?)\};",
                  PAGE, re.S)
    assert m, "_fitBoxW body not found"
    assert "acts.children" in m.group(1), m.group(1)
    assert "getBoundingClientRect().width" in m.group(1), \
        m.group(1)
    assert "Math.max(mediaW + 56, actsW + 56)" in m.group(1), \
        m.group(1)
    assert "Math.min(1400, window.innerWidth * 0.96)" in \
        m.group(1), m.group(1)
    # used by both media branches + both settle re-fits; the
    # old direct assignments are gone
    assert "if(box) box.style.width = _fitBoxW(fitW)" in PAGE
    assert "if(box) box.style.width = _fitBoxW(w)" in PAGE
    assert "box.style.width = _fitBoxW(iw)" in PAGE
    assert "box.style.width = _fitBoxW(vw)" in PAGE
    assert "box.style.width = Math.min(fitW + 56" not in PAGE
    assert "box.style.width = Math.min(w + 56" not in PAGE
    # image/video fit sizing itself unchanged (contained/fit,
    # same scale caps, same chrome allowance)
    assert "img.style.width = fitW" in PAGE
    assert "vid.style.width = w" in PAGE
    assert "object-fit:contain" in PAGE
    assert "Math.min(availW / natW, availH / natH, 2)" in PAGE
    assert "Math.min(availW / vw, availH / vh, 1.5)" in PAGE
    print("HUG-STATIC: fitpic/fitvid have no min-width/"
          "min-height (frameless variant gone too); JS "
          "_fitBoxW = max(media, row) + 56, cap min(1400, "
          "96vw), used by pic + vid + both re-fits; fit "
          "sizing + opacity unchanged")


def test_unchanged_static():
    """Spot-checks: 3.1.15 items that must NOT have moved --
    standard overlay .78, buttons never truncate, badge
    beside the file size."""
    m = re.search(r"\.previewpop \{(.*?)\}", PAGE, re.S)
    assert m and "background:rgba(3,5,10,.78)" in m.group(1), m
    m2 = re.search(r"\.previewbox \.pvact \{(.*?)\}", PAGE, re.S)
    assert m2 and "flex:none" in m2.group(1), m2
    assert "flex:1 1 0" not in m2.group(1), m2.group(1)
    m3 = re.search(
        r"\.previewbox \.pvact span:not\(\.aiload\) \{(.*?)\}",
        PAGE, re.S)
    assert m3 and "white-space:nowrap" in m3.group(1), m3
    assert "text-overflow:ellipsis" not in m3.group(1), m3
    assert '<span id="previewsize"></span><span class="pvbadge" ' \
        'id="previewbadge"></span>' in PAGE
    assert 'if(_pvbadge) _pvbadge.innerHTML = pvBadgeFor(name);' \
        in PAGE
    print("UNCHANGED-STATIC: std overlay .78, buttons "
          "flex:none + nowrap labels, badge in .pvsub beside "
          "the size")


# ---------------------------------------------------------------- live

def _measure(pg):
    """Box + media + row geometry for the open preview."""
    return pg.evaluate("""() => {
      const box = document.querySelector('.previewbox');
      const pop = document.querySelector('#previewpop');
      const br = box.getBoundingClientRect();
      const img = document.querySelector('#previewbody img');
      const vid = document.querySelector('#previewbody video');
      const media = img || vid;
      const mr = media ? media.getBoundingClientRect() : null;
      const acts = document.querySelector('#previewacts');
      // row width = the BUTTONS (rect widths + gaps), not the
      // row element -- it is a block-level flex container,
      // so its scrollWidth is just the box content width
      const gap = acts ? (parseFloat(getComputedStyle(acts).gap) || 0) : 0;
      const rowW = acts ? [...acts.children].reduce(
        (w, b) => w + b.getBoundingClientRect().width, 0)
        + gap * Math.max(0, acts.children.length - 1) : 0;
      const btns = [...document.querySelectorAll(
        '#previewacts .pvact')].map(b => {
        const r = b.getBoundingClientRect();
        const span = b.querySelector('span:not(.aiload)');
        return {cls: b.className, label: span ? span.textContent : '',
          top: Math.round(r.top), left: Math.round(r.left - br.left),
          right: Math.round(br.right - r.right),
          w: Math.round(r.width),
          scrollW: b.scrollWidth, clientW: b.clientWidth,
          clipped: span ? span.scrollWidth > span.clientWidth + 1 : null,
          loading: !!b.querySelector('.aiload')};
      });
      const badge = document.querySelector('#previewbadge');
      const sizeEl = document.querySelector('#previewsize');
      const cs = getComputedStyle(pop);
      const bcs = getComputedStyle(box);
      return {
        vw: window.innerWidth, vh: window.innerHeight,
        boxW: Math.round(br.width), boxH: Math.round(br.height),
        boxLeft: Math.round(br.left), boxTop: Math.round(br.top),
        overlayBg: cs.backgroundColor, boxBg: bcs.backgroundColor,
        mediaW: mr ? Math.round(mr.width) : null,
        mediaH: mr ? Math.round(mr.height) : null,
        mediaLeft: mr ? Math.round(mr.left - br.left) : null,
        mediaRight: mr ? Math.round(br.right - mr.right) : null,
        rowW: Math.round(rowW),
        btns: btns,
        badgeText: badge ? badge.textContent.trim() : null,
        badgeInSub: !!(document.querySelector('#previewsub') || {})
          .contains && document.querySelector('#previewsub')
          .contains(badge),
        sizeText: sizeEl ? sizeEl.textContent : null,
        titleText: (document.querySelector('#previewtitle') || {})
          .textContent || null,
      };
    }""")


def _assert_full_labels(m, where):
    """Every action button shows its FULL label, on one row,
    inside the box, never clipped, never '…'."""
    assert m["btns"], "no action buttons in %s: %s" % (where, m)
    tops = {b["top"] for b in m["btns"]}
    assert len(tops) == 1, \
        "buttons must share one row in %s: %s" % (where, m)
    for b in m["btns"]:
        assert b["label"] in ("Convert", "Transcribe",
                              "Translate"), (where, b)
        assert "…" not in b["label"], (where, b)
        assert b["scrollW"] <= b["clientW"] + 1, \
            "button overflows its own box in %s: %s" % (where, b)
        assert b["clipped"] is False, \
            "label clipped in %s: %s" % (where, b)
        assert b["left"] >= -1 and b["right"] >= -1, \
            "button outside preview box in %s: %s" % (where, b)


def _assert_hugs(m, where):
    """The window hugs the media: its width is the content
    width (media + 56 chrome, or the button row + 56 --
    whichever is wider), NOT the old near-full-window box;
    the media sits centred with no big empty sides."""
    assert m["mediaW"], "no media in %s: %s" % (where, m)
    expect = max(m["mediaW"] + 56, m["rowW"] + 56)
    assert abs(m["boxW"] - expect) <= 12, \
        "box %d, want ~%d (media %d + 56, row %d + 56) in %s" % (
            m["boxW"], expect, m["mediaW"], m["rowW"], where)
    assert m["boxW"] < 0.6 * m["vw"], \
        "box still near-full-window in %s: %s" % (where, m)
    # no big empty sides: the box is the content width (the
    # equality above), so each side's slack is at most the
    # button-row floor, and the media sits centred
    assert abs(m["mediaLeft"] - m["mediaRight"]) <= 12, \
        "media off-centre in %s: %s" % (where, m)


def _open_preview(pg, name):
    pg.click("#files .frow[data-frow='%s'] .fname" % name)
    pg.wait_for_selector("#previewpop.open", timeout=10000)


def _close_preview(pg):
    pg.keyboard.press("Escape")
    pg.wait_for_function(
        "() => !document.querySelector('#previewpop.open')",
        timeout=5000)
    pg.wait_for_timeout(300)


def test_narrow_portrait_loading_live(tmp_path):
    """Live, LOADING: narrow portrait (400x1000) mid-load --
    3 loading buttons (spinners) full labels one row, window
    hugs (box = max(image, row) + 56, well under half the
    viewport -- 3.1.15 forced >=0.9*vw), opacity unchanged."""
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
        _r74_files(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_selector(
                    "#files .frow[data-frow='portrait.png']",
                    timeout=10000)
                _open_preview(pg, "portrait.png")
                pg.wait_for_selector("#previewacts .pvact",
                                     timeout=5000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector("
                    "'#previewbody img'); return i && i.complete "
                    "&& i.naturalWidth > 0; }", timeout=10000)
                pg.wait_for_timeout(300)
                spinners = pg.evaluate(
                    "() => document.querySelectorAll("
                    "'#previewacts .aiload').length")
                assert spinners >= 2, \
                    "expected loading spinners mid-load, got %s" \
                    % spinners
                m = _measure(pg)
                assert len(m["btns"]) == 3, m
                _assert_full_labels(m, "portrait loading")
                _assert_hugs(m, "portrait loading")
                # fit size itself unchanged: 400x1000 portrait
                # at 1280x800 frameless -> ~218 wide, ~544 tall
                assert 190 <= m["mediaW"] <= 250, m
                assert 500 <= m["mediaH"] <= 590, m
                # opacity unchanged from 3.1.15
                assert m["overlayBg"] == "rgba(3, 5, 10, 0.65)", m
                assert m["boxBg"] == "rgba(18, 23, 42, 0.97)", m
                assert m["badgeText"] == "PNG", m
                assert m["badgeInSub"], m
                pg.screenshot(path=os.path.join(
                    PROOF, "01-loading-portrait-hugging.png"))
                print("LOADING-PORTRAIT: box %dx%d (viewport "
                      "%dx%d), image %dx%d, row %d, 3 loading "
                      "buttons full labels one row, %d spinners, "
                      "badge PNG beside size"
                      % (m["boxW"], m["boxH"], m["vw"], m["vh"],
                         m["mediaW"], m["mediaH"], m["rowW"],
                         spinners))
                _close_preview(pg)
            finally:
                browser.close()
    finally:
        dropit_ai.ai_eligible = _orig_eligible
        _inproc_teardown(client, srv, old_home)


def test_narrow_portrait_loaded_live(tmp_path):
    """Live, LOADED: narrow portrait after the verdicts
    settle (Transcribe/Translate resolve away -- a PNG has
    no text -- leaving Convert) -- the width re-fits, so the
    box hugs the image itself (box ~ image + 56), buttons
    full labels one row, no big empty sides or height."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r74_files(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_selector(
                    "#files .frow[data-frow='portrait.png']",
                    timeout=10000)
                _open_preview(pg, "portrait.png")
                pg.wait_for_selector("#previewacts .pvact",
                                     timeout=5000)
                pg.wait_for_function(
                    "() => !document.querySelector("
                    "'#previewacts .aiload')", timeout=20000)
                pg.wait_for_timeout(400)
                m = _measure(pg)
                _assert_full_labels(m, "portrait loaded")
                _assert_hugs(m, "portrait loaded")
                # loaded: only Convert survives, so the box is
                # the image + chrome -- a thin window, not the
                # 1200px 3.1.15 box
                assert m["boxW"] - m["mediaW"] <= 120, m
                assert m["boxW"] < 0.4 * m["vw"], m
                # height hugs the content too (no forced tall box)
                assert m["boxH"] <= m["mediaH"] + 230, m
                assert m["badgeText"] == "PNG", m
                pg.screenshot(path=os.path.join(
                    PROOF, "02-loaded-portrait-hugging.png"))
                print("LOADED-PORTRAIT: box %dx%d, image %dx%d, "
                      "row %d, buttons %s, badge PNG beside size"
                      % (m["boxW"], m["boxH"], m["mediaW"],
                         m["mediaH"], m["rowW"],
                         [b["label"] for b in m["btns"]]))
                _close_preview(pg)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_wide_image_unchanged_live(tmp_path):
    """Live: WIDE image (1600x900) -- the image displays at
    the SAME fit size as 3.1.15 (~1045px wide); only the
    forced 1200px floor is gone, so the window hugs the
    image (+56 chrome) instead of adding empty sides.
    Buttons full labels, one row."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r74_files(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_selector(
                    "#files .frow[data-frow='wide.png']",
                    timeout=10000)
                _open_preview(pg, "wide.png")
                pg.wait_for_selector("#previewacts .pvact",
                                     timeout=5000)
                pg.wait_for_function(
                    "() => !document.querySelector("
                    "'#previewacts .aiload')", timeout=20000)
                pg.wait_for_timeout(400)
                m = _measure(pg)
                assert m["badgeText"] == "PNG", m
                _assert_full_labels(m, "wide loaded")
                # image fit size unchanged vs 3.1.15: 1600x900
                # at 1280x800 frameless -> s = min(1172/1600,
                # 544/900, 2) = 0.604 -> ~967 wide, ~544 tall
                assert 940 <= m["mediaW"] <= 990, m
                # window hugs it now (was forced to 1200)
                assert abs(m["boxW"] - (m["mediaW"] + 56)) <= 40, m
                assert m["boxW"] < 1200, m
                pg.screenshot(path=os.path.join(
                    PROOF, "03-loaded-wide.png"))
                print("LOADED-WIDE: box %d wide, image %d wide "
                      "(same fit size as 3.1.15), buttons %s"
                      % (m["boxW"], m["mediaW"],
                         [b["label"] for b in m["btns"]]))
                _close_preview(pg)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_portrait_video_hugging_live(tmp_path):
    """Live: PORTRAIT video (480x640) -- the fitvid branch
    uses the same rule: window hugs the video (+56 chrome
    or the button row, whichever is wider), buttons full
    labels one row, no near-full-window box."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r74_files(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_selector(
                    "#files .frow[data-frow='portrait.mp4']",
                    timeout=10000)
                _open_preview(pg, "portrait.mp4")
                pg.wait_for_function(
                    "() => { const v = document.querySelector("
                    "'#previewbody video'); return v && "
                    "v.videoWidth > 0; }", timeout=10000)
                pg.wait_for_function(
                    "() => !document.querySelector("
                    "'#previewacts .aiload')", timeout=20000)
                pg.wait_for_timeout(400)
                m = _measure(pg)
                assert m["badgeText"] == "MP4", m
                if m["btns"]:
                    _assert_full_labels(m, "portrait video loaded")
                _assert_hugs(m, "portrait video loaded")
                # 480x640 at 1280x800 frameless -> ~408 wide
                assert 370 <= m["mediaW"] <= 460, m
                pg.screenshot(path=os.path.join(
                    PROOF, "04-portrait-video-hugging.png"))
                print("PORTRAIT-VIDEO: box %dx%d, video %dx%d, "
                      "row %d, buttons %s"
                      % (m["boxW"], m["boxH"], m["mediaW"],
                         m["mediaH"], m["rowW"],
                         [b["label"] for b in m["btns"]]))
                _close_preview(pg)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_narrow_viewport_live(tmp_path):
    """Live at 390px wide: portrait loading -- the 96vw cap
    holds, full labels, one row, inside the box (the tight
    narrow-viewport sizing, not truncation)."""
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
        _r74_files(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = _launch(pw)
            try:
                ctx = browser.new_context(
                    viewport={"width": 390, "height": 844})
                pg = ctx.new_page()
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.wait_for_function(
                    "() => !document.querySelector('#guestlogin')"
                    ".classList.contains('open')", timeout=10000)
                # 390px is the mobile layout: one tab at a time,
                # Files hidden until its tab is tapped.
                pg.click('.mtab[data-tab="files"]')
                pg.wait_for_timeout(500)
                pg.wait_for_selector(
                    "#files .frow[data-frow='portrait.png']",
                    timeout=10000)
                _open_preview(pg, "portrait.png")
                pg.wait_for_selector("#previewacts .pvact",
                                     timeout=5000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector("
                    "'#previewbody img'); return i && i.complete "
                    "&& i.naturalWidth > 0; }", timeout=10000)
                pg.wait_for_timeout(300)
                m = _measure(pg)
                assert len(m["btns"]) == 3, m
                _assert_full_labels(m, "portrait 390px loading")
                assert m["boxW"] <= 0.96 * m["vw"] + 1, m
                assert m["boxW"] < 390, m
                pg.screenshot(path=os.path.join(
                    PROOF, "05-narrow-390-loading.png"))
                print("NARROW-390-LOADING: box %d wide (viewport "
                      "%d), image %d wide, 3 loading buttons full "
                      "labels one row"
                      % (m["boxW"], m["vw"], m["mediaW"]))
                _close_preview(pg)
                ctx.close()
            finally:
                browser.close()
    finally:
        dropit_ai.ai_eligible = _orig_eligible
        _inproc_teardown(client, srv, old_home)
