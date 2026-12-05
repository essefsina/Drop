"""Drop v3.1.8 -- WEB/SERVER track (round 66): PDF editor redesign.

  1. Delete Pages is a PENDING edit: the picked pages join
     st.actions as delete_pages, the preview reloads from a
     preview pdfedit job (/api/convert/pdfpage?job=...), the
     "Page X of N" label and st.pages update, the editor stays
     open (no finished/Save dialog), and a final Apply & Save
     saves the whole edited file.
  2. One save step: Apply & Save goes straight to the save
     dialog / download -- no intermediate finished window in
     the editor flow. (Convert / merge finished windows stay.)
  3. No X close button on the Edit PDF window.
  4. Cancel after changes warns "all changes will be
     discarded" and only cancels on confirm; no changes ->
     Cancel just closes.
  5. Every tool's options panel animates in on select and out
     on switching (text / highlight / draw / erase panels).
  6. Selected tool: dark solid + gold border + check, like the
     Starred button's ON state.
  7. Delete Pages is RED and never greyed out.
  8. Highlight: click-and-drag paints the rect (no
     select-text path in the editor).
  9. Draw: icon colour dots (red/yellow/white/black) +
     thickness; Text: colour + bold/italic + font choice.
 10. Undo (curved arrow + "Undo", red) + Clear edits (red).
 11. Redo (green); Undo + Redo top-right, side by side.
 12. Zoom in/out (+ Ctrl+wheel), live, coordinates intact.
 13. All toolbar buttons the same size.
 14. No "Add drawing" step -- strokes appear live as drawn.
 15. Eraser is a red classic eraser icon; tap a stroke to
     erase ONE stroke at a time (no whole-page clear).

Server: /api/convert/pdfpage?job= renders from a finished
job's output; text honours colour/bold/italic/font; rect
highlights honour colour.
"""
import ast
import http.client
import json
import os
import re
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dropit as D  # noqa: E402
import dropit_convert as CV  # noqa: E402
from test_convert_round61 import _fixtures, _live_server, _poll_job  # noqa: E402
from test_tunnel_round60 import (  # noqa: E402
    _clip_hook, _inproc_server, _inproc_teardown, _lan_url, _pc_page,
    _qr_bytes)

PROOF = "/home/hatch/workspace/dropit-proof-round66"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
CV_SRC = open(os.path.join(os.path.dirname(__file__), "..",
                          "dropit_convert.py"), encoding="utf-8").read()
PAGE = D.PAGE


def _page_scripts():
    tree = ast.parse(SRC)
    page = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            page = node.value.value
            break
    assert page is not None
    return page


def _three_page_pdf(folder, name="threepages.pdf"):
    import fitz
    doc = fitz.open()
    for i in range(3):
        p = doc.new_page()
        p.insert_text((72, 72), "DEL PAGE %d" % (i + 1), fontsize=20)
    doc.save(os.path.join(folder, name))
    doc.close()
    return os.path.join(folder, name)


# ------------------------------------------------------------ static
def test_version_is_3_1_8():
    assert D.VERSION == "3.1.8", D.VERSION


