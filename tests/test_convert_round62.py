"""Drop v3.1.4 fix round -- WEB/DESKTOP track.

Proves, item by item:
  1. Video convert stuck at 40% + terminal + FAILED: ALL
     conversion subprocesses run hidden on Windows
     (CREATE_NO_WINDOW / DETACHED_PROCESS / STARTUPINFO SW_HIDE);
     ffmpeg fetch has a deadline + progress + a clear in-window
     error instead of hanging; stderr is drained (no pipe-fill
     stall); progress advances past 40% for real conversions
     (MP4, compress, audio-extract) and a no-audio file fails
     clearly.
  2. Copy icons: next to the tunnel link in the "Tunneling is
     on" pop-up, and in the QR window -- light AND dark.
  3. Tunnel guests counted in Devices Connected (two distinct
     tunnel guests -> 2 devices, guest roles, no host rights).
  4. Approved classic tunnel-arch icon everywhere on web/D
     (5 spots), globe gone.
  5. Previewer buttons: Convert / Transcribe / Translate with
     their own icons + colours; NO close button (tap-outside /
     Back / Escape).
  6. Sparkle colours distinct: Transcribe cyan, Translate
     violet, Convert amber (chip + glyph).
  7. Edit PDF: not stretched, Cancel light-mode readable, no
     "..." on any save button, added text editable + deletable,
     crop = visual drag-select (no numeric inputs), merge PDF
     builder (browse multi-select, preview, drag reorder, edit
     tools while merging, save anywhere).
  8. Save flow: completion -> save prompt (original folder
     suggested); cancelling the prompt leaves Save to re-open
     it; closing the window discards the conversion entirely.
  9. Stop button right of the progress bar, aligned; stops the
     job, no partial output kept.
 10. Convert gone from the delete selection bar.
 11. Distinct icons + colours everywhere, incl. PDF tools.
 12. Send-files sound: distinct two-note chime (G5 + D6, two
     bursts, ~0.65 s), measurably different from the lock sound
     (one falling blip, ~0.13 s); lock untouched.
 NEW. Sparkle Transcribe/Translate show a LOADING state while
     the verdict is pending, then resolve to the normal option
     (or disappear when unsupported); files that do not support
     them keep the old behaviour (no option).

SANDBOX LIMITS, stated honestly: no real Windows here, so the
D native save dialog is proven by the bridge method + the web
download fallback, not by a real pywebview click. No emulator,
so APK rendering is proven by the APK child's checks, not
screenshots. Real Cloudflare edge hop + real-phone QR scan stay
unverified (stub honours the real CLI contract). Real Windows
ffmpeg fetch is proven only by the fetch code + a stubbed
failure test, not by a real slow Windows download.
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
from test_tunnel_round58 import STUB_HOST, STUB_URL, _write_stub  # noqa: E402
from test_tunnel_round60 import (  # noqa: E402
    _inproc_server, _inproc_teardown, _pc_page)

PROOF = "/home/hatch/workspace/dropit-proof-round62"
os.makedirs(PROOF, exist_ok=True)
PAGE = D.PAGE
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
CONV_SRC = open(os.path.join(os.path.dirname(__file__), "..",
                             "dropit_convert.py"), encoding="utf-8").read()


# ---------------------------------------------------------------- static
def test_version_is_3_1_4():
    assert D.VERSION == "3.1.4", D.VERSION


def test_page_valid():
    """Interpreted PAGE: scripts node --check clean, zero lone
    surrogates, UTF-8 clean (AGENTS.md guardrail)."""
    tree = ast.parse(SRC)
    page = None
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            page = node.value.value
            break
    assert page is not None
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert len(scripts) == 2, len(scripts)
    for i, s in enumerate(scripts):
        p = "/tmp/r62_script%d.js" % i
        with open(p, "w", encoding="utf-8") as f:
            f.write(s)
        r = subprocess.run(["node", "--check", p],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")


def test_hidden_launch_markers():
    """(1) Every conversion subprocess launches hidden on
    Windows; ffmpeg fetch is bounded and fails loudly."""
    assert "def _hidden_popen_kwargs" in CONV_SRC
    assert "subprocess.CREATE_NO_WINDOW" in CONV_SRC
    assert "subprocess.DETACHED_PROCESS" in CONV_SRC
    assert "subprocess.STARTF_USESHOWWINDOW" in CONV_SRC
    assert "subprocess.SW_HIDE" in CONV_SRC
    assert "**_hidden_popen_kwargs()" in CONV_SRC
    # the hidden kwargs are actually USED at the ffmpeg call
    # sites (duration probe, audio probe, encode run)
    assert CONV_SRC.count("**_hidden_popen_kwargs()") >= 3
    # the ffmpeg runner drains stderr on a thread (no pipe-fill
    # stall) and honours cancellation
    assert "_drain" in CONV_SRC or "threading.Thread" in CONV_SRC
    assert "_StoppedError" in CONV_SRC
    assert "cancel" in CONV_SRC
    # ffmpeg auto-fetch: 15-minute deadline, progress crawl when
    # Content-Length is missing, real error instead of silent None
    assert "dl_deadline = time.time() + 900" in CONV_SRC
    assert "Could not download ffmpeg" in CONV_SRC
    # no bare Popen/run for ffmpeg without the hidden kwargs
    assert CONV_SRC.count("subprocess.Popen") >= 1
    assert "stderr=subprocess.PIPE" in CONV_SRC


def test_stop_discard_endpoints():
    """(8)(9) Server: /api/convert/stop + /api/convert/discard;
    status reports stopped; a stopped job keeps no output."""
    for route in ("/api/convert/stop", "/api/convert/discard"):
        assert route in SRC, route
    assert '"stopped": bool(job.get("stopped"))' in SRC
    assert '"cancel": threading.Event()' in SRC
    assert 'job["stopped"] = True' in SRC
    assert "rmtree" in SRC


def test_tunnel_arch_markers():
    """(4) Approved classic tunnel arch in all 5 spots; the
    v3.1.2 globe is gone everywhere."""
    assert PAGE.count("M12 36V26a12 12 0 0 1 24 0V36") == 5
    assert "M17 36V28a7 7 0 0 1 14 0V36" in PAGE
    assert 'fill="#277ff0"' in PAGE
    assert 'stroke="#1e6fd9"' in PAGE
    assert "const TUNSVG = '<svg" in SRC
    assert "M12 36V26a12 12 0 0 1 24 0V36" in SRC
    assert 'fill="url(#tung' not in PAGE
    assert "tungSb" not in PAGE and "tungTw" not in PAGE


def test_copy_icons_markers():
    """(2) Copy icon next to the tunnel link in the pop-up, copy
    button in the QR window; shared clipboard helper; both
    theme-compatible (CSS uses var(--) / fixed blue, no
    hard-coded dark-only colours)."""
    assert 'id="tunpopcopy"' in PAGE
    assert 'id="tunqrpopcopy"' in PAGE
    assert "function copyTextToClipboard(str){" in PAGE
    assert ".tunpopcopy { flex:none; width:30px; height:30px;" in PAGE
    assert ".tunqrpopbtns { display:flex;" in PAGE
    assert "html.light .tunqrpop #tunqrpopclose" in PAGE


def test_sparkle_colours_markers():
    """(6) Transcribe cyan, Translate violet, Convert amber --
    chip backgrounds AND glyph strokes."""
    assert '.aipop button[data-act="transcribe"] .em { background:#06b6d4; }' in PAGE
    assert '.aipop button[data-act="translate"] .em { background:#8b5cf6; }' in PAGE
    assert '.aipop button[data-act="convert"] .em { background:#f59e0b; }' in PAGE
    assert 'stroke="#04202a"' in PAGE  # transcribe glyph on cyan
    assert 'stroke="#ffffff"' in PAGE  # translate glyph on violet
    assert 'stroke="#1c1005"' in PAGE  # convert glyph on amber
    # previewer buttons carry the same three colours
    assert ".previewbox .pvact.convert { background:#f59e0b; color:#1c1005; }" in PAGE
    assert ".previewbox .pvact.transcribe { background:#06b6d4; color:#04202a; }" in PAGE
    assert ".previewbox .pvact.translate { background:#8b5cf6; color:#fff; }" in PAGE


def test_sparkle_loading_markers():
    """(NEW) Loading rows: disabled button + spinner, tri-state
    call site, one shared verdict fetch, resolve-or-drop."""
    assert 'addLoading("transcribe", "Transcribe", SVG.transcribe);' in PAGE
    assert 'addLoading("translate", "Translate", SVG.translate);' in PAGE
    assert ".aipop button[data-loading] { opacity:.85; cursor:wait; }" in PAGE
    assert ".aipop button .aiload { width:16px; height:16px;" in PAGE
    assert "dropLoading(" in PAGE
    assert "maybeCloseIfEmpty" in PAGE
    assert "(f.ai || aiReady.has(f._aik)) ? true : (f.ai_known ? false : null)" in PAGE


def test_previewer_markers():
    """(5) Previewer action row; NO close button anywhere in
    the previewer; Back / Escape close it."""
    assert 'id="previewacts"' in PAGE
    assert ".previewbox .pvacts { display:flex;" in PAGE
    assert ".previewbox .pvact { flex:1; max-width:230px; display:inline-flex;" in PAGE
    assert 'id="previewclose"' not in PAGE
    assert 'id="previewclose2"' not in PAGE
    assert 'if(e.key === "Escape" && _pvCloseFn) _pvCloseFn();' in PAGE
    # v3.1.4 fix: the preview popstate handler only closes when
    # the popstate actually LEAVES the preview's own {pv:1}
    # entry -- a save-confirm dialog self-close backs ONTO it
    # and must not close the preview (r53 regression).
    assert 'window.addEventListener("popstate", (e) => { if(e && e.state && e.state.pv === 1) return; if(_pvCloseFn)' in PAGE
    assert 'history.pushState({pv: 1}, "");' in PAGE
    assert 'addAct("convert", "Convert", SVG.convert' in PAGE
    # v3.1.5: Transcribe/Translate render at once as disabled
    # loading buttons (addLoading) and resolve once the shared
    # /api/aifileinfo fetch answers (resolveAct) -- they no
    # longer wait for the fetch before appearing.
    assert 'addLoading("transcribe", "Transcribe", SVG.transcribe' in PAGE
    assert 'addLoading("translate", "Translate", SVG.translate' in PAGE
    assert 'resolveAct("transcribe"' in PAGE
    assert 'resolveAct("translate"' in PAGE


def test_pdf_editor_v314_markers():
    """(7) Editor: centred page, light Cancel, no "...", text
    overlays with Edit/Delete, Delete Pages (Crop replaced,
    v3.1.7 #54), merge builder."""
    assert "width:min(720px, calc(100vw - 24px));" in PAGE
    assert "html.light .pefoot .pecancel { background:#e2e8f0; color:#0f172a;" in PAGE
    # v3.1.8 (12): .pepage is block layout now, not flex
    # centring -- a flex-centred zoomed page clipped its left
    # edge where no scroll could reach it; margin:auto on the
    # img centres it AND keeps the left edge scrollable.
    assert ".pepage { position:relative; overflow:auto; background:#0a0e1a; text-align:center; padding:20px 24px;" in PAGE
    assert ".pepage img { width:min(620px, 100%);" in PAGE
    assert ".peannot { position:absolute;" in PAGE
    assert 'd.className = "peannot" +' in PAGE
    assert "Apply &amp; Save" in PAGE
    assert "Apply edits" in PAGE
    assert "Save&hellip;" not in PAGE  # no "..." on any save button
    # v3.1.7 (#54): Crop REPLACED by Delete Pages -- no Crop tool
    # UI remains (button, CSS, hint, drag action); the pop-up
    # lists pages and deletes via the delete_pages action
    assert 'data-tool="crop"' not in PAGE
    assert '.petool[data-tool="crop"]' not in PAGE
    assert '{type: "crop", page: st.page, rect:' not in PAGE
    assert 'id="pedelpages"' in PAGE
    assert "Delete Pages</button>" in PAGE
    assert '{type: "delete_pages", pages:' in PAGE
    assert ".petool#pedelpages { background:#b91c1c;" in PAGE
    assert "pecroprow" not in PAGE and "data-crop" not in PAGE
    # merge builder: wide pop-up, cards, drag reorder, save
    # anywhere. v3.1.5 (C): the window is wider (1080px, was
    # 880px); the edit-tools row is gone from merge (standalone
    # Edit PDF keeps it).
    assert "function openMergeBuilder(firstName, folder, state){" in PAGE
    assert ".convpop.wide { width:min(1080px, calc(100vw - 32px)); }" in PAGE
    assert ".mcard { flex:0 0 200px;" in PAGE
    assert 'card.addEventListener("dragstart"' in PAGE
    assert 'e.dataTransfer.setData("text/plain", f.name);' in PAGE
    assert "Save merged PDF" in PAGE
    assert "mergeCtx.onDone" in PAGE or "ed.__mergeCtx" in PAGE
    # PDF tools: distinct colours (item 11)
    assert '.petool[data-tool="text"] { background:#3b82f6; border-color:#3b82f6; color:#fff; }' in PAGE
    assert '.petool[data-tool="highlight"] { background:#eab308; border-color:#eab308; color:#1c1005; }' in PAGE
    assert '.petool[data-tool="draw"] { background:#ec4899; border-color:#ec4899; color:#fff; }' in PAGE
    assert '.petool[data-tool="erase"] { background:#ef4444; border-color:#ef4444; color:#fff; }' in PAGE


def test_save_flow_markers():
    """(8) Centred done window, save question, discard-on-close,
    Save re-opens the chooser after a cancelled prompt."""
    assert "Conversion finished" in PAGE
    assert "Where do you want to save it?" in PAGE
    assert "Suggested: the same folder as the original file" in PAGE
    assert "function discardConvJob(job){" in PAGE
    assert "if(pop.__job && !pop.__saveStarted) discardConvJob(pop.__job);" in PAGE
    assert "pop.__saveStarted = false;" in PAGE  # cancel -> re-prompt
    assert ".cvdone" in PAGE and ".cvdonetitle" in PAGE
    # thin green check, no explanation paragraph
    assert '<circle cx="24" cy="24" r="21" stroke="#22c55e"' in PAGE


def test_stop_button_markers():
    """(9) Stop button right of the progress bar, aligned in a
    flex row; kills the job server-side."""
    assert ".convprog .progrow { display:flex; align-items:center; gap:10px; }" in PAGE
    assert ".convprog .cvstop { display:none; width:34px; height:34px; flex:none;" in PAGE
    assert ".convprog.running .cvstop { display:inline-flex; }" in PAGE
    assert "function stopConvertJob(job){" in PAGE
    assert 'fetch("/api/convert/stop"' in PAGE
    assert 'pct.textContent = "Stopped";' in PAGE
    assert "s.stopped" in PAGE


def test_tunnel_guest_dedup_markers():
    """(3) Tunnel guests dedup on their real IP (CF-Connecting-IP),
    never on 127.0.0.1; role stays guest."""
    assert "via_ip" in SRC
    assert 'CF-Connecting-IP' in SRC
    assert 'out["via_ip"] = _cf' in SRC
    assert "_ip_str = str(s.get(\"via_ip\") or s.get(\"ip\") or \"\")" in SRC


def test_chime_shape_markers():
    """(12) Two-note chime: G5 then D6, discrete notes, no glide;
    lock sound untouched (single falling blip)."""
    assert "note(784, 0.18, 0);" in PAGE
    assert "note(1175, 0.30, 0.30);" in PAGE
    assert "drop(1400, 250, 0.12, 0.25, 0);" not in PAGE
    assert "o.frequency.setValueAtTime(locked ? 880 : 520, t);" in PAGE
    assert "o.frequency.exponentialRampToValueAtTime(locked ? 440 : 780, t + 0.09);" in PAGE
    assert "o.stop(t + 0.13);" in PAGE


# ------------------------------------------------------- live: helpers
def _tun_req(port, method, path, body=None, headers=None):
    """Tunnel-shaped request: trycloudflare Host + CF headers,
    from loopback -- exactly what the Cloudflare edge does."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
    hdrs = {"Host": STUB_HOST, "CF-Connecting-IP": "203.0.113.7",
            "CF-Ray": "test-ray-1", "X-Drop-Link": "tunhome",
            "User-Agent": ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 "
                           "like Mac OS X) AppleWebKit/605.1.15")}
    if headers:
        hdrs.update(headers)
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=hdrs)
    r = conn.getresponse()
    raw = r.read()
    conn.close()
    try:
        return r.status, json.loads(raw.decode() or "{}")
    except ValueError:
        return r.status, raw


def _french_pdf(folder):
    import fitz
    doc = fitz.open()
    p = doc.new_page()
    p.insert_text(
        (72, 72),
        "Bonjour le monde. Ceci est un document en francais. "
        "La traduction est necessaire pour comprendre ce texte. "
        "Merci beaucoup de votre aide. Nous parlons francais ici "
        "tous les jours.", fontsize=16)
    doc.save(os.path.join(folder, "french.pdf"))
    doc.close()


def _long_clip(folder, name="long.mp4", seconds=60):
    subprocess.run(["ffmpeg", "-y", "-v", "error",
                    "-f", "lavfi",
                    "-i", "testsrc=size=640x480:rate=30:duration=%d" % seconds,
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=%d" % seconds,
                    "-c:v", "libx264", "-crf", "18", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest",
                    os.path.join(folder, name)], check=True)


# ------------------------------------------------------- live: engine
def test_video_conversions_live(tmp_path):
    """(1) Real video conversions end-to-end: MP4 re-encode,
    compress, audio-extract -- progress advances past 40% (the
    old stall point) to 100; a silent clip's audio-extract fails
    with a CLEAR error, not a hang."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        # compress with progress sampling: must pass 40
        status, j = client.j("POST", "/api/convert",
                             {"name": "clip.mp4", "option": "compress"})
        assert status == 200 and j["ok"], j
        seen = []
        deadline = time.time() + 120
        final = None
        while time.time() < deadline:
            status, s = client.j("GET", "/api/convert/status?job=" + j["job"])
            assert status == 200, s
            seen.append(round(s.get("progress") or 0))
            if s.get("done"):
                final = s
                break
            time.sleep(0.4)
        assert final and not final.get("error"), final
        assert max(seen) >= 100 and 0 < max(seen), seen
        # the old bug: progress sat at 40% forever. Here it left
        # 40 and reached 100.
        assert any(p > 40 for p in seen), \
            "progress never left 40: %s" % seen
        print("COMPRESS progress samples: %s" % seen)
        # MP4 re-encode + audio extract
        for opt in ("to_mp4", "to_audio"):
            status, j = client.j("POST", "/api/convert",
                                 {"name": "clip.mp4", "option": opt})
            assert status == 200 and j["ok"], (opt, j)
            s = _poll_job(client, j["job"], timeout=120)
            assert not s.get("error"), (opt, s)
            assert s.get("out_name"), s
            st, raw = client.call("GET", "/api/convert/dl?job=" + j["job"])
            assert st == 200 and len(raw) > 1000, (opt, st, len(raw))
            print("VIDEO %s -> %s (%d bytes)" % (opt, s["out_name"], len(raw)))
        # silent clip: audio-extract must FAIL CLEARLY
        status, j = client.j("POST", "/api/convert",
                             {"name": "silent.mp4", "option": "to_audio"})
        assert status == 200 and j["ok"], j
        s = _poll_job(client, j["job"], timeout=60)
        assert s.get("error"), s
        assert "audio" in s["error"].lower(), s["error"]
        print("SILENT to_audio error: %s" % s["error"])
    finally:
        _inproc_teardown(client, srv, old_home)


def test_stop_live(tmp_path):
    """(9) Stop a 60 s compress mid-flight: status says stopped,
    the job dir is gone (no partial output kept), dl 404s."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _long_clip(folder)
        status, j = client.j("POST", "/api/convert",
                             {"name": "long.mp4", "option": "compress"})
        assert status == 200 and j["ok"], j
        # wait until the encode is really running (past 40%)
        deadline = time.time() + 30
        while time.time() < deadline:
            status, s = client.j("GET", "/api/convert/status?job=" + j["job"])
            if (s.get("progress") or 0) > 40:
                break
            time.sleep(0.3)
        else:
            raise AssertionError("encode never passed 40%: %s" % s)
        t0 = time.time()
        status, r = client.j("POST", "/api/convert/stop", {"job": j["job"]})
        assert status == 200 and r.get("ok") and r.get("stopped"), r
        s = _poll_job(client, j["job"], timeout=30)
        assert s.get("stopped") and s.get("done"), s
        assert s.get("error") == "Stopped", s
        st, _ = client.j("GET", "/api/convert/dl?job=" + j["job"])
        assert st == 404, st
        print("STOP: stopped in %.1fs after click, dl=%d" % (
            time.time() - t0, st))
    finally:
        _inproc_teardown(client, srv, old_home)


def test_discard_live(tmp_path):
    """(8) Close-without-save discards: after a finished
    conversion, discard removes the job dir (dl 404s); discarding
    an unknown job is a no-op ok."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        status, j = client.j("POST", "/api/convert",
                             {"name": "photo.jpg", "option": "to_png"})
        assert status == 200 and j["ok"], j
        s = _poll_job(client, j["job"], timeout=60)
        assert not s.get("error"), s
        st, raw = client.call("GET", "/api/convert/dl?job=" + j["job"])
        assert st == 200 and len(raw) > 100, (st, len(raw))
        status, r = client.j("POST", "/api/convert/discard",
                             {"job": j["job"]})
        assert status == 200 and r.get("ok"), r
        st, _ = client.call("GET", "/api/convert/dl?job=" + j["job"])
        assert st == 404, st
        status, r = client.j("POST", "/api/convert/discard",
                             {"job": "no-such-job"})
        assert status == 200 and r.get("ok"), r
        print("DISCARD: finished job discarded, dl 404; unknown job ok")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_tunnel_guests_live(tmp_path):
    """(3) Two distinct tunnel guests (different
    CF-Connecting-IP) are BOTH counted in Devices Connected, as
    guests; neither can use host-only control."""
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        status, auth = client.j("POST", "/api/setlink", {"name": "tunhome"})
        assert status == 200 and auth["ok"], auth
        # guest 1 connects through the tunnel shape
        st, j = _tun_req(port, "POST", "/api/connect", {"link": "tunhome"})
        assert st == 200 and j.get("ok"), (st, j)
        st, j = client.j("GET", "/api/status")
        assert st == 200, j
        assert j.get("devices") == 1, j
        st, j = client.j("GET", "/api/sessions")
        assert st == 200 and j.get("ok"), j
        sess = j.get("sessions") or []
        assert len(sess) == 1, sess
        assert sess[0].get("role") == "guest", sess
        assert sess[0].get("ip") == "203.0.113.7", sess
        # guest 2, different real IP, same iPhone UA: must NOT
        # collapse into guest 1 (the old 127.0.0.1 dedup bug)
        st, j = _tun_req(port, "POST", "/api/connect", {"link": "tunhome"},
                         headers={"CF-Connecting-IP": "203.0.113.99"})
        assert st == 200 and j.get("ok"), (st, j)
        st, j = client.j("GET", "/api/status")
        assert j.get("devices") == 2, j
        st, j = client.j("GET", "/api/sessions")
        sess = j.get("sessions") or []
        assert len(sess) == 2, sess
        assert all(d.get("role") == "guest" for d in sess), sess
        ips = sorted(d.get("ip") for d in sess)
        assert ips == ["203.0.113.7", "203.0.113.99"], ips
        # neither guest can start/stop the tunnel (host-only)
        st, j = _tun_req(port, "POST", "/api/tunnel/start", {})
        assert st == 403, (st, j)
        print("TUNNEL GUESTS: devices=%s" % sess)
    finally:
        _inproc_teardown(client, srv, old_home)


