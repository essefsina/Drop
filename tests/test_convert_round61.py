"""Drop v3.1.3 fix round -- Convert, tunnel QR, pill fix, water-drop
sound, drop-in animation, plus the §14-§17 tunnel-window fixes.

Proves, item by item:
  A. Convert: Spark menu gains Convert (own icon); the pop-up
     (z 3000, on top, clickable) lists only server-returned
     options per file kind; every conversion runs for real
     (image, Word<->PDF, merged PDF, cropped/edited PDF, MP4,
     compressed video, extracted audio); real progress bar;
     save prompt (D bridge / web download); PDF editor (text,
     highlight, crop, draw, erase) applied to a copy; merge via
     multi-select checkboxes in picked order; PDF edit options
     only for PDFs; video options only for videos.
  B. Tunnel QR: beside the timer pill (button, opens a QR
     pop-up), in the Set Up Tunneling title row, and in the
     "Tunneling is on" pop-up -- each decodes to the live tunnel
     URL; NO stop button beside the timer.
  C. Uploading pill, mobile web only: thicker (44px) and lower
     (right above the tab bar), centred, slogan stays visible,
     no card resize, no scroller; D pill unchanged.
  D. Water-drop sound on send (web): 1400->250 Hz glide + faint
     ripple, audibly different from the lock sound (880->440 Hz,
     untouched); APK side covered by the APK child's sound suite.
  E. Drop-in animation (web): the pill flies into the new file
     row and the row flashes.
  §14-§17: tunnel-window wording, solid blue Turn On button,
     light mode for the window, the pop-up, and the timer pill.

SANDBOX LIMITS, stated honestly: no real Windows here, so the
D native save dialog is proven by the bridge method + the web
download fallback, not by a real pywebview click. No emulator,
so APK rendering is proven by the APK child's aapt2/xmltree
checks, not screenshots. Real Cloudflare edge hop + real-phone
QR scan stay unverified (stub honours the real CLI contract).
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
from test_link_round2 import _raw  # noqa: E402
from test_tunnel_round58 import STUB_URL, _write_stub  # noqa: E402
from test_tunnel_round60 import (  # noqa: E402
    _inproc_server, _inproc_teardown, _pc_page, _slow_upload)

PROOF = "/home/hatch/workspace/dropit-proof-round61"
os.makedirs(PROOF, exist_ok=True)
PAGE = D.PAGE
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()


# ---------------------------------------------------------------- static
def test_version_is_3_1_8():
    # v3.1.8 pin follows the bump.
    assert D.VERSION == "3.1.8", D.VERSION


def test_page_valid():
    """Interpreted PAGE: script node-checks, zero lone surrogates,
    utf-8 encodes (AGENTS.md guardrail)."""
    tree = ast.parse(SRC)
    page = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            page = node.value.value
            break
    assert page is not None
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    open("/tmp/r61_script.js", "w", encoding="utf-8").write(scripts[-1])
    r = subprocess.run(["node", "--check", "/tmp/r61_script.js"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")


def test_requirements_pymupdf():
    req = open(os.path.join(os.path.dirname(__file__), "..",
                            "requirements.txt"), encoding="utf-8").read()
    assert "PyMuPDF" in req, req


def test_convert_endpoints_present():
    for route in ("/api/convert/options", "/api/convert/status",
                  "/api/convert/dl", "/api/convert/pdfpage",
                  "/qr-tunnel.png", "/api/convert", "/api/convert/pdfedit"):
        assert route in SRC, route
    assert "def _convert_run_job" in SRC
    assert "_convert_purge_old" in SRC
    assert "_convert_src_path" in SRC


def test_convert_popup_markers():
    """(A) Pop-up on top (z 3000), option grid, real progress bar,
    save row; client never hard-codes the option list."""
    assert ".convpop { position:fixed; z-index:3000;" in PAGE
    assert ".convgrid { display:grid;" in PAGE
    assert ".convprog .cvfill" in PAGE
    assert ".convsave .cvbtn" in PAGE
    assert "function openConvPop(names){" in PAGE
    assert "function runConvert(pop, names, opt){" in PAGE
    assert "function pollConvertJob(job, onprog){" in PAGE
    assert "function wireConvSave(pop, job, outName, srcName){" in PAGE
    assert "function convKind(name){" in PAGE
    assert "function convIcon(id){" in PAGE
    assert "SVG.convert" in PAGE
    # options come from the server, never a hard-coded list
    assert 'getJSON("/api/convert/options?name=" + encodeURIComponent(name))' in PAGE
    assert '"/api/convert/options?name=" + encodeURIComponent(names[0])' in PAGE
    # multi-select shows merge only
    assert 'if(multi) opts = opts.filter(o => o.id === "merge_pdf");' in PAGE
    # edit opens the editor, never a conversion job (v3.1.7:
    # the Crop option is gone -- replaced by Delete Pages in
    # the editor, issue #54)
    assert 'if(o.id === "edit"){ closeConvPop(); openPdfEditor(names[0], o.id, pop.__pages, pop.__folder); return; }' in PAGE


def test_convert_sparkle_markers():
    """(A) The sparkle shows on convertible files even with no
    text; Transcribe stays gated on has-text.
    v3.1.4: openAiPopup is tri-state (true / false / null) --
    null shows Transcribe + Translate as LOADING rows until the
    /api/aifileinfo verdict lands. Convert is OUT of the delbar
    (item 10): no #delconvert anywhere, Convert lives in the
    Sparkle menu per file and in the previewer only."""
    assert "|| convKind(f.name) ? `<button data-ai=" in PAGE
    assert "openAiPopup(f.name, b, (f.ai || aiReady.has(f._aik)) ? true : (f.ai_known ? false : null))" in PAGE
    assert "async function openAiPopup(name, btn, hasText){" in PAGE
    assert 'addLoading("transcribe", "Transcribe", SVG.transcribe);' in PAGE
    assert 'addLoading("translate", "Translate", SVG.translate);' in PAGE
    assert 'const verdict = () => {' in PAGE
    assert 'getJSON("/api/aifileinfo?name=" + encodeURIComponent(name))' in PAGE
    # delbar Convert is GONE (v3.1.4 item 10)
    assert 'id="delconvert"' not in PAGE
    assert "delconvert" not in PAGE
    assert ".delbar .convdel" not in PAGE
    assert "openConvPop([...picked]);" not in PAGE


def test_pdf_editor_markers():
    """(A) PDF editor: text / highlight / draw / erase +
    Delete Pages, page render + navigation, Apply via pdfedit,
    save row. v3.1.4: added text renders as DOM overlays with
    Edit/Delete; merge mode takes a 5th mergeCtx param.
    v3.1.7 (#54): Crop is REPLACED by Delete Pages -- no Crop
    tool UI remains (button, CSS, hint, drag action)."""
    assert ".pdfedit { position:fixed; z-index:3000;" in PAGE
    assert "function openPdfEditor(name, startTool, pageCount, folder, mergeCtx){" in PAGE
    assert '"/api/convert/pdfpage?name=" + encodeURIComponent(name) + "&page=" + p' in PAGE
    assert '"/api/convert/pdfedit"' in PAGE
    assert '{type: "highlight", page: st.page, rect:' in PAGE
    assert '{type: "crop", page: st.page, rect:' not in PAGE
    assert 'data-tool="crop"' not in PAGE
    assert 'id="pedelpages"' in PAGE
    assert "Delete Pages</button>" in PAGE
    assert '{type: "delete_pages", pages:' in PAGE
    assert '{type: "ink", page: st.page, points: pts' in PAGE
    assert '{type: "text", page: st.page, x: Math.round(st.pending.x)' in PAGE
    assert "pecroprow" not in PAGE
    assert "data-crop" not in PAGE
    assert "pecropadd" not in PAGE
    assert 'class="peannot"' in PAGE or 'd.className = "peannot"' in PAGE
    assert "Apply &amp; Save" in PAGE
    assert "Save&hellip;" not in PAGE
    # server: rect highlight + pages/folder in options
    conv_src = open(os.path.join(os.path.dirname(__file__), "..",
                                "dropit_convert.py"), encoding="utf-8").read()
    assert "fitz.Rect(*[float(v) for v in rect])" in conv_src
    assert 'extra["pages"] = dropit_convert.pdf_page_count(src)' in SRC
    assert 'extra["folder"] = self._dir()' in SRC


def test_tunnel_qr_markers():
    """(B) QR beside the timer pill (button + pop-up), in the
    Set Up Tunneling title row, and in the tunnel-on pop-up.
    No stop button beside the timer."""
    assert 'id="tunnelqrbtn"' in PAGE
    assert ".tunnelqrbtn { display:inline-flex;" in PAGE
    assert 'id="tunqrpopwrap"' in PAGE
    assert ".tunqrpopwrap { display:none; position:fixed; inset:0; z-index:3000;" in PAGE
    assert 'id="tunqr"' in PAGE
    assert ".tunbox h4 .tunqr { width:52px; height:52px;" in PAGE
    assert 'id="tunpopqr"' in PAGE
    assert ".tunpopqr { display:block; width:140px; height:140px;" in PAGE
    assert '"/qr-tunnel.png?v=" + Date.now()' in PAGE
    assert "tunstop" not in PAGE
    assert "Stop Tunneling" in PAGE  # the stop action lives in the window only
    # the QR button stops propagation so a D tap does not re-open the window
    assert "_tunQrBtn.addEventListener(\"click\", async (e) => {" in PAGE
    assert "if(e) e.stopPropagation();" in PAGE


def test_pill_low_markers():
    """(C) Mobile web only: thicker + lower, above the tab bar,
    slogan stays visible; D untouched."""
    assert "html:not(.pcapp) .upfloat.lowpill { height:44px; }" in PAGE
    assert "window.innerWidth <= 720" in PAGE
    assert "f.style.top = Math.max(8, Math.round(tr.top - ph - 12))" in PAGE
    # the low branch runs before the v3.1.2 slogan-slot branch
    # in _upShow (anchored on the _upShow-only phrase, not the
    # same comment text that also sits in the CSS section)
    assert SRC.index("window.innerWidth <= 720") < SRC.index(
        "the pill goes in the slogan's spot at the bottom of the")
    # lowpill never leaks into the other placements
    assert 'f.classList.remove("lowpill");' in PAGE
    assert 'f.classList.remove("show", "fading", "lowpill");' in PAGE


def test_water_drop_sound():
    """(D) Send sound is a two-note chime now (v3.1.4 item 12 --
    the v3.1.3 water drop still sounded like the lock sound);
    the lock sound is untouched (same params as v3.1.2)."""
    assert "note(784, 0.18, 0);" in PAGE
    assert "note(1175, 0.30, 0.30);" in PAGE
    assert "drop(1400, 250, 0.12, 0.25, 0);" not in PAGE
    assert "drop(700, 350, 0.06, 0.08, 0.18);" not in PAGE
    assert "o.frequency.setValueAtTime(950, t0);" not in PAGE
    # lock sound unchanged
    assert "o.frequency.setValueAtTime(locked ? 880 : 520, t);" in PAGE
    assert "o.frequency.exponentialRampToValueAtTime(locked ? 440 : 780, t + 0.09);" in PAGE


def test_drop_in_markers():
    """(E) v3.1.5 (F): the drop-in animation was REMOVED at Essef's
    word -- files just appear, no flying pill, no row flash.
    The _dropIn function, .dropfly/.frow.flash CSS and the call
    site must all be gone from the page."""
    assert "async function _dropIn(name){" not in PAGE
    assert "_dropIn(" not in PAGE
    assert ".dropfly" not in PAGE
    assert ".frow.flash" not in PAGE
    assert "rowflash" not in PAGE
    assert 'sent"); loadFiles(); }' in PAGE  # upload ok -> files just appear


def test_tunnel_window_fixes_markers():
    """(§14-§17) Wording, solid blue button, light mode for the
    window, the pop-up, and the timer pill."""
    assert "Change it in Set Up Your Addresses." in PAGE
    assert "Copied from Set Up Your Addresses" not in PAGE
    assert ".tunbtnrow .btn.primary:not(.stop) { background:#277ff0; color:#fff; border:none; }" in PAGE
    assert "html.light .tunbox { background:#ffffff; border-color:#c3cfde;" in PAGE
    assert "html.light .tunpop { background:#ffffff;" in PAGE
    assert "html.light .tunnelcount { color:#92400e; background:rgba(251,191,36,.22); border-color:rgba(217,119,6,.55); }" in PAGE


def test_engine_options():
    """(A) Engine option lists per kind (mirrors the earlier
    /tmp/cvtest run). v3.1.4: merge_pdf is offered for a SINGLE
    file too (image + PDF) -- the merge builder adds the rest;
    the multi flag no longer gates it."""
    assert [o["id"] for o in CV.options_for("a.jpg", False)] == [
        "to_png", "to_jpg", "to_webp", "to_pdf", "merge_pdf"]
    assert [o["id"] for o in CV.options_for("a.jpg", True)] == [
        "to_png", "to_jpg", "to_webp", "to_pdf", "merge_pdf"]
    assert [o["id"] for o in CV.options_for("a.pdf", False)] == [
        "to_jpg", "to_png", "to_docx", "edit", "merge_pdf"]
    assert [o["id"] for o in CV.options_for("a.docx", False)] == ["to_pdf"]
    assert [o["id"] for o in CV.options_for("a.mp4", False)] == [
        "to_mp4", "compress", "to_audio"]
    assert CV.options_for("a.txt", False) == []
    assert CV.kind_for("a.JPG") == "image"
    assert CV.kind_for("a.PDF") == "pdf"
    # legacy .doc offers NOTHING: python-docx cannot open it, so
    # Convert must not appear for it (was offered, failed on click).
    assert CV.options_for("a.doc", False) == []
    assert CV.kind_for("a.doc") == "other"


# ------------------------------------------------------- live: fixtures
def _fixtures(base):
    """Real files in the shared folder: jpg, png, pdf, docx, mp4."""
    from PIL import Image
    img = Image.new("RGB", (400, 300), (200, 30, 30))
    img.save(os.path.join(base, "photo.jpg"), "JPEG")
    img2 = Image.new("RGB", (300, 200), (30, 60, 200))
    img2.save(os.path.join(base, "photo2.png"), "PNG")
    import fitz
    doc = fitz.open()
    for i in range(2):
        p = doc.new_page()
        p.insert_text((72, 72), "Hello PDF page %d" % (i + 1), fontsize=20)
    doc.save(os.path.join(base, "doc.pdf"))
    doc.close()
    from docx import Document
    d = Document()
    d.add_paragraph("Hello Word document")
    d.save(os.path.join(base, "doc.docx"))
    subprocess.run(["ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-i", "testsrc=size=640x480:rate=30:duration=3",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest",
                    os.path.join(base, "clip.mp4")],
                   check=True)
    # a silent clip: to_audio must fail clearly, not cryptically
    subprocess.run(["ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi", "-i", "testsrc=size=320x240:rate=30:duration=2",
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    os.path.join(base, "silent.mp4")],
                   check=True)
    return base


def _live_server(tmp_path):
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    status, auth = client.j("POST", "/api/setlink", {"name": "tunhome"})
    assert status == 200 and auth["ok"], auth
    folder = os.path.join(str(base), "tunhome")
    os.makedirs(folder, exist_ok=True)
    _fixtures(folder)
    return client, base, port, srv, old_home, folder


def _poll_job(client, job, timeout=60):
    deadline = time.time() + timeout
    while time.time() < deadline:
        status, s = client.j("GET", "/api/convert/status?job=" + job)
        assert status == 200, s
        if s.get("done"):
            return s
        time.sleep(0.4)
    raise RuntimeError("job %s did not finish: %s" % (job, s))


# ------------------------------------------------------- live: endpoints
def test_options_endpoint(tmp_path):
    """(A) Options per kind over HTTP, incl. pages + host folder.
    v3.1.4: merge_pdf is offered for a single file too."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        for name, kind, ids in (
                ("photo.jpg", "image", ["to_png", "to_jpg", "to_webp", "to_pdf", "merge_pdf"]),
                ("doc.pdf", "pdf", ["to_jpg", "to_png", "to_docx", "edit", "merge_pdf"]),
                ("doc.docx", "docx", ["to_pdf"]),
                ("clip.mp4", "video", ["to_mp4", "compress", "to_audio"])):
            status, j = client.j("GET", "/api/convert/options?name=" + name)
            assert status == 200 and j["ok"], (name, j)
            assert j["kind"] == kind, j
            assert [o["id"] for o in j["options"]] == ids, j
        status, j = client.j("GET", "/api/convert/options?name=doc.pdf")
        assert j["pages"] == 2, j
        assert j["folder"] == folder, j  # host (localhost) sees it
        status, j = client.j("GET",
                             "/api/convert/options?name=photo.jpg&multi=1")
        assert [o["id"] for o in j["options"]] == [
            "to_png", "to_jpg", "to_webp", "to_pdf", "merge_pdf"], j
        status, j = client.j("GET", "/api/convert/options?name=nope.jpg")
        assert status == 404, j
        print("OPTIONS: jpg/pdf/docx/mp4 ok, pdf pages=2, folder host-only")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_convert_e2e_http(tmp_path):
    """(A) Real conversions through the HTTP API: jpg->png,
    jpg->webp, images merge->PDF, pdf->docx, docx->pdf,
    video->mp4 + compress (smaller) + audio; progress hits 100."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        import fitz
        from PIL import Image
        import io

        def run(body, expect_suffix):
            status, j = client.j("POST", "/api/convert", body)
            assert status == 200 and j.get("ok"), j
            s = _poll_job(client, j["job"])
            assert not s.get("error"), s
            assert s["progress"] == 100 and s["out_size"] > 0, s
            assert s["out_name"].endswith(expect_suffix), s
            return s, j["job"]

        s, job = run({"name": "photo.jpg", "option": "to_png"}, ".png")
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request("GET", "/api/convert/dl?job=" + job)
        r = conn.getresponse(); data = r.read(); conn.close()
        assert r.status == 200 and data[:8] == b"\x89PNG\r\n\x1a\n", r.status
        im = Image.open(io.BytesIO(data)); assert im.size == (400, 300), im.size

        run({"name": "photo.jpg", "option": "to_webp"}, ".webp")
        s, job = run({"names": ["photo.jpg", "photo2.png"], "option": "merge_pdf"}, ".pdf")
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request("GET", "/api/convert/dl?job=" + job)
        r = conn.getresponse(); data = r.read(); conn.close()
        d = fitz.open(stream=data, filetype="pdf")
        assert d.page_count == 2, d.page_count
        d.close()

        run({"name": "doc.pdf", "option": "to_docx"}, ".docx")
        run({"name": "doc.docx", "option": "to_pdf"}, ".pdf")

        orig = os.path.getsize(os.path.join(folder, "clip.mp4"))
        s, _job = run({"name": "clip.mp4", "option": "compress"}, ".mp4")
        assert s["out_size"] < orig, (s["out_size"], orig)
        run({"name": "clip.mp4", "option": "to_audio"}, ".mp3")

        # silent video -> clear "no audio track" error, not ffmpeg noise
        status, j = client.j("POST", "/api/convert",
                             {"name": "silent.mp4", "option": "to_audio"})
        assert status == 200 and j.get("ok"), j
        s = _poll_job(client, j["job"])
        assert s.get("done") and "no audio track" in (s.get("error") or ""), s

        # bad option / unknown job / missing file
        status, j = client.j("POST", "/api/convert",
                             {"name": "photo.jpg", "option": "to_docx"})
        assert status == 400, j
        status, j = client.j("GET", "/api/convert/status?job=deadbeef")
        assert status == 404, j
        status, j = client.j("POST", "/api/convert",
                             {"name": "nope.jpg", "option": "to_png"})
        assert status == 404, j
        print("CONVERT-E2E: png/webp/merge2p/docx/pdf/compress %d->%d/audio ok"
              % (orig, s["out_size"]))
    finally:
        _inproc_teardown(client, srv, old_home)


def test_pdfedit_and_pdfpage_e2e_http(tmp_path):
    """(A) PDF editor actions over HTTP: text + rect highlight +
    crop + ink, applied to a copy; pdfpage renders a PNG."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        import fitz
        status, j = client.j("POST", "/api/convert/pdfedit", {
            "name": "doc.pdf", "actions": [
                {"type": "text", "page": 0, "x": 72, "y": 200,
                 "text": "EDITED", "size": 16, "color": "#000000"},
                {"type": "highlight", "page": 0,
                 "rect": [72, 72, 220, 95]},
                {"type": "ink", "page": 1,
                 "points": [[72, 72], [120, 120], [180, 90]],
                 "color": "#ff0000", "width": 2},
                {"type": "crop", "page": 1, "left": 36, "top": 36,
                 "right": 36, "bottom": 36}]})
        assert status == 200 and j.get("ok"), j
        s = _poll_job(client, j["job"])
        assert not s.get("error"), s
        assert s["out_name"].endswith("-edited.pdf"), s
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request("GET", "/api/convert/dl?job=" + j["job"])
        r = conn.getresponse(); data = r.read(); conn.close()
        assert r.status == 200 and data[:5] == b"%PDF-", r.status
        d = fitz.open(stream=data, filetype="pdf")
        assert "EDITED" in d[0].get_text(), d[0].get_text()
        annots = list(d[0].annots() or [])
        assert len(annots) == 1, len(annots)
        assert d[1].cropbox.x0 == 36 and d[1].cropbox.y0 == 36, d[1].cropbox
        assert len(list(d[1].annots() or [])) == 1, "ink annot missing"
        d.close()

        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request("GET", "/api/convert/pdfpage?name=doc.pdf&page=0")
        r = conn.getresponse(); data = r.read(); conn.close()
        assert r.status == 200 and data[:8] == b"\x89PNG\r\n\x1a\n", r.status
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
        conn.request("GET", "/api/convert/pdfpage?name=doc.pdf&page=9")
        r = conn.getresponse(); r.read(); conn.close()
        assert r.status == 404, r.status
        print("PDFEDIT: text+highlight+ink+crop ok, pdfpage PNG ok, p9 404")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_qr_tunnel_endpoint(tmp_path):
    """(B) /qr-tunnel.png: 404 while off, the live tunnel URL's
    QR while on."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/qr-tunnel.png")
        r = conn.getresponse(); r.read(); conn.close()
        assert r.status == 404, r.status
        stub = _write_stub(str(tmp_path / "cloudflared"))
        os.environ["DROP_CLOUDFLARED"] = stub
        os.environ["STUB_PID_FILE"] = str(tmp_path / "stub.pid")
        status, j = client.j("POST", "/api/tunnel/start", {})
        assert status == 200 and j["ok"], j
        deadline = time.time() + 25
        while time.time() < deadline:
            status, st = client.j("GET", "/api/tunnel/status")
            if status == 200 and st.get("on") and st.get("url"):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("stub tunnel did not come up: %s" % st)
        assert st["url"] == STUB_URL, st
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/qr-tunnel.png")
        r = conn.getresponse(); data = r.read(); conn.close()
        assert r.status == 200 and data == D.qr_png(STUB_URL + "/"), r.status
        status, j = client.j("POST", "/api/tunnel/stop", {})
        assert status == 200 and j["ok"], j
        print("QR-TUNNEL: off 404, on == qr_png(tunnel url)")
    finally:
        _inproc_teardown(client, srv, old_home)


# ------------------------------------------------------- live: UI (Playwright)
def _light_on(pg):
    pg.evaluate("localStorage.setItem('drop_theme','light')")
    pg.reload()
    pg.wait_for_timeout(1200)


def test_convert_ui_live(tmp_path):
    """(A) Live: sparkle on a text-less jpg -> Convert only ->
    pop-up lists the 4 image options -> PNG runs with a real
    progress bar -> save row appears. Pop-up on top + clickable
    (the option click itself proves it)."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1500)
                pg.wait_for_selector("#files .frow[data-frow='photo.jpg']",
                                    timeout=10000)
                row = pg.query_selector("#files .frow[data-frow='photo.jpg']")
                assert row is not None
                spark = row.query_selector("[data-ai]")
                assert spark is not None, "no sparkle on convertible jpg"
                spark.click()
                pg.wait_for_timeout(1200)
                assert pg.is_visible(".aipop"), "AI popup did not open"
                labels = pg.eval_on_selector_all(
                    ".aipop button", "els => els.map(e => e.textContent.trim())")
                assert "Convert" in labels, labels
                assert "Transcribe" not in labels, labels  # no text in jpg
                pg.click(".aipop button[data-act='convert']")
                pg.wait_for_selector(".convpop.open", timeout=5000)
                z = pg.evaluate(
                    "getComputedStyle(document.querySelector('.convpop')).zIndex")
                assert z == "3000", z
                opts = pg.eval_on_selector_all(
                    ".convopt", "els => els.map(e => e.textContent.trim())")
                assert opts == ["PNG", "JPG", "WebP", "PDF", "Merge to PDF"], opts
                pg.screenshot(path=os.path.join(
                    PROOF, "04-convert-popup-desktop.png"), full_page=True)
                # run PNG and watch the progress bar move
                pg.click(".convopt >> nth=0")
                pg.wait_for_selector(".convprog.show", timeout=5000)
                pg.wait_for_timeout(600)
                mid = pg.evaluate(
                    "document.querySelector('.convprog .cvfill').style.width")
                pg.wait_for_selector(".convsave.show", timeout=30000)
                # v3.1.4: the progress bar is hidden on done; the
                # centred done window says "Conversion finished"
                # and asks where to save it.
                done_title = pg.evaluate(
                    "document.querySelector('.convsave .cvdonetitle').textContent")
                assert done_title == "Conversion finished", done_title
                assert "Where do you want to save it?" in pg.inner_text(".convsave")
                name = pg.evaluate(
                    "document.querySelector('.convsave .cvname').textContent")
                assert name.endswith(".png"), name
                pg.screenshot(path=os.path.join(
                    PROOF, "05-convert-done-saverow.png"), full_page=True)
                print("CONVERT-UI: popup z=3000, opts=%s, progress mid=%s, "
                      "done -> %s" % (opts, mid, name))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_pdf_editor_ui_live(tmp_path):
    """(A) Live: PDF -> Convert -> Edit opens the editor, the page
    renders, text is placed + applied, save row appears."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1500)
                pg.wait_for_selector("#files .frow[data-frow='doc.pdf']",
                                    timeout=10000)
                row = pg.query_selector("#files .frow[data-frow='doc.pdf']")
                row.query_selector("[data-ai]").click()
                pg.wait_for_timeout(1200)
                pg.click(".aipop button[data-act='convert']")
                pg.wait_for_selector(".convpop.open", timeout=5000)
                opts = pg.eval_on_selector_all(
                    ".convopt", "els => els.map(e => e.textContent.trim())")
                # v3.1.7 (#54): Crop is gone -- replaced by Delete
                # Pages in the editor; Edit PDF is still offered
                assert "Crop" not in opts and "Edit PDF" in opts, opts
                assert "Compress" not in opts and "MP4" not in opts, opts
                pg.screenshot(path=os.path.join(
                    PROOF, "06-convert-popup-pdf.png"), full_page=True)
                pg.click(".convopt >> nth=3")  # Edit (4th: JPG PNG Word Edit)
                pg.wait_for_selector(".pdfedit.open", timeout=5000)
                pg.wait_for_selector("#peimg[src]", timeout=8000)
                pg.wait_for_timeout(800)
                nat = pg.evaluate(
                    "document.querySelector('#peimg').naturalWidth")
                assert nat > 0, "page image did not load"
                pg.screenshot(path=os.path.join(
                    PROOF, "07-pdf-editor.png"), full_page=True)
                # place text: click the page, type, Add
                box = pg.query_selector("#pecv").bounding_box()
                pg.mouse.click(box["x"] + box["width"] / 2,
                               box["y"] + box["height"] / 2)
                pg.wait_for_timeout(300)
                assert pg.is_visible(".petextrow"), "text row did not open"
                pg.fill("#petextin", "REVIEWED")
                pg.click("#petextadd")
                pg.wait_for_timeout(300)
                stat = pg.evaluate(
                    "document.querySelector('#pestat').textContent")
                assert "1 change" in stat, stat
                # v3.1.8 (2): Apply & Save goes STRAIGHT to the
                # download -- no intermediate finished window, so
                # there is no #pesave.show any more.
                with pg.expect_download(timeout=30000) as dl:
                    pg.click("#peapply")
                name = dl.value.suggested_filename
                assert name.endswith("-edited.pdf"), name
                pg.screenshot(path=os.path.join(
                    PROOF, "08-pdf-editor-done.png"), full_page=True)
                print("PDF-EDITOR-UI: page img %dpx, text queued+applied -> %s"
                      % (nat, name))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_merge_ui_live(tmp_path):
    """(A) Live v3.1.4: picking 2 files shows NO Convert in the
    delbar (item 10); merge now goes Sparkle -> Convert ->
    Merge to PDF -> merge builder (Choose files, add the 2nd
    file) -> Save merged PDF -> done window.
    v3.1.5 (B): the checkbox list is gone -- "Choose files..."
    opens the native picker (hidden #mgfile on web); the 2nd
    file is staged via /api/convert/stage and merges from there.
    """
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1500)
                pg.wait_for_selector("#files .frow[data-frow='photo.jpg']",
                                    timeout=10000)
                pg.evaluate("""() => {
                  selSet(true);
                  document.querySelectorAll('#files .frow').forEach(r => {
                    if(r.dataset.frow === 'photo.jpg' || r.dataset.frow === 'photo2.png')
                      togglePick(r);
                  });
                  updateDelBar();
                }""")
                pg.wait_for_timeout(400)
                assert pg.query_selector("#delconvert") is None, \
                    "Convert still in the delete selection bar"
                # Sparkle on photo.jpg -> Convert -> Merge to PDF
                pg.click("#files .frow[data-frow='photo.jpg'] [data-ai]")
                pg.wait_for_selector(".aipop button[data-act='convert']",
                                     timeout=5000)
                pg.click(".aipop button[data-act='convert']")
                pg.wait_for_selector(".convpop.open", timeout=5000)
                pg.wait_for_selector(".convopt", timeout=5000)
                opts = pg.eval_on_selector_all(
                    ".convopt", "els => els.map(e => e.textContent.trim())")
                assert "Merge to PDF" in opts, opts
                pg.click(".convopt:has-text('Merge to PDF')")
                pg.wait_for_selector(".convpop.wide.open", timeout=5000)
                pg.wait_for_selector(".mcard", timeout=5000)
                # add the 2nd file through the native picker
                # (v3.1.5 B: no checkbox list any more; the web
                # picker is the hidden #mgfile input, staged to
                # the server and merged from there).
                assert pg.query_selector("#mglist") is None
                assert pg.query_selector("#mgfile") is not None
                pg.set_input_files(
                    "#mgfile", [os.path.join(folder, "photo2.png")])
                pg.wait_for_selector(".mcard >> nth=1", timeout=10000)
                cards = pg.eval_on_selector_all(
                    ".mcard .nm", "els => els.map(e => e.textContent.trim())")
                assert cards == ["photo.jpg", "photo2.png"], cards
                assert not pg.is_disabled("#mgsave")
                pg.click("#mgsave")
                pg.wait_for_selector(".convsave.show", timeout=30000)
                name = pg.evaluate(
                    "document.querySelector('.convsave .cvname').textContent")
                assert name.endswith(".pdf"), name
                assert "Conversion finished" in pg.inner_text(".convsave")
                pg.screenshot(path=os.path.join(
                    PROOF, "09-merge-done.png"), full_page=True)
                print("MERGE-UI: sparkle -> merge builder -> %s" % name)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_pill_low_and_dropin_live(tmp_path):
    """(C)+(E) Live mobile web 390px: uploading puts the pill LOW
    (above the tab bar), thicker, slogan visible; on completion
    the row flashes (drop-in)."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        import pathlib
        fpath = str(pathlib.Path(PROOF) / "up61.bin")
        with open(fpath, "wb") as f:
            f.write(os.urandom(3 * 1024 * 1024))
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 390, 844)
            try:
                _slow_upload(pg)  # hold the upload in flight
                pg.set_input_files("#mpicker", fpath)
                pg.wait_for_selector("#upfloat.show", timeout=8000)
                pg.wait_for_timeout(400)
                m = pg.evaluate("""() => {
                  const p = document.querySelector('#upfloat').getBoundingClientRect();
                  const tabs = document.querySelector('.mtabs').getBoundingClientRect();
                  const foot = document.querySelector('.msendfoot');
                  const card = document.querySelector('.col[data-col="send"]').getBoundingClientRect();
                  return {pill: {t: p.top, b: p.bottom, h: p.height, cx: p.left + p.width/2},
                          tabsTop: tabs.top, tabsCx: tabs.left + tabs.width/2,
                          sloganVis: getComputedStyle(foot).visibility,
                          upInFoot: document.body.classList.contains('upinfoot'),
                          lowpill: document.querySelector('#upfloat').classList.contains('lowpill'),
                          cardBottom: card.bottom}; }""")
                assert m["lowpill"], m
                assert m["pill"]["h"] == 44, m
                assert abs(m["pill"]["b"] - (m["tabsTop"] - 12)) <= 2, m
                assert abs(m["pill"]["cx"] - m["tabsCx"]) <= 3, m
                assert m["sloganVis"] == "visible", m
                assert not m["upInFoot"], m
                assert m["pill"]["b"] < m["cardBottom"], m  # clear of the card
                pg.screenshot(path=os.path.join(
                    PROOF, "10-pill-low-mobile.png"), full_page=True)
                print("PILL-LOW: h=44, bottom=%d (tab top %d - 12), "
                      "slogan visible, no upinfoot" % (m["pill"]["b"], m["tabsTop"]))
                # let it finish: v3.1.5 (F) -- the file just
                # appears. No flying pill clone, no row flash.
                # The row lives in the Files column, which is
                # HIDDEN on the mobile Send tab -- wait for it
                # attached, not visible.
                pg.wait_for_selector("#files .frow[data-frow='up61.bin']",
                                    state="attached", timeout=120000)
                pg.wait_for_timeout(1500)
                gone = pg.evaluate(
                    """() => ({fly: !!document.querySelector('.dropfly'),
                              flash: !!document.querySelector('#files .frow.flash')})""")
                assert not gone["fly"], "dropfly clone still flies after upload"
                assert not gone["flash"], "row still flashes after upload"
                pg.screenshot(path=os.path.join(
                    PROOF, "11-no-dropin.png"), full_page=True)
                print("NO-DROP-IN: new row present, no flying pill, no flash")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_qr_timer_and_window_live(tmp_path):
    """(B) Live: stub tunnel on -> QR button sits in the timer pill
    (pill stays centred), click opens the QR pop-up with the live
    URL's QR; the Set Up Tunneling title row shows its QR too."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        stub = _write_stub(str(tmp_path / "cloudflared"))
        os.environ["DROP_CLOUDFLARED"] = stub
        os.environ["STUB_PID_FILE"] = str(tmp_path / "stub.pid")
        status, j = client.j("POST", "/api/tunnel/start", {})
        assert status == 200 and j["ok"], j
        deadline = time.time() + 25
        while time.time() < deadline:
            status, st = client.j("GET", "/api/tunnel/status")
            if status == 200 and st.get("on") and st.get("url"):
                break
            time.sleep(0.5)
        else:
            raise RuntimeError("stub tunnel did not come up: %s" % st)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(6500)
                assert pg.is_visible("#tunnelcount"), "no countdown"
                assert pg.is_visible("#tunnelqrbtn"), "no QR button in pill"
                b = pg.evaluate("""() => {
                  const pill = document.querySelector('#tunnelcount').getBoundingClientRect();
                  const col = document.querySelector('.col[data-col="send"]').getBoundingClientRect();
                  const btn = document.querySelector('#tunnelqrbtn').getBoundingClientRect();
                  return {pillCx: pill.left + pill.width/2,
                          colCx: col.left + col.width/2,
                          btnRightOfTime: btn.left > pill.left + pill.width/2,
                          stopBtn: !!document.querySelector('#tunstop')}; }""")
                assert abs(b["pillCx"] - b["colCx"]) <= 2, b
                assert b["btnRightOfTime"], b
                assert not b["stopBtn"], b
                pg.click("#tunnelqrbtn")
                pg.wait_for_selector("#tunqrpopwrap.open", timeout=5000)
                q = pg.evaluate("""() => {
                  const img = document.querySelector('#tunqrpopimg');
                  return {nat: img.naturalWidth,
                          url: document.querySelector('#tunqrpopurl').textContent}; }""")
                assert q["nat"] > 0, q
                assert q["url"] == STUB_URL, q
                pg.screenshot(path=os.path.join(
                    PROOF, "12-qr-popup-timer.png"), full_page=True)
                pg.click("#tunqrpopclose")
                pg.wait_for_timeout(400)
                pg.click("#menubtn")
                pg.wait_for_timeout(500)
                pg.click("#sblock")
                pg.wait_for_timeout(700)
                assert pg.is_visible("#tunwrap .tunbox"), "window not open"
                tq = pg.evaluate("""() => {
                  const img = document.querySelector('#tunqr');
                  const r = img.getBoundingClientRect();
                  return {vis: getComputedStyle(img).display !== 'none',
                          nat: img.naturalWidth, w: Math.round(r.width)}; }""")
                assert tq["vis"] and tq["nat"] > 0, tq
                assert tq["w"] == 52, tq
                pg.screenshot(path=os.path.join(
                    PROOF, "13-qr-title-row.png"), full_page=True)
                print("QR: pill centred (off %.1fpx), popup QR=%s, "
                      "title-row QR %dpx" % (b["pillCx"] - b["colCx"], q["url"], tq["w"]))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_sounds_live(tmp_path):
    """(D) Live page: record the WebAudio calls -- the send sound
    is the two-note chime (v3.1.4: G5 784 Hz + D6 1175 Hz,
    discrete notes), the lock sound is unchanged (880->440 Hz,
    single blip)."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.evaluate("""() => {
                  window.__rec = [];
                  const mkGain = () => ({gain: {setValueAtTime(){}, exponentialRampToValueAtTime(v, t){ window.__rec.push(['gain', v, t]); }}, connect(){}});
                  const mkOsc = () => ({type: '', frequency: {setValueAtTime(v, t){ window.__rec.push(['freq', v, t]); }, exponentialRampToValueAtTime(v, t){ window.__rec.push(['ramp', v, t]); }}, connect(){}, start(){}, stop(){}});
                  window.AudioContext = function(){ return {currentTime: 0, createOscillator: mkOsc, createGain: mkGain, destination: {}, close(){}}; };
                  window.webkitAudioContext = window.AudioContext;
                }""")
                pg.evaluate("playPopSound()")
                pop = pg.evaluate("window.__rec.slice()")
                pg.evaluate("window.__rec = []")
                pg.evaluate("playLockSound(true)")
                lock = pg.evaluate("window.__rec.slice()")
                print("POP:", pop)
                print("LOCK:", lock)
                freqs = [r[1] for r in pop if r[0] in ("freq", "ramp")]
                assert freqs == [784, 1175], pop  # two discrete notes
                assert len([r for r in pop if r[0] == "freq"]) == 2, pop
                assert not [r for r in pop if r[0] == "ramp"], pop  # no glide
                lockfreqs = [r[1] for r in lock if r[0] in ("freq", "ramp")]
                assert lockfreqs == [880, 440], lock
                assert len([r for r in lock if r[0] == "freq"]) == 1, lock
                print("SOUNDS: chime 784+1175 (2 notes), lock 880->440 single")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
