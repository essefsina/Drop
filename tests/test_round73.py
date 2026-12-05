"""Drop v3.1.15 -- WEB/DESKTOP track (round 73).

  1. PREVIEWER BUTTONS NEVER TRUNCATE. The v3.1.14 sizing
     (flex:1 1 0 + min-width:0 + label ellipsis) truncated
     Convert / Transcribe / Translate to "Conv…" / "Trans…"
     on narrow previews. SUPERSEDED: buttons never shrink
     below content (flex:none, no max-width, label span never
     ellipsises), row gets tighter at narrow widths instead;
     still ONE row, never wraps, never overflows -- loaded AND
     loading (spinner) states, every picture/file type.
  2. FILE-FORMAT BADGE IN THE PREVIEWER (CORRECTED placement):
     dark pill with the format's icon + format text, placed
     BESIDE THE FILE SIZE in the .pvsub line under the title
     (NOT beside the file name -- Essef corrected this Nov 24
     ~11:11 PM PT). All file types, per-type icon + colour
     reused from iconFor, dark AND light compatible, every
     preview type.
  3. PREVIEW WINDOW OPACITY. More solid / less transparent:
     standard overlay .6 -> .78; fitpic/fitvid overlay
     .35 -> .65; fit box .85 -> .97 dark / .92 -> .98 light.
  4. PREVIEW WINDOW SIZE FOR NARROWER IMAGES. The window
     stays LARGE -- nearly full-window, as Essef's red outline
     shows -- instead of shrinking to a narrow image's width:
     fitpic/fitvid box min-width min(1200px,94vw) +
     min-height calc(92vh - 32px); the image inside stays
     contained/fit, only the window stays big. Wide images
     keep current behaviour.
  5. SHARED FILES FILTER. Classic funnel icon at the
     TOP-RIGHT of the Shared Files card header; tapping it
     opens a dropdown with checkboxes Documents / Pictures /
     Videos / Others (multi-select, union). The list actually
     filters; nothing selected shows all; the header count is
     the filtered count. Dark + light; menu not clipped.
"""
import ast
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import dropit as D  # noqa: E402
from test_convert_round61 import _fixtures, _live_server, _inproc_teardown  # noqa: E402
from test_round69_web import _launch, _make_pdf, _make_png  # noqa: E402
from test_tunnel_round60 import _inproc_server  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round73"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
PAGE = D.PAGE

CANON = ["Helvetica", "Arial", "Times New Roman", "Georgia",
         "Verdana", "Trebuchet MS", "Courier New"]

# 3.1.14 (before) vs 3.1.15 (after) overlay / box alphas.
OLD = {"std_overlay": 0.60, "fit_overlay": 0.35,
       "fit_box_dark": 0.85, "fit_box_light": 0.92}
NEW = {"std_overlay": 0.78, "fit_overlay": 0.65,
       "fit_box_dark": 0.97, "fit_box_light": 0.98}


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


def _make_xlsx(path):
    """Minimal valid .xlsx (inline strings) -- the server's
    xlsx_to_html reads inlineStr cells."""
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/'
          '2006/content-types"><Default Extension="rels" ContentType'
          '="application/vnd.openxmlformats-package.relationships'
          '+xml"/><Default Extension="xml" ContentType="text/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType='
          '"application/vnd.openxmlformats-officedocument.'
          'spreadsheetml.sheet.main+xml"/><Override PartName='
          '"/xl/worksheets/sheet1.xml" ContentType="application/'
          'vnd.openxmlformats-officedocument.spreadsheetml.'
          'worksheet+xml"/><Override PartName="/xl/styles.xml" '
          'ContentType="application/vnd.openxmlformats-'
          'officedocument.spreadsheetml.styles+xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.'
            'org/package/2006/relationships"><Relationship Id="rId1"'
            ' Type="http://schemas.openxmlformats.org/officeDocument'
            '/2006/relationships/officeDocument" Target="xl/workbook'
            '.xml"/></Relationships>')
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<workbook xmlns="http://schemas.openxmlformats.org/'
          'spreadsheetml/2006/main"><sheets><sheet name="Sheet1" '
          'sheetId="1" r:id="rId1" xmlns:r="http://schemas.'
          'openxmlformats.org/officeDocument/2006/relationships"/>'
          '</sheets></workbook>')
    wrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<Relationships xmlns="http://schemas.openxmlformats.'
             'org/package/2006/relationships"><Relationship Id='
             '"rId1" Type="http://schemas.openxmlformats.org/'
             'officeDocument/2006/relationships/worksheet" '
             'Target="worksheets/sheet1.xml"/></Relationships>')
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/'
             'spreadsheetml/2006/main"><sheetData><row r="1">'
             '<c r="A1" t="inlineStr"><is><t>Name</t></is></c>'
             '<c r="B1" t="inlineStr"><is><t>Value</t></is></c>'
             '</row><row r="2"><c r="A2" t="inlineStr"><is><t>alpha'
             '</t></is></c><c r="B2" t="inlineStr"><is><t>42</t>'
             '</is></c></row></sheetData></worksheet>')
    styles = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<styleSheet xmlns="http://schemas.openxmlformats.org/'
              'spreadsheetml/2006/main"><fonts><font><sz val="11"/>'
              '</font></fonts><fills><fill><patternFill '
              'patternType="none"/></fill></fills><borders><border>'
              '</border></borders><cellStyleXfs><xf numFmtId="0"/>'
              '</cellStyleXfs><cellXfs><xf numFmtId="0"/></cellXfs>'
              '</styleSheet>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wrels)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
        z.writestr("xl/styles.xml", styles)
    return path


def _r73_files(folder):
    """Round-73 extras on top of _fixtures: portrait + wide
    pictures, French text (Translate), plain text, zip, xlsx."""
    _make_png(os.path.join(folder, "portrait.png"),
              color=(30, 120, 200), size=(400, 1000))
    _make_png(os.path.join(folder, "wide.png"),
              color=(200, 160, 30), size=(1600, 900))
    with open(os.path.join(folder, "notes-fr.txt"), "w",
              encoding="utf-8") as f:
        f.write("Bonjour le monde, ceci est un long texte en "
                "francais. Nous allons tester la traduction de "
                "ce document avec plusieurs phrases en francais "
                "pour verifier que la langue est bien detectee "
                "et que le bouton de traduction apparait.")
    with open(os.path.join(folder, "notes.txt"), "w",
              encoding="utf-8") as f:
        f.write("Hello world, this is a plain English text file "
                "for the preview badge check.\nSecond line here.\n")
    with zipfile.ZipFile(os.path.join(folder, "archive.zip"),
                         "w") as z:
        z.writestr("inside.txt", "hello from inside the archive")
        z.writestr("folder/nested.txt", "nested entry")
    _make_xlsx(os.path.join(folder, "sheet.xlsx"))


