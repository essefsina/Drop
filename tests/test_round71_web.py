"""Drop v3.1.13 -- WEB/DESKTOP track (round 71).

  7.  D PDF EDITOR -- CLEAR EDITS LEAVES BLANK PAGE: Clear edits
      must fully revert page-structure edits (added pages removed,
      deleted pages restored, order restored, page count back to
      the original). Root cause: the Clear handler was the only
      st.actions reset that never called recalcPages(), so the
      label kept the rebuilt count and loadPage() asked the
      server for a page past the end of the original file (a 404
      that rendered as a blank leftover page).
  8.  PREVIEWER -- CANCEL BUTTON IS BACK (web/D): a Cancel button
      (NOT an X) in the preview row for ALL preview types and
      formats, alongside Escape / Back / tap-outside.
  9.  EDIT PAGES -- AUTO-SCROLL to the expanded pages when a
      multi-page file card is clicked open.
  11. D PREVIEWER -- LOADING BUTTONS OVERFLOW: the Convert /
      Transcribe / Translate row (spinners included) must stay
      inside the preview box at every width -- it now wraps and
      each button may shrink (label ellipsises) instead of
      forcing the row wider than the box.
  12. D SEARCH RESULTS -- NEW AI TOOLS (Sparkle) BUTTON: Search
      rows use the same openAiPopup as the file list (same
      gating rules), and the AI verdict / convert options are
      fetched ONCE per file per address and cached -- no
      re-fetch on a second search / second tap, no /api/aiocr
      re-run on tap any more.
  13. BOLD ON D -- INVESTIGATED: the editor preview rendered
      added text semi-bold BY DEFAULT (.peannot font-weight:600;
      bold only raised it to 800), so toggling B changed almost
      nothing visible -- that is a real code bug, fixed here
      (default 400, bold 800). The saved-PDF bold path itself
      is verified correct for all 7 canonical fonts (embedded
      faces carry the bold bit). The stale-frozen-exe hypothesis
      is NOT ruled out for Essef's PC: if he never re-ran
      build.bat after 3.1.12, his running exe predates the
      server fix -- he must re-run build.bat and check the
      in-app version reads 3.1.13.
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

PROOF = "/home/hatch/workspace/dropit-proof-round71"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
PAGE = D.PAGE

CANON = ["Helvetica", "Arial", "Times New Roman", "Georgia",
         "Verdana", "Trebuchet MS", "Courier New"]
CANON_WIRE = {"Helvetica": "helv", "Arial": "arial",
              "Times New Roman": "tnr", "Georgia": "georgia",
              "Verdana": "verdana", "Trebuchet MS": "trebuchet",
              "Courier New": "cour"}


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


def _slow_network(pg, latency_ms=1200):
    cdp = pg.context.new_cdp_session(pg)
    cdp.send("Network.enable")
    cdp.send("Network.emulateNetworkConditions", {
        "offline": False, "latency": latency_ms,
        "downloadThroughput": -1, "uploadThroughput": -1})
    return cdp


# ---------------------------------------------------------------- static

def test_version_is_3_1_13():
    assert D.VERSION == "3.1.13", D.VERSION
    assert 'VERSION = "3.1.13"' in SRC
    print("VERSION: 3.1.13")


def test_page_valid():
    """Interpreted PAGE: scripts node-check, zero lone
    surrogates, UTF-8 encodes (AGENTS.md guardrail)."""
    page = _interpreted_page()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    for i, s in enumerate(scripts):
        open("/tmp/r71_script_%d.js" % i, "w",
             encoding="utf-8").write(s)
        r = subprocess.run(["node", "--check",
                            "/tmp/r71_script_%d.js" % i],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")
    print("PAGE-VALID: %d script blocks node-clean, no surrogates"
          % len(scripts))


def test_clear_edits_calls_recalc_pages():
    """(7) static: the Clear handler resets the page model --
    and it is the only st.actions reset that used to skip it."""
    m = re.search(r'#peclear"\)\.onclick = \(\) => \{(.*?)\n  \};',
                  PAGE, re.S)
    assert m, "peclear handler not found"
    body = m.group(1)
    assert "st.actions = []" in body, body
    assert "recalcPages()" in body, body
    assert body.index("recalcPages()") < body.index("syncPreview()"), body
    # every other st.actions reset in the editor also recalcs
    assert PAGE.count("recalcPages()") >= 5
    print("CLEAR-EDITS-STATIC: handler clears + recalcPages + sync")


def test_preview_cancel_static():
    """(8) static: Cancel button (not an X) in the preview row,
    wired to the same close as Escape/Back/tap-outside."""
    assert 'id="previewcancel"' in PAGE
    assert "Cancel</button>" in PAGE
    assert ".pvcancel" in PAGE
    assert 'id="previewclose"' not in PAGE
    assert 'id="previewclose2"' not in PAGE
    assert '_pvcx.onclick = () => close()' in PAGE
    assert 'e.key === "Escape" && _pvCloseFn' in PAGE
    assert 'if(e.target === pop) close()' in PAGE
    print("PREVIEW-CANCEL-STATIC: #previewcancel wired to close(); "
          "no X; Escape/Back/tap-outside kept")


def test_preview_acts_wrap_static():
    """(11) static: the loading action row wraps and shrinks
    inside the box instead of overflowing it."""
    m = re.search(r"\.previewbox \.pvacts \{(.*?)\}", PAGE, re.S)
    assert m and "flex-wrap:wrap" in m.group(1), m
    m2 = re.search(r"\.previewbox \.pvact \{(.*?)\}", PAGE, re.S)
    assert m2 and "min-width:0" in m2.group(1), m2
    assert "flex:1 1 150px" in m2.group(1), m2.group(1)
    assert ".pvact span:not(.aiload)" in PAGE
    m3 = re.search(r"\.previewbox \.pvrow \{(.*?)\}", PAGE, re.S)
    assert m3 and "flex-wrap:wrap" in m3.group(1), m3
    print("PREVIEW-WRAP-STATIC: .pvacts wraps, .pvact shrinks "
          "(min-width:0, flex:1 1 0), .pvrow wraps")


def test_editpages_autoscroll_static():
    """(9) static: expanding a file card scrolls the grid to
    the expanded sub-view."""
    assert 'sub.scrollIntoView({behavior: "smooth", block: "nearest"})' \
        in PAGE
    assert 'grid.querySelector(".peesubgrid")' in PAGE
    print("AUTOSCROLL-STATIC: sub-grid scrollIntoView on expand")


def test_search_ai_popup_and_cache_static():
    """(12) static: Search rows open the shared AI popup (same
    rules as the file list); the verdict/options fetches go
    through the once-per-file cache; the old per-tap OCR call
    is gone from Search rows."""
    # cache helpers exist, keyed per address (aiKey)
    assert "function aiFileInfoCached(name)" in PAGE
    assert "function convOptionsCached(name)" in PAGE
    assert "_aiInfoCache" in PAGE and "_convOptsCache" in PAGE
    # exactly one direct fetch of the AI verdict -- inside the
    # cached helper, nowhere else
    assert PAGE.count('getJSON("/api/aifileinfo?name="') == 1, \
        PAGE.count('getJSON("/api/aifileinfo?name="')
    # convert/options has TWO direct fetches: the cached helper
    # (AI popup + preview) and the merge builder's addFile,
    # which only reads the page count for the merge list -- a
    # different call site, out of scope for the AI-tools cache.
    assert PAGE.count('getJSON("/api/convert/options?name="') == 2, \
        PAGE.count('getJSON("/api/convert/options?name="')
    # both call sites use the cache
    assert PAGE.count("aiFileInfoCached(name)") >= 3  # def + 2 uses
    assert PAGE.count("convOptionsCached(name)") >= 3
    assert "infoP = getJSON" not in PAGE
    # Search rows: same popup as the file list, same gating
    assert "openAiPopup(f.name, b, f.has_text ? true : null)" in PAGE
    assert "(f.has_text || convKind(f.name))" in PAGE
    assert "readText(f.name, b)" not in PAGE
    print("SEARCH-AI-STATIC: rows use openAiPopup (has_text || "
          "convKind); verdict/options fetched once, cached")


def test_peannot_weight_static():
    """(13) static: added text previews at normal weight by
    default; bold raises it to 800 (was 600 -> 800, which read
    as 'already bold, B does nothing')."""
    m = re.search(r"\.peannot \{(.*?)\}", PAGE, re.S)
    assert m and "font-weight:400" in m.group(1), m
    assert 'if(a.bold) d.style.fontWeight = "800"' in PAGE
    print("BOLD-PREVIEW-STATIC: .peannot 400 default, 800 when bold")


def test_bold_saved_pdf_canonical_fonts():
    """(13) server proof: bold / italic / bold+italic text in
    every one of the 7 canonical fonts embeds the right face
    (bold bit 16 / italic bit 2 in the span flags). The web
    preview faking bold via fontWeight is not proof."""
    import fitz
    base = "/tmp/r71_base.pdf"
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    doc.save(base)
    doc.close()
    got = []
    for name, wire in CANON_WIRE.items():
        for bold, ital in [(False, False), (True, False),
                           (False, True), (True, True)]:
            acts = [{"type": "text", "page": 0, "x": 72, "y": 100,
                     "text": "T", "size": 14, "color": "#000000",
                     "bold": bold, "italic": ital, "font": wire}]
            out = CV.apply_pdf_edits(base, acts, "/tmp")
            d = fitz.open(out)
            spans = d[0].get_text("dict")["blocks"][0]["lines"][0]["spans"]
            s = spans[0]
            d.close()
            os.remove(out)
            flags = s["flags"]
            assert bool(flags & 16) == bold, (name, bold, ital, s)
            assert bool(flags & 2) == ital, (name, bold, ital, s)
            if bold:
                assert "Bold" in s["font"], (name, s)
            if ital:
                assert ("Italic" in s["font"]
                        or "Oblique" in s["font"]), (name, s)
            got.append("%s b%d i%d -> %s"
                       % (name, bold, ital, s["font"]))
    print("BOLD-SAVED-PDF: %d combos ok:\n  %s"
          % (len(got), "\n  ".join(got)))


# ---------------------------------------------------------------- live: 7

def test_clear_edits_live(tmp_path):
    """(7) live: 4-page PDF + a 2-page PDF via Edit Pages, Done
    (6 pages), go to the added page 6, Clear edits -> the count
    is back to 4, the current page clamps to 4, the page image
    renders (no blank leftover page); Undo restores 6."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r71clear"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "r71clear")
        os.makedirs(folder, exist_ok=True)
        _fixtures(folder)
        _make_pdf(folder, "fourpages.pdf", 4, "EDIT PAGE")
        added_pdf = _make_pdf(str(tmp_path), "added.pdf", 2, "ADDED")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = _launch(pw)
            try:
                ctx = browser.new_context(
                    viewport={"width": 1280, "height": 900})
                pg = ctx.new_page()
                _open_editor(pg, port)
                pg.click("#peeditpages")
                pg.wait_for_selector("#peeditpop", timeout=5000)
                pg.set_input_files("#peeaddin", [added_pdf])
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#peegrid > .peeunit > .peecard').length === 5",
                    timeout=15000)
                pg.click("#peedone")
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl') && "
                    "document.querySelector('#pepagelbl').textContent "
                    "=== 'Page 1 of 6'", timeout=30000)
                pg.wait_for_timeout(2500)
                # the rebuilt preview lands only when the Done
                # pdfedit job returns -- Next past page 4 needs
                # it (the original file has no page 5/6), so wait
                # for the job id in the page image URL first
                pg.wait_for_function(
                    "() => { const i = "
                    "document.querySelector('#peimg'); return i && "
                    "i.src.indexOf('job=') >= 0; }",
                    timeout=30000)
                # go to the ADDED page 6, then Clear edits
                for _ in range(5):
                    pg.click("#penext")
                    pg.wait_for_timeout(350)
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl')"
                    ".textContent === 'Page 6 of 6'", timeout=15000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector('#peimg'); "
                    "return i && i.complete && i.naturalWidth > 0; }",
                    timeout=15000)
                pg.screenshot(path=os.path.join(
                    PROOF, "01-clear-before-6pages.png"))
                pg.click("#peclear")
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl')"
                    ".textContent === 'Page 4 of 4'", timeout=15000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector('#peimg'); "
                    "return i && i.complete && i.naturalWidth > 0; }",
                    timeout=15000)
                assert "change" not in pg.inner_text("#pestat"), \
                    pg.inner_text("#pestat")
                assert pg.query_selector("#peclear").is_disabled(), \
                    "Clear edits must disable with nothing queued"
                pg.wait_for_timeout(500)
                pg.screenshot(path=os.path.join(
                    PROOF, "02-clear-after-4pages.png"))
                # Undo brings the rebuild back (history intact) --
                # same current page (4), restored count (6)
                pg.click("#peundo")
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl')"
                    ".textContent === 'Page 4 of 6'", timeout=15000)
                print("CLEAR-EDITS-LIVE: 4 + 2 -> Done (6pp, on p6) -> "
                      "Clear edits -> Page 4 of 4, image renders, "
                      "Undo restores 6pp")
                ctx.close()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


