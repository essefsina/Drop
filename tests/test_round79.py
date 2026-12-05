"""Drop v3.1.21 -- WEB/DESKTOP track (round 79).

  1. WARM-UP BURST: the 3.1.20 verdict pump started the instant
     loadFiles saw a new file, so the first load after upgrade
     ran /api/aifileinfo -> extract_text for the whole folder in
     the server process and the desktop UI glitched. Now the pump
     waits for idle time (requestIdleCallback, 5s timeout;
     setTimeout 2.5s fallback), yields 120ms between files, and
     caps at 25 files per idle burst (rest resumes next idle).
     Verdicts still land before any preview, with no loading
     state -- only the post-load burst goes.
  2. TRANSLATE MEMO: /api/aitranslate + /api/aitranslate/stream
     memoise results IN MEMORY ONLY (process-lifetime dict keyed
     abspath|mtime|size|text-hash, like the transcribe cache).
     Nothing is written to disk; a repeat Translate of the same
     file in one session is instant; after a restart it
     translates again. The client sends the file name with both
     calls so the server can key the memo.
  3. RECEIVED ON LINK SWITCH: the received baseline is keyed per
     address -- switching link/address re-seeds it (loadFiles
     detects the aiPrefix() change; the setlink success paths
     reseed explicitly), so switching never notifies for files
     already there; a file that then arrives notifies once.
  4. NATIVE WINDOWS TOAST (D only): received files show as a
     native Windows toast via the pywebview bridge
     (Api.notify_received -> dropit.send_windows_toast -> hidden
     PowerShell + WinRT ToastNotificationManager, explicit
     AppUserModelID, no new dependency). Any failure falls back
     to the in-app card and is logged; web keeps the in-app card.
     A real Windows toast cannot be screenshotted on this Linux
     box -- proven by the command construction + bridge wiring,
     and flagged as must-verify on his real PC.
  5. WORDING: no user-visible "arrived" survives in the
     received-notification path; the single-file card carries a
     "received" label (it showed only the name); the >4 summary
     still says "N files received".
  6. CONVERT OPTIONS: no file is offered its OWN format (JPG no
     JPG, PNG no PNG, WebP no WebP, MP4 no MP4); the PDF "Edit"
     option is gone from Convert (it moved out, item 9).
  7. PICTURE COMPRESSION + UPSCALE + IMAGE EDITOR: compression
     window with High/Medium/Low quality levels showing REAL
     post-compression sizes for that file (server compresses to
     temp buffers and measures), resolution presets + custom WxH,
     an Upscale 2x row (Pillow Lanczos -- NOT AI, no model used),
     and an image editor (Text/Highlight/Draw/Erase, Undo/Redo)
     that saves a -edited copy. Quality floors (lowest level
     quality 55, Lanczos everywhere) keep heavy compression from
     going blurry/unseeable.
  9. EDIT BUTTON BESIDE CONVERT: "Edit PDF" / "Edit Photo" is
     its own green button beside Convert in the preview row
     (same 40px tall / 112px wide, black text + black pencil),
     opening the PDF editor / picture editor respectively.

SUPERSEDES (3.1.20, round 78 / round 61 / round 65):
  - test_convert_round61.py test_options_static (lines ~266-270),
    test_options_endpoint (~346-347, 360) and the PAGE assertion
    at line 128 (the `o.id === "edit"` Convert intercept): the
    option lists changed by design (no self-format, no PDF edit,
    + Compress... / Upscale 2x for images, no MP4 for MP4).
  - test_round65_web.py lines 161/165/231 (PDF options incl.
    "edit"): same reason.
  - The 3.1.20 in-app-only received notification on D (round 78
    test_recv_notif_live still passes: the fake bridge has no
    notify_received, so D falls back to the in-app card there;
    the native path is proven here with a stubbed bridge).
  - The 3.1.20 warm pump starting at loadFiles (round 78
    test_lazy_load_live still passes: verdicts land, just on
    idle instead of instantly).
"""
import ast
import base64
import hashlib
import http.client
import json
import os
import random
import re
import subprocess
import sys
import time
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import dropit as D  # noqa: E402
import dropit_convert as CV  # noqa: E402
from test_convert_round61 import _live_server, _inproc_teardown  # noqa: E402
from test_link_round34 import _Fwd  # noqa: E402
from test_link_round46 import _TB_STUB, _pc_page  # noqa: E402
from test_round73 import _make_png, _r73_files  # noqa: E402
from test_round78 import _pc_page_routed  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round79"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
PAGE = D.PAGE
ROOT = os.path.join(os.path.dirname(__file__), "..")
ZIP79 = "/home/hatch/workspace/dropit-desktop-v3.1.20.zip"


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


def _parse_size(s):
    """Parse fmt() output ('786.7 KB', '1.24 MB', '512 B') to bytes."""
    m = re.match(r"([\d.]+)\s*(B|KB|MB)", (s or "").strip())
    assert m, s
    mult = {"B": 1, "KB": 1024, "MB": 1024 * 1024}[m.group(2)]
    return float(m.group(1)) * mult