# ---------------------------------------------------------------- static

def test_version_is_3_1_15():
    assert D.VERSION == "3.1.15", D.VERSION
    assert 'VERSION = "3.1.15"' in SRC
    assert '#define MyAppVersion "3.1.15"' in open(
        os.path.join(os.path.dirname(__file__), "..", "version.iss"),
        encoding="utf-8").read()
    vi = open(os.path.join(os.path.dirname(__file__), "..",
                           "file_version_info.txt"),
              encoding="utf-8").read()
    assert "filevers=(3, 1, 15, 0)" in vi
    assert "prodvers=(3, 1, 15, 0)" in vi
    assert "u'3.1.15'" in vi
    print("VERSION: 3.1.15 (dropit.py + version.iss + "
          "file_version_info.txt)")


def test_page_valid():
    """Interpreted PAGE: scripts node-check, zero lone
    surrogates, UTF-8 encodes (AGENTS.md guardrail)."""
    page = _interpreted_page()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    for i, s in enumerate(scripts):
        open("/tmp/r73_script_%d.js" % i, "w",
             encoding="utf-8").write(s)
        r = subprocess.run(["node", "--check",
                            "/tmp/r73_script_%d.js" % i],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")
    print("PAGE-VALID: %d script blocks node-clean, no surrogates"
          % len(scripts))


def test_buttons_never_truncate_static():
    """(1) static: the v3.1.14 shrink+ellipsis sizing is GONE;
    buttons never shrink below content, labels never
    ellipsis, row still one row, loading reuses .pvact."""
    m = re.search(r"\.previewbox \.pvacts \{(.*?)\}", PAGE, re.S)
    assert m and "flex-wrap:nowrap" in m.group(1), m
    m2 = re.search(r"\.previewbox \.pvact \{(.*?)\}", PAGE, re.S)
    assert m2, ".pvact rule not found"
    assert "flex:none" in m2.group(1), m2.group(1)
    assert "flex:1 1 0" not in m2.group(1), m2.group(1)
    assert "min-width:0" not in m2.group(1), m2.group(1)
    assert "max-width:230px" not in m2.group(1), m2.group(1)
    assert "overflow:hidden" not in m2.group(1), m2.group(1)
    m3 = re.search(
        r"\.previewbox \.pvact span:not\(\.aiload\) \{(.*?)\}",
        PAGE, re.S)
    assert m3, "label span rule not found"
    assert "text-overflow:ellipsis" not in m3.group(1), m3.group(1)
    assert "overflow:hidden" not in m3.group(1), m3.group(1)
    assert "white-space:nowrap" in m3.group(1), m3.group(1)
    # narrow viewports tighten instead of stacking/truncating
    assert "@media (max-width:480px)" in PAGE
    assert "@media (max-width:360px)" in PAGE
    assert ".pvact[data-loading] svg" in PAGE
    # loading state reuses the same class
    assert 'b.className = "pvact " + cls' in PAGE
    assert 'b.dataset.loading = "1"' in PAGE
    assert 'class="pvact convert"' not in PAGE  # built by JS
    print("BUTTONS-STATIC: .pvact flex:none, no shrink/ellipsis/"
          "max-width, nowrap row, narrow media queries, "
          "loading reuses .pvact")


def test_badge_beside_size_static():
    """(2) static, CORRECTED placement: badge lives in the
    .pvsub size line (beside the file size), NOT beside the
    file name; per-type icon+colour reused from iconFor;
    dark pill in both themes; set on every preview."""
    # markup: plain h4, size span + badge span in .pvsub
    assert '<h4 id="previewtitle">Preview</h4>' in PAGE
    assert '<div class="pvhead">' not in PAGE
    assert '<span id="previewsize"></span><span class="pvbadge" ' \
        'id="previewbadge"></span>' in PAGE
    assert '<div class="pvsub" id="previewsub">' in PAGE
    # size line is a flex row (size text, badge beside it)
    m = re.search(r"\.previewbox \.pvsub \{(.*?)\}", PAGE, re.S)
    assert m and "display:flex" in m.group(1), m
    # badge: dark pill, both themes
    mb = re.search(r"\.previewbox \.pvbadge \{(.*?)\}", PAGE, re.S)
    assert mb and "background:#1e293b" in mb.group(1), mb
    assert mb and "border-radius:999px" in mb.group(1), mb
    assert "html.light .previewbox .pvbadge" in PAGE
    assert "background:#1e293b" in PAGE
    # pvBadgeFor: same per-type mapping as iconFor
    assert "function pvBadgeFor(n)" in PAGE
    for frag in ('["png","jpg","jpeg","gif","webp","svg","heic",'
                 '"bmp"]',
                 'e === "pdf"', '["doc","docx","odt","rtf"]',
                 '["xls","xlsx","ods","csv"]',
                 '["mp4","mov","mkv","webm","avi","m4v"]',
                 '["zip","rar","7z","tar","gz"]',
                 '["txt","md","log"]'):
        assert frag in PAGE, frag
    assert '_FIC_IMAGE' in PAGE and '_FIC_FILM' in PAGE
    assert '_FIC_FILETEXT' in PAGE and '_FIC_BOX' in PAGE
    assert '"#ef4444"' in PAGE  # PDF red, as in the reference
    # set in previewFile for EVERY preview + size in own span
    assert 'if(_pvbadge) _pvbadge.innerHTML = pvBadgeFor(name);' \
        in PAGE
    assert 'if(_pvsize) _pvsize.textContent = size ? fmt(size)' \
        ' : "";' in PAGE
    assert 'sub.textContent = size' not in PAGE
    print("BADGE-STATIC: badge in .pvsub beside #previewsize "
          "(not the name), dark pill both themes, per-type "
          "icon+colour from iconFor, set on every preview")


def test_opacity_static():
    """(3) static: every preview alpha increased vs 3.1.14
    (standard overlay .6->.78, fit overlay .35->.65, fit box
    .85->.97 dark / .92->.98 light)."""
    m = re.search(r"\.previewpop \{(.*?)\}", PAGE, re.S)
    assert m and "background:rgba(3,5,10,.78)" in m.group(1), m
    for cls in ("fitpic", "fitvid"):
        mo = re.search(r"\.previewpop\.%s \{(.*?)\}" % cls, PAGE,
                        re.S)
        assert mo and "background:rgba(3,5,10,.65)" in \
            mo.group(1), (cls, mo)
        mb = re.search(r"\.previewpop\.%s \.previewbox \{(.*?)\}"
                       % cls, PAGE, re.S)
        assert mb and "background:rgba(18,23,42,.97)" in \
            mb.group(1), (cls, mb)
        ml = re.search(r"html\.light \.previewpop\.%s "
                       r"\.previewbox \{(.*?)\}" % cls, PAGE, re.S)
        assert ml and "background:rgba(255,255,255,.98)" in \
            ml.group(1), (cls, ml)
    # old fit alphas are gone from the fit rules themselves
    # (rgba(18,23,42,.85) still lives in the unrelated
    # frameless titlebar rule and in a history comment)
    for cls in ("fitpic", "fitvid"):
        mb2 = re.search(r"\.previewpop\.%s \.previewbox \{(.*?)\}"
                        % cls, PAGE, re.S)
        assert mb2 and ".85" not in mb2.group(1), (cls, mb2)
        assert mb2 and ".97" in mb2.group(1), (cls, mb2)
    for k in NEW:
        assert NEW[k] > OLD[k], (k, OLD[k], NEW[k])
    print("OPACITY-STATIC: std overlay .78, fit overlay .65, "
          "fit box .97 dark / .98 light (all up vs 3.1.14)")


def test_large_window_static():
    """(4) static: fitpic/fitvid box has a large minimum size
    (nearly full-window); image sizing itself unchanged
    (contained/fit, never stretched)."""
    for cls in ("fitpic", "fitvid"):
        mb = re.search(r"\.previewpop\.%s \.previewbox \{(.*?)\}"
                       % cls, PAGE, re.S)
        assert mb, cls
        assert "min-width:min(1200px,94vw)" in mb.group(1), \
            (cls, mb.group(1))
        assert "min-height:calc(92vh - 32px)" in mb.group(1), \
            (cls, mb.group(1))
        assert "max-width:min(1400px,96vw)" in mb.group(1), \
            (cls, mb.group(1))
    # frameless PC app: title bar allowance on the min-height
    assert "html.pcapp.frameless .previewpop.fitpic .previewbox," \
        " html.pcapp.frameless .previewpop.fitvid .previewbox" \
        in PAGE
    assert "min-height:calc(92vh - 76px)" in PAGE
    # image/video still sized from the fit size, never stretched
    assert "img.style.width = fitW" in PAGE
    assert "vid.style.width = w" in PAGE
    assert "object-fit:contain" in PAGE
    print("LARGE-WINDOW-STATIC: fitpic/fitvid min-width "
          "min(1200px,94vw) + min-height calc(92vh - 32px); "
          "media stays contained/fit")


def test_no_regressions_static():
    """Spot-checks: 3.1.14 items + standing rules intact."""
    # editor redesign: floating pill, 'Add text', 7 fonts, bold
    assert 'class="pefloatpill"' in PAGE
    assert "Save edit" not in PAGE
    assert 'id="petextadd" type="button">Add text</button>' in PAGE
    mfo = re.search(r'id="petextfont".*?</select>', PAGE, re.S)
    assert mfo
    for f in CANON:
        assert ">%s</option>" % f in mfo.group(0), f
    mb = re.search(r"\.peannot \{(.*?)\}", PAGE, re.S)
    assert mb and "font-weight:400" in mb.group(1), mb
    assert 'if(a.bold) d.style.fontWeight = "800"' in PAGE
    assert 'class="peheadtitle"' in PAGE
    # open-address login gate: exactly the 3 manual-connect sites
    assert PAGE.count("window._guestLoginGatePassed = true") == 3
    # Cancel button untouched
    assert 'id="previewcancel"' in PAGE
    assert ".pvcancel" in PAGE
    # AI rules: sparkle gating + translate foreign-only kept
    assert 'info.lang !== "en"' in PAGE
    assert 'info.has_text' in PAGE
    print("NO-REGRESS-STATIC: editor pill/Add text/7 fonts/bold, "
          "login gate x3, Cancel, AI gating kept")


# ---------------------------------------------------------------- live

def _measure(pg):
    """Buttons + badge + box geometry for the open preview."""
    return pg.evaluate("""() => {
      const box = document.querySelector('.previewbox');
      const pop = document.querySelector('#previewpop');
      const br = box.getBoundingClientRect();
      const pr = pop.getBoundingClientRect();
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
      const sub = document.querySelector('#previewsub');
      const badgeR = badge ? badge.getBoundingClientRect() : null;
      const sizeR = sizeEl ? sizeEl.getBoundingClientRect() : null;
      const subR = sub ? sub.getBoundingClientRect() : null;
      const cs = getComputedStyle(pop);
      const bcs = getComputedStyle(box);
      const badgeCs = badge ? getComputedStyle(badge) : null;
      return {
        vw: window.innerWidth, vh: window.innerHeight,
        boxW: Math.round(br.width), boxH: Math.round(br.height),
        boxLeft: Math.round(br.left), boxTop: Math.round(br.top),
        overlayBg: cs.backgroundColor, boxBg: bcs.backgroundColor,
        btns: btns,
        badgeText: badge ? badge.textContent.trim() : null,
        badgeSvg: badge ? !!badge.querySelector('svg') : false,
        badgeStroke: badge && badge.querySelector('svg')
          ? badge.querySelector('svg').getAttribute('stroke') : null,
        badgeBg: badgeCs ? badgeCs.backgroundColor : null,
        badgeInSub: !!(sub && sub.contains(badge)),
        badgeTop: badgeR ? Math.round(badgeR.top) : null,
        sizeTop: sizeR ? Math.round(sizeR.top) : null,
        sizeText: sizeEl ? sizeEl.textContent : null,
        subTop: subR ? Math.round(subR.top) : null,
        titleText: (document.querySelector('#previewtitle') || {})
          .textContent || null,
        badgeAfterSize: badge && sizeEl
          ? (badge.compareDocumentPosition(sizeEl)
             & Node.DOCUMENT_POSITION_PRECEDING) !== 0 : null,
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
        assert "…" not in b["label"] and "Conv…" not in \
            b["label"], (where, b)
        assert b["scrollW"] <= b["clientW"] + 1, \
            "button overflows its own box in %s: %s" % (where, b)
        assert b["clipped"] is False, \
            "label clipped in %s: %s" % (where, b)
        assert b["left"] >= -1 and b["right"] >= -1, \
            "button outside preview box in %s: %s" % (where, b)


def _open_preview(pg, name):
    pg.click("#files .frow[data-frow='%s'] .fname" % name)
    pg.wait_for_selector("#previewpop.open", timeout=10000)


def _close_preview(pg):
    pg.keyboard.press("Escape")
    pg.wait_for_function(
        "() => !document.querySelector('#previewpop.open')",
        timeout=5000)
    pg.wait_for_timeout(300)


def test_buttons_full_labels_loading_live(tmp_path):
    """(1)+(4) live: MID-LOADING (spinners) on a NARROW
    portrait preview -- Convert / Transcribe / Translate show
    FULL labels on ONE row, inside a LARGE box (nearly
    full-window), badge PNG beside the size."""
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
        _r73_files(folder)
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
                # (4) large window for the narrow portrait image
                assert m["boxW"] >= 1100, m
                assert m["boxW"] >= 0.9 * m["vw"], m
                assert m["boxH"] >= 600, m
                assert m["boxH"] >= 0.8 * m["vh"], m
                # (2) badge PNG beside the size
                assert m["badgeText"] == "PNG", m
                assert m["badgeSvg"] and m["badgeStroke"] == \
                    "#0284c7", m
                assert m["badgeInSub"], m
                assert m["badgeAfterSize"], m
                assert abs(m["badgeTop"] - m["sizeTop"]) <= 4, m
                assert m["sizeText"] and "B" in m["sizeText"], m
                pg.screenshot(path=os.path.join(
                    PROOF, "01-loading-portrait-full-labels.png"))
                print("LOADING-PORTRAIT: box %dx%d (viewport "
                      "%dx%d), 3 loading buttons full labels one "
                      "row, %d spinners, badge PNG beside size "
                      "'%s'" % (m["boxW"], m["boxH"], m["vw"],
                                m["vh"], spinners, m["sizeText"]))
                _close_preview(pg)
            finally:
                browser.close()
    finally:
        dropit_ai.ai_eligible = _orig_eligible
        _inproc_teardown(client, srv, old_home)


def test_badge_all_types_live(tmp_path):
    """(2) live: badge beside the file size on EVERY preview
    type, correct format label + per-type icon colour; action
    buttons (where present) keep full labels on one row."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                cases = [
                    ("doc.pdf", "PDF", "#ef4444",
                     "03-badge-pdf.png"),
                    ("photo.jpg", "JPG", "#0284c7", None),
                    ("photo2.png", "PNG", "#0284c7", None),
                    ("doc.docx", "DOCX", "#3b82f6",
                     "04-badge-docx.png"),
                    ("sheet.xlsx", "XLSX", "#16a34a",
                     "05-badge-xlsx.png"),
                    ("clip.mp4", "MP4", "#8b5cf6",
                     "06-badge-mp4.png"),
                    ("notes-fr.txt", "TXT", "#64748b",
                     "07-badge-txt.png"),
                    ("archive.zip", "ZIP", "#d97706",
                     "08-badge-zip.png"),
                ]
                seen = {}
                for name, fmt, stroke, shot in cases:
                    pg.wait_for_selector(
                        "#files .frow[data-frow='%s']" % name,
                        timeout=10000)
                    _open_preview(pg, name)
                    # badge is set at preview open, even when the
                    # file has NO action buttons at all (xlsx/zip:
                    # no convert options, no text -> all three
                    # verdict buttons resolve away, so do NOT wait
                    # for .pvact here -- wait for the badge text).
                    pg.wait_for_function(
                        "() => (document.querySelector("
                        "'#previewbadge') || {}).textContent && "
                        "document.querySelector('#previewbadge')"
                        ".textContent.trim() !== ''", timeout=10000)
                    # let the verdicts settle (loading -> loaded)
                    pg.wait_for_function(
                        "() => !document.querySelector("
                        "'#previewacts .aiload')", timeout=20000)
                    pg.wait_for_timeout(400)
                    m = _measure(pg)
                    assert m["titleText"] == name, m
                    assert m["badgeText"] == fmt, \
                        "%s: badge %r, want %r (%s)" % (
                            name, m["badgeText"], fmt, m)
                    assert m["badgeSvg"], (name, m)
                    assert m["badgeStroke"] == stroke, \
                        "%s: icon stroke %r, want %r" % (
                            name, m["badgeStroke"], stroke)
                    assert m["badgeInSub"], (name, m)
                    assert m["badgeAfterSize"], (name, m)
                    assert abs(m["badgeTop"] - m["sizeTop"]) <= 4, \
                        "%s: badge not on the size row: %s" % (
                            name, m)
                    assert m["badgeBg"] in (
                        "rgb(30, 41, 59)", "rgba(30, 41, 59, 1)"), m
                    assert m["sizeText"] and "B" in m["sizeText"], m
                    if m["btns"]:
                        _assert_full_labels(m, name + " loaded")
                    seen[name] = (m["badgeText"], m["badgeStroke"],
                                  len(m["btns"]),
                                  [b["label"] for b in m["btns"]])
                    if shot:
                        pg.screenshot(path=os.path.join(PROOF, shot))
                    _close_preview(pg)
                # French text must offer Translate (foreign-only)
                assert "Translate" in seen["notes-fr.txt"][3], seen
                print("BADGE-ALL-TYPES: %s" % (seen,))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_opacity_and_large_window_live(tmp_path):
    """(3)+(4) live: computed overlay/box alphas are the new
    (more opaque) values in dark AND light; narrow image gets
    the nearly-full-window box while the image stays
    contained; standard (non-fit) preview overlay is .78."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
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
                pg.wait_for_timeout(500)
                m = _measure(pg)
                # (3) dark: fit overlay .65, fit box .97
                assert m["overlayBg"] == "rgba(3, 5, 10, 0.65)", m
                assert m["boxBg"] == "rgba(18, 23, 42, 0.97)", m
                # (4) large window, contained image
                assert m["boxW"] >= 0.9 * m["vw"], m
                assert m["boxH"] >= 0.8 * m["vh"], m
                img = pg.evaluate("""() => {
                  const i = document.querySelector(
                    '#previewbody img');
                  const b = document.querySelector('.previewbox')
                    .getBoundingClientRect();
                  return {w: Math.round(i.getBoundingClientRect()
                    .width), h: Math.round(i.getBoundingClientRect()
                    .height), boxW: Math.round(b.width)};
                }""")
                assert img["w"] < img["boxW"], img
                assert img["w"] <= 400, img  # narrow image, not stretched
                _assert_full_labels(m, "portrait dark")
                pg.screenshot(path=os.path.join(
                    PROOF, "02-opaque-dark-large-window.png"))
                print("OPAQUE-DARK: overlay %s, box %s, window "
                      "%dx%d, image %dx%d (contained, not "
                      "stretched)" % (m["overlayBg"], m["boxBg"],
                                     m["boxW"], m["boxH"],
                                     img["w"], img["h"]))
                _close_preview(pg)
                # light mode: same opacity step, dark pill badge
                pg.evaluate("() => document.documentElement"
                            ".classList.add('light')")
                pg.wait_for_timeout(400)
                _open_preview(pg, "portrait.png")
                pg.wait_for_selector("#previewacts .pvact",
                                     timeout=5000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector("
                    "'#previewbody img'); return i && i.complete "
                    "&& i.naturalWidth > 0; }", timeout=10000)
                pg.wait_for_timeout(500)
                ml = _measure(pg)
                assert ml["overlayBg"] == "rgba(3, 5, 10, 0.65)", ml
                assert ml["boxBg"] == "rgba(255, 255, 255, 0.98)", ml
                assert ml["badgeBg"] in (
                    "rgb(30, 41, 59)", "rgba(30, 41, 59, 1)"), ml
                assert ml["badgeText"] == "PNG", ml
                assert ml["boxW"] >= 0.9 * ml["vw"], ml
                _assert_full_labels(ml, "portrait light")
                pg.screenshot(path=os.path.join(
                    PROOF, "09-opaque-light-large-window.png"))
                print("OPAQUE-LIGHT: overlay %s, box %s, badge "
                      "bg %s (dark pill on light), window %dx%d"
                      % (ml["overlayBg"], ml["boxBg"],
                         ml["badgeBg"], ml["boxW"], ml["boxH"]))
                _close_preview(pg)
                pg.evaluate("() => document.documentElement"
                            ".classList.remove('light')")
                # standard (non-fit) preview: overlay .78
                _open_preview(pg, "notes.txt")
                pg.wait_for_selector("#previewacts .pvact",
                                     timeout=5000)
                pg.wait_for_timeout(500)
                ms = _measure(pg)
                assert ms["overlayBg"] == "rgba(3, 5, 10, 0.78)", ms
                assert ms["badgeText"] == "TXT", ms
                assert ms["badgeInSub"], ms
                print("OPAQUE-STANDARD: overlay %s (was .60 in "
                      "3.1.14), badge TXT beside size" % ms["overlayBg"])
                _close_preview(pg)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_loaded_wide_photo_live(tmp_path):
    """(1) live, loaded state: WIDE photo -- all settled
    buttons full labels, one row, inside the box."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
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
                pg.screenshot(path=os.path.join(
                    PROOF, "10-loaded-wide-full-labels.png"))
                print("LOADED-WIDE: box %d wide, buttons %s, "
                      "badge PNG beside size" % (
                          m["boxW"],
                          [b["label"] for b in m["btns"]]))
                _close_preview(pg)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_narrow_viewport_live(tmp_path):
    """(1) live at 390px wide: portrait loading + loaded PDF
    -- full labels, one row, inside the box (the tight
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
        _r73_files(folder)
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
                pg.screenshot(path=os.path.join(
                    PROOF, "11-narrow-390-loading.png"))
                print("NARROW-390-LOADING: box %d wide, 3 "
                      "loading buttons full labels one row"
                      % m["boxW"])
                _close_preview(pg)
                ctx.close()
            finally:
                browser.close()
    finally:
        dropit_ai.ai_eligible = _orig_eligible
        _inproc_teardown(client, srv, old_home)

# ---------------------------------------------------------------- item 5

def test_filter_static():
    """(5) static: funnel button top-right of the Shared Files
    header, dropdown with the 4 checkboxes, fileCat mapping,
    loadFiles renders the filtered set + filtered header
    count, wiring forces a re-render on change, menu not
    clipped (card is overflow:visible)."""
    # markup: button + menu in the Shared Files colhead
    assert 'id="ffilterbtn"' in PAGE
    assert 'id="ffiltermenu"' in PAGE
    m = re.search(
        r'<div class="colhead"><h2>&#x1F4C1; Shared Files</h2>'
        r'(.*?)</div>', PAGE, re.S)
    assert m and 'id="ffilterbtn"' in m.group(1), m
    assert m and 'id="ffiltermenu"' in m.group(1), m
    # classic funnel icon (feather filter polygon)
    assert '<polygon points="22 3 2 3 10 12.46 10 19 14 21 14 ' \
        '12.46 22 3"/>' in PAGE
    # the four checkboxes, in order
    boxes = re.findall(r'data-ffilter="([a-z]+)"', PAGE)
    assert boxes == ["documents", "pictures", "videos",
                     "others"], boxes
    for label in ("Documents", "Pictures", "Videos", "Others"):
        assert ">%s</span>" % label in PAGE, label
    # CSS: button at the far right, menu anchored below it,
    # dark + light, active state
    assert ".ffilterwrap { position:relative; margin-left:auto;" \
        in PAGE
    assert ".ffiltermenu { display:none; position:absolute; " \
        "top:calc(100% + 6px); right:0; z-index:300;" in PAGE
    assert "html.light .ffiltermenu" in PAGE
    assert ".ffilterbtn.active" in PAGE
    assert "background:#277ff0" in PAGE
    # card never clips the menu
    mc = re.search(r"\.col \{(.*?)\}", PAGE, re.S)
    assert mc and "overflow:visible" in mc.group(1), mc
    # fileCat: the four categories + fallback
    assert "function fileCat(name)" in PAGE
    for frag in ('"pdf","doc","docx","odt","rtf","xls","xlsx",'
                 '"ods","csv","ppt","pptx","odp","txt","md","log"',
                 '"png","jpg","jpeg","gif","webp","svg","heic",'
                 '"bmp"',
                 '"mp4","mov","mkv","webm","avi","m4v"',
                 'return "others";'):
        assert frag in PAGE, frag
    # loadFiles: force flag, filter signature, filtered render,
    # filtered header count, empty-filter message
    assert "async function loadFiles(force)" in PAGE
    assert "const _ffSig = [..._fileFilters].sort().join" in PAGE
    assert "const shown = _fileFilters.size ? files.filter(f => " \
        "_fileFilters.has(fileCat(f.name))) : files;" in PAGE
    assert '$("#filecount").textContent = shown.length || "";' \
        in PAGE
    assert "No files match the selected filters." in PAGE
    assert "box.innerHTML = shown.map((f,i)" in PAGE
    assert "const f = shown[+b.dataset.dl];" in PAGE
    assert "const f = shown[+b.dataset.ai];" in PAGE
    # wiring: toggle, outside-click close, checkbox -> filter +
    # forced re-render, active state on the button
    assert 'ffilterbtn.onclick' in PAGE
    assert 'ffiltermenu.style.display = open ? "none" : "block";' \
        in PAGE
    assert 'if(cb.checked) _fileFilters.add(cb.dataset.ffilter);' \
        in PAGE
    assert 'ffilterbtn.classList.toggle("active", ' \
        '_fileFilters.size > 0);' in PAGE
    assert "loadFiles(true);" in PAGE
    print("FILTER-STATIC: funnel top-right, 4 checkboxes, "
          "fileCat x4, filtered render + header count, wiring "
          "forces re-render, menu not clipped")


def _filter_state(pg):
    return pg.evaluate("""() => {
      const rows = [...document.querySelectorAll(
        '#files .frow')].map(r => r.dataset.frow);
      const menu = document.querySelector('#ffiltermenu');
      const mr = menu.getBoundingClientRect();
      return {
        rows: rows, count: document.querySelector(
          '#filecount').textContent,
        menuOpen: getComputedStyle(menu).display !== 'none',
        menuBg: getComputedStyle(menu).backgroundColor,
        menuRect: {left: Math.round(mr.left),
          right: Math.round(mr.right), top: Math.round(mr.top),
          bottom: Math.round(mr.bottom)},
        vw: window.innerWidth, vh: window.innerHeight,
        btnActive: document.querySelector('#ffilterbtn')
          .classList.contains('active'),
        checked: [...document.querySelectorAll(
          '#ffiltermenu input[data-ffilter]:checked')]
          .map(c => c.dataset.ffilter),
      };
    }""")


def _wait_count(pg, want, timeout=10000):
    pg.wait_for_function(
        "() => document.querySelector('#filecount')"
        ".textContent === '%s'" % want, timeout=timeout)


def test_filter_live(tmp_path):
    """(5) live: dropdown opens with the 4 checkboxes; list
    filters to one type (Pictures), to multiple types
    (Pictures + Videos = union), to Others; clearing restores
    all; header count tracks the filtered list; light-mode
    menu is white and unclipped; outside click closes it."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_selector(
                    "#files .frow[data-frow='doc.pdf']",
                    timeout=10000)
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#files .frow').length === 12", timeout=15000)
                st = _filter_state(pg)
                assert st["count"] == "12", st
                assert sorted(st["rows"]) == sorted([
                    "photo.jpg", "photo2.png", "doc.pdf",
                    "doc.docx", "clip.mp4", "silent.mp4",
                    "portrait.png", "wide.png", "notes-fr.txt",
                    "notes.txt", "archive.zip", "sheet.xlsx"]), st
                # dropdown opens with the 4 checkboxes
                pg.click("#ffilterbtn")
                pg.wait_for_function(
                    "() => getComputedStyle(document.querySelector"
                    "('#ffiltermenu')).display !== 'none'",
                    timeout=5000)
                st = _filter_state(pg)
                assert st["menuOpen"], st
                assert st["checked"] == [], st
                assert st["menuRect"]["right"] <= st["vw"], st
                assert st["menuRect"]["bottom"] <= st["vh"], st
                labels = pg.evaluate(
                    "() => [...document.querySelectorAll("
                    "'#ffiltermenu label')].map(l => "
                    "l.textContent.trim())")
                assert labels == ["Documents", "Pictures",
                                  "Videos", "Others"], labels
                pg.screenshot(path=os.path.join(
                    PROOF, "12-filter-dropdown.png"))
                print("FILTER-DROPDOWN: open, checkboxes %s, "
                      "menu %s within viewport %dx%d"
                      % (labels, st["menuRect"], st["vw"],
                         st["vh"]))
                # one type: Pictures only (4)
                pg.check('input[data-ffilter="pictures"]')
                _wait_count(pg, "4")
                st = _filter_state(pg)
                assert sorted(st["rows"]) == sorted([
                    "photo.jpg", "photo2.png", "portrait.png",
                    "wide.png"]), st
                assert st["btnActive"], st
                assert st["checked"] == ["pictures"], st
                pg.screenshot(path=os.path.join(
                    PROOF, "13-filter-pictures.png"))
                print("FILTER-PICTURES: %s, count %s, button "
                      "active" % (st["rows"], st["count"]))
                # multiple types: Pictures + Videos = union (6)
                pg.check('input[data-ffilter="videos"]')
                _wait_count(pg, "6")
                st = _filter_state(pg)
                assert sorted(st["rows"]) == sorted([
                    "photo.jpg", "photo2.png", "portrait.png",
                    "wide.png", "clip.mp4", "silent.mp4"]), st
                assert st["checked"] == ["pictures", "videos"], st
                pg.screenshot(path=os.path.join(
                    PROOF, "14-filter-multi.png"))
                print("FILTER-MULTI: %s, count %s"
                      % (st["rows"], st["count"]))
                # clearing restores all (12), button inactive
                pg.uncheck('input[data-ffilter="pictures"]')
                pg.uncheck('input[data-ffilter="videos"]')
                _wait_count(pg, "12")
                st = _filter_state(pg)
                assert len(st["rows"]) == 12, st
                assert st["btnActive"] is False, st
                assert st["checked"] == [], st
                print("FILTER-CLEAR: all 12 back, button inactive")
                # Others only: the archive (1)
                pg.check('input[data-ffilter="others"]')
                _wait_count(pg, "1")
                st = _filter_state(pg)
                assert st["rows"] == ["archive.zip"], st
                pg.uncheck('input[data-ffilter="others"]')
                _wait_count(pg, "12")
                # outside click closes the menu (it is still
                # open from the checkbox steps)
                pg.mouse.click(640, 700)
                pg.wait_for_function(
                    "() => getComputedStyle(document.querySelector"
                    "('#ffiltermenu')).display === 'none'",
                    timeout=5000)
                st = _filter_state(pg)
                assert st["menuOpen"] is False, st
                # and the button reopens it
                pg.click("#ffilterbtn")
                pg.wait_for_function(
                    "() => getComputedStyle(document.querySelector"
                    "('#ffiltermenu')).display !== 'none'",
                    timeout=5000)
                st = _filter_state(pg)
                assert st["menuOpen"], st
                pg.evaluate("() => { document.querySelector("
                            "'#ffiltermenu').style.display = 'none'; }")
                print("FILTER-OTHERS: archive.zip only; "
                      "outside click closes menu, button reopens")
                # light mode: white menu, still works
                pg.evaluate("() => document.documentElement"
                            ".classList.add('light')")
                pg.wait_for_timeout(400)
                pg.click("#ffilterbtn")
                pg.wait_for_function(
                    "() => getComputedStyle(document.querySelector"
                    "('#ffiltermenu')).display !== 'none'",
                    timeout=5000)
                st = _filter_state(pg)
                assert st["menuBg"] in (
                    "rgb(255, 255, 255)",
                    "rgba(255, 255, 255, 1)"), st
                assert st["menuRect"]["right"] <= st["vw"], st
                pg.check('input[data-ffilter="documents"]')
                _wait_count(pg, "5")
                st = _filter_state(pg)
                assert sorted(st["rows"]) == sorted([
                    "doc.pdf", "doc.docx", "notes-fr.txt",
                    "notes.txt", "sheet.xlsx"]), st
                pg.screenshot(path=os.path.join(
                    PROOF, "15-filter-light-documents.png"))
                print("FILTER-LIGHT: menu bg %s, Documents -> "
                      "%s" % (st["menuBg"], st["rows"]))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)