# ---------------------------------------------------------------- live: 8

def test_preview_cancel_live(tmp_path):
    """(8) live: the Cancel button is visible in the previewer
    for PDF, image, text and video -- and clicking it closes
    the preview. Escape still closes too."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from PIL import Image
        Image.new("RGB", (500, 400), (30, 120, 200)).save(
            os.path.join(folder, "pic.png"))
        with open(os.path.join(folder, "note.txt"), "w") as fh:
            fh.write("hello preview\nsecond line\n")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_selector(
                    "#files .frow[data-frow='doc.pdf']", timeout=10000)
                seen = {}
                for name in ("doc.pdf", "pic.png", "note.txt",
                             "clip.mp4"):
                    pg.click(
                        "#files .frow[data-frow='%s'] .fname" % name)
                    pg.wait_for_selector(
                        "#previewpop.open", timeout=10000)
                    pg.wait_for_timeout(600)
                    vis = pg.evaluate("""() => {
                      const b = document.querySelector('#previewcancel');
                      if(!b) return null;
                      const r = b.getBoundingClientRect();
                      const cs = getComputedStyle(b);
                      return {text: b.textContent.trim(),
                        visible: r.width > 0 && r.height > 0
                          && cs.visibility !== 'hidden'
                          && cs.display !== 'none',
                        x: Math.round(r.x), y: Math.round(r.y),
                        w: Math.round(r.width)};
                    }""")
                    assert vis and vis["text"] == "Cancel" \
                        and vis["visible"], (name, vis)
                    seen[name] = vis
                    if name in ("doc.pdf", "pic.png"):
                        pg.screenshot(path=os.path.join(
                            PROOF, "03-cancel-%s.png"
                            % name.replace(".", "-")))
                    pg.click("#previewcancel")
                    pg.wait_for_function(
                        "() => !document.querySelector("
                        "'#previewpop.open')", timeout=5000)
                    assert pg.query_selector(
                        "#previewpop.open") is None, name
                # Escape still closes a preview
                pg.click("#files .frow[data-frow='doc.pdf'] .fname")
                pg.wait_for_selector("#previewpop.open", timeout=10000)
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(500)
                assert pg.query_selector("#previewpop.open") is None
                print("PREVIEW-CANCEL-LIVE: Cancel visible + closes "
                      "for %s; Escape still closes"
                      % ", ".join(seen))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


# ---------------------------------------------------------------- live: 11

def test_preview_loading_no_overflow_live(tmp_path):
    """(11) live: MID-LOADING (spinners visible) on a NARROW
    portrait-image preview and on a PDF preview -- every action
    button + Cancel + Download/Open stays inside the preview
    box. The verdict fetch is slowed server-side (a 2.5 s sleep
    in ai_eligible, in-process server only) so the loading
    window is observable AFTER the image has fitted its narrow
    box -- CDP latency would slow the image too and the window
    would be a race."""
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
                      const out = [];
                      document.querySelectorAll(
                        '#previewacts .pvact, #previewdl,'
                        + ' #previewcancel').forEach(b => {
                        const r = b.getBoundingClientRect();
                        out.push({cls: b.className,
                          left: Math.round(r.left - box.left),
                          right: Math.round(box.right - r.right),
                          top: Math.round(r.top - box.top),
                          bottom: Math.round(box.bottom - r.bottom),
                          w: Math.round(r.width)});
                      });
                      return {boxW: Math.round(box.width),
                        boxH: Math.round(box.height), btns: out};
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
                # image fitted first (fast localhost load), the
                # verdict still pending: narrow box + spinners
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
                for b in m["btns"]:
                    assert b["left"] >= -1 and b["right"] >= -1 \
                        and b["top"] >= -1 and b["bottom"] >= -1, (m, b)
                pg.screenshot(path=os.path.join(
                    PROOF, "04-loading-portrait-narrow.png"))
                print("OVERFLOW-PORTRAIT: box %dx%d, %d buttons "
                      "inside, %d spinners visible"
                      % (m["boxW"], m["boxH"], len(m["btns"]), loading))
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(600)
                # PDF preview, same slow verdict, same assertion
                pg.click("#files .frow[data-frow='doc.pdf'] .fname")
                pg.wait_for_selector("#previewacts .pvact",
                                     timeout=5000)
                pg.wait_for_timeout(300)
                loading = _spinners()
                assert loading >= 1, loading
                m2 = _measure()
                for b in m2["btns"]:
                    assert b["left"] >= -1 and b["right"] >= -1 \
                        and b["top"] >= -1 and b["bottom"] >= -1, (m2, b)
                pg.screenshot(path=os.path.join(
                    PROOF, "05-loading-pdf.png"))
                print("OVERFLOW-PDF: box %dx%d, %d buttons inside, "
                      "%d spinners visible"
                      % (m2["boxW"], m2["boxH"], len(m2["btns"]), loading))
            finally:
                browser.close()
    finally:
        dropit_ai.ai_eligible = _orig_eligible
        _inproc_teardown(client, srv, old_home)


# ---------------------------------------------------------------- live: 12

def test_search_ai_cached_live(tmp_path):
    """(12) live: Search rows show the NEW AI tools (Sparkle)
    button; tapping it opens the shared popup (Transcribe /
    Convert) -- and a second search + second tap issues NO new
    /api/aifileinfo or /api/convert/options request, and no
    /api/aiocr request at all."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                counts = {"aifileinfo": 0, "options": 0, "aiocr": 0}

                def _on_req(req):
                    u = req.url
                    if "/api/aifileinfo" in u:
                        counts["aifileinfo"] += 1
                    elif "/api/convert/options" in u:
                        counts["options"] += 1
                    elif "/api/aiocr" in u:
                        counts["aiocr"] += 1

                pg.on("request", _on_req)
                pg.wait_for_selector(
                    "#files .frow[data-frow='doc.pdf']", timeout=10000)
                # --- file-list Sparkle, twice: one fetch each
                pg.click("#files .frow[data-frow='doc.pdf'] [data-ai]")
                pg.wait_for_selector(".aipop", timeout=5000)
                pg.wait_for_selector(
                    ".aipop button[data-act='transcribe']",
                    timeout=15000)
                pg.wait_for_timeout(300)
                assert counts["aifileinfo"] == 1, counts
                assert counts["options"] == 1, counts
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(300)
                pg.click("#files .frow[data-frow='doc.pdf'] [data-ai]")
                pg.wait_for_selector(".aipop", timeout=5000)
                pg.wait_for_timeout(500)
                assert counts["aifileinfo"] == 1, counts
                assert counts["options"] == 1, counts
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(300)
                # --- Search "Hello": desktop Search is the #askpop
                # dropdown opened by #askbtn; doc.pdf / doc.docx match
                pg.click("#askbtn")
                pg.wait_for_selector("#askpop.open", timeout=5000)
                found = False
                for _attempt in range(6):
                    pg.fill("#asktext2", "Hello")
                    pg.click("#asksend2")
                    try:
                        pg.wait_for_selector(
                            "#asklist2 .ares", timeout=8000)
                        found = True
                        break
                    except Exception:
                        pg.wait_for_timeout(2000)
                assert found, "no Search results for 'Hello'"
                row = pg.locator(
                    "#asklist2 .ares:has-text('doc.pdf')")
                assert row.count() == 1, \
                    pg.locator("#asklist2 .ares").all_inner_texts()
                spark = row.locator(".abtn2")
                assert spark.count() == 1, \
                    "Search row must carry the new AI tools button"
                assert spark.inner_text().strip() == "✨"
                spark.click()
                pg.wait_for_selector(".aipop", timeout=5000)
                pg.wait_for_selector(
                    ".aipop button[data-act='transcribe']",
                    timeout=15000)
                pg.wait_for_timeout(300)
                assert counts["aifileinfo"] == 1, counts
                assert counts["options"] == 1, counts
                assert counts["aiocr"] == 0, counts
                pg.screenshot(path=os.path.join(
                    PROOF, "06-search-ai-popup.png"))
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(300)
                # --- second search, second tap: still no new fetch
                pg.fill("#asktext2", "Hello")
                pg.click("#asksend2")
                pg.wait_for_selector("#asklist2 .ares", timeout=15000)
                pg.wait_for_timeout(500)
                pg.locator(
                    "#asklist2 .ares:has-text('doc.pdf')").locator(
                        ".abtn2").first.click()
                pg.wait_for_selector(".aipop", timeout=5000)
                pg.wait_for_timeout(500)
                assert counts["aifileinfo"] == 1, counts
                assert counts["options"] == 1, counts
                assert counts["aiocr"] == 0, counts
                print("SEARCH-AI-CACHED: file-list 2x tap + search "
                      "tap + 2nd search tap = aifileinfo %d, options "
                      "%d, aiocr %d"
                      % (counts["aifileinfo"], counts["options"],
                         counts["aiocr"]))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