def _make_noisy_jpg(path, size=(1200, 900)):
    from PIL import Image
    rnd = random.Random(79)
    im = Image.new("RGB", size)
    px = im.load()
    for y in range(size[1]):
        for x in range(size[0]):
            px[x, y] = (rnd.randint(0, 255), rnd.randint(0, 255),
                        rnd.randint(0, 255))
    im.save(path, "JPEG", quality=95)
    return os.path.getsize(path)


def _make_pdf(folder, name="doc.pdf", pages=2):
    import fitz
    doc = fitz.open()
    for i in range(pages):
        p = doc.new_page()
        p.insert_text((72, 72), "page %d" % (i + 1))
    doc.save(os.path.join(folder, name))
    doc.close()


# ------------------------------------------------------------------- static
def test_version_is_3_1_21():
    assert D.VERSION == "3.1.21", D.VERSION
    assert 'VERSION = "3.1.21"' in SRC
    assert '#define MyAppVersion "3.1.21"' in open(
        os.path.join(ROOT, "version.iss"), encoding="utf-8").read()
    vi = open(os.path.join(ROOT, "file_version_info.txt"),
              encoding="utf-8").read()
    assert "filevers=(3, 1, 21, 0)" in vi
    assert "prodvers=(3, 1, 21, 0)" in vi
    assert "u'3.1.21'" in vi
    print("VERSION: 3.1.21 (dropit.py + version.iss + "
          "file_version_info.txt)")


def test_dropit_ai_byte_identical():
    """Guardrail: dropit_ai.py untouched -- search precision is
    the v2.7.71 gold standard and none of these items touches it."""
    with zipfile.ZipFile(ZIP79) as z:
        old = z.read("dropit/dropit_ai.py")
    new = open(os.path.join(ROOT, "dropit_ai.py"), "rb").read()
    assert hashlib.sha256(old).hexdigest() == \
        hashlib.sha256(new).hexdigest()
    print("DROPIT_AI: byte-identical to 3.1.20 zip")