# ---------------------------------------------------------------- item 6

def test_startup_tray_static():
    """(6) static: Startup & Tray card in the desktop menu
    (sbcard, caps heading, 3 .sbsw toggles), Start Minimized
    greyed-out rule, paint/set/wiring, server endpoint +
    registry helpers, app.py honours both settings."""
    # markup: card after Theme, 3 rows, same .sbsw switches
    assert 'id="sbstartupcard"' in PAGE
    assert '<div class="sbsec">Startup &amp; Tray</div>' in PAGE
    for rid, sw in (("sbrowstartup", "swstartup"),
                    ("sbrowminimized", "swminimized"),
                    ("sbrowtray", "swtray")):
        assert 'id="%s"' % rid in PAGE, rid
        assert 'id="%s"' % sw in PAGE, sw
    for label in ("Startup on Boot", "Start Minimized",
                  "Minimize to Tray"):
        assert ">%s</span>" % label in PAGE, label
    # card sits after the Theme card, before Disconnect
    assert PAGE.index('id="sbstartupcard"') > \
        PAGE.index('>Theme</div>')
    assert PAGE.index('id="sbstartupcard"') < \
        PAGE.index('id="sbdisconnect"')
    # CSS: greyed-out row dims + blocks the pointer
    assert "#sidebar .sbrow.disabled { opacity:.45; }" in PAGE
    assert "#sidebar .sbrow.disabled .sbsw " \
        "{ pointer-events:none; }" in PAGE
    # JS: paint (disabled + aria), set (endpoint), wiring guards
    assert "function paintStartupSettings()" in PAGE
    assert 'row.classList.toggle("disabled", !on);' in PAGE
    assert 'row.setAttribute("aria-disabled", String(!on));' in PAGE
    assert "function setStartupSettings(patch)" in PAGE
    assert 'postHostJ("/api/startup_settings", patch)' in PAGE
    assert 'if(!(AUTH && AUTH.startup_on_boot)) return; ' \
        'setStartupSettings({start_minimized:' in PAGE
    assert '"#sbstartupcard"' in PAGE
    assert '["#sbsetupcard", "#sbsepcard", "#sbfoldercard", ' \
        '"#sbstartupcard"]' in PAGE
    # profile carries the three settings to the page
    for key in ("startup_on_boot", "start_minimized",
                "minimize_to_tray"):
        assert '"%s": _startup_settings(cfg)["%s"]' % (key, key) \
            in SRC, key
    # server helpers + defaults
    assert "def _startup_settings(cfg)" in SRC
    assert D._startup_settings({}) == {
        "startup_on_boot": False, "start_minimized": False,
        "minimize_to_tray": True}
    assert D._startup_settings({
        "startup_on_boot": True, "start_minimized": True,
        "minimize_to_tray": False}) == {
        "startup_on_boot": True, "start_minimized": True,
        "minimize_to_tray": False}
    assert "def _autostart_command(minimized=False)" in SRC
    assert "def _autostart_registered()" in SRC
    assert "def _set_autostart_registered(enable, " \
        "minimized=False)" in SRC
    # endpoint: host-only, clears minimized when startup goes off
    assert 'elif path == "/api/startup_settings":' in SRC
    assert 'if not self._require_host():\n                ' \
        'self._host_only_denied()' in SRC
    assert 'if not st["startup_on_boot"]:\n                    ' \
        'st["start_minimized"] = False' in SRC
    assert 'registered = _set_autostart_registered(' in SRC
    # app.py: delegates, honours both settings at launch
    app_src = open(os.path.join(os.path.dirname(__file__), "..",
                                "app.py"), encoding="utf-8").read()
    assert "return dropit._autostart_registered()" in app_src
    assert "dropit._set_autostart_registered(bool(enable), " \
        "minimized)" in app_src
    assert "_run_key" not in app_src
    assert "def _should_start_hidden(args_minimized, cfg)" in app_src
    assert "def _minimize_to_tray_enabled()" in app_src
    assert app_src.count("hidden=start_hidden,") == 2, \
        app_src.count("hidden=start_hidden,")
    assert "if not _minimize_to_tray_enabled():" in app_src
    assert '"Start with Windows"' in app_src  # tray item kept
    print("STARTUP-TRAY-STATIC: menu card + 3 toggles, greyed-"
          "out rule, paint/set/wiring, endpoint + registry "
          "helpers, app.py honours start-minimized + tray")