# ---------------------------------------------------------------- live: 9

def test_editpages_autoscroll_live(tmp_path):
    """(9) live: add a 6-page PDF in Edit Pages, click its file
    card -- the grid scrolls down to the expanded sub-view
    (scrollTop moves, first expanded page visible)."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r71scroll"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "r71scroll")
        os.makedirs(folder, exist_ok=True)
        _fixtures(folder)
        _make_pdf(folder, "fourpages.pdf", 4, "EDIT PAGE")
        big_pdf = _make_pdf(str(tmp_path), "big.pdf", 6, "BIG")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = _launch(pw)
            try:
                ctx = browser.new_context(
                    viewport={"width": 1100, "height": 650})
                pg = ctx.new_page()
                _open_editor(pg, port)
                pg.click("#peeditpages")
                pg.wait_for_selector("#peeditpop", timeout=5000)
                pg.set_input_files("#peeaddin", [big_pdf])
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#peegrid > .peeunit > .peecard').length === 5",
                    timeout=15000)
                before = pg.evaluate(
                    "() => document.querySelector('#peegrid')"
                    ".scrollTop")
                pg.locator(".peecard.peefilecard").click()
                pg.wait_for_selector(".peesubgrid", timeout=5000)
                pg.wait_for_timeout(1500)  # smooth scroll settles
                after = pg.evaluate("""() => {
                  const g = document.querySelector('#peegrid');
                  const sub = document.querySelector('.peesubgrid');
                  const gr = g.getBoundingClientRect();
                  const sr = sub.getBoundingClientRect();
                  const first = sub.querySelector('.peecard')
                    .getBoundingClientRect();
                  return {scrollTop: g.scrollTop,
                    subTop: Math.round(sr.top - gr.top),
                    firstTop: Math.round(first.top - gr.top),
                    firstBottom: Math.round(first.bottom - gr.top),
                    gridH: Math.round(gr.height)};
                }""")
                assert after["scrollTop"] > before, (before, after)
                assert after["firstTop"] >= -1, after
                assert after["firstBottom"] <= after["gridH"] + 1, after
                pg.screenshot(path=os.path.join(
                    PROOF, "07-autoscroll-expanded.png"))
                print("AUTOSCROLL-LIVE: grid scrollTop %d -> %d; "
                      "first expanded page top %d (grid %d high)"
                      % (before, after["scrollTop"],
                         after["firstTop"], after["gridH"]))
                ctx.close()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


# ---------------------------------------------------------------- live: 13

def test_bold_preview_weight_live(tmp_path):
    """(13) live: added text previews at NORMAL weight (400) by
    default; toggling B on the selected text visibly bolds it
    (800); toggling back returns to 400."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r71bold"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "r71bold")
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
                box = _canvas_box(pg)
                pg.mouse.click(box["x"] + box["w"] * 0.5,
                               box["y"] + box["h"] * 0.3)
                pg.wait_for_timeout(300)
                pg.fill("#petextin", "PLAIN ONE")
                pg.click("#petextadd")
                pg.wait_for_selector(".peannot", timeout=5000)
                w_plain = pg.evaluate(
                    "() => getComputedStyle(document.querySelector"
                    "('.peannot')).fontWeight")
                assert w_plain == "400", w_plain
                pg.click(".peannot")
                pg.wait_for_timeout(300)
                pg.click("#petextbold")
                pg.wait_for_timeout(300)
                w_bold = pg.evaluate(
                    "() => getComputedStyle(document.querySelector"
                    "('.peannot')).fontWeight")
                assert w_bold == "800", w_bold
                pg.screenshot(path=os.path.join(
                    PROOF, "08-bold-preview-800.png"))
                pg.click("#petextbold")
                pg.wait_for_timeout(300)
                w_back = pg.evaluate(
                    "() => getComputedStyle(document.querySelector"
                    "('.peannot')).fontWeight")
                assert w_back == "400", w_back
                print("BOLD-PREVIEW-LIVE: default %s -> B on %s -> "
                      "B off %s" % (w_plain, w_bold, w_back))
                ctx.close()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
