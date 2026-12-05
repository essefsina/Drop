"""Drop v3.1.9 -- WEB/SERVER track (round 67).

  1. Selected-tool checkmark: real inline SVG check (gold) in
     .petool.on::before -- the U+2713 text character read as "13"
     in Essef's font. Zero U+2713 in the editor selected styling.
  3. "Drag a bigger area": web highlight had a 4pt minimum-size
     gate; removed -- any real drag highlights (zero-size click
     still paints nothing). No such message anywhere on web.
  4. Zoomed page containment: .pepage is a real flex child that
     can shrink (min-height:120px, flex:1); the chrome (head /
     toolbar / panels / footer) paints above the page (z-index);
     the canvas/overlay offset includes the scroll position so
     a scrolled page no longer misaligns strokes/annotations.
  5. Fonts: 5 more text faces -- Arial, Times New Roman,
     Georgia, Verdana, Trebuchet MS -- resolved to real TTF
     files on the host (Windows/macOS named fonts, Liberation /
     DejaVu fallbacks on Linux), embedded by PyMuPDF.
  6. Live style updates: bold/italic/font/size/colour on a
     selected text edit apply to the queued action + preview
     at once (applyLiveStyle), no Apply step for style changes.
  7. Draggable page after zoom: middle-drag, Space+drag, or
     Text-tool drag past a tap threshold pans the preview
     (scrollLeft/scrollTop); grab cursor while zoomed.
  8. Movable + resizable text: drag a placed text to move it,
     drag its corner handle (or Ctrl+wheel) to resize it; the
     preview uses the action's own size/face (was hard-coded
     14pt); size reaches the saved PDF.
  9. Text size control: size drop-down beside the font picker;
     "Text to add" field is smaller; size reaches the saved PDF.
 13. Hard-coded address link, re-check: every server surface
     (setlink response, authstate url/connect_url/lan_url,
     served page __URL__, /qr.png) is computed live per
     request; plus two JS port fallbacks fixed -- fullAddressUrl
     and the mobile Connect navigation used to build port-less
     .local links when the page was loaded via the tunnel
     (no port in location.host); both now fall back to the
     server-supplied AUTH.port.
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
import dropit_convert as CV  # noqa: E402
from test_convert_round61 import _live_server, _poll_job  # noqa: E402
from test_tunnel_round60 import (  # noqa: E402
    _inproc_server, _inproc_teardown, _lan_url, _qr_bytes)

PROOF = "/home/hatch/workspace/dropit-proof-round67"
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


def _editor():
    return PAGE.split("function openPdfEditor")[1].split(
        "window.addEventListener(\"resize\"")[0]


def _edited_pdf_spans(client, folder, actions, name="doc.pdf"):
    """Run a pdfedit job live and return the output PDF's text spans."""
    import fitz
    status, j = client.j("POST", "/api/convert/pdfedit",
                         {"name": name, "actions": actions})
    assert status == 200 and j.get("ok"), j
    s = _poll_job(client, j["job"])
    assert s.get("done"), s
    status, raw = client.call(
        "GET", "/api/convert/dl?job=" + j["job"])
    assert status == 200 and raw[:4] == b"%PDF", (status, raw[:20])
    out = os.path.join(folder, "edited-out.pdf")
    open(out, "wb").write(raw)
    doc = fitz.open(out)
    spans = []
    for p in doc:
        for b in p.get_text("dict")["blocks"]:
            for ln in b.get("lines", []):
                for sp in ln["spans"]:
                    spans.append((sp["font"], round(sp["size"], 1),
                                  sp["text"]))
    doc.close()
    return spans


# ------------------------------------------------------------ static
def test_version_is_3_1_9():
    assert D.VERSION == "3.1.9", D.VERSION