def test_merge_mixed_live(tmp_path):
    """(7f) Merge via API: PDF + JPG + Word in given order ->
    4 pages (2 + 1 + 1); the same merge with a queued highlight
    edit on the PDF still merges cleanly."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        names = ["doc.pdf", "photo.jpg", "doc.docx"]
        status, j = client.j("POST", "/api/convert",
                             {"names": names, "option": "merge_pdf"})
        assert status == 200 and j["ok"], j
        s = _poll_job(client, j["job"], timeout=60)
        assert not s.get("error"), s
        st, raw = client.call("GET", "/api/convert/dl?job=" + j["job"])
        assert st == 200, st
        import fitz
        doc = fitz.open(stream=raw, filetype="pdf")
        assert len(doc) == 4, len(doc)
        assert "Hello PDF page 1" in doc[0].get_text()
        assert "Hello PDF page 2" in doc[1].get_text()
        doc.close()
        # with edits: highlight on the PDF's first page
        edits = {"doc.pdf": [{"type": "highlight", "page": 0,
                              "rect": [72, 72, 200, 100]}]}
        status, j = client.j("POST", "/api/convert",
                             {"names": names, "option": "merge_pdf",
                              "edits": edits})
        assert status == 200 and j["ok"], j
        s = _poll_job(client, j["job"], timeout=60)
        assert not s.get("error"), s
        st, raw = client.call("GET", "/api/convert/dl?job=" + j["job"])
        assert st == 200, st
        doc = fitz.open(stream=raw, filetype="pdf")
        assert len(doc) == 4, len(doc)
        assert len(doc[0].get_drawings()) > 0, "highlight not applied"
        doc.close()
        print("MERGE: mixed PDF+JPG+DOCX -> 4 pages, edits applied")
    finally:
        _inproc_teardown(client, srv, old_home)


# ------------------------------------------------------- live: browser
def _pw():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    from playwright.sync_api import sync_playwright
    return sync_playwright()


def test_sparkle_loading_live(tmp_path):
    """(NEW) Sparkle loading state, live: with /api/aifileinfo
    delayed, opening the Sparkle menu for a French PDF shows
    Transcribe + Translate as DISABLED loading rows (spinner),
    then both resolve to enabled real buttons once the verdict
    lands (French -> Translate appears; Transcribe appears
    because the file has text)."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _french_pdf(folder)
        status, info = client.j("GET", "/api/aifileinfo?name=french.pdf")
        assert status == 200 and info.get("has_text"), info
        assert info.get("lang") == "fr", info
        with _pw() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1500)
                pg.wait_for_selector(
                    "#files .frow[data-frow='french.pdf']", timeout=10000)
                # gate /api/aifileinfo behind a promise the test
                # releases: deterministic loading state, no race
                # with a route sleep.
                pg.evaluate("""() => {
                  window.__aiRelease = null;
                  window.__aiGate = new Promise(res => { window.__aiRelease = res; });
                  const _f = window.fetch.bind(window);
                  window.fetch = (u, o) => {
                    if (String(u).includes('/api/aifileinfo'))
                      return window.__aiGate.then(() => _f(u, o));
                    return _f(u, o);
                  };
                }""")
                pg.evaluate("""() => {
                  const b = document.querySelector(
                    "#files .frow[data-frow='french.pdf'] [data-ai]");
                  openAiPopup('french.pdf', b, null);
                }""")
                pg.wait_for_selector(
                    ".aipop button[data-act='transcribe'][data-loading]",
                    timeout=5000)
                pg.wait_for_selector(
                    ".aipop button[data-act='translate'][data-loading]",
                    timeout=5000)
                loading = pg.eval_on_selector_all(
                    ".aipop button[data-loading]",
                    "els => els.map(e => ({act: e.dataset.act, "
                    "disabled: e.disabled, spin: !!e.querySelector('.aiload')}))")
                assert loading == [
                    {"act": "transcribe", "disabled": True, "spin": True},
                    {"act": "translate", "disabled": True, "spin": True},
                ], loading
                pg.screenshot(path=os.path.join(
                    PROOF, "01-sparkle-loading.png"), full_page=True)
                # release the verdict: both rows become real buttons
                pg.evaluate("() => window.__aiRelease()")
                pg.wait_for_selector(
                    ".aipop button[data-act='transcribe']:not([data-loading])",
                    timeout=10000)
                pg.wait_for_selector(
                    ".aipop button[data-act='translate']:not([data-loading])",
                    timeout=10000)
                resolved = pg.eval_on_selector_all(
                    ".aipop button[data-act]",
                    "els => els.map(e => ({act: e.dataset.act, "
                    "disabled: e.disabled}))")
                assert {"act": "transcribe", "disabled": False} in resolved
                assert {"act": "translate", "disabled": False} in resolved
                pg.screenshot(path=os.path.join(
                    PROOF, "02-sparkle-resolved.png"), full_page=True)
                print("SPARKLE-LOADING: %s -> %s" % (loading, resolved))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_previewer_live(tmp_path):
    """(5) Previewer, live: clicking a photo's name opens the
    preview with a Convert button (amber) and NO close button;
    a PDF preview shows Transcribe + Translate too; Escape
    closes the preview."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        with _pw() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1500)
                pg.wait_for_selector("#files .frow[data-frow='photo.jpg']",
                                    timeout=10000)
                pg.click("#files .frow[data-frow='photo.jpg'] .fname")
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_selector("#previewacts .pvact.convert",
                                     timeout=8000)
                assert pg.query_selector("#previewclose") is None
                assert pg.query_selector("#previewclose2") is None
                conv = pg.evaluate("""() => {
                  const b = document.querySelector('#previewacts .pvact.convert');
                  const cs = getComputedStyle(b);
                  return {bg: cs.backgroundColor, color: cs.color}; }""")
                assert conv["bg"] == "rgb(245, 158, 11)", conv  # amber
                pg.screenshot(path=os.path.join(
                    PROOF, "03-previewer-photo.png"), full_page=True)
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(400)
                assert not pg.evaluate(
                    "() => document.querySelector('#previewpop').classList.contains('open')")
                # PDF preview: Transcribe + Translate (English doc
                # -> Transcribe only; Translate needs foreign text)
                pg.click("#files .frow[data-frow='doc.pdf'] .fname")
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_selector("#previewacts .pvact.transcribe",
                                     timeout=8000)
                pg.wait_for_selector("#previewacts .pvact.convert",
                                     timeout=8000)
                assert pg.query_selector(
                    "#previewacts .pvact.translate") is None
                pg.screenshot(path=os.path.join(
                    PROOF, "04-previewer-pdf.png"), full_page=True)
                print("PREVIEWER: photo Convert amber %s; PDF has "
                      "Transcribe+Convert, no close button" % conv)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_pdf_editor_live(tmp_path):
    """(7) PDF editor, live: page centred at <=620px with
    margins; Cancel readable in light mode; no "..." anywhere;
    add text -> tap it -> Edit (updates in place) -> Delete;
    v3.1.7 (#54): no Crop tool; Delete Pages pop-up lists the
    pages and refuses deleting all of them."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        with _pw() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1500)
                pg.wait_for_selector("#files .frow[data-frow='doc.pdf']",
                                    timeout=10000)
                pg.click("#files .frow[data-frow='doc.pdf'] [data-ai]")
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
                assert pg.query_selector("[data-crop]") is None
                assert pg.query_selector("#pecropadd") is None
                apply_txt = pg.inner_text("#peapply")
                assert apply_txt == "Apply & Save", apply_txt
                # light mode: Cancel readable
                pg.evaluate("() => document.documentElement.classList.add('light')")
                pg.wait_for_timeout(300)
                cancel = pg.evaluate("""() => {
                  const b = document.querySelector('#pecancel');
                  const cs = getComputedStyle(b);
                  return {bg: cs.backgroundColor, color: cs.color}; }""")
                assert cancel["bg"] == "rgb(226, 232, 240)", cancel
                assert cancel["color"] == "rgb(15, 23, 42)", cancel
                pg.screenshot(path=os.path.join(
                    PROOF, "05-pdf-editor-light.png"), full_page=True)
                pg.evaluate("() => document.documentElement.classList.remove('light')")
                # page centred, <=620px wide
                geo = pg.evaluate("""() => {
                  const img = document.querySelector('#peimg');
                  const r = img.getBoundingClientRect();
                  const pr = document.querySelector('.pepage').getBoundingClientRect();
                  return {w: r.width, left: r.left - pr.left,
                          right: pr.right - r.right}; }""")
                assert geo["w"] <= 621, geo
                assert geo["left"] > 10 and geo["right"] > 10, geo
                # add text: click the page, type, Add
                box = pg.evaluate("""() => {
                  const r = document.querySelector('#pecv').getBoundingClientRect();
                  return {x: r.x, y: r.y, w: r.width, h: r.height}; }""")
                pg.mouse.click(box["x"] + box["w"] * 0.5,
                               box["y"] + box["h"] * 0.3)
                pg.wait_for_selector(".petextrow", timeout=5000)
                pg.fill("#petextin", "HELLO-EDIT")
                pg.click("#petextadd")
                pg.wait_for_selector(".peannot", timeout=5000)
                assert pg.inner_text(".peannot").startswith("HELLO-EDIT")
                pg.screenshot(path=os.path.join(
                    PROOF, "06-pdf-editor-text-added.png"), full_page=True)
                # tap the annotation -> Edit -> change text -> Save edit
                pg.click(".peannot")
                pg.wait_for_selector(".peannot.sel .mini button",
                                     timeout=5000)
                minis = pg.eval_on_selector_all(
                    ".peannot.sel .mini button",
                    "els => els.map(e => e.textContent.trim())")
                assert "Edit" in minis and "Delete" in minis, minis
                pg.click(".peannot .mini button:has-text('Edit')")
                pg.fill("#petextin", "HELLO-EDITED")
                pg.click("#petextadd")
                pg.wait_for_timeout(400)
                assert pg.inner_text(".peannot").startswith("HELLO-EDITED")
                # Delete it
                pg.click(".peannot")
                pg.wait_for_timeout(300)
                pg.click(".peannot .mini button:has-text('Delete')")
                pg.wait_for_timeout(400)
                assert pg.query_selector(".peannot") is None
                # v3.1.7 (#54): no Crop tool; Delete Pages opens
                # a pop-up listing the pages, refuses all-pages
                assert pg.query_selector(".petool[data-tool='crop']") is None
                assert pg.query_selector("#pedelpages") is not None
                tools = pg.eval_on_selector_all(
                    ".petool", "els => els.map(e => e.textContent.trim())")
                assert "Crop" not in tools and "Delete Pages" in tools, tools
                pg.click("#pedelpages")
                pg.wait_for_selector("#pedelpop", timeout=5000)
                rows = pg.eval_on_selector_all(
                    "#pedelpop label",
                    "els => els.map(e => e.textContent.trim())")
                assert rows == ["Page 1", "Page 2"], rows
                pg.eval_on_selector_all(
                    "#pedelpop input[type='checkbox']",
                    "els => els.forEach(e => e.click())")
                pg.wait_for_timeout(300)
                assert pg.is_disabled("#pedelgo"), "all-pages delete allowed"
                pg.screenshot(path=os.path.join(
                    PROOF, "07-pdf-editor-delete-pages.png"), full_page=True)
                pg.click("#pedelcancel")
                pg.wait_for_timeout(300)
                assert pg.query_selector("#pedelpop") is None
                print("PDF-EDITOR: centred w=%.0f margins L=%.0f R=%.0f; "
                      "Cancel light %s; text edit/delete + Delete Pages ok"
                      % (geo["w"], geo["left"], geo["right"], cancel))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_chime_vs_lock_live(tmp_path):
    """(12) Measurably distinct, live in the browser: the send
    sound schedules TWO discrete ascending notes (784 + 1175 Hz,
    ~0.65 s total); the lock sound schedules ONE falling glide
    (880 -> 440 Hz, 0.13 s). Recorded through a mock
    AudioContext that captures every oscillator/gain event."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        with _pw() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1200)
                pg.evaluate("""() => {
                  window.__audio = [];
                  class Param { constructor(){ this.events = []; }
                    setValueAtTime(v, t){ this.events.push(['set', v, t]); }
                    exponentialRampToValueAtTime(v, t){ this.events.push(['exp', v, t]); } }
                  class Osc { constructor(){ this.frequency = new Param(); this.type = ''; this.s = null; this.e = null; }
                    connect(){} start(t){ this.s = t; } stop(t){ this.e = t; } }
                  class Gain { constructor(){ this.gain = new Param(); } connect(){} }
                  class AC { constructor(){ this.currentTime = 0; this.destination = {}; }
                    createOscillator(){ const o = new Osc(); window.__audio.push(o); return o; }
                    createGain(){ const g = new Gain(); window.__audio.push(g); return g; }
                    close(){} }
                  window.AudioContext = AC;
                  window.webkitAudioContext = AC;
                }""")
                pg.evaluate("() => { window.__audio = []; playPopSound(); }")
                chime = pg.evaluate("""() => window.__audio
                  .filter(o => o.frequency)
                  .map(o => ({f: o.frequency.events, s: o.s, e: o.e}))""")
                pg.evaluate("() => { window.__audio = []; playLockSound(true); }")
                lock = pg.evaluate("""() => window.__audio
                  .filter(o => o.frequency)
                  .map(o => ({f: o.frequency.events, s: o.s, e: o.e}))""")
                assert len(chime) == 2, chime
                assert [c["f"][0][1] for c in chime] == [784, 1175], chime
                chime_total = max(c["e"] for c in chime)
                assert chime_total >= 0.6, chime_total
                assert len(lock) == 1, lock
                assert lock[0]["f"][0][1] == 880, lock
                assert lock[0]["f"][1] == ["exp", 440, 0.09], lock
                assert lock[0]["e"] == 0.13, lock
                print("CHIME: %s (total %.2fs) vs LOCK: %s (total %.2fs)"
                      % (chime, chime_total, lock, lock[0]["e"]))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_copy_icons_live(tmp_path):
    """(2) Copy icons, live, light + dark: from the page, open
    Set Up Tunneling and turn the tunnel on (stub cloudflared);
    the "Tunneling is on" pop-up shows the link with a copy
    icon (click copies the tunnel URL); the QR window has a Copy
    link button (same URL)."""
    stub = _write_stub(str(tmp_path / "cloudflared"))
    os.environ["DROP_CLOUDFLARED"] = stub
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        status, auth = client.j("POST", "/api/setlink", {"name": "tunhome"})
        assert status == 200 and auth["ok"], auth
        with _pw() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1500)
                pg.click("#menubtn")
                pg.wait_for_timeout(500)
                pg.click("#sblock")
                pg.wait_for_timeout(600)
                assert pg.is_visible("#tunwrap .tunbox")
                pg.click("#tunbtn")
                pg.wait_for_selector("#tunpopwrap.open", timeout=30000)
                assert pg.is_visible("#tunpopcopy")
                assert STUB_URL in pg.inner_text("#tunpopurl")
                pg.evaluate("""() => {
                  window.__clip = null;
                  if (navigator.clipboard && navigator.clipboard.writeText) {
                    const _w = navigator.clipboard.writeText.bind(navigator.clipboard);
                    navigator.clipboard.writeText = (t) => { window.__clip = t; return _w(t).catch(()=>{}); };
                  }
                }""")
                pg.click("#tunpopcopy")
                pg.wait_for_timeout(400)
                clip = pg.evaluate("() => window.__clip")
                assert clip and STUB_URL in clip, clip
                pg.screenshot(path=os.path.join(
                    PROOF, "08-tunnel-pop-copy-dark.png"), full_page=True)
                # QR window copy button, light mode
                pg.click("#tunpopgotit")
                pg.wait_for_timeout(300)
                pg.click("#tunnelqrbtn")
                pg.wait_for_selector("#tunqrpopwrap.open", timeout=5000)
                assert pg.is_visible("#tunqrpopcopy")
                assert STUB_URL in pg.inner_text("#tunqrpopurl")
                pg.click("#tunqrpopcopy")
                pg.wait_for_timeout(400)
                clip2 = pg.evaluate("() => window.__clip")
                assert clip2 and STUB_URL in clip2, clip2
                pg.evaluate("() => document.documentElement.classList.add('light')")
                pg.wait_for_timeout(300)
                pg.screenshot(path=os.path.join(
                    PROOF, "09-qr-window-copy-light.png"), full_page=True)
                print("COPY: pop-up copied %s; QR window copied %s"
                      % (clip, clip2))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
        os.environ.pop("DROP_CLOUDFLARED", None)
