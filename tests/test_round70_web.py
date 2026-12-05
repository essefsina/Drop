"""Drop v3.1.12 -- WEB/DESKTOP track (round 70).

  1. EDIT PAGES WINDOW near-full-editor-window (Essef's red-outline
     clarification, supersedes "thumbnails ~2x" wording): the modal
     grows to nearly the full editor window, thumbnails large
     inside it (A4 aspect, contain, never cropped), grid scrolls
     with the SAME thin scroller as the D Files tab; file previews
     (PDF / Excel / other) use that scroller too.
  2. DRAGGABLE GRIP icon between the page cards (2x3 dots): grab
     it to drag-reorder; dashed BLUE drop-target outline while
     dragging; the ‹ › buttons stay.
  3. HELPER TEXT deleted: "Pictures become new pages; a PDF adds
     its pages." is gone.
  4. SUBTITLE rewritten to exactly "Add, Delete or Drag to
     Reorder Pages." (delete-all-refused still applies).
  5. LONG FILE NAMES never crop/clutter: full name wraps at word
     boundaries, never mid-word, never clipped at the card edge.
  7. BOLD on D for non-Helvetica fonts: the v3.1.11 server fix is
     proven correct in a Windows-shaped run, but it never landed
     in Essef's RUNNING app -- the desktop zip ships loose source
     while the app he launches is the PyInstaller-frozen exe
     (build.bat), which only changes when build.bat is re-run on
     his PC. So the symptom (Helvetica bold works, TTF fonts save
     regular) is exactly the PRE-v3.1.11 fallback (regular file
     under a "-Bold" name) in a stale frozen build. v3.1.12
     closes the other half of the gap: the server now also
     searches a BUNDLED fonts/ folder (Liberation stand-ins,
     shipped in the zip, carried into the exe by build.bat), so
     bold/italic never depend on what a host PC has in its Fonts
     folder at all. Proved from the live web editor: bold text
     saved in Arial, Georgia, Verdana, Times New Roman, Trebuchet
     MS and Courier New, embedded faces inspected.
  8. ONE canonical font list (CANONICAL_FONTS.md, written by the
     APK track): exactly Helvetica, Arial, Times New Roman,
     Georgia, Verdana, Trebuchet MS, Courier New in the web
     dropdown AND the server map. Times New Roman must be present
     everywhere; bold + italic work for every font in the list.
"""
import ast
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import dropit as D  # noqa: E402
import dropit_convert as CV  # noqa: E402
from test_convert_round61 import _fixtures  # noqa: E402
from test_round69_web import (  # noqa: E402
    _canvas_box, _inproc_server, _inproc_teardown, _launch,
    _make_pdf, _make_png, _open_editor)

PROOF = "/home/hatch/workspace/dropit-proof-round70"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
CV_SRC = open(os.path.join(os.path.dirname(__file__), "..",
                          "dropit_convert.py"), encoding="utf-8").read()
PAGE = D.PAGE

CANON = ["Helvetica", "Arial", "Times New Roman", "Georgia",
         "Verdana", "Trebuchet MS", "Courier New"]
CANON_WIRE = {"Helvetica": "helv", "Arial": "arial",
              "Times New Roman": "tnr", "Georgia": "georgia",
              "Verdana": "verdana", "Trebuchet MS": "trebuchet",
              "Courier New": "cour"}
BOLD_FONTS = ["arial", "georgia", "verdana", "tnr", "trebuchet",
              "cour"]