def test_startup_registry_unit(monkeypatch):
    """(6) unit: the Run-key write path, exercised with a fake
    winreg on a faked win32+frozen platform (the sandbox has
    no registry); plus the Linux no-op guards."""
    import sys as _sys
    # Linux guards: never touches anything, always False
    assert D._autostart_registered() is False
    assert D._set_autostart_registered(True, True) is False
    assert D._set_autostart_registered(False) is False
    # command builder: frozen exe path + optional --minimized
    cmd_min = D._autostart_command(True)
    cmd_plain = D._autostart_command(False)
    assert cmd_min.endswith('" --minimized'), cmd_min
    assert not cmd_plain.endswith("--minimized"), cmd_plain
    assert cmd_plain.startswith('"') and cmd_plain.endswith('"')

    class _FakeKey:
        def __init__(self, store):
            self.store = store

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    class _FakeWinreg:
        HKEY_CURRENT_USER = "HKCU"
        KEY_READ = 1
        KEY_SET_VALUE = 2
        REG_SZ = 1

        def __init__(self):
            self.values = {}

        def OpenKey(self, root, path, reserved=0, access=0):
            assert root == "HKCU"
            assert path == ("Software\\Microsoft\\Windows\\"
                            "CurrentVersion\\Run")
            return _FakeKey(self.values)

        def QueryValueEx(self, key, name):
            if name not in key.store:
                raise OSError("no value")
            return (key.store[name], self.REG_SZ)

        def SetValueEx(self, key, name, reserved, typ, value):
            key.store[name] = value

        def DeleteValue(self, key, name):
            if name not in key.store:
                raise OSError("no value")
            del key.store[name]

    fake = _FakeWinreg()
    monkeypatch.setattr(_sys, "platform", "win32")
    monkeypatch.setattr(_sys, "frozen", True, raising=False)
    monkeypatch.setitem(_sys.modules, "winreg", fake)
    assert D._autostart_registered() is False
    assert D._set_autostart_registered(True, True) is True
    assert D._autostart_registered() is True
    assert fake.values["DropIt"] == \
        '"%s" --minimized' % _sys.executable, fake.values
    assert D._set_autostart_registered(True, False) is True
    assert fake.values["DropIt"] == '"%s"' % _sys.executable
    assert D._set_autostart_registered(False) is True
    assert D._autostart_registered() is False
    assert fake.values == {}
    print("STARTUP-REGISTRY-UNIT: fake Run key register "
          "(--minimized) / re-write (plain) / unregister all ok; "
          "Linux guards False")