def test_page_valid():
    """Interpreted PAGE: last script node --check clean, zero lone
    surrogates, UTF-8 clean (AGENTS.md guardrail)."""
    page = _page_scripts()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    open("/tmp/r66_script.js", "w", encoding="utf-8").write(scripts[-1])
    r = subprocess.run(["node", "--check", "/tmp/r66_script.js"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")


def test_item1_delete_is_pending_edit():
    # delete joins the queued actions; no finished dialog from
    # the delete path; preview comes from a job render.
    assert 'st.actions.push({type: "delete_pages", pages:' in PAGE
    assert "wireConvSave(ed, j.job" not in PAGE
    assert 'st.previewJob = j.job' in PAGE
    assert '"&job=" + encodeURIComponent(st.previewJob)' in PAGE
    assert "recalcPages()" in PAGE
    assert "syncPreview()" in PAGE
    # server: pdfpage honours ?job=
    assert 'elif k == "job":' in SRC
    assert '_job.get("out_path")' in SRC
    print("ITEM1-STATIC: delete is a pending action + preview job; "
          "no finished window from delete")


def test_item2_apply_goes_straight_to_save():
    # Apply handler: no wireConvSave call in the editor flow;
    # direct download / bridge save instead.
    assert "wireConvSave(ed" not in PAGE
    assert 'a.href = "/api/convert/dl?job=" + encodeURIComponent(j.job);' in PAGE
    assert "window.pywebview.api.save_converted({job: j.job" in PAGE
    # Convert + merge finished windows untouched
    assert "wireConvSave(pop, j.job" in PAGE
    print("ITEM2-STATIC: editor Apply -> direct save/download; "
          "Convert/merge wireConvSave untouched")


def test_item3_no_x_button():
    ed = PAGE.split("function openPdfEditor")[1]
    ed = ed.split("window.addEventListener(\"resize\"")[0]
    assert "lkclosebtn" not in ed, "editor still has an X close button"
    assert "#pecancel" in ed
    print("ITEM3-STATIC: no X in the editor; Cancel remains")


def test_item4_cancel_warns_when_dirty():
    assert "all changes will be discarded" in PAGE
    assert 'c.id = "peconfirm"' in PAGE
    assert "Discard changes?" in PAGE
    assert "Keep editing" in PAGE
    assert "function askCancel()" in PAGE
    print("ITEM4-STATIC: Cancel confirm present")


def test_item5_tool_panels_animate():
    assert "@keyframes peoptsIn" in PAGE
    assert 'class="peopt petextrow" id="peopt-text"' in PAGE
    assert 'id="peopt-highlight"' in PAGE
    assert 'id="peopt-draw"' in PAGE
    assert 'id="peopt-erase"' in PAGE
    assert "function showToolPanel(t){" in PAGE
    assert ".peopt.show { display:flex; animation:peoptsIn .18s ease-out; }" in PAGE
    print("ITEM5-STATIC: 4 tool panels, animated in on select")


def test_item6_selected_tool_starred_style():
    m = re.search(r"\.petool\.on \{([^}]*)\}", PAGE)
    assert m, ".petool.on rule missing"
    on = m.group(1)
    assert "#231303" in on and "#fbbf24" in on, on
    assert '.petool.on::before { content:"' in PAGE
    print("ITEM6-STATIC: selected tool dark #231303 + gold border + check")


def test_item7_delete_pages_red_never_greyed():
    m = re.search(r"\.petool#pedelpages \{([^}]*)\}", PAGE)
    assert m and "#b91c1c" in m.group(1), m
    assert ".petool#pedelpages:disabled { opacity:1; cursor:pointer; }" in PAGE
    print("ITEM7-STATIC: Delete Pages red, never greyed")


def test_item8_highlight_is_drag():
    assert '{type: "highlight", page: st.page, rect:' in PAGE
    # no select-text highlight path in the editor
    assert "getSelection" not in PAGE.split(
        "function openPdfEditor")[1].split(
        "window.addEventListener(\"resize\"")[0]
    print("ITEM8-STATIC: highlight is drag-rect only")


def test_item9_draw_and_text_controls():
    for c in ("#ef4444", "#eab308", "#ffffff", "#000000"):
        assert 'data-c="%s"' % c in PAGE, c
    assert 'data-w="2"' in PAGE and 'data-w="4"' in PAGE
    assert 'data-w="6"' in PAGE
    assert 'id="petextbold"' in PAGE and 'id="petextitalic"' in PAGE
    assert 'id="petextfont"' in PAGE
    assert 'color: st.textColor, bold: st.textBold' in PAGE
    assert 'color: st.drawColor, width: st.drawWidth' in PAGE
    print("ITEM9-STATIC: draw dots+thickness, text colour/bold/italic/font")


def test_items_10_11_undo_redo_clear():
    assert 'id="peundo"' in PAGE and 'id="peredo"' in PAGE
    assert 'id="peclear"' in PAGE and ">Clear edits<" in PAGE
    assert ".pefoot .peclear { background:#b91c1c;" in PAGE
    assert ".petool#peundo { background:#b91c1c;" in PAGE
    assert ".petool#peredo { background:#15803d;" in PAGE
    assert "function commitHist(){" in PAGE
    assert "function histApply(idx){" in PAGE
    assert "Undo</button>" in PAGE and "Redo</button>" in PAGE
    # undo/redo sit in the toolbar, undo before redo
    tools = PAGE.split('<div class="petools">')[1].split("</div>")[0]
    assert tools.index("peundo") < tools.index("peredo")
    print("ITEM10/11-STATIC: Undo red + Redo green + Clear edits red, "
          "snapshot history")


def test_item12_zoom():
    assert 'id="pezoomin"' in PAGE and 'id="pezoomout"' in PAGE
    assert 'id="pezoomlbl"' in PAGE
    assert "function applyZoom(){" in PAGE
    assert "function setZoom(z){" in PAGE
    assert "ctrlKey || e.metaKey" in PAGE
    assert "img.style.width = Math.round(base * st.zoom)" in PAGE
    print("ITEM12-STATIC: zoom buttons + ctrl-wheel, img scaled")


def test_item13_uniform_toolbar():
    m = re.search(r"\.petool \{([^}]*)\}", PAGE)
    assert m, ".petool rule missing"
    rule = m.group(1)
    assert "width:132px" in rule and "height:36px" in rule, rule
    print("ITEM13-STATIC: toolbar buttons 132px x 36px uniform")


def test_item15_eraser_per_stroke():
    # classic eraser icon (lucide eraser path) on the Erase tool
    assert 'M7 21l-4.3-4.3c-1-1-1-2.5 0-3.4l9.6-9.6' in PAGE
    assert "tap a stroke, that stroke goes" in PAGE.lower() or \
        "Tap a drawn stroke to erase it" in PAGE
    assert "Clear drawing" not in PAGE
    print("ITEM15-STATIC: classic eraser icon, per-stroke erase")


def test_no_regressions_v317():
    # v3.1.7 pins: 520px done dialog, 200px merge cards +
    # ellipsis, 830px preview cap, Delete Pages replaces Crop.
    assert ".convpop.done-narrow { width:min(520px, calc(100vw - 32px)); }" in PAGE
    assert ".mcard { flex:0 0 200px; min-width:0;" in PAGE
    assert "max-width:830px" in PAGE
    assert 'data-tool="crop"' not in PAGE
    assert 'id="pedelpages"' in PAGE
    assert "discardConvJob" in PAGE
    print("NO-REGRESS: v3.1.7 done-narrow/cards/preview/Delete-Pages intact")


# ------------------------------------------------------------ server
def test_server_text_style_and_highlight_colour(tmp_path):
    """pdfedit honours text colour/bold/italic/font and rect
    highlight colour; pdfpage?job= renders the edited output."""
    import fitz
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        src = _three_page_pdf(folder, "style.pdf")
        # text: red, bold, Times on page 1
        s, j = client.j("POST", "/api/convert/pdfedit", {
            "name": "style.pdf", "actions": [
                {"type": "text", "page": 0, "x": 72, "y": 200,
                 "text": "STYLED-TEXT", "size": 14, "color": "#ef4444",
                 "bold": True, "italic": False, "font": "ti"},
                {"type": "highlight", "page": 0,
                 "rect": [72, 250, 300, 270], "color": "#4ade80"},
                {"type": "delete_pages", "pages": [1]}]})
        assert s == 200 and j["ok"], j
        st = _poll_job(client, j["job"])
        assert st["done"] and not st.get("error"), st
        # pdfpage?job= renders the EDITED file: 2 pages, page 2
        # is the old page 3.
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request("GET", "/api/convert/pdfpage?name=style.pdf&page=1&job="
                     + j["job"])
        r = conn.getresponse()
        data = r.read()
        conn.close()
        assert r.status == 200 and data[:8] == b"\x89PNG\r\n\x1a\n", r.status
        # download the edited file and check contents
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request("GET", "/api/convert/dl?job=" + j["job"])
        r = conn.getresponse()
        data = r.read()
        conn.close()
        assert r.status == 200 and data[:5] == b"%PDF-", r.status
        d = fitz.open(stream=data, filetype="pdf")
        assert len(d) == 2, len(d)
        pg0 = d[0]
        assert "STYLED-TEXT" in pg0.get_text()
        assert "DEL PAGE 3" in d[1].get_text()
        annots = list(pg0.annots() or [])
        assert annots, "highlight annot missing"
        ar = annots[0].rect
        # PyMuPDF pads highlight rects a few points out
        assert abs(ar.x0 - 72) < 6 and abs(ar.y0 - 250) < 6, ar
        d.close()
        print("SERVER: styled text + coloured highlight + delete "
              "in one job; pdfpage?job= renders edited output")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_server_fontname_map():
    assert CV._text_fontname("helv", True, True) == "hebi"
    assert CV._text_fontname("ti", True, False) == "tibo"
    assert CV._text_fontname("ti", False, True) == "tiit"
    assert CV._text_fontname("cour", True, False) == "cobo"
    assert CV._text_fontname("helv", False, False) == "helv"
    print("SERVER: font map helv/ti/cour x bold/italic ok")


# ------------------------------------------------------------ live
def test_editor_live_full_flow(tmp_path):
    """Live browser: open the 3-page editor and drive items
    1/2/4/5/6/9/10/11/12/14/15 end to end."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    from pathlib import Path
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink", {"name": "tunhome"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "tunhome")
        os.makedirs(folder, exist_ok=True)
        _fixtures(folder)
        _three_page_pdf(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 900)
            try:
                pg.wait_for_timeout(1500)
                pg.wait_for_selector(
                    "#files .frow[data-frow='threepages.pdf']", timeout=10000)
                pg.click("#files .frow[data-frow='threepages.pdf'] [data-ai]")
                pg.wait_for_selector(".aipop button[data-act='convert']",
                                    timeout=5000)
                pg.click(".aipop button[data-act='convert']")
                pg.wait_for_selector(".convpop.open", timeout=5000)
                pg.wait_for_selector(".convopt", timeout=5000)
                pg.click(".convopt:has-text('Edit PDF')")
                pg.wait_for_selector(".pdfedit.open", timeout=5000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector('#peimg'); "
                    "return i && i.complete && i.naturalWidth > 0; }",
                    timeout=15000)
                # (3) no X button anywhere in the editor
                assert pg.query_selector(".pdfedit .lkclosebtn") is None
                # (13) uniform toolbar buttons
                sizes = pg.evaluate(
                    "() => [...document.querySelectorAll('.petool')].map("
                    "b => { const r = b.getBoundingClientRect(); "
                    "return Math.round(r.width) + 'x' + Math.round(r.height); })")
                assert len(set(sizes)) == 1, sizes
                # (5) text panel visible on select; (6) selected
                # tool is dark + gold
                assert pg.is_visible("#peopt-text")
                sel = pg.evaluate(
                    "() => { const b = document.querySelector("
                    "'.petool[data-tool=\"text\"]'); const cs = "
                    "getComputedStyle(b); return {bg: cs.backgroundColor, "
                    "border: cs.borderColor, cls: b.className}; }")
                assert sel["bg"] == "rgb(35, 19, 3)", sel
                assert sel["border"] == "rgb(251, 191, 36)", sel
                pg.screenshot(path=os.path.join(
                    PROOF, "01-editor-text-panel.png"))
                # (9) text: red + bold; place it
                pg.click(".pedots[data-group='text'] .pedot[data-c='#ef4444']")
                pg.click("#petextbold")
                box = pg.evaluate(
                    "() => { const r = document.querySelector('#pecv').getBoundingClientRect(); "
                    "return {x: r.x, y: r.y, w: r.width, h: r.height}; }")
                pg.mouse.click(box["x"] + box["w"] * 0.5,
                               box["y"] + box["h"] * 0.3)
                pg.wait_for_timeout(300)
                pg.fill("#petextin", "LIVE-TEXT")
                pg.click("#petextadd")
                pg.wait_for_selector(".peannot", timeout=5000)
                assert pg.inner_text(".peannot").startswith("LIVE-TEXT")
                annot = pg.evaluate(
                    "() => { const d = document.querySelector('.peannot'); "
                    "const cs = getComputedStyle(d); return {color: cs.color, "
                    "weight: cs.fontWeight}; }")
                assert annot["color"] == "rgb(239, 68, 68)", annot
                assert int(annot["weight"]) >= 700, annot
                # (10) Undo removes the text; (11) Redo brings it back
                assert pg.is_enabled("#peundo")
                pg.click("#peundo")
                pg.wait_for_timeout(400)
                assert pg.query_selector(".peannot") is None
                assert pg.is_enabled("#peredo")
                pg.click("#peredo")
                pg.wait_for_timeout(400)
                assert pg.query_selector(".peannot") is not None
                # (8) drag-highlight + (9) draw stroke, live
                pg.click(".petool[data-tool='highlight']")
                pg.wait_for_timeout(300)
                assert pg.is_visible("#peopt-highlight")
                assert not pg.is_visible("#peopt-text")
                box = pg.evaluate(
                    "() => { const r = document.querySelector('#pecv').getBoundingClientRect(); "
                    "return {x: r.x, y: r.y, w: r.width, h: r.height}; }")
                pg.mouse.move(box["x"] + box["w"] * 0.2, box["y"] + box["h"] * 0.2)
                pg.mouse.down()
                pg.mouse.move(box["x"] + box["w"] * 0.8, box["y"] + box["h"] * 0.25,
                              steps=8)
                pg.mouse.up()
                pg.wait_for_timeout(300)
                stat = pg.inner_text("#pestat")
                assert "2 change" in stat, stat
                pg.click(".petool[data-tool='draw']")
                pg.wait_for_timeout(300)
                assert pg.is_visible("#peopt-draw")
                pg.click(".pedots[data-group='draw'] .pedot[data-c='#000000']")
                pg.mouse.move(box["x"] + box["w"] * 0.3, box["y"] + box["h"] * 0.5)
                pg.mouse.down()
                pg.mouse.move(box["x"] + box["w"] * 0.6, box["y"] + box["h"] * 0.6,
                              steps=8)
                pg.mouse.up()
                pg.wait_for_timeout(300)
                assert "3 change" in pg.inner_text("#pestat")
                pg.screenshot(path=os.path.join(
                    PROOF, "02-editor-highlight-draw.png"))
                # (15) eraser: tap the stroke, only it goes.
                # Re-measure the canvas first: switching tools
                # changes the panel, which can shift the page.
                pg.click(".petool[data-tool='erase']")
                pg.wait_for_timeout(300)
                box = pg.evaluate(
                    "() => { const r = document.querySelector('#pecv').getBoundingClientRect(); "
                    "return {x: r.x, y: r.y, w: r.width, h: r.height}; }")
                pg.mouse.click(box["x"] + box["w"] * 0.45,
                               box["y"] + box["h"] * 0.55)
                pg.wait_for_timeout(400)
                assert "2 change" in pg.inner_text("#pestat")
                # (12) zoom to 150% -- image grows, label updates
                pg.click("#pezoomin")
                pg.click("#pezoomin")
                pg.wait_for_timeout(400)
                assert pg.inner_text("#pezoomlbl") == "150%"
                zw = pg.evaluate(
                    "() => document.querySelector('#peimg').getBoundingClientRect().width")
                assert zw > 700, zw
                pg.screenshot(path=os.path.join(
                    PROOF, "03-editor-zoom-150.png"))
                pg.click("#pezoomout")
                pg.click("#pezoomout")
                pg.wait_for_timeout(300)
                assert pg.inner_text("#pezoomlbl") == "100%"
                # (4) Cancel with changes -> confirm -> Keep editing
                pg.click("#pecancel")
                pg.wait_for_selector("#peconfirm", timeout=5000)
                assert "all changes will be discarded" in pg.inner_text("#peconfirm")
                pg.screenshot(path=os.path.join(
                    PROOF, "04-cancel-confirm.png"))
                pg.click("#pekeepedit")
                pg.wait_for_timeout(300)
                assert pg.query_selector("#peconfirm") is None
                assert pg.query_selector(".pdfedit.open")
                # (1) Delete Pages: pick page 2 of 3 -> stays in
                # the editor, label becomes "Page 1 of 2"
                pg.click("#pedelpages")
                pg.wait_for_selector("#pedelpop", timeout=5000)
                pg.screenshot(path=os.path.join(
                    PROOF, "05-delete-pages-popup.png"))
                pg.eval_on_selector_all(
                    "#pedelpop input[type='checkbox']",
                    "els => { els[1].click(); }")
                pg.wait_for_timeout(300)
                assert pg.is_enabled("#pedelgo")
                pg.click("#pedelgo")
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl') && "
                    "document.querySelector('#pepagelbl').textContent "
                    "=== 'Page 1 of 2'", timeout=30000)
                assert pg.query_selector("#pesave.show") is None
                assert pg.query_selector(".pdfedit.open")
                # the preview is the edited file: go to page 2 --
                # it must show old page 3 ("DEL PAGE 3")
                pg.click("#penext")
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl').textContent "
                    "=== 'Page 2 of 2'", timeout=15000)
                pg.wait_for_timeout(600)
                pg.screenshot(path=os.path.join(
                    PROOF, "06-after-delete-page2of2.png"))
                # (2) Apply & Save -> straight to download, no
                # finished window; the file has 2 pages: text +
                # highlight kept, old page 3 second
                with pg.expect_download(timeout=30000) as dl:
                    pg.click("#peapply")
                dl.value.save_as(os.path.join(PROOF, "edited-download.pdf"))
                assert dl.value.suggested_filename.endswith("-edited.pdf")
                pg.wait_for_timeout(1200)
                assert pg.query_selector(".pdfedit.open") is None, \
                    "editor did not close after download"
                import fitz
                d = fitz.open(os.path.join(PROOF, "edited-download.pdf"))
                assert len(d) == 2, len(d)
                assert "LIVE-TEXT" in d[0].get_text()
                assert "DEL PAGE 3" in d[1].get_text()
                assert list(d[0].annots() or []), "highlight lost on save"
                d.close()
                print("LIVE-FULL: text(red/bold)+undo/redo+highlight+"
                      "draw+erase+zoom+cancel-confirm+delete->Page 1 of 2"
                      "+Apply->download 2pp ok")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_editor_cancel_clean_closes(tmp_path):
    """(4) Cancel with NO changes closes at once, no pop-up."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    from pathlib import Path
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink", {"name": "tunhome"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "tunhome")
        os.makedirs(folder, exist_ok=True)
        _fixtures(folder)
        _three_page_pdf(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 900)
            try:
                pg.wait_for_timeout(1500)
                pg.wait_for_selector(
                    "#files .frow[data-frow='threepages.pdf']", timeout=10000)
                pg.click("#files .frow[data-frow='threepages.pdf'] [data-ai]")
                pg.wait_for_selector(".aipop button[data-act='convert']",
                                    timeout=5000)
                pg.click(".aipop button[data-act='convert']")
                pg.wait_for_selector(".convpop.open", timeout=5000)
                pg.wait_for_selector(".convopt", timeout=5000)
                pg.click(".convopt:has-text('Edit PDF')")
                pg.wait_for_selector(".pdfedit.open", timeout=5000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector('#peimg'); "
                    "return i && i.complete && i.naturalWidth > 0; }",
                    timeout=15000)
                pg.click("#pecancel")
                pg.wait_for_timeout(500)
                assert pg.query_selector("#peconfirm") is None
                assert pg.query_selector(".pdfedit.open") is None
                print("LIVE-CANCEL-CLEAN: no changes -> closes at once")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