LIB = "/usr/share/fonts/truetype/liberation"
WIN_NAMES = {
    "arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf",
              "arialbi.ttf"),
    "tnr": ("times.ttf", "timesbd.ttf", "timesi.ttf",
            "timesbi.ttf"),
    "georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf",
                "georgiaz.ttf"),
    "verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf",
                "verdanaz.ttf"),
    "trebuchet": ("trebuc.ttf", "trebucbd.ttf", "trebucit.ttf",
                  "trebucbi.ttf"),
}
WIN_FILL = {  # Liberation stand-in bytes per Windows file name
    "arial.ttf": "LiberationSans-Regular.ttf",
    "arialbd.ttf": "LiberationSans-Bold.ttf",
    "ariali.ttf": "LiberationSans-Italic.ttf",
    "arialbi.ttf": "LiberationSans-BoldItalic.ttf",
    "times.ttf": "LiberationSerif-Regular.ttf",
    "timesbd.ttf": "LiberationSerif-Bold.ttf",
    "timesi.ttf": "LiberationSerif-Italic.ttf",
    "timesbi.ttf": "LiberationSerif-BoldItalic.ttf",
    "georgia.ttf": "LiberationSerif-Regular.ttf",
    "georgiab.ttf": "LiberationSerif-Bold.ttf",
    "georgiai.ttf": "LiberationSerif-Italic.ttf",
    "georgiaz.ttf": "LiberationSerif-BoldItalic.ttf",
    "verdana.ttf": "LiberationSans-Regular.ttf",
    "verdanab.ttf": "LiberationSans-Bold.ttf",
    "verdanai.ttf": "LiberationSans-Italic.ttf",
    "verdanaz.ttf": "LiberationSans-BoldItalic.ttf",
    "trebuc.ttf": "LiberationSans-Regular.ttf",
    "trebucbd.ttf": "LiberationSans-Bold.ttf",
    "trebucit.ttf": "LiberationSans-Italic.ttf",
    "trebucbi.ttf": "LiberationSans-BoldItalic.ttf",
}


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


def _fake_win_fonts(root):
    """A fake C:\\Windows\\Fonts: the real Windows file names
    filled with Liberation stand-in bytes (no MS fonts exist
    on this Linux box)."""
    fonts = os.path.join(root, "Fonts")
    os.makedirs(fonts, exist_ok=True)
    for win_name, lib_name in WIN_FILL.items():
        shutil.copy(os.path.join(LIB, lib_name),
                    os.path.join(fonts, win_name))
    return root


def _dropdown_options():
    m = re.search(r'<select id="petextfont"[^>]*>(.*?)</select>',
                  PAGE, re.S)
    assert m, "font select missing from PAGE"
    return re.findall(r'<option value="([^"]+)">([^<]+)</option>',
                      m.group(1))


def _span_for(out, text):
    import fitz
    d = fitz.open(out)
    spans = [s for b in d[0].get_text("dict")["blocks"]
             for l in b.get("lines", []) for s in l["spans"]
             if s["text"].strip() == text]
    d.close()
    assert spans, (text, "span missing")
    return spans[0]


def _make_dense_pdf(folder, name, pages):
    """A form-like PDF: title + many text lines per page, so a
    thumbnail shows genuinely readable page content (a single
    line on a blank page proves nothing about readability)."""
    import fitz
    doc = fitz.open()
    lines = ["Applicant name: Shahriar Fahim",
             "Address: 26239 Flamingo Ave, Hayward CA 94544",
             "Phone: (510) 555-0148  Email: essef@example.com",
             "Application for tenancy -- month to month",
             "Monthly rent: $1,850  Deposit: $1,850",
             "Move-in date: December 1, 2026",
             "Employer: Balance Staffing, Fremont CA",
             "Emergency contact: Emalee Bennett-Hofmann",
             "Vehicle: 2016 Nissan Leaf, license 7XYZ123",
             "Pets: none  Smokers: none",
             "References available on request.",
             "Signature: ______________________  Date: ________"]
    for i in range(pages):
        p = doc.new_page(width=612, height=792)
        p.insert_text((54, 72),
                      "EDIT PAGE %d -- APPLICATION FORM" % (i + 1),
                      fontsize=16, fontname="helv")
        y = 112
        for ln in lines:
            p.insert_text((54, y), ln, fontsize=11,
                          fontname="helv")
            y += 24
    doc.save(os.path.join(folder, name))
    doc.close()
    return os.path.join(folder, name)


# ------------------------------------------------------------------ static

def test_version_is_3_1_12():
    assert D.VERSION == "3.1.12", D.VERSION
    assert 'VERSION = "3.1.12"' in SRC
    print("VERSION: 3.1.12")