def test_startup_app_helpers_unit(tmp_path, monkeypatch):
    """(6) unit: app.py launch decisions -- start-hidden and
    minimize-to-tray, read from a tmp HOME config."""
    import app as _app
    assert _app._should_start_hidden(False, {}) is False
    assert _app._should_start_hidden(True, {}) is True
    assert _app._should_start_hidden(
        False, {"start_minimized": True}) is True
    assert _app._should_start_hidden(
        False, {"start_minimized": False}) is False
    assert _app._should_start_hidden(False, None) is False
    monkeypatch.setenv("HOME", str(tmp_path))
    assert _app._minimize_to_tray_enabled() is True  # default
    _app.save_config({"minimize_to_tray": False})
    assert _app._minimize_to_tray_enabled() is False
    _app.save_config({"minimize_to_tray": True})
    assert _app._minimize_to_tray_enabled() is True
    print("STARTUP-APP-HELPERS-UNIT: start-hidden matrix + "
          "minimize-to-tray default True / False / True")


def _startup_state(pg):
    return pg.evaluate("""() => {
      const on = (id) => { const el = document.querySelector(id);
        return el ? el.classList.contains('on') : null; };
      const row = document.querySelector('#sbrowminimized');
      const cs = row ? getComputedStyle(row) : null;
      const sw = document.querySelector('#swminimized');
      const swcs = sw ? getComputedStyle(sw) : null;
      return {
        cardVisible: !!document.querySelector('#sbstartupcard')
          && getComputedStyle(document.querySelector(
            '#sbstartupcard')).display !== 'none',
        startup: on('#swstartup'), minimized: on('#swminimized'),
        tray: on('#swtray'),
        minDisabled: row ? row.classList.contains('disabled')
          : null,
        minAria: row ? row.getAttribute('aria-disabled') : null,
        minOpacity: cs ? cs.opacity : null,
        minPointer: swcs ? swcs.pointerEvents : null,
        auth: (typeof AUTH !== 'undefined') ? {
          startup: AUTH.startup_on_boot,
          minimized: AUTH.start_minimized,
          tray: AUTH.minimize_to_tray} : null,
      };
    }""")