def test_page_js_valid():
    """PAGE rules: extract the INTERPRETED page via ast, node
    --check both <script> blocks, zero lone surrogates, utf-8
    encodes."""
    page = _interpreted_page()
    bad = [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    assert not bad, "lone surrogates in PAGE"
    page.encode("utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert len(scripts) == 2, len(scripts)
    for i, s in enumerate(scripts):
        p = os.path.join(PROOF, "_script%d.js" % i)
        with open(p, "w", encoding="utf-8") as f:
            f.write(s)
        r = subprocess.run(["node", "--check", p],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    print("PAGE-JS: 2 script blocks node --check clean, 0 "
          "surrogates, utf-8 ok")


def test_options_no_self_format_static():
    """(6) static: no self-format option anywhere; PDF edit gone
    from Convert; images gain Compress... + Upscale 2x."""
    cases = {
        "a.jpg": ["to_png", "to_webp", "to_pdf", "merge_pdf",
                  "compress_img", "upscale"],
        "a.jpeg": ["to_png", "to_webp", "to_pdf", "merge_pdf",
                   "compress_img", "upscale"],
        "a.png": ["to_jpg", "to_webp", "to_pdf", "merge_pdf",
                  "compress_img", "upscale"],
        "a.webp": ["to_png", "to_jpg", "to_pdf", "merge_pdf",
                   "compress_img", "upscale"],
        "a.bmp": ["to_png", "to_jpg", "to_webp", "to_pdf",
                  "merge_pdf", "compress_img", "upscale"],
        "a.pdf": ["to_jpg", "to_png", "to_docx", "merge_pdf"],
        "a.docx": ["to_pdf"],
        "a.mp4": ["compress", "to_audio"],
        "a.mov": ["to_mp4", "compress", "to_audio"],
        "a.mkv": ["to_mp4", "compress", "to_audio"],
    }
    for name, want in cases.items():
        got = [o["id"] for o in CV.options_for(name)]
        assert got == want, (name, got)
    assert "edit" not in [o["id"] for o in CV.options_for("a.pdf")]
    assert 'if(o.id === "edit")' not in PAGE, \
        "Convert-menu edit intercept must be gone (item 9)"
    print("OPTIONS-STATIC: no self-format; PDF edit out of "
          "Convert; images +Compress.../+Upscale 2x")


def test_warmup_deferred_static():
    """(1) static: warm-up never starts at load -- it is scheduled
    for idle time, yields between files, and caps per burst."""
    warm = PAGE[PAGE.index("const _aiWarmQ"):PAGE.index(
        "async function openAiPopup")]
    assert "requestIdleCallback" in warm
    assert "const _AI_WARM_IDLE_MS = 2500" in warm
    assert "const _AI_WARM_GAP_MS = 120" in warm
    assert "const _AI_WARM_BURST = 25" in warm
    assert "_aiWarmSchedule();" in warm
    assert warm.count("_aiWarmPump();") == 1, \
        "only the idle kick may start the pump"
    assert "aiVerdictWarm" in warm
    # aiVerdictWarm must NOT call the pump directly any more
    fn = warm[warm.index("function aiVerdictWarm"):warm.index(
        "function _aiWarmSchedule")]
    assert "_aiWarmPump()" not in fn, fn
    assert "_aiWarmSchedule()" in fn
    print("WARMUP-STATIC: idle start (2.5s fallback), 120ms gap, "
          "25-file burst cap; no synchronous pump start")


def test_recv_reseed_static():
    """(3) static: baseline re-seeds on address switch; (5) no
    user-visible 'arrived' in the recv path; single card carries
    a 'received' label."""
    assert "function _recvReseed()" in PAGE
    assert "let _recvPrefix = null;" in PAGE
    assert ("if(_recvPrefix !== null && _recvPfx !== _recvPrefix)"
            " _recvReseed();" in PAGE)
    assert PAGE.count("_recvReseed();") >= 3, \
        "loadFiles check + 2 setlink paths must reseed"
    assert "arrived from a connected device" not in PAGE
    assert '"arrived"' not in PAGE and "'arrived'" not in PAGE
    assert '<span class="rnrecv">received</span>' in PAGE
    assert ".recvnotif .rnrecv" in PAGE
    assert "files received</span>" in PAGE  # summary card kept
    print("RECV-STATIC: reseed on switch (loadFiles + setlink x2); "
          "'received' label on single card; no 'arrived'")


def test_toast_static():
    """(4) static: native toast path exists -- bridge call from
    showRecvNotif with in-app fallback + logging, PS builder,
    AUMID, app.py bridge method."""
    assert "_recvNativeToast" in PAGE
    assert "window.pywebview.api.notify_received" in PAGE
    assert 'console.warn("[Drop] native toast unavailable, "' in PAGE
    assert "def send_windows_toast" in SRC
    assert "def windows_toast_command" in SRC
    assert "def windows_toast_ps" in SRC
    assert '_TOAST_AUMID = "Essef.DropIt"' in SRC
    assert "ToastNotificationManager" in SRC
    assert "SetCurrentProcessExplicitAppUserModelID" in SRC
    assert "def notify_received" in open(
        os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    print("TOAST-STATIC: bridge notify_received + PS WinRT toast "
          "+ fallback/log wiring present")


def test_toast_command_wellformed():
    """(4): the PowerShell command is well-formed -- decode the
    -EncodedCommand (UTF-16LE base64) and check the script: WinRT
    toast manager, the AUMID, the escaped title/body, the Open
    action. On this Linux box the send itself must report
    not_windows without spawning anything."""
    cmd = D.windows_toast_command("Drop — file received",
                                  "photo.jpg — received",
                                  "dropit://open?name=photo.jpg")
    assert cmd[0] == "powershell.exe"
    assert "-EncodedCommand" in cmd
    ps = base64.b64decode(cmd[cmd.index("-EncodedCommand") + 1]
                          ).decode("utf-16-le")
    assert "ToastNotificationManager" in ps
    assert "Essef.DropIt" in ps
    assert "SetCurrentProcessExplicitAppUserModelID" in ps
    assert "Drop — file received" in ps
    assert "photo.jpg — received" in ps
    assert "dropit://open?name=photo.jpg" in ps
    assert 'activationType="foreground"' in ps
    assert "Open" in ps
    r = D.send_windows_toast("t", "b")
    assert r == {"ok": False, "toast": False,
                 "error": "not_windows"}, r
    import app as appmod
    api = appmod.Api.__new__(appmod.Api)
    r2 = api.notify_received([{"name": "photo.jpg", "size": 10}])
    assert r2["ok"] is False and r2["error"] == "not_windows", r2
    print("TOAST-CMD: PS script well-formed (WinRT + AUMID + Open "
          "action); Linux send reports not_windows, no spawn")


def test_translate_memo_static():
    """(2) static: in-memory memo exists, keyed like the
    transcribe cache, capped, never written to disk."""
    assert "_TRANSLATE_MEMO = {}" in SRC
    assert "def _translate_memo_key" in SRC
    assert "def _translate_memo_get" in SRC
    assert "def _translate_memo_put" in SRC
    assert "_TRANSLATE_MEMO_MAX = 50" in SRC
    assert "st.st_mtime_ns" in SRC and "st.st_size" in SRC
    memo = SRC[SRC.index("# --- /api/aitranslate result memo"):
               SRC.index("# --- Windows system toast")]
    assert "open(" not in memo and "write" not in memo, \
        "memo must never touch disk"
    assert '"cached": True' in SRC or "'cached': True" in SRC or \
        '_hit["cached"] = True' in SRC
    assert 'body: JSON.stringify({text: t.text, name: name})' in PAGE
    assert "aiTranslateStream(t.text, name)" in PAGE
    print("TRANSLATE-MEMO-STATIC: in-memory dict, "
          "abspath|mtime|size|text-hash key, cap 50, no disk writes")


def test_edit_button_static():
    """(9) static: Edit button beside Convert in the preview row,
    labelled by file type, same size, green + black text/icon."""
    assert ".previewbox .pvact.edit { background:#22c55e; color:#000; }" \
        in PAGE
    assert 'addAct("edit", _isPdf ? "Edit PDF" : "Edit Photo", ' \
           'SVG.edit' in PAGE
    assert "openPdfEditor(name, null, _pvPages, _pvFolder)" in PAGE
    assert "openImageEditor(name)" in PAGE
    assert "const _isPdf = /\\.pdf$/i.test(name);" in PAGE
    print("EDIT-BTN-STATIC: Edit PDF / Edit Photo beside Convert, "
          "40x112, green, black text/icon")


def test_compress_window_static():
    """(7a-d) static: compression window with real-size level rows,
    resolution presets + custom, Upscale row (Lanczos, not AI),
    estimate/compress/upscale endpoints."""
    assert "function openCompressWin" in PAGE
    assert "function closeCompressWin" in PAGE
    assert '"/api/image/estimate"' in PAGE
    assert '"/api/image/compress"' in PAGE
    assert '"/api/image/upscale"' in PAGE
    assert "Lanczos resampling &mdash; not AI" in PAGE
    assert "cvlevel" in PAGE and "cvres" in PAGE
    assert "compress_img" in PAGE
    assert 'if(o.id === "compress_img")' in PAGE
    assert '"/api/image/estimate"' in SRC
    assert '"/api/image/compress"' in SRC
    assert '"/api/image/upscale"' in SRC
    assert '"/api/image/edit"' in SRC
    assert "def compress_estimates" in open(
        os.path.join(ROOT, "dropit_convert.py"),
        encoding="utf-8").read()
    print("COMPRESS-STATIC: window + 3 real-size levels + "
          "resolution + Lanczos upscale row + endpoints")


def test_image_editor_static():
    """(7e) static: picture editor reusing the PDF editor chrome,
    Text/Highlight/Draw/Erase + Undo/Redo, normalised coords,
    saves via /api/image/edit."""
    assert "function openImageEditor" in PAGE
    assert "function closeImageEditor" in PAGE
    assert '"/api/image/edit"' in PAGE
    assert "Edit Photo &mdash;" in PAGE
    assert 'data-tool="erase"' in PAGE
    assert "_ownUploaded.add(aiKey(j.out_name))" in PAGE
    print("IMG-EDITOR-STATIC: editor opens like the PDF editor, "
          "4 tools + undo/redo, saves -edited copy")


# -------------------------------------------------------------------- live
def test_options_endpoint_live(tmp_path):
    """(6) live: /api/convert/options returns the narrowed lists
    per file kind."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        for name, ids in (
                ("photo.jpg", ["to_png", "to_webp", "to_pdf",
                               "merge_pdf", "compress_img",
                               "upscale"]),
                ("doc.pdf", ["to_jpg", "to_png", "to_docx",
                             "merge_pdf"]),
                ("doc.docx", ["to_pdf"]),
                ("clip.mp4", ["compress", "to_audio"])):
            status, j = client.j(
                "GET", "/api/convert/options?name=" + name)
            assert status == 200 and j["ok"], (name, j)
            assert [o["id"] for o in j["options"]] == ids, (name, j)
        print("OPTIONS-LIVE: narrowed lists over HTTP")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_image_estimate_live(tmp_path):
    """(7a/b) live: estimate returns REAL sizes per level for that
    file (High > Medium > Low bytes on a noisy JPG) and honours
    a custom resolution (smaller output dims)."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _make_noisy_jpg(os.path.join(folder, "photo.jpg"))
        status, j = client.j("POST", "/api/image/estimate",
                             {"name": "photo.jpg"})
        assert status == 200 and j["ok"], j
        assert j["original_bytes"] > 100_000, j
        assert (j["width"], j["height"]) == (1200, 900), j
        lv = j["levels"]
        assert lv["high"]["bytes"] > lv["medium"]["bytes"] > \
            lv["low"]["bytes"], lv
        assert lv["low"]["bytes"] < j["original_bytes"] * 0.6, lv
        status, j2 = client.j(
            "POST", "/api/image/estimate",
            {"name": "photo.jpg", "width": 800, "height": 800})
        assert status == 200 and j2["ok"], j2
        assert j2["levels"]["high"]["width"] == 800, j2
        assert j2["levels"]["high"]["height"] == 600, j2
        status, j3 = client.j("POST", "/api/image/estimate",
                              {"name": "doc.pdf"})
        assert status == 400 and j3["error"] == "not_image", j3
        print("ESTIMATE-LIVE: real sizes High %d > Medium %d > "
              "Low %d bytes; custom 800px honoured" % (
                  lv["high"]["bytes"], lv["medium"]["bytes"],
                  lv["low"]["bytes"]))
    finally:
        _inproc_teardown(client, srv, old_home)


def test_image_compress_upscale_edit_live(tmp_path):
    """(7a/d/e/f) live: compress / upscale / edit write real
    copies into the shared folder (never overwriting: second
    run gains -2); upscale doubles dims; edit keeps dims; a
    heavily compressed copy is still a valid picture."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _make_noisy_jpg(os.path.join(folder, "photo.jpg"))
        from PIL import Image
        status, j = client.j("POST", "/api/image/compress",
                             {"name": "photo.jpg", "level": "low"})
        assert status == 200 and j["ok"], j
        assert j["out_name"] == "photo-compressed.jpg", j
        assert j["bytes"] < 600_000, j
        assert Image.open(
            os.path.join(folder, j["out_name"])).size == (1200, 900)
        status, j2 = client.j("POST", "/api/image/compress",
                              {"name": "photo.jpg", "level": "low"})
        assert j2["out_name"] == "photo-compressed-2.jpg", j2
        status, j3 = client.j("POST", "/api/image/upscale",
                              {"name": "photo.jpg", "factor": 2})
        assert status == 200 and j3["ok"], j3
        assert j3["out_name"] == "photo-upscaled2x.jpg", j3
        assert Image.open(
            os.path.join(folder, j3["out_name"])).size == (2400, 1800)
        status, j4 = client.j("POST", "/api/image/edit",
                              {"name": "photo.jpg", "actions": [
                                  {"type": "text", "x": 0.1, "y": 0.1,
                                   "text": "Hello", "size": 0.05,
                                   "color": "#ff0000", "bold": True},
                                  {"type": "highlight", "x": 0.2,
                                   "y": 0.2, "w": 0.3, "h": 0.1,
                                   "color": "#facc15"},
                                  {"type": "draw",
                                   "points": [[0.1, 0.5], [0.5, 0.6],
                                              [0.9, 0.5]],
                                   "color": "#000000",
                                   "width": 0.005}]})
        assert status == 200 and j4["ok"], j4
        assert j4["out_name"] == "photo-edited.jpg", j4
        assert Image.open(
            os.path.join(folder, j4["out_name"])).size == (1200, 900)
        print("IMG-OPS-LIVE: compress %d bytes, upscale 2400x1800, "
              "edit 1200x900, -2 dedup works" % j["bytes"])
    finally:
        _inproc_teardown(client, srv, old_home)


def test_translate_memo_live(tmp_path):
    """(2) live: with the NLLB call stubbed (counted), the same
    file+text translates ONCE -- the second tap on both
    /api/aitranslate and /api/aitranslate/stream returns
    cached:true with no second inference -- and nothing new is
    written to the data dir. A changed file (mtime/size) misses
    the memo and translates again."""
    import dropit_mt
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        with open(os.path.join(folder, "notes-fr.txt"), "w") as f:
            f.write("Bonjour le monde, ceci est un texte francais.")
        calls = {"n": 0, "streams": 0}

        def _fake_translate(text, data_dir=None):
            calls["n"] += 1
            return {"ok": True, "text": "Hello world",
                    "src": "fr"}

        def _fake_stream(text, data_dir=None):
            calls["streams"] += 1
            yield {"ok": True, "index": 0, "total": 1, "src": "fr",
                   "text": "Hello world"}
            yield {"ok": True, "done": True, "src": "fr",
                   "text": "Hello world"}

        old_t = dropit_mt.translate_to_english
        old_s = dropit_mt.iter_chunk_translations
        dropit_mt.translate_to_english = _fake_translate
        dropit_mt.iter_chunk_translations = _fake_stream
        try:
            before = set(os.listdir(D._data_dir()))
            body = {"text": "Bonjour le monde, ceci est un texte "
                            "francais.",
                    "name": "notes-fr.txt"}
            s1, r1 = client.j("POST", "/api/aitranslate", body)
            assert s1 == 200 and r1["ok"] and not r1.get("cached"), r1
            s2, r2 = client.j("POST", "/api/aitranslate", body)
            assert s2 == 200 and r2["ok"] and r2.get("cached"), r2
            assert calls["n"] == 1, calls
            # stream: the memo is SHARED with the single-shot
            # endpoint, so this text is already cached -- one line,
            # no inference at all. A FRESH text misses, streams
            # once, then replays cached.
            conn = http.client.HTTPConnection("127.0.0.1", port,
                                             timeout=10)
            conn.request("POST", "/api/aitranslate/stream",
                         body=json.dumps(body),
                         headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            lines1 = [ln for ln in resp.read().decode().splitlines()
                      if ln.strip()]
            conn.close()
            assert resp.status == 200 and len(lines1) == 1, lines1
            assert '"cached": true' in lines1[0], lines1
            assert calls["streams"] == 0, calls
            body_s = {"text": "Bonjour tout le monde, un autre "
                              "texte francais.",
                      "name": "notes-fr.txt"}
            conn = http.client.HTTPConnection("127.0.0.1", port,
                                             timeout=10)
            conn.request("POST", "/api/aitranslate/stream",
                         body=json.dumps(body_s),
                         headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            lines2 = [ln for ln in resp.read().decode().splitlines()
                      if ln.strip()]
            conn.close()
            assert resp.status == 200 and any(
                '"done": true' in ln for ln in lines2), lines2
            assert calls["streams"] == 1, calls
            conn = http.client.HTTPConnection("127.0.0.1", port,
                                             timeout=10)
            conn.request("POST", "/api/aitranslate/stream",
                         body=json.dumps(body_s),
                         headers={"Content-Type": "application/json"})
            resp = conn.getresponse()
            lines3 = [ln for ln in resp.read().decode().splitlines()
                      if ln.strip()]
            conn.close()
            assert resp.status == 200 and len(lines3) == 1, lines3
            assert '"cached": true' in lines3[0], lines3
            assert calls["streams"] == 1, calls
            # nothing new on disk
            after = set(os.listdir(D._data_dir()))
            assert after == before, (before ^ after)
            # changed file -> memo miss -> translates again
            time.sleep(0.05)
            with open(os.path.join(folder, "notes-fr.txt"), "a") as f:
                f.write(" Plus une phrase de plus.")
            body2 = {"text": "Bonjour le monde, ceci est un texte "
                             "francais. Plus une phrase de plus.",
                     "name": "notes-fr.txt"}
            s3, r3 = client.j("POST", "/api/aitranslate", body2)
            assert s3 == 200 and r3["ok"] and not r3.get("cached"), r3
            assert calls["n"] == 2, calls
            print("TRANSLATE-MEMO-LIVE: 1 inference serves 2 taps "
                  "on both endpoints; cached:true; no disk writes; "
                  "changed file re-translates")
        finally:
            dropit_mt.translate_to_english = old_t
            dropit_mt.iter_chunk_translations = old_s
    finally:
        _inproc_teardown(client, srv, old_home)


def test_warmup_lands_live(tmp_path):
    """(1) live: with 30 un-warmed files, verdicts still land in
    the localStorage ledger after idle (no preview opened), and
    the page stays responsive while the pump works -- evaluates
    answer in well under half a second throughout."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        for i in range(30):
            with open(os.path.join(folder, "warm-%02d.txt" % i),
                      "w") as f:
                f.write("warm file %d\n" % i)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page_routed(
                pw, port, 1280, 800,
                [("**/api/aifileinfo*",
                  lambda route: route.fulfill(
                      status=200,
                      content_type="application/json",
                      body=json.dumps({"ok": True, "has_text": True,
                                       "lang": "en"})))])
            try:
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('warm-29.txt')", timeout=15000)
                lat = []
                for _ in range(10):
                    t0 = time.time()
                    pg.evaluate("() => 1 + 1")
                    lat.append(time.time() - t0)
                    time.sleep(0.3)
                pg.wait_for_function(
                    "() => { const v = JSON.parse(localStorage"
                    ".getItem('dropit_aiverdicts') || '{}'); "
                    "return Object.keys(v).length >= 30; }",
                    timeout=30000)
                assert max(lat) < 0.5, lat
                print("WARMUP-LIVE: 30 verdicts landed after idle; "
                      "max evaluate latency %.3fs during pump"
                      % max(lat))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_recv_reseed_and_toast_live(tmp_path):
    """(3)(4)(5) live: switching to a second address does NOT
    notify for files already there; a file that then arrives
    notifies ONCE -- via the native toast when the bridge offers
    it (no in-app card), and via the in-app card (with the
    'received' label) when the bridge does not."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        # second address with files already in it
        status, j = client.j("POST", "/api/setlink",
                             {"name": "second"})
        assert status == 200 and j["ok"], j
        folder2 = os.path.join(str(base), "second")
        with open(os.path.join(folder2, "second-file.txt"),
                  "w") as f:
            f.write("already here\n")
        status, j = client.j("POST", "/api/setlink",
                             {"name": "tunhome"})
        assert status == 200 and j["ok"], j
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_function(
                    "() => _recvSeeded === true && "
                    "document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('notes-fr.txt')", timeout=15000)
                # bridge offers a native toast: record its calls
                pg.evaluate("""() => {
                  window.__toastCalls = [];
                  window.pywebview.api.notify_received = (files) => {
                    window.__toastCalls.push(files);
                    return Promise.resolve({ok: true, toast: true});
                  };
                }""")
                # switch address via the link UI (host setlink)
                pg.evaluate("""() => {
                  const inp = document.querySelector('#lkin');
                  inp.value = 'second';
                  document.querySelector('#lkset').click();
                }""")
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('second-file.txt')", timeout=15000)
                pg.wait_for_timeout(1500)
                assert pg.evaluate(
                    "() => document.querySelectorAll('.recvnotif')"
                    ".length") == 0, "link switch must not notify"
                assert pg.evaluate(
                    "() => window.__toastCalls.length") == 0
                print("RECV-RESEED-LIVE: switch to 'second' -- no "
                      "card, no toast for files already there")
                # a file arrives on the new address -> ONE toast
                with open(os.path.join(folder2, "fresh-arrival.txt"),
                          "w") as f:
                    f.write("just arrived\n")
                pg.evaluate("() => loadFiles()")
                pg.wait_for_function(
                    "() => window.__toastCalls.length === 1",
                    timeout=10000)
                pg.wait_for_timeout(800)
                assert pg.evaluate(
                    "() => document.querySelectorAll('.recvnotif')"
                    ".length") == 0, "native toast replaces the card"
                calls = pg.evaluate("() => window.__toastCalls")
                assert calls[0][0]["name"] == "fresh-arrival.txt", calls
                pg.screenshot(path=os.path.join(
                    PROOF, "09-toast-no-card.png"))
                print("TOAST-LIVE: arrival on new address -> ONE "
                      "native toast call, no in-app card")
                # bridge toast unavailable -> in-app fallback card
                pg.evaluate("""() => {
                  window.__toastCalls = [];
                  window.pywebview.api.notify_received = () =>
                    Promise.resolve({ok: false, toast: false,
                                     error: 'blocked'});
                }""")
                with open(os.path.join(folder2, "fresh-two.txt"),
                          "w") as f:
                    f.write("second arrival\n")
                pg.evaluate("() => loadFiles()")
                pg.wait_for_selector(".recvnotif", timeout=10000)
                pg.wait_for_timeout(400)
                m = pg.evaluate("""() => {
                  const c = document.querySelector('.recvnotif');
                  return {name: c.querySelector('.rnname')
                            .textContent,
                          recv: c.querySelector('.rnrecv') ?
                            c.querySelector('.rnrecv').textContent
                            : null,
                          open: c.querySelector('.rnopen')
                            .textContent};
                }""")
                assert m == {"name": "fresh-two.txt",
                             "recv": "received", "open": "Open"}, m
                # the setlink flow left the Set Up dialog open;
                # close it so the proof shot shows the card cleanly
                pg.evaluate("() => { const x = document.querySelector"
                            "('#lkcloseX'); if(x) x.click(); }")
                pg.wait_for_timeout(400)
                pg.screenshot(path=os.path.join(
                    PROOF, "10-recv-fallback-received.png"))
                print("RECV-FALLBACK-LIVE: toast blocked -> in-app "
                      "card 'fresh-two.txt' + 'received' label")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_preview_edit_buttons_live(tmp_path):
    """(9)(7e) live: a picture preview shows Convert + Edit Photo
    (+ Transcribe/Translate from the verdict); Edit Photo is
    112x40, green with black text; it opens the picture editor.
    A PDF preview shows Edit PDF, opening the PDF editor."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        _make_pdf(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page_routed(
                pw, port, 1280, 800,
                [("**/api/aifileinfo*",
                  lambda route: route.fulfill(
                      status=200,
                      content_type="application/json",
                      body=json.dumps({"ok": True, "has_text": True,
                                       "lang": "fr"})))])
            try:
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('portrait.png')", timeout=15000)
                pg.evaluate("() => previewFile('portrait.png', 1000)")
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#previewacts .pvact').length === 4 && "
                    "!document.querySelector("
                    "'#previewacts .pvact[data-loading]')",
                    timeout=15000)
                m = pg.evaluate("""() => {
                  const bs = [...document.querySelectorAll(
                    '#previewacts .pvact')];
                  return bs.map(b => {
                    const r = b.getBoundingClientRect();
                    const cs = getComputedStyle(b);
                    return {label: b.textContent.trim(),
                            w: Math.round(r.width),
                            h: Math.round(r.height),
                            color: cs.color, bg: cs.backgroundColor};
                  });
                }""")
                assert [b["label"] for b in m] == [
                    "Convert", "Edit Photo", "Transcribe",
                    "Translate"], m
                edit = m[1]
                assert edit["w"] == 112 and edit["h"] == 40, m
                assert edit["color"] == "rgb(0, 0, 0)", m
                assert edit["bg"] == "rgb(34, 197, 94)", m
                pg.screenshot(path=os.path.join(
                    PROOF, "20-edit-photo-row.png"))
                print("EDIT-ROW-LIVE: picture row Convert + Edit "
                      "Photo + Transcribe + Translate, Edit 112x40 "
                      "green/black")
                pg.click("#previewacts .pvact.edit")
                pg.wait_for_selector(".pdfedit.open", timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelector('.pdfedit "
                    ".peheadtitle').textContent.includes"
                    "('Edit Photo')", timeout=5000)
                pg.wait_for_timeout(600)
                pg.screenshot(path=os.path.join(
                    PROOF, "21-picture-editor.png"))
                print("IMG-EDITOR-LIVE: Edit Photo opens the "
                      "picture editor")
                pg.click(".pdfedit #iecancel")
                pg.wait_for_function(
                    "() => !document.querySelector('.pdfedit')",
                    timeout=5000)
                pg.evaluate("() => previewFile('doc.pdf', 1000)")
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_function(
                    "() => [...document.querySelectorAll("
                    "'#previewacts .pvact')].some(b => "
                    "b.textContent.trim() === 'Edit PDF')",
                    timeout=15000)
                pg.screenshot(path=os.path.join(
                    PROOF, "22-edit-pdf-row.png"))
                pg.click("#previewacts .pvact.edit")
                pg.wait_for_selector(".pdfedit.open", timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelector('.pdfedit "
                    ".peheadtitle').textContent.includes"
                    "('Edit PDF')", timeout=5000)
                pg.wait_for_timeout(800)
                pg.screenshot(path=os.path.join(
                    PROOF, "23-pdf-editor.png"))
                print("EDIT-PDF-LIVE: PDF row shows Edit PDF; it "
                      "opens the PDF editor")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_compress_window_live(tmp_path):
    """(6)(7a/b/c) live: Convert on a JPG lists no JPG option;
    Compress... opens the compression window with REAL sizes
    (High > Medium > Low); Apply saves a -compressed copy."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _make_noisy_jpg(os.path.join(folder, "photo.jpg"))
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page_routed(
                pw, port, 1280, 800,
                [("**/api/aifileinfo*",
                  lambda route: route.fulfill(
                      status=200,
                      content_type="application/json",
                      body=json.dumps({"ok": True, "has_text": False,
                                       "lang": None})))])
            try:
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('photo.jpg')", timeout=15000)
                pg.evaluate("() => previewFile('photo.jpg', 1000)")
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.click("#previewacts .pvact.convert")
                pg.wait_for_selector(".convpop.open", timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelectorAll('.convopt')"
                    ".length > 0", timeout=10000)
                opts = pg.evaluate(
                    "() => [...document.querySelectorAll('.convopt')]"
                    ".map(b => b.textContent.trim())")
                assert "JPG" not in opts, opts
                assert "Compress..." in opts and "Upscale 2x" in opts, opts
                assert opts == ["PNG", "WebP", "PDF", "Merge to PDF",
                                "Compress...", "Upscale 2x"], opts
                pg.wait_for_timeout(500)  # let the .18s pop-in finish
                pg.screenshot(path=os.path.join(
                    PROOF, "30-convert-narrowed.png"))
                print("CONVERT-NARROWED-LIVE: JPG offers %s" % opts)
                pg.evaluate("""() => [...document.querySelectorAll(
                    '.convopt')].find(b =>
                    b.textContent.trim() === 'Compress...').click()""")
                pg.wait_for_selector(".convpop.cmpwin.open",
                                     timeout=5000)
                pg.wait_for_function(
                    "() => ![...document.querySelectorAll("
                    "'#cmplevels [data-size]')].some(el => "
                    "el.textContent.includes('Measuring'))",
                    timeout=15000)
                pg.wait_for_timeout(400)
                sizes = pg.evaluate(
                    "() => [...document.querySelectorAll("
                    "'#cmplevels .cvlevel')].map(r => ({"
                    "level: r.dataset.level, "
                    "size: r.querySelector('[data-size]')"
                    ".textContent}))")
                assert [s["level"] for s in sizes] == [
                    "high", "medium", "low"], sizes
                b = [_parse_size(s["size"]) for s in sizes]
                assert b[0] > b[1] > b[2], sizes
                pg.screenshot(path=os.path.join(
                    PROOF, "31-compress-window.png"))
                print("COMPRESS-WIN-LIVE: real sizes %s" % sizes)
                pg.click("#cmpapply")
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('photo-compressed.jpg')",
                    timeout=15000)
                assert os.path.isfile(os.path.join(
                    folder, "photo-compressed.jpg"))
                print("COMPRESS-APPLY-LIVE: -compressed copy saved "
                      "into the shared folder")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_boot_8899_live(tmp_path):
    """Boot test: real `python dropit.py --port 8899` subprocess
    with a temp HOME (never the real ~/.config/DropIt); key
    endpoints answer 200, including the new image endpoints."""
    home = tmp_path / "home"
    (home / ".config" / "DropIt").mkdir(parents=True)
    base = tmp_path / "base"
    base.mkdir()
    (base / "hello.txt").write_text("hi\n")
    _make_noisy_jpg(os.path.join(str(base), "photo.jpg"),
                    size=(400, 300))
    env = dict(os.environ, HOME=str(home), TMPDIR=str(tmp_path))
    proc = subprocess.Popen(
        [sys.executable, os.path.join(ROOT, "dropit.py"),
         "--port", "8899", "--dir", str(base)],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        text=True)
    try:
        deadline = time.time() + 25
        up = False
        while time.time() < deadline:
            try:
                conn = http.client.HTTPConnection(
                    "127.0.0.1", 8899, timeout=2)
                conn.request("POST", "/api/setlink",
                             body=json.dumps({"name": "booty"}),
                             headers={"Content-Type": "application/json"})
                r = conn.getresponse()
                r.read()
                conn.close()
                if r.status == 200:
                    up = True
                    break
            except OSError:
                pass
            time.sleep(0.3)
        assert up, "server did not come up on 8899"
        conn = http.client.HTTPConnection("127.0.0.1", 8899, timeout=5)
        for path, want in [("/", 200), ("/api/authstate", 200),
                           ("/api/files", 200), ("/api/notes", 200),
                           ("/logo.png", 200),
                           ("/api/aifileinfo?name=hello.txt", 200),
                           ("/api/convert/options?name=hello.txt",
                            200)]:
            conn.request("GET", path)
            r = conn.getresponse()
            r.read()
            assert r.status == want, (path, r.status)
        conn.request("POST", "/api/image/estimate",
                     body=json.dumps({"name": "photo.jpg"}),
                     headers={"Content-Type": "application/json"})
        r = conn.getresponse()
        body = json.loads(r.read())
        assert r.status == 200 and body["ok"], body
        assert body["levels"]["high"]["bytes"] > \
            body["levels"]["low"]["bytes"], body
        conn.close()
        print("BOOT-8899: / + authstate + files + notes + logo + "
              "aifileinfo + convert/options 200, image/estimate "
              "200 with real sizes")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