def test_page_valid():
    """Interpreted PAGE: scripts node-check, zero lone
    surrogates, UTF-8 encodes (AGENTS.md guardrail)."""
    page = _interpreted_page()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    for i, s in enumerate(scripts):
        open("/tmp/r70_script_%d.js" % i, "w",
             encoding="utf-8").write(s)
        r = subprocess.run(["node", "--check",
                            "/tmp/r70_script_%d.js" % i],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")
    print("PAGE-VALID: %d script blocks node-clean, no surrogates"
          % len(scripts))


def test_item1_modal_near_full_window_static():
    """Item 1 (clarified): the Edit Pages WINDOW is near-full
    editor window; thumbnails large inside, aspect-true,
    never cropped; the grid scrolls with the Files-tab thin
    scroller; file previews use the same scroller."""
    assert ("width:min(1760px, calc(100vw - 24px)); "
            "height:calc(100dvh - 32px);") in PAGE
    assert "width:min(560px, calc(100vw - 32px))" not in PAGE
    assert ".peeditpop { position:fixed; z-index:3001;" in PAGE
    assert "display:flex; flex-direction:column; " in PAGE
    assert "overflow:hidden; background:var(--card);" in PAGE
    # thumbnails: ~2x the old 110px, A4 aspect, contain (never
    # cover-cropped)
    assert ".peeditpop .peecard { position:relative; " \
        "flex:0 0 208px; width:208px;" in PAGE
    assert "aspect-ratio:1 / 1.414;" in PAGE
    assert "object-fit:contain;" in PAGE
    assert "height:110px; object-fit:cover;" not in PAGE
    # the grid is the scroller: flex column, thin Files-tab style
    assert ".peeditpop .peegrid { display:flex; flex-wrap:wrap;" \
        in PAGE
    assert "flex:1 1 auto; min-height:0; overflow-y:auto;" in PAGE
    assert ".peeditpop .peegrid { display:flex; flex-wrap:wrap; " \
        "gap:10px; align-content:flex-start; flex:1 1 auto; " \
        "min-height:0; overflow-y:auto; margin-bottom:12px; " \
        "padding-right:4px; scrollbar-width:thin; " \
        "scrollbar-color:#2a3560 transparent; }" in PAGE
    assert ".peeditpop .peegrid::-webkit-scrollbar { " \
        "width:8px; height:8px; }" in PAGE
    assert ".peeditpop .peegrid::-webkit-scrollbar-thumb { " \
        "background:#2a3560; border-radius:8px; }" in PAGE
    assert "html.light .peeditpop .peegrid::-webkit-scrollbar-thumb " \
        "{ background:#b6c2d4; }" in PAGE
    # file previews (PDF / Excel / other) share the scroller
    assert ".previewbox .pvbody { overflow:auto; " in PAGE
    assert ".previewbox .pvbody { overflow:auto; min-height:120px;" \
        in PAGE
    assert ".previewbox .pvbody::-webkit-scrollbar { " \
        "width:8px; height:8px; }" in PAGE
    assert ".previewbox .pvbody::-webkit-scrollbar-thumb { " \
        "background:#2a3560; border-radius:8px; }" in PAGE
    assert "html.light .previewbox .pvbody::-webkit-scrollbar-thumb " \
        "{ background:#b6c2d4; }" in PAGE
    # the PDF editor page area shares it too
    assert ".pepage { position:relative; overflow:auto; " in PAGE
    assert "scrollbar-width:thin; scrollbar-color:#2a3560 " \
        "transparent; }" in PAGE
    assert ".pepage::-webkit-scrollbar-thumb { " \
        "background:#2a3560; border-radius:8px; }" in PAGE
    assert "html.light .pepage::-webkit-scrollbar-thumb { " \
        "background:#b6c2d4; }" in PAGE
    print("ITEM1-STATIC: modal near-full-window, thumbs 208px "
          "A4 contain, Files-tab scroller on grid + previews")


def test_item2_grip_static():
    """Item 2: a grip-dots handle between the page cards,
    draggable, dashed BLUE drop-target outline; ‹ › stay."""
    assert ".peeditpop .peegrip { flex:0 0 26px;" in PAGE
    assert "cursor:grab;" in PAGE
    assert ".peeditpop .peegrip .dots { width:12px; height:18px;" \
        in PAGE
    assert "background-image:radial-gradient(circle, currentColor" \
        in PAGE
    assert ".peeditpop .peegrip.droptarget { outline:2px dashed " \
        "#3b82f6;" in PAGE
    assert ".peeditpop .peeunit { display:flex; gap:6px;" in PAGE
    assert 'grip.className = "peegrip"; grip.draggable = true;' \
        in PAGE
    assert 'grip.title = "Drag to reorder";' in PAGE
    assert 'grip.classList.add("droptarget")' in PAGE
    assert 'grip.classList.remove("droptarget")' in PAGE
    assert 'unit.className = "peeunit";' in PAGE
    # the grip drags the same card/group as dragging the card
    assert 'grip.addEventListener("dragstart"' in PAGE
    assert 'grip.addEventListener("drop"' in PAGE
    assert 'card.addEventListener("dragstart"' in PAGE
    # the ‹ › reorder buttons are still there
    assert 'up.textContent = "‹"; up.title = "Move up";' in PAGE
    assert 'dn.textContent = "›"; dn.title = "Move down";' in PAGE
    print("ITEM2-STATIC: grip handle + blue dashed drop target, "
          "move buttons kept")


def test_item3_helper_gone_static():
    """Item 3: the helper line is deleted, nothing replaces it."""
    assert "Pictures become new pages; a PDF adds its pages." \
        not in PAGE
    assert "peehint" not in PAGE
    print("ITEM3-STATIC: helper text gone")


def test_item4_subtitle_static():
    """Item 4: the subtitle is exactly the new wording."""
    assert "Add, Delete or Drag to Reorder Pages." in PAGE
    assert "Delete, add or reorder pages. At least one page " \
        "must stay." not in PAGE
    # the delete-all-refused rule still applies functionally
    assert 'warn.textContent = "At least one page must stay.";' \
        in PAGE
    print("ITEM4-STATIC: subtitle rewritten, refuse-rule kept")


def test_item5_long_names_static():
    """Item 5: long file names wrap at word boundaries, never
    mid-word, never clipped at the card edge."""
    assert 'nm.className = "nm";' in PAGE
    assert ".peeditpop .peecard .peelbl .nm { min-width:0; " \
        "overflow-wrap:break-word; word-break:normal; }" in PAGE
    assert ".peeditpop .peecard .peefile { position:absolute;" \
        in PAGE
    assert "overflow-wrap:break-word; word-break:normal; " \
        "white-space:normal; text-overflow:clip; }" in PAGE
    # the old clipping chip (nowrap + ellipsis) is gone
    m = re.search(r"\.peeditpop \.peecard \.peefile \{[^}]*\}",
                  PAGE)
    assert m and "text-overflow:ellipsis" not in m.group(0), m
    assert m and "white-space:nowrap" not in m.group(0), m
    print("ITEM5-STATIC: names wrap at word boundaries, no "
          "ellipsis clip")


def test_item8_canonical_fonts_static():
    """Item 8: the web dropdown is exactly the 7 canonical
    fonts (CANONICAL_FONTS.md), in order; the server map
    resolves every one in all 4 styles."""
    opts = _dropdown_options()
    assert [label for _, label in opts] == CANON, opts
    assert [v for v, _ in opts] == [CANON_WIRE[n] for n in CANON], \
        opts
    canon_path = "/home/hatch/workspace/dropit-proof-round70/" \
        "CANONICAL_FONTS.md"
    assert os.path.isfile(canon_path), canon_path
    canon = open(canon_path, encoding="utf-8").read()
    for name in CANON:
        assert name in canon, name
    for wire in CANON_WIRE.values():
        for bold, ital in ((False, False), (True, False),
                           (False, True), (True, True)):
            fn, _ff = CV._text_font(wire, bold, ital)
            # Base-14 faces use short names (hebo/cobo/...);
            # TTF faces use -Bold/-Italic suffixes
            if bold:
                assert "Bold" in fn or fn in (
                    "hebo", "tibo", "cobo", "hebi", "tibi",
                    "cobi"), (wire, bold, ital, fn)
            if ital:
                assert ("Italic" in fn or "Oblique" in fn or fn in (
                    "heit", "tiit", "coit", "hebi", "tibi",
                    "cobi")), (wire, bold, ital, fn)
    # old picker keys still resolve server-side (back-compat
    # for actions saved before 3.1.12) but are NOT offered
    assert CV._text_font("serif", True, False)[0] in (
        "TimesNewRoman-Bold", "tibo")
    assert CV._text_font("mono", True, False)[0] == "cobo"
    assert CV._text_font("ti", True, False)[0] == "tibo"
    print("ITEM8-STATIC: dropdown is exactly the 7 canonical "
          "fonts; server resolves all 4 styles each")


def test_item7_bold_server_windows_shaped(tmp_path):
    """Item 7, server proof on a Windows-shaped run: the fake
    C:\\Windows\\Fonts holds the real Windows file names, so
    the win32 branch of _find_font_file is what resolves them.
    Bold text saved in every TTF font + Courier New must embed
    a real bold face (flags bold bit + Bold in the face name).
    """
    import fitz
    winroot = _fake_win_fonts(str(tmp_path / "winroot"))
    base = str(tmp_path / "base.pdf")
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    doc.save(base)
    doc.close()
    with mock.patch.object(sys, "platform", "win32"):
        with mock.patch.dict(os.environ,
                             {"SystemRoot": winroot}):
            CV._FONT_FILE_CACHE.clear()
            for font in BOLD_FONTS:
                acts = [{"type": "text", "page": 0, "x": 72,
                         "y": 100, "text": "BOLD-" + font,
                         "size": 20, "color": "#000000",
                         "bold": True, "italic": False,
                         "font": font}]
                out = CV.apply_pdf_edits(base, acts,
                                         str(tmp_path))
                s = _span_for(out, "BOLD-" + font)
                assert s["flags"] & 16, (font, s)
                assert "Bold" in s["font"], (font, s)
                os.remove(out)
            # italic spot-check on a TTF face
            acts = [{"type": "text", "page": 0, "x": 72, "y": 100,
                     "text": "ITAL", "size": 20, "color": "#000000",
                     "bold": False, "italic": True,
                     "font": "georgia"}]
            out = CV.apply_pdf_edits(base, acts, str(tmp_path))
            s = _span_for(out, "ITAL")
            assert s["flags"] & 2 and "Italic" in s["font"], s
            os.remove(out)
    print("ITEM7-WINSHAPED: bold embeds a Bold face for "
          "arial/georgia/verdana/tnr/trebuchet/cour on a "
          "Windows-shaped run")


def test_item7_bundled_fallback(tmp_path):
    """Item 7, bundled-fonts proof: with the system font dirs
    EMPTY (win32 branch, empty Fonts folder), the bundled
    fonts/ folder still answers -- bold never depends on the
    host's Fonts folder. Also asserts the shipped folder is
    really in the tree (so build.bat can carry it)."""
    import fitz
    shipped = os.path.join(os.path.dirname(__file__), "..",
                           "fonts")
    for name in ("LiberationSans-Regular.ttf",
                 "LiberationSans-Bold.ttf",
                 "LiberationSans-Italic.ttf",
                 "LiberationSans-BoldItalic.ttf",
                 "LiberationSerif-Regular.ttf",
                 "LiberationSerif-Bold.ttf",
                 "LiberationSerif-Italic.ttf",
                 "LiberationSerif-BoldItalic.ttf",
                 "OFL.txt", "README.md"):
        assert os.path.isfile(os.path.join(shipped, name)), name
    bundled = str(tmp_path / "bundled")
    os.makedirs(bundled, exist_ok=True)
    for name in os.listdir(shipped):
        if name.endswith(".ttf"):
            shutil.copy(os.path.join(shipped, name),
                        os.path.join(bundled, name))
    empty_root = str(tmp_path / "emptywin")
    os.makedirs(os.path.join(empty_root, "Fonts"), exist_ok=True)
    base = str(tmp_path / "base.pdf")
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    doc.save(base)
    doc.close()
    with mock.patch.object(sys, "platform", "win32"):
        with mock.patch.dict(os.environ,
                             {"SystemRoot": empty_root}):
            with mock.patch.object(CV, "_bundled_fonts_dir",
                                   return_value=bundled):
                CV._FONT_FILE_CACHE.clear()
                fn, ff = CV._text_font("arial", True, False)
                assert ff and ff.startswith(bundled), (fn, ff)
                assert fn == "Arial-Bold", fn
                acts = [{"type": "text", "page": 0, "x": 72,
                         "y": 100, "text": "BUNDLED-BOLD",
                         "size": 20, "color": "#000000",
                         "bold": True, "italic": False,
                         "font": "arial"}]
                out = CV.apply_pdf_edits(base, acts,
                                         str(tmp_path))
                s = _span_for(out, "BUNDLED-BOLD")
                assert s["flags"] & 16 and "Bold" in s["font"], s
                os.remove(out)
    print("ITEM7-BUNDLED: empty system Fonts dir still yields a "
          "real Bold face via bundled fonts/")


def test_item7_no_regular_under_bold_name():
    """Item 7 invariant: with NO styled file anywhere, the map
    falls back to the Base-14 bold/italic face -- never the
    regular face under a "-Bold"/"-Italic" name (the v3.1.10
    bug that made bold silently do nothing)."""
    with mock.patch.object(CV, "_find_font_file",
                           return_value=None):
        assert CV._text_font("georgia", True, False) == (
            "tibo", None)
        assert CV._text_font("georgia", False, True) == (
            "tiit", None)
        assert CV._text_font("verdana", True, True) == (
            "hebi", None)
        assert CV._text_font("arial", True, False) == (
            "hebo", None)
    print("ITEM7-INVARIANT: no-file fallback is Base-14 bold, "
          "never regular-under-Bold")


# -------------------------------------------------------------------- live

def test_item1_2_5_editpages_live(tmp_path):
    """Items 1/2/5, live browser: the Edit Pages modal is
    near-full-window with large readable thumbnails and a
    grip per card; dragging a grip reorders (dashed blue
    drop-target shows on hover); a long file name shows in
    full with no clipping."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    from pathlib import Path
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r70edit"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "r70edit")
        os.makedirs(folder, exist_ok=True)
        _fixtures(folder)
        # 10 pages: 3 grid rows at 4 units/row, so the grid
        # genuinely overflows and the scroller exists to test
        _make_dense_pdf(folder, "fourpages.pdf", 10)
        long_name = ("DDSS Live Scan Form_EMALEE-JOHNSON-"
                     "Application-edited.pdf")
        long_pdf = _make_pdf(str(tmp_path), long_name, 2, "LONG")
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
                pg.wait_for_selector("#peegrid > .peeunit",
                                     timeout=5000)
                # ---- item 1: modal geometry + thumbnail size
                geom = pg.evaluate("""() => {
                  const vw = window.innerWidth, vh = window.innerHeight;
                  const m = document.querySelector('#peeditpop')
                    .getBoundingClientRect();
                  const img = document.querySelector(
                    '#peegrid .peecard img').getBoundingClientRect();
                  const g = document.querySelector('#peegrid');
                  const cs = getComputedStyle(g);
                  return {vw, vh, mw: m.width, mh: m.height,
                          mx: m.x, my: m.y,
                          iw: img.width, ih: img.height,
                          ratio: img.width / img.height,
                          scrollH: g.scrollHeight,
                          clientH: g.clientHeight,
                          sbWidth: cs.scrollbarWidth,
                          overflowY: cs.overflowY};
                }""")
                assert geom["mw"] >= 0.9 * geom["vw"], geom
                assert geom["mh"] >= 0.9 * geom["vh"], geom
                assert geom["mx"] <= 20 and geom["my"] <= 20, geom
                assert geom["iw"] >= 190, geom
                assert geom["ih"] >= 200, geom
                assert abs(geom["ratio"] - 1 / 1.414) < 0.06, geom
                assert geom["scrollH"] > geom["clientH"], geom
                assert geom["sbWidth"] == "thin", geom
                assert geom["overflowY"] == "auto", geom
                assert pg.inner_text(".peesub") == \
                    "Add, Delete or Drag to Reorder Pages."
                assert "Pictures become new pages" not in \
                    pg.inner_text("#peeditpop")
                # ---- item 2: one grip per card, visible, grab
                grips = pg.query_selector_all(
                    "#peegrid > .peeunit > .peegrip")
                cards = pg.query_selector_all(
                    "#peegrid > .peeunit > .peecard")
                assert len(grips) == len(cards) == 10, \
                    (len(grips), len(cards))
                grip_geom = pg.evaluate("""() => {
                  const g = document.querySelector(
                    '#peegrid > .peeunit > .peegrip');
                  const b = g.getBoundingClientRect();
                  const d = g.querySelector('.dots')
                    .getBoundingClientRect();
                  return {w: b.width, h: b.height,
                          cursor: getComputedStyle(g).cursor,
                          dotsW: d.width, dotsH: d.height,
                          title: g.title};
                }""")
                assert grip_geom["w"] == 26, grip_geom
                assert grip_geom["h"] >= 200, grip_geom
                assert grip_geom["cursor"] == "grab", grip_geom
                assert grip_geom["dotsW"] == 12, grip_geom
                assert grip_geom["dotsH"] == 18, grip_geom
                assert grip_geom["title"] == "Drag to reorder", \
                    grip_geom
                # move buttons still present on every card
                assert len(pg.query_selector_all(
                    "#peegrid .peemv button")) == 20
                # ---- item 2: drag grip 0 onto grip 2 -- the
                # dashed BLUE drop-target shows, order changes.
                # (Synthetic DragEvents with a stubbed
                # dataTransfer: the browser's native drag
                # initiation cannot be scripted; the handlers
                # themselves -- dragstart/dragover/drop -- are
                # the real code under test.)
                drag = pg.evaluate("""() => {
                  const mkDt = () => ({effectAllowed: 'move',
                    dropEffect: 'move', files: [], types: [],
                    setData(){}, getData(){ return ''; },
                    clearData(){}, setDragImage(){}});
                  const grips = [...document.querySelectorAll(
                    '#peegrid > .peeunit > .peegrip')];
                  const fire = (el, type) => {
                    const ev = new DragEvent(type, {bubbles: true,
                      cancelable: true});
                    Object.defineProperty(ev, 'dataTransfer',
                      {value: mkDt()});
                    el.dispatchEvent(ev);
                  };
                  fire(grips[0], 'dragstart');
                  fire(grips[2], 'dragover');
                  const t = grips[2];
                  const cs = getComputedStyle(t);
                  const outlined = t.classList.contains(
                    'droptarget') && cs.outlineStyle === 'dashed'
                    && cs.outlineColor === 'rgb(59, 130, 246)';
                  fire(grips[2], 'drop');
                  fire(grips[0], 'dragend');
                  return {outlined};
                }""")
                assert drag["outlined"], drag
                pg.wait_for_timeout(600)
                first = pg.locator(
                    "#peegrid > .peeunit > .peecard").first.locator(
                        ".peelbl .nm").inner_text()
                assert first.startswith("Page 2"), first
                # ---- item 5: long file name shows in full,
                # wrapped, never clipped at the card edge
                pg.set_input_files("#peeaddin", [long_pdf])
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#peegrid > .peeunit').length === 11",
                    timeout=15000)
                pg.wait_for_timeout(500)
                label = pg.evaluate("""() => {
                  const card = document.querySelector(
                    '.peecard.peefilecard');
                  const nm = card.querySelector('.peelbl .nm');
                  const chip = card.querySelector('.peefile');
                  const cr = card.getBoundingClientRect();
                  const lr = nm.getBoundingClientRect();
                  return {nmText: nm.textContent,
                          chipText: chip.textContent,
                          nmScroll: nm.scrollWidth,
                          nmClient: nm.clientWidth,
                          chipScroll: chip.scrollWidth,
                          chipClient: chip.clientWidth,
                          inside: lr.left >= cr.left - 1 &&
                            lr.right <= cr.right + 1 &&
                            lr.top >= cr.top - 1 &&
                            lr.bottom <= cr.bottom + 1};
                }""")
                assert long_name in label["nmText"], label
                assert "2 pages" in label["nmText"], label
                assert label["chipText"] == long_name, label
                assert label["nmScroll"] <= label["nmClient"] + 1, \
                    label
                assert label["chipScroll"] <= label["chipClient"] + 1, \
                    label
                assert label["inside"], label
                pg.screenshot(path=os.path.join(
                    PROOF, "01-editpages-near-full.png"))
                # second shot, scrolled to the long-name card
                # (row 3): the full wrapped name must be
                # readable in the picture, not just in the DOM
                pg.evaluate("() => { const g = document."
                            "querySelector('#peegrid'); "
                            "g.scrollTop = g.scrollHeight; }")
                pg.wait_for_timeout(400)
                pg.screenshot(path=os.path.join(
                    PROOF, "02-long-name-card.png"))
                pg.click("#peecancel")
                pg.wait_for_timeout(800)
                assert pg.inner_text("#pepagelbl") == "Page 1 of 10"
                print("EDITPAGES-LIVE: modal %.0fx%.0f of %.0fx%.0f, "
                      "thumb %.0fx%.0f ratio %.2f, grip drag "
                      "Page 1 -> after Page 2, long name full" % (
                          geom["mw"], geom["mh"], geom["vw"],
                          geom["vh"], geom["iw"], geom["ih"],
                          geom["ratio"]))
                ctx.close()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_item7_bold_from_editor_live(tmp_path):
    """Item 7, live browser: bold text typed in the web editor
    in Arial, Georgia, Verdana, Times New Roman, Trebuchet MS
    and Courier New, Apply & Save, downloaded PDF inspected --
    every one must carry a real Bold face (not the preview's
    fontWeight fake)."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    from pathlib import Path
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r70bold"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "r70bold")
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
                # the font dropdown offers exactly the 7
                # canonical fonts, in order
                opts = pg.evaluate(
                    "() => [...document.querySelectorAll("
                    "'#petextfont option')].map(o => "
                    "o.value + '=' + o.textContent)")
                assert opts == ["helv=Helvetica", "arial=Arial",
                                "tnr=Times New Roman",
                                "georgia=Georgia",
                                "verdana=Verdana",
                                "trebuchet=Trebuchet MS",
                                "cour=Courier New"], opts
                pg.click(".petool[data-tool='text']")
                pg.wait_for_timeout(300)
                box = _canvas_box(pg)
                for i, font in enumerate(BOLD_FONTS):
                    pg.select_option("#petextfont", font)
                    pg.wait_for_timeout(150)
                    if "sel" not in (pg.get_attribute(
                            "#petextbold", "class") or ""):
                        pg.click("#petextbold")
                        pg.wait_for_timeout(150)
                    pg.mouse.click(
                        box["x"] + box["w"] * 0.25,
                        box["y"] + box["h"] * (0.12 + i * 0.08))
                    pg.wait_for_timeout(200)
                    pg.fill("#petextin", "BOLD-" + font)
                    pg.click("#petextadd")
                    pg.wait_for_selector(
                        ".peannot >> text=BOLD-%s" % font,
                        timeout=5000)
                assert "6 change" in pg.inner_text("#pestat")
                pg.screenshot(path=os.path.join(
                    PROOF, "02-bold-editor.png"))
                with pg.expect_download(timeout=30000) as dl:
                    pg.click("#peapply")
                out = os.path.join(PROOF, "bold-from-editor.pdf")
                dl.value.save_as(out)
                assert dl.value.suggested_filename.endswith(
                    "-edited.pdf")
                pg.wait_for_timeout(1200)
                import fitz
                d = fitz.open(out)
                got = []
                for font in BOLD_FONTS:
                    s = _span_for(out, "BOLD-" + font)
                    assert s["flags"] & 16, (font, s)
                    assert "Bold" in s["font"], (font, s)
                    got.append("%s -> %s" % (font, s["font"]))
                d.close()
                print("BOLD-LIVE: saved from the editor:\n  %s"
                      % "\n  ".join(got))
                ctx.close()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