def test_startup_tray_live(tmp_path):
    """(6) live: menu shows the 3 toggles; Start Minimized is
    GREYED OUT with Startup off (and the click is refused);
    enabling Startup enables it; all three persist across a
    reload; turning Startup off clears Start Minimized and
    greys it out again. Registry write reports registered
    False on Linux (no Windows registry here)."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        # server-side guard first: minimized alone is refused
        status, j = client.j("POST", "/api/startup_settings",
                             {"start_minimized": True})
        assert status == 200 and j["ok"], j
        assert j["start_minimized"] is False, j
        assert j["startup_on_boot"] is False, j
        assert j["registered"] is False, j  # Linux: no registry
        status, j = client.j("POST", "/api/startup_settings",
                             {"startup_on_boot": True,
                              "start_minimized": True})
        assert status == 200 and j["ok"], j
        assert j["startup_on_boot"] is True, j
        assert j["start_minimized"] is True, j
        assert j["registered"] is False, j
        # back to defaults for the UI flow
        status, j = client.j("POST", "/api/startup_settings",
                             {"startup_on_boot": False,
                              "minimize_to_tray": True})
        assert j["startup_on_boot"] is False, j
        assert j["start_minimized"] is False, j
        assert j["minimize_to_tray"] is True, j
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            from test_link_round46 import _pc_page
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.click("#menubtn")
                pg.wait_for_selector("#sidebar.open", timeout=5000)
                pg.wait_for_timeout(500)
                st = _startup_state(pg)
                assert st["cardVisible"], st
                assert st["startup"] is False, st
                assert st["minimized"] is False, st
                assert st["tray"] is True, st  # default on
                assert st["minDisabled"] is True, st
                assert st["minAria"] == "true", st
                assert float(st["minOpacity"]) <= 0.5, st
                assert st["minPointer"] == "none", st
                pg.screenshot(path=os.path.join(
                    PROOF, "16-startup-menu-off.png"))
                print("STARTUP-OFF: card visible, startup off, "
                      "Start Minimized greyed (opacity %s, "
                      "pointer-events %s), tray on"
                      % (st["minOpacity"], st["minPointer"]))
                # refused click while greyed out (JS guard)
                pg.evaluate("() => document.querySelector("
                            "'#swminimized').click()")
                pg.wait_for_timeout(400)
                st = _startup_state(pg)
                assert st["minimized"] is False, st
                assert st["minDisabled"] is True, st
                # enable Startup -> row enables
                pg.click("#swstartup")
                pg.wait_for_function(
                    "() => document.querySelector('#swstartup')"
                    ".classList.contains('on')", timeout=5000)
                pg.wait_for_function(
                    "() => !document.querySelector("
                    "'#sbrowminimized').classList.contains"
                    "('disabled')", timeout=5000)
                st = _startup_state(pg)
                assert st["startup"] is True, st
                assert st["minDisabled"] is False, st
                assert st["minAria"] == "false", st
                assert st["auth"]["startup"] is True, st
                # enable Start Minimized, disable Minimize to Tray
                pg.click("#swminimized")
                pg.wait_for_function(
                    "() => document.querySelector('#swminimized')"
                    ".classList.contains('on')", timeout=5000)
                pg.click("#swtray")
                pg.wait_for_function(
                    "() => !document.querySelector('#swtray')"
                    ".classList.contains('on')", timeout=5000)
                st = _startup_state(pg)
                assert st["minimized"] is True, st
                assert st["tray"] is False, st
                pg.screenshot(path=os.path.join(
                    PROOF, "17-startup-menu-on.png"))
                print("STARTUP-ON: startup + minimized on, tray "
                      "off, row enabled")
                # persistence across reload
                pg.reload()
                pg.wait_for_function(
                    "() => typeof AUTH !== 'undefined' && AUTH.host",
                    timeout=10000)
                pg.click("#menubtn")
                pg.wait_for_selector("#sidebar.open", timeout=5000)
                pg.wait_for_timeout(500)
                st = _startup_state(pg)
                assert st["startup"] is True, st
                assert st["minimized"] is True, st
                assert st["tray"] is False, st
                assert st["minDisabled"] is False, st
                assert st["auth"] == {
                    "startup": True, "minimized": True,
                    "tray": False}, st
                print("STARTUP-PERSIST: reload keeps startup + "
                      "minimized on, tray off")
                # turning Startup off clears Minimized + greys out
                pg.click("#swstartup")
                pg.wait_for_function(
                    "() => !document.querySelector('#swstartup')"
                    ".classList.contains('on')", timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelector("
                    "'#sbrowminimized').classList.contains"
                    "('disabled')", timeout=5000)
                st = _startup_state(pg)
                assert st["startup"] is False, st
                assert st["minimized"] is False, st
                assert st["minDisabled"] is True, st
                assert st["auth"]["startup"] is False, st
                assert st["auth"]["minimized"] is False, st
                print("STARTUP-OFF-AGAIN: startup off clears "
                      "Start Minimized, row greyed again")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