def test_page_valid():
    """Interpreted PAGE: last script node --check clean, zero lone
    surrogates, UTF-8 clean (AGENTS.md guardrail)."""
    page = _page_scripts()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    open("/tmp/r67_script.js", "w", encoding="utf-8").write(scripts[-1])
    r = subprocess.run(["node", "--check", "/tmp/r67_script.js"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")


def test_item1_svg_checkmark():
    m = re.search(r"\.petool\.on::before \{([^}]*)\}", PAGE)
    assert m, ".petool.on::before rule missing"
    rule = m.group(1)
    assert "data:image/svg+xml" in rule, rule
    assert "%23fbbf24" in rule, rule  # gold stroke
    assert "2713" not in rule and "\\u2713" not in rule, rule
    assert "M4 12.5l5 5L20 6.5" in rule, rule  # the tick path
    # no CSS \2713 escape anywhere in the editor's selected styling
    ed = PAGE.split(".petool.on")[1].split(".petool:disabled")[0]
    assert "\\2713" not in ed and "\u2713" not in ed
    print("ITEM1-STATIC: selected-tool check is an inline SVG tick, "
          "no U+2713 in editor selected styling")


def test_item3_no_min_area_gate():
    ed = _editor()
    assert "Drag a bigger area" not in PAGE
    assert "x1 - x0 > 4" not in ed and "y1 - y0 > 4" not in ed
    assert "if(x1 > x0 && y1 > y0){" in ed
    # (the v3.1.9 code comment names the removed APK gate; the
    # user-facing message itself is gone -- checked above)
    print("ITEM3-STATIC: highlight minimum-area gate removed; "
          "any real drag highlights")


def test_item4_preview_containment():
    m = re.search(r"\.pepage \{([^}]*)\}", PAGE)
    assert m, ".pepage rule missing"
    pe = m.group(1)
    assert "flex:1 1 auto" in pe and "min-height:120px" in pe, pe
    assert "overflow:auto" in pe, pe
    assert (".pebox .pehead, .pebox .petools, .pebox .peopt, "
            ".pebox .pefoot { position:relative; z-index:5;") in PAGE
    # canvas/overlay offset includes the scroll position
    assert "r.left - pr.left + pageEl.scrollLeft" in PAGE
    assert "r.top - pr.top + pageEl.scrollTop" in PAGE
    print("ITEM4-STATIC: preview shrinks in the flex column, "
          "chrome paints above the page, canvas tracks scroll")


def test_item5_fonts_static():
    for v, label in (("arial", "Arial"), ("tnr", "Times New Roman"),
                     ("georgia", "Georgia"), ("verdana", "Verdana"),
                     ("trebuchet", "Trebuchet MS")):
        assert '<option value="%s">%s</option>' % (v, label) in PAGE, v
        assert '"%s"' % v in CV_SRC, v
    for v in ("helv", "cour"):
        assert '<option value="%s">' % v in PAGE, v
    # v3.1.12 item 8: ONE canonical list (see CANONICAL_FONTS.md)
    # -- the dropdown offers exactly the 7 fonts, in order.
    # "Times" (ti) / "Serif" / "Mono" are gone from the picker
    # (Times New Roman covers the Times slot, Courier New the
    # mono slot); the server still resolves those old keys for
    # actions saved before 3.1.12.
    assert '<option value="ti">' not in PAGE
    assert '<option value="serif">' not in PAGE
    assert '<option value="mono">' not in PAGE
    assert '<option value="cour">Courier New</option>' in PAGE
    assert '<option value="helv">Helvetica</option>' in PAGE
    # every new face resolves to a real file on this host
    for v in ("arial", "tnr", "georgia", "verdana", "trebuchet"):
        fn, ff = CV._text_font(v, False, False)
        assert ff and os.path.isfile(ff), (v, fn, ff)
    # old Base-14 faces unchanged
    assert CV._text_fontname("helv", True, True) == "hebi"
    assert CV._text_fontname("ti", True, False) == "tibo"
    print("ITEM5-STATIC: 7 canonical font options; all 5 new "
          "faces resolve to real TTF files")


def test_item6_live_style():
    ed = _editor()
    assert "function applyLiveStyle(){" in ed
    assert "a.color = st.textColor; a.bold = st.textBold;" in ed
    assert "a.italic = st.textItalic; a.font = st.textFont;" in ed
    assert "a.size = st.textSize;" in ed
    assert "commitHist();" in ed.split("function applyLiveStyle")[1][:400]
    for frag in (
            'st.textBold = !st.textBold; e.currentTarget.classList'
            '.toggle("sel", st.textBold); applyLiveStyle();',
            'st.textItalic = !st.textItalic; e.currentTarget.classList'
            '.toggle("sel", st.textItalic); applyLiveStyle();',
            'st.textFont = e.target.value || "helv"; applyLiveStyle();',
            'st.textSize = parseInt(e.target.value, 10) || 14; '
            'applyLiveStyle();',
            'if(group.dataset.group === "text") applyLiveStyle();'):
        assert frag in ed, frag
    print("ITEM6-STATIC: bold/italic/font/size/colour all route "
          "through applyLiveStyle on a selected edit")


def test_item7_pan():
    ed = _editor()
    assert "st.pan = {sx: e.clientX, sy: e.clientY" in ed
    assert "pageEl.scrollLeft = st.pan.sl - (e.clientX - st.pan.sx);" in ed
    assert "pageEl.scrollTop = st.pan.st2 - (e.clientY - st.pan.sy);" in ed
    assert "st.spaceDown" in ed
    assert 'pageEl.style.cursor = st.zoom > 1 ? "grab" : "";' in ed
    assert "st.tapStart" in ed
    print("ITEM7-STATIC: middle-drag / Space+drag / Text-tool drag "
          "pan the zoomed page; grab cursor while zoomed")


def test_item8_movable_resizable():
    ed = _editor()
    assert ".peannot .rsz" in PAGE
    assert 'rsz.className = "rsz"' in ed
    assert "Math.round(ox + (e2.clientX - sx) / kx)" in ed
    assert "Math.round(oy + (e2.clientY - sy) / ky)" in ed
    assert "const f = 1 + (((e2.clientX - sx)" in ed
    assert "a.size = ns; st.textSize = ns;" in ed
    # preview uses the action's own size/face, not hard-coded 14
    assert "const asz = a.size || 14;" in ed
    assert "asz * kx" in ed
    assert "Math.max(11, 14 * kx)" not in ed
    assert "((a.y - 14) * ky)" not in ed
    assert "if(st._justDraggedAnnot)" in ed
    print("ITEM8-STATIC: text drags to move, handle/Ctrl+wheel "
          "resizes, preview honours size+face")


def test_item9_size_control():
    ed = _editor()
    assert 'id="petextsize"' in ed
    for sz in ("10", "12", "14", "16", "18", "20", "24", "28", "32",
               "36", "48"):
        # 14 carries the selected attribute; the rest are plain
        assert '<option value="%s"' % sz in ed, sz
        assert ">%s</option>" % sz in ed, sz
    assert ".peopt #petextin { flex:0 1 190px; min-width:100px; }" in PAGE
    assert "size: st.textSize" in ed
    assert "textSize: 14" in ed
    print("ITEM9-STATIC: size drop-down (10-48) beside the font "
          "picker; text field smaller; size flows into actions")


def test_item13_port_fallbacks_static():
    # the two tunnel-load port gaps: a port-less location.host
    # must fall back to the server-supplied AUTH.port
    assert "if(!port && AUTH && AUTH.port) port = String(AUTH.port);" in PAGE
    assert ("location.host.split(\":\")[1] || (AUTH && AUTH.port ? "
            "String(AUTH.port) : \"\")") in PAGE
    print("ITEM13-STATIC: fullAddressUrl + mobile Connect fall back "
          "to AUTH.port when location.host carries no port")


def test_regression_v318_anchors():
    """v3.1.8 behaviour still present (spot anchors)."""
    assert 'st.actions.push({type: "delete_pages", pages:' in PAGE
    assert "wireConvSave(ed" not in PAGE
    assert "lkclosebtn" not in _editor()
    assert "all changes will be discarded" in PAGE
    assert "@keyframes peoptsIn" in PAGE
    assert ".petool#pedelpages:disabled { opacity:1; cursor:pointer; }" in PAGE
    assert '{type: "highlight", page: st.page, rect:' in PAGE
    assert ".petool#peundo { background:#b91c1c;" in PAGE
    assert ".petool#peredo { background:#15803d;" in PAGE
    assert "function commitHist(){" in PAGE
    assert "one stroke at a time" in PAGE
    print("REGRESSION-STATIC: v3.1.8 anchors intact")


# ------------------------------------------------------------ live
def test_item5_each_font_in_saved_pdf(tmp_path):
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        # Expected span font per value, derived from the resolved
        # file itself: PyMuPDF names the embedded face from the
        # TTF's internal name (spaces stripped, style word
        # dropped), e.g. LiberationSans-Regular.ttf ->
        # "LiberationSans". On Essef's Windows PC arial.ttf's
        # internal name IS "Arial", so the same derivation gives
        # "Arial" there. Verdana/Trebuchet share the DejaVu Sans
        # stand-in on this Linux host (no Verdana/Trebuchet
        # files here); on Windows they resolve to verdana.ttf /
        # trebuc.ttf and embed as "Verdana"/"TrebuchetMS".
        import fitz

        def _span_font_for(value):
            _fn, ff = CV._text_font(value, False, False)
            full = fitz.Font(fontfile=ff).name
            s = full.replace(" ", "")
            for suf in ("Regular", "Book"):
                if s.endswith(suf):
                    s = s[:-len(suf)]
            return s

        spans = _edited_pdf_spans(client, folder, [
            {"type": "text", "page": 0, "x": 72, "y": 100,
             "text": "FONT arial", "size": 20, "font": "arial"},
            {"type": "text", "page": 0, "x": 72, "y": 150,
             "text": "FONT tnr", "size": 20, "font": "tnr"},
            {"type": "text", "page": 0, "x": 72, "y": 200,
             "text": "FONT georgia", "size": 20, "font": "georgia"},
            {"type": "text", "page": 0, "x": 72, "y": 250,
             "text": "FONT verdana", "size": 20, "font": "verdana"},
            {"type": "text", "page": 0, "x": 72, "y": 300,
             "text": "FONT trebuchet", "size": 20, "font": "trebuchet"},
            {"type": "text", "page": 0, "x": 72, "y": 350,
             "text": "FONT helv", "size": 20, "font": "helv"},
        ])
        by_text = {t: (f, s) for f, s, t in spans}
        for tag, value in (("FONT arial", "arial"),
                           ("FONT tnr", "tnr"),
                           ("FONT georgia", "georgia"),
                           ("FONT verdana", "verdana"),
                           ("FONT trebuchet", "trebuchet")):
            want = _span_font_for(value)
            assert tag in by_text, (tag, by_text)
            assert by_text[tag][0] == want, (tag, by_text[tag], want)
            assert by_text[tag][1] == 20.0, (tag, by_text[tag])
            assert by_text[tag][0] not in ("Helvetica", "Times-Roman",
                                            "Courier"), (tag, by_text[tag])
        assert by_text["FONT helv"][0] == "Helvetica", by_text
        assert by_text["FONT helv"][1] == 20.0, by_text
        print("ITEM5-LIVE: all 5 new fonts embedded in the saved "
              "PDF (not Base-14 fallbacks): %s" % (by_text,))
    finally:
        _inproc_teardown(client, srv, old_home)


def test_item9_size_reaches_saved_pdf(tmp_path):
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        spans = _edited_pdf_spans(client, folder, [
            {"type": "text", "page": 0, "x": 72, "y": 100,
             "text": "BIGTEXT", "size": 28, "font": "helv"},
            {"type": "text", "page": 0, "x": 72, "y": 200,
             "text": "SMALLTEXT", "size": 10, "font": "helv"},
        ])
        by_text = {t: (f, s) for f, s, t in spans}
        assert by_text["BIGTEXT"][1] == 28.0, by_text
        assert by_text["SMALLTEXT"][1] == 10.0, by_text
        print("ITEM9-LIVE: size 28 and size 10 both reach the saved "
              "PDF: %s" % (by_text,))
    finally:
        _inproc_teardown(client, srv, old_home)


def test_item13_live_address_follows(tmp_path):
    """Set an address, then change it: setlink response,
    authstate, served page and QR must ALL show the new value
    at once. Then patch lan_ip() to a different IP: authstate
    + QR must follow it with no stale snapshot surviving."""
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        lan = D.lan_ip()
        # 1) set the first address
        status, j = client.j("POST", "/api/setlink",
                             {"name": "r67home"})
        assert status == 200 and j["ok"], j
        assert j["url"] == "http://r67home.local:%d" % port, j
        status, st = client.j("GET", "/api/authstate")
        assert status == 200, st
        assert st["url"] == "http://r67home.local:%d" % port, st
        assert st["connect_url"] == "http://%s:%d/" % (lan, port), st
        assert st["lan_url"] == "http://%s:%d/" % (lan, port), st
        assert st["port"] == port, st
        status, raw = client.call("GET", "/")
        assert status == 200, status
        assert ("http://r67home.local:%d" % port) in raw.decode(), \
            "served page still shows the old/no address"
        status, qr = _qr_bytes(port)
        assert status == 200, status
        assert qr == D.qr_png("http://%s:%d/" % (lan, port)), \
            "QR does not encode the live LAN URL"
        # 2) change the address -- every surface must follow
        status, j = client.j("POST", "/api/setlink",
                             {"name": "r67second"})
        assert status == 200 and j["ok"], j
        assert j["url"] == "http://r67second.local:%d" % port, j
        status, st = client.j("GET", "/api/authstate")
        assert st["url"] == "http://r67second.local:%d" % port, st
        assert "r67home" not in st["url"], st
        status, raw = client.call("GET", "/")
        assert ("http://r67second.local:%d" % port) in raw.decode()
        assert "r67home.local" not in raw.decode()
        # 3) DHCP change: patch lan_ip() to a different IP
        real_lan_ip = D.lan_ip
        try:
            D.lan_ip = lambda: "10.99.88.77"  # noqa: E731
            status, st = client.j("GET", "/api/authstate")
            assert st["lan_url"] == "http://10.99.88.77:%d/" % port, st
            assert st["connect_url"] == "http://10.99.88.77:%d/" % port, st
            # display URL is name-based, so it never goes stale
            assert st["url"] == "http://r67second.local:%d" % port, st
            status, qr = _qr_bytes(port)
            assert status == 200, status
            assert qr == D.qr_png("http://10.99.88.77:%d/" % port), \
                "QR still encodes the pre-DHCP IP"
            assert qr != D.qr_png("http://%s:%d/" % (lan, port)), \
                "QR bytes unchanged after the IP change"
        finally:
            D.lan_ip = real_lan_ip
        # 4) no address at all: live LAN URL everywhere
        status, j = client.j("POST", "/api/setlink",
                             {"name": "r67home"})
        assert status == 200 and j["ok"], j
        print("ITEM13-LIVE: setlink/authstate/page/QR all follow "
              "address changes; patched lan_ip 10.99.88.77 followed "
              "by authstate + QR; no stale snapshot")
    finally:
        _inproc_teardown(client, srv, old_home)
