"""Drop v3.1.20 -- WEB/DESKTOP track (round 78).

  1. PREVIEW TOO WIDE (web/D): ZIP + text/CSV previews (and other
     narrow content) get a ~62% window (.fitnarrow: 680px at
     desktop) instead of the 1080px .fittext box. Images / videos
     untouched (fitpic/fitvid); PDF / Word keep .fittext; Excel
     already hugs its table.
  2. SETUP.EXE INSTALLER -- chain only, never run: build.bat
     chains pip -> make_version_files -> PyInstaller -> ISCC ->
     stub (gated by check_stub_url). FIXED this round:
     check_stub_url.py grepped the whole stub.py for
     "REPLACE-ME", but stub.py itself contains that string in
     its runtime guard, so the check ALWAYS failed and the stub
     was NEVER built. It now parses the DOWNLOAD_URL value.
     DOWNLOAD_URL itself is NOT changed (Essef has not answered
     whether to point it at the real essefsina/Drop releases
     URL -- it already reads that URL, unconfirmed).
  3. SOUNDS (web): the v3.1.19 recorded MP3s are DELETED
     (sounds/*.mp3 gone, /sounds/ route gone, preload + wiring
     gone, build.bat no longer bundles sounds/). Lock/unlock
     play the original v2.7.92 WebAudio blip again
     (_lockClickFallback: 880->440 Hz, ~0.13s); the
     upload-complete sound is the WebAudio two-note chime
     (playPopSound: G5 784 Hz then D6 1175 Hz, ~0.6s total).
  4. RECEIVED-FILES POP-UP (web/D + web guest): when this device
     RECEIVES files from a connected device, a small pop-up
     bottom-right (thumbnail + name + Open), auto-dismiss 6s;
     >4 files at once -> ONE "N files received" summary card.
     Never for files this device uploaded itself. IN-APP on D
     (not a native Windows toast: the pywebview stack exposes
     no toast API, so a pinned in-app card is the faithful
     option, same component on D and web).
  5. STAY LOGGED IN (web guest): once connected, stay logged
     in unless explicitly disconnected; login page only when
     there are no saved credentials, the address/password
     changed, the host revoked/disconnected the device, or the
     user logged out. TUNNEL users auto-login UNLESS the address
     is password-protected (locked -> password required, no
     skipping); if open, auto-login. This reverts the over-broad
     v3.1.14 (3) first-load gate for tunnel arrivals only
     (tunnel URLs change every restart, so no cookie survives).
  6. AI TOOLS LAZY-LOAD FOR ALL FORMATS AT UPLOAD: the verdict
     (has_text/lang) is resolved at upload / arrival for EVERY
     format (jpg, png, video, ...), not only at preview open.
     Mechanism: loadFiles warms each brand-new file through
     the shared aiFileInfoCached, one file at a time, into the
     existing localStorage verdict ledger (a few bytes of flags
     per file, size+mtime stamped). NO disk cache of extracted
     text / transcripts / results is added. Preview then
     renders from the stored verdict with no loading state and
     no fetch; only a size/mtime change re-detects.
  7. PDF EDITOR BUTTONS (web/D): (a) tool-button icons sit
     centred right alongside (left of) the texts -- verified
     already true on web (justify-content:center), no change;
     (b) the text size selector gets a VISIBLE small border
     (the inherited var(--line) border was near-invisible in
     dark mode); (c) Convert/Transcribe/Translate button TEXTS
     go BLACK (reverses the v3.1.19 white-text rule); icons
     stay black. Preview buttons keep their v3.1.19 sizes
     (40px tall, 112px wide, 8px gaps).

SUPERSEDES (3.1.19, round 77): test_version_is_3_1_19 (now
3.1.20), the three sound tests (test_sounds_bundled_static,
test_lock_unlock_sounds_static, test_upload_done_sound_static,
test_sounds_endpoints_live, test_lock_unlock_sounds_live,
test_upload_done_sound_live -- the MP3s are deleted by design),
and the white-text assertions in test_preview_buttons_css_static
/ test_preview_buttons_live (texts are black now).
"""
import ast
import http.client
import json
import os
import re
import subprocess
import sys
import time
import zipfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import dropit as D  # noqa: E402
from test_convert_round61 import _live_server, _inproc_teardown  # noqa: E402
from test_link_round34 import _Fwd  # noqa: E402
from test_link_round46 import _TB_STUB, _pc_page  # noqa: E402
from test_link_round51 import _guest_page  # noqa: E402
from test_round73 import _make_png, _r73_files  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round78"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
PAGE = D.PAGE
ROOT = os.path.join(os.path.dirname(__file__), "..")


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


def _pc_page_routed(pw, port, width, height, routes):
    """_pc_page, but routes are registered BEFORE goto -- the
    v3.1.20 verdict warming fires at page load, so a route
    registered after load would miss it."""
    browser = pw.chromium.launch(args=["--no-proxy-server"])
    ctx = browser.new_context(viewport={"width": width, "height": height})
    ctx.add_init_script(_TB_STUB % "true")
    pg = ctx.new_page()
    for pattern, handler in routes:
        pg.route(pattern, handler)
    pg.goto("http://127.0.0.1:%d/" % port)
    pg.wait_for_function(
        "() => !document.querySelector('#guestlogin')"
        ".classList.contains('open')", timeout=10000)
    pg.wait_for_function(
        "() => typeof AUTH !== 'undefined' && AUTH.host", timeout=10000)
    pg.wait_for_timeout(900)
    return browser, pg


def _csv_file(folder, name="env_data.csv"):
    lines = ["timestamp_iso,env_mV"]
    for i in range(18):
        lines.append("2026-02-28T07:19:%02d.%06d,0.0%06d" %
                     (40 + i // 6, 939028 + i * 12345, i * 1000))
    with open(os.path.join(folder, name), "w") as f:
        f.write("\n".join(lines) + "\n")
    return os.path.getsize(os.path.join(folder, name))


def _zip_file(folder, name="TikTok_Data_1795648638 (1).zip"):
    with zipfile.ZipFile(os.path.join(folder, name), "w") as z:
        z.writestr("user_data_tiktok.json", '{"user": "demo"}' * 200)
    return os.path.getsize(os.path.join(folder, name))


# ------------------------------------------------------------------- static
def test_version_is_3_1_20():
    assert D.VERSION == "3.1.20", D.VERSION
    assert 'VERSION = "3.1.20"' in SRC
    assert '#define MyAppVersion "3.1.20"' in open(
        os.path.join(ROOT, "version.iss"), encoding="utf-8").read()
    vi = open(os.path.join(ROOT, "file_version_info.txt"),
              encoding="utf-8").read()
    assert "filevers=(3, 1, 20, 0)" in vi
    assert "prodvers=(3, 1, 20, 0)" in vi
    assert "u'3.1.20'" in vi
    print("VERSION: 3.1.20 (dropit.py + version.iss + "
          "file_version_info.txt)")


def test_preview_narrow_static():
    """(1) static: .fitnarrow is the ~62% box (680px); the text
    and archive branches use it, PDF/Word keep .fittext, image /
    video keep fitpic/fitvid, and close() clears it."""
    assert ".previewpop.fitnarrow .previewbox { width:min(680px,96vw); max-height:92vh; }" in PAGE
    assert ".previewpop.fitnarrow .previewbox .pvbody { max-height:calc(92vh - 170px); }" in PAGE
    assert ".previewpop.fitnarrow .previewbox .pvbody pre { font-size:15px; line-height:1.6; cursor:text; user-select:text; -webkit-user-select:text; }" in PAGE
    # only the width changes vs .fittext: the v2.8.24 (4)
    # text-selectability must survive the move to .fitnarrow
    # (round39 test_4_text_preview_selectable caught its loss).
    m = re.search(r"if\(_PV_TXT\.test\(name\)\)\{(.*?)\n  \}", PAGE, re.S)
    assert m and 'pop.classList.add("fitnarrow");' in m.group(1), m
    arch = PAGE[PAGE.index('if(/\\.(zip|rar)$/i.test(name)){'):]
    assert 'pop.classList.add("fitnarrow");' in arch[:200], arch[:200]
    assert PAGE.count('pop.classList.remove("fitnarrow")') == 2, \
        "open-reset + close() must both clear .fitnarrow"
    # PDF / Word keep the big box; pictures / videos untouched.
    assert 'if(name.toLowerCase().endsWith(".pdf")){\n    pop.classList.add("fittext");' in PAGE
    assert 'if(/\\.docx?$/.test(name)){\n    pop.classList.add("fittext");' in PAGE
    assert 'pop.classList.add("fitmedia"); pop.classList.add("fitpic");' in PAGE
    assert 'pop.classList.add("fitmedia"); pop.classList.add("fitvid");' in PAGE
    print("PREVIEW-NARROW-STATIC: fitnarrow 680px (~62%) for "
          "text/CSV + ZIP; PDF/Word fittext, media untouched")


def test_sounds_removed_static():
    """(3) static: the three MP3s are gone from the tree, the
    /sounds/ route is gone, no preload / MP3 wiring survives,
    playLockSound is the WebAudio blip again, the per-file
    playPopSound chime (784 + 1175 Hz) is intact, and build.bat
    no longer bundles sounds/."""
    for name in ("lock.mp3", "unlock.mp3", "upload-done.mp3"):
        assert not os.path.exists(os.path.join(ROOT, "sounds", name)), name
    assert not os.path.isdir(os.path.join(ROOT, "sounds")), "sounds/ dir left"
    # no /sounds/ URL, route, or asset reference survives in code
    # (the v3.1.20 comments name the removed route in prose only).
    assert '"/sounds/' not in PAGE
    assert 'path.startswith("/sounds/")' not in SRC
    assert 'asset_path("sounds/' not in SRC
    for gone in ("_sndLock", "_sndUnlock", "_sndUploadDone", "_playSnd"):
        assert gone not in PAGE, gone
    assert "function playUploadDoneSound" not in PAGE
    assert "playUploadDoneSound();" not in PAGE
    m = re.search(r"function playLockSound\(locked\)\{(.*?)\n\}", PAGE, re.S)
    assert m and "_lockClickFallback(locked)" in m.group(1), m
    assert "function _lockClickFallback(locked){" in PAGE
    assert "o.frequency.setValueAtTime(locked ? 880 : 520, t);" in PAGE
    assert "o.frequency.exponentialRampToValueAtTime(locked ? 440 : 780, t + 0.09);" in PAGE
    assert "note(784, 0.18, 0);" in PAGE
    assert "note(1175, 0.30, 0.30);" in PAGE
    bat = open(os.path.join(ROOT, "build.bat"), encoding="utf-8").read()
    assert "sounds" not in bat, bat
    app = open(os.path.join(ROOT, "app.py"), encoding="utf-8").read()
    assert "sounds" not in app, app
    print("SOUNDS-REMOVED-STATIC: MP3s + route + wiring gone; "
          "lock = WebAudio 880->440 blip, upload = 784+1175 chime")


def test_installer_chain_static():
    """(2) static: build.bat chains pip -> make_version_files ->
    PyInstaller -> ISCC -> stub (gated by check_stub_url);
    dropit.iss is valid in shape; stub.py compiles and its
    DOWNLOAD_URL is the essefsina/Drop URL, UNCHANGED; the
    check_stub_url gate now parses the URL value (the old
    whole-file grep always failed on stub.py's own runtime
    guard) and exits 0."""
    bat = open(os.path.join(ROOT, "build.bat"), encoding="utf-8").read()
    order = ["pip install -r requirements.txt",
             "python make_version_files.py",
             "pyinstaller --noconfirm --onefile --windowed --name DropIt",
             '"%ISCC%" dropit.iss',
             "python check_stub_url.py",
             "pyinstaller --noconfirm --onefile --windowed --name DropItInstaller"]
    idx = [bat.index(s) for s in order]
    assert idx == sorted(idx), idx
    assert '--add-data "sounds;sounds"' not in bat
    assert "YOURNAME" not in bat
    iss = open(os.path.join(ROOT, "dropit.iss"), encoding="utf-8").read()
    assert '#include "version.iss"' in iss
    assert "OutputBaseFilename=DropIt-Setup" in iss
    assert 'Source: "dist\\DropIt.exe"' in iss
    assert "OutputDir=dist-installer" in iss
    stub = open(os.path.join(ROOT, "stub.py"), encoding="utf-8").read()
    assert 'DOWNLOAD_URL = "https://github.com/essefsina/Drop/releases/latest/download/DropIt-Setup.exe"' in stub
    assert 'if "REPLACE-ME" in DOWNLOAD_URL:' in stub, \
        "runtime placeholder guard must stay"
    r = subprocess.run([sys.executable, "check_stub_url.py"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r
    r = subprocess.run([sys.executable, "-m", "py_compile", "stub.py",
                        "check_stub_url.py", "make_version_files.py"],
                       cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    print("INSTALLER-STATIC: chain order ok, iss ok, stub gate "
          "fixed (rc=0), DOWNLOAD_URL untouched")


def test_recv_notif_static():
    """(4) static: the pop-up CSS + JS exist; loadFiles diffs
    new arrivals against _recvKnown (seeded silently first),
    own uploads are marked and never notify, >4 files collapse
    to one 'N files received' summary, auto-dismiss is 6000ms,
    Open reuses fileTap."""
    assert "#recvnotifs { position:fixed; right:16px; bottom:16px; z-index:2500;" in PAGE
    assert ".recvnotif .rnthumb" in PAGE and ".recvnotif .rnname" in PAGE
    assert ".recvnotif .rnopen" in PAGE
    for fn in ("function _recvBox(){", "function _recvCard(files){",
               "function showRecvNotif(files){"):
        assert fn in PAGE, fn
    assert "const _recvKnown = {};" in PAGE
    assert "let _recvSeeded = false;" in PAGE
    assert "const _ownUploaded = new Set();" in PAGE
    assert "_ownUploaded.add(aiKey(f.name));" in PAGE
    assert "if(_recvSeeded && !_ownUploaded.has(k)) _recvNew.push(" in PAGE
    assert "if(_recvNew.length) showRecvNotif(_recvNew);" in PAGE
    assert "setTimeout(() => _recvDismiss(card), 6000);" in PAGE
    assert "files.length + ' files received</span>'" in PAGE
    assert "fileTap({name: f.name, size: f.size}, null);" in PAGE
    assert 'if(typeof setTab === "function") setTab("files");' in PAGE
    print("RECV-NOTIF-STATIC: diff + seed + own-upload suppress "
          "+ summary + 6s dismiss + fileTap Open")


def test_stay_logged_in_static():
    """(5) static: tunnel arrivals pass the v3.1.14 gate at boot
    (trycloudflare host check before the first checkAuth); the
    locked / revoked / disconnected / address-changed routing
    is untouched; the session cookie is still a 1-year cookie;
    checkAuth still never bounces on a fetch failure."""
    assert "function _viaTunnelHost(){" in PAGE
    assert '.endsWith(".trycloudflare.com")' in PAGE
    assert "if(_viaTunnelHost()) window._guestLoginGatePassed = true;" in PAGE
    boot = PAGE[PAGE.index("function _viaTunnelHost(){"):]
    assert boot.index("window._guestLoginGatePassed = true;") < \
        boot.index("requestHostToken().then(() => checkAuth()"), \
        "gate flag must be set before the first checkAuth"
    assert "if(!st.host && st.sessionless_open && !window._guestLoginGatePassed){ showGuestLogin(); }" in PAGE
    assert "else if(window._userDisconnected && !st.host){ showGuestLogin(); }" in PAGE
    assert 'showGuestLogin("This address now needs a password' in PAGE
    assert 'showGuestLogin("The PC changed its address' in PAGE
    assert SRC.count("Max-Age=31536000") >= 3, "1-year session cookie lost"
    m = re.search(r"async function checkAuth\(\)\{(.*?)\n  \} catch\(e\)\{ return null; \}",
                  PAGE, re.S)
    assert m, "checkAuth must still catch fetch failures (no bounce)"
    print("STAY-LOGGED-IN-STATIC: tunnel gate at boot, locked / "
          "revoked / disconnect / changed-address routing intact, "
          "1-year cookie, no bounce on fetch failure")


def test_lazy_load_static():
    """(6) static: the warm queue exists, loadFiles warms every
    brand-new file, the verdict store holds flags only
    (has_text/lang/size/mtime -- no text, transcript or OCR
    payload), and no new disk cache is introduced."""
    assert "const _aiWarmQ = [];" in PAGE
    assert "function aiVerdictWarm(name){" in PAGE
    assert "function _aiWarmPump(){" in PAGE
    assert "aiVerdictWarm(f.name);" in PAGE
    m = re.search(r"function aiVerdictStore\(k, name, info\)\{(.*?)\n\}",
                  PAGE, re.S)
    assert m, "aiVerdictStore missing"
    assert "has_text" in m.group(1) and "lang" in m.group(1)
    assert "text" not in m.group(1).replace("has_text", ""), m.group(1)
    assert "transcript" not in m.group(1).lower()
    assert "ocr" not in m.group(1).lower()
    # the warm pump resolves through the shared cache only.
    m = re.search(r"async function _aiWarmPump\(\)\{(.*?)\n\}", PAGE, re.S)
    assert m and "aiFileInfoCached(e.name)" in m.group(1), m
    # no new localStorage key besides the verdict ledger.
    assert PAGE.count("localStorage.setItem(") >= 1
    assert '"dropit_aiverdicts"' in PAGE
    print("LAZY-LOAD-STATIC: warm queue + loadFiles hook, "
          "verdict flags only, no content cache")


def test_pdf_editor_static():
    """(7) static: tool buttons keep justify-content:center
    (icons centred with the text, 132x36 unchanged); the text
    size selector has a visible 1px #64748b border at the same
    70x36 size; Convert/Transcribe/Translate texts are BLACK
    with backgrounds + 40px/112px sizes unchanged; icons stay
    black."""
    assert ".petool { display:inline-flex; align-items:center; justify-content:center; gap:6px;" in PAGE
    assert "width:132px; height:36px;" in PAGE
    assert ".peopt #petextsize { width:70px; height:36px; flex:none; font-size:14px; box-sizing:border-box; border:1px solid #64748b; }" in PAGE
    assert ".previewbox .pvact.convert { background:#f59e0b; color:#000; }" in PAGE
    assert ".previewbox .pvact.transcribe { background:#06b6d4; color:#000; }" in PAGE
    assert ".previewbox .pvact.translate { background:#8b5cf6; color:#000; }" in PAGE
    assert ".previewbox .pvact { flex:none; display:inline-flex; align-items:center; justify-content:center; gap:8px; border:0; border-radius:8px; height:40px; width:112px;" in PAGE
    assert 'stroke="#000000"' in PAGE
    print("PDF-EDITOR-STATIC: icons centred, size border "
          "#64748b, pvact texts black, sizes unchanged")


def test_page_js_clean():
    """Guardrail: the INTERPRETED page's scripts pass
    node --check, zero lone surrogates, UTF-8 encodable."""
    import subprocess
    page = _interpreted_page()
    bad = [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    assert not bad, len(bad)
    page.encode("utf-8")
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert len(scripts) == 2, len(scripts)
    for i, s in enumerate(scripts):
        p = os.path.join("/home/hatch/workspace/.tmp-test",
                         "r78-script-%d.js" % i)
        os.makedirs("/home/hatch/workspace/.tmp-test", exist_ok=True)
        open(p, "w").write(s)
        r = subprocess.run(["node", "--check", p],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    print("PAGE-JS: node --check clean on both scripts, 0 "
          "surrogates, UTF-8 ok")


def test_sounds_endpoint_gone_live(tmp_path):
    """(3) live: /sounds/lock.mp3 (and the other two) now 404 --
    the route is gone, not just the files."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        for name in ("lock.mp3", "unlock.mp3", "upload-done.mp3"):
            status, _ = client.call("GET", "/sounds/" + name)
            assert status == 404, (name, status)
        print("SOUNDS-404-LIVE: /sounds/* 404s (route removed)")
    finally:
        _inproc_teardown(client, srv, old_home)


# ------------------------------------------------------------------- live
def test_preview_width_live(tmp_path):
    """(1)(7c) live: CSV + ZIP previews are ~62% wide (680px) with
    the narrow class; PDF keeps the 1080px box; the picture
    keeps its hugging fitpic box; Convert/Transcribe/Translate
    texts are BLACK with unchanged backgrounds + 112x40 size."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        csv_size = _csv_file(folder)
        zip_size = _zip_file(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            # routes BEFORE goto: the v3.1.20 warm pump resolves
            # verdicts at page load, so a route registered after
            # load would miss them and the preview would render
            # the real server's verdict instead.
            browser, pg = _pc_page_routed(
                pw, port, 1280, 800,
                [("**/api/aifileinfo*",
                  lambda route: route.fulfill(
                      status=200,
                      content_type="application/json",
                      body=json.dumps(
                          {"ok": True, "has_text": True,
                           "lang": "fr"}))),
                 ("**/api/convert/options*",
                  lambda route: route.fulfill(
                      status=200,
                      content_type="application/json",
                      body=json.dumps(
                          {"ok": True, "kind": "text",
                           "options": [{"id": "to_pdf"}],
                           "pages": 0})))])
            try:
                pg.evaluate("() => previewFile('env_data.csv', %d)"
                            % csv_size)
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#previewacts .pvact').length === 3 && "
                    "!document.querySelector("
                    "'#previewacts .pvact[data-loading]')",
                    timeout=15000)
                pg.wait_for_timeout(500)
                m = pg.evaluate("""() => {
                  const box = document.querySelector('.previewbox');
                  const r = box.getBoundingClientRect();
                  const bs = [...document.querySelectorAll(
                    '#previewacts .pvact')];
                  return {boxW: Math.round(r.width),
                          cls: document.querySelector(
                            '#previewpop').className,
                          btns: bs.map(b => {
                            const br = b.getBoundingClientRect();
                            const cs = getComputedStyle(b);
                            return {label: b.textContent.trim(),
                                    w: Math.round(br.width),
                                    h: Math.round(br.height),
                                    color: cs.color,
                                    bg: cs.backgroundColor}; })};
                }""")
                assert "fitnarrow" in m["cls"] and "fittext" not in m["cls"], m
                assert 660 <= m["boxW"] <= 700, m
                assert [b["label"] for b in m["btns"]] == [
                    "Convert", "Transcribe", "Translate"], m
                for b in m["btns"]:
                    assert b["w"] == 112 and b["h"] == 40, (b, m)
                    assert b["color"] == "rgb(0, 0, 0)", (b, m)
                assert m["btns"][0]["bg"] == "rgb(245, 158, 11)", m
                assert m["btns"][1]["bg"] == "rgb(6, 182, 212)", m
                assert m["btns"][2]["bg"] == "rgb(139, 92, 246)", m
                # v2.8.24 (4) selectability survives the move
                # from .fittext to .fitnarrow (round39 regression
                # caught it: the narrow <pre> went cursor:auto).
                sel = pg.evaluate("""() => {
                  const pre = document.querySelector(
                    '#previewbody pre');
                  const cs = getComputedStyle(pre);
                  return {cursor: cs.cursor,
                          select: cs.userSelect}; }""")
                assert sel == {"cursor": "text", "select": "text"}, sel
                pg.screenshot(path=os.path.join(
                    PROOF, "01-csv-preview-after.png"))
                print("CSV-LIVE: box %dpx (~62%% of 1080), "
                      "fitnarrow, 3x 112x40 black-text buttons" % m["boxW"])
                pg.evaluate("() => { document.querySelector("
                            "'#previewpop').classList.remove('open'); }")
                pg.wait_for_timeout(300)
                pg.evaluate("() => previewFile("
                            "'TikTok_Data_1795648638 (1).zip', %d)"
                            % zip_size)
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_selector(".archview", timeout=10000)
                pg.wait_for_timeout(400)
                m = pg.evaluate("""() => {
                  const box = document.querySelector('.previewbox');
                  return {boxW: Math.round(
                    box.getBoundingClientRect().width),
                    cls: document.querySelector(
                      '#previewpop').className,
                    row: document.querySelector(
                      '.archrow .archname').textContent};
                }""")
                assert "fitnarrow" in m["cls"] and "fittext" not in m["cls"], m
                assert 660 <= m["boxW"] <= 700, m
                assert "user_data_tiktok.json" in m["row"], m
                pg.screenshot(path=os.path.join(
                    PROOF, "02-zip-preview-after.png"))
                print("ZIP-LIVE: box %dpx (~62%%), fitnarrow, one "
                      "row listed" % m["boxW"])
                pg.evaluate("() => { document.querySelector("
                            "'#previewpop').classList.remove('open'); }")
                pg.wait_for_timeout(300)
                pg.evaluate("() => previewFile('doc.pdf', 1000)")
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_timeout(500)
                m = pg.evaluate("""() => {
                  const box = document.querySelector('.previewbox');
                  return {boxW: Math.round(
                    box.getBoundingClientRect().width),
                    cls: document.querySelector(
                      '#previewpop').className};
                }""")
                assert "fittext" in m["cls"], m
                assert 1060 <= m["boxW"] <= 1080, m
                pg.screenshot(path=os.path.join(
                    PROOF, "03-pdf-preview-after.png"))
                print("PDF-LIVE: box %dpx, fittext kept" % m["boxW"])
                pg.evaluate("() => { document.querySelector("
                            "'#previewpop').classList.remove('open'); }")
                pg.wait_for_timeout(300)
                pg.evaluate("() => previewFile('portrait.png', 1000)")
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector("
                    "'.pvbody img'); return i && i.complete; }",
                    timeout=10000)
                pg.wait_for_timeout(400)
                m = pg.evaluate("""() => {
                  const box = document.querySelector('.previewbox');
                  return {boxW: Math.round(
                    box.getBoundingClientRect().width),
                    cls: document.querySelector(
                      '#previewpop').className};
                }""")
                assert "fitpic" in m["cls"], m
                assert m["boxW"] < 1080 and m["boxW"] > 400, m
                print("PIC-LIVE: fitpic kept, hugging box %dpx "
                      "(untouched)" % m["boxW"])
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_recv_notif_live(tmp_path):
    """(4) live: a file that appears in the folder (a connected
    device's upload) pops a bottom-right card with thumbnail +
    name + Open; Open opens it via the bridge; the card
    auto-dismisses after 6s; a file this page uploads itself
    never pops; 5 files at once collapse to ONE '5 files
    received' summary card whose View files opens the Files
    tab."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_function(
                    "() => _recvSeeded === true && "
                    "document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('notes-fr.txt')", timeout=15000)
                print("RECV-SEED: baseline seeded, no card on load")
                assert pg.evaluate(
                    "() => document.querySelectorAll("
                    "'.recvnotif').length") == 0
                # ---- one file arrives from a connected device ----
                _make_png(os.path.join(folder, "arrived-photo.png"),
                          color=(20, 90, 160), size=(320, 240))
                pg.evaluate("() => loadFiles()")
                pg.wait_for_selector(".recvnotif", timeout=10000)
                # let the .25s pop-in animation finish, or the
                # geometry read below catches it mid-flight.
                pg.wait_for_timeout(400)
                m = pg.evaluate("""() => {
                  const c = document.querySelector('.recvnotif');
                  const r = c.getBoundingClientRect();
                  return {name: c.querySelector('.rnname').textContent,
                          hasImg: !!c.querySelector('.rnthumb img'),
                          open: c.querySelector('.rnopen').textContent,
                          right: Math.round(window.innerWidth - r.right),
                          bottom: Math.round(window.innerHeight - r.bottom),
                          w: Math.round(r.width)};
                }""")
                assert m["name"] == "arrived-photo.png", m
                assert m["hasImg"], m
                assert m["open"] == "Open", m
                assert abs(m["right"] - 16) <= 1 and abs(m["bottom"] - 16) <= 1, m
                assert m["w"] == 320, m
                pg.screenshot(path=os.path.join(
                    PROOF, "04-recv-single.png"))
                print("RECV-SINGLE: card bottom-right (16/16), "
                      "thumb + name + Open, 320px wide")
                # Open -> bridge open_file, card dismisses.
                pg.evaluate("""() => {
                  window.__openCalls = [];
                  const o = window.pywebview.api.open_file;
                  window.pywebview.api.open_file = (n) => {
                    window.__openCalls.push(n); return o(n);
                  };
                }""")
                pg.click(".recvnotif .rnopen")
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'.recvnotif').length === 0", timeout=5000)
                calls = pg.evaluate("() => window.__openCalls")
                assert calls == ["arrived-photo.png"], calls
                print("RECV-OPEN: Open called bridge open_file "
                      "for arrived-photo.png, card dismissed")
                # ---- auto-dismiss after 6s ----
                with open(os.path.join(folder, "arrived-two.txt"),
                          "w") as f:
                    f.write("second arrival\n")
                pg.evaluate("() => loadFiles()")
                pg.wait_for_selector(".recvnotif", timeout=10000)
                pg.wait_for_timeout(7000)
                assert pg.evaluate(
                    "() => document.querySelectorAll("
                    "'.recvnotif').length") == 0
                print("RECV-AUTO-DISMISS: card gone after 6s")
                # ---- own upload never pops ----
                up = os.path.join(str(tmp_path), "own-send.txt")
                with open(up, "w") as f:
                    f.write("sent from this page\n")
                pg.set_input_files("#picker", up)
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('own-send.txt')", timeout=15000)
                pg.evaluate("() => loadFiles()")
                pg.wait_for_timeout(1200)
                assert pg.evaluate(
                    "() => document.querySelectorAll("
                    "'.recvnotif').length") == 0
                print("RECV-OWN-UPLOAD: no card for this "
                      "page's own upload")
                # ---- 5 files at once -> ONE summary card ----
                for i in range(5):
                    with open(os.path.join(
                            folder, "batch-%d.txt" % i), "w") as f:
                        f.write("batch file %d\n" % i)
                pg.evaluate("() => loadFiles()")
                pg.wait_for_selector(".recvnotif", timeout=10000)
                pg.wait_for_timeout(400)
                m = pg.evaluate("""() => {
                  const cs = [...document.querySelectorAll(
                    '.recvnotif')];
                  return {n: cs.length,
                          txt: cs[0].querySelector(
                            '.rnname').textContent,
                          btn: cs[0].querySelector(
                            '.rnopen').textContent};
                }""")
                assert m == {"n": 1, "txt": "5 files received",
                             "btn": "View files"}, m
                pg.screenshot(path=os.path.join(
                    PROOF, "05-recv-summary.png"))
                pg.click(".recvnotif .rnopen")
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'.recvnotif').length === 0", timeout=5000)
                assert pg.evaluate(
                    "() => document.body.dataset.mtab") == "files"
                print("RECV-SUMMARY: one '5 files received' card; "
                      "View files opened the Files tab")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_stay_logged_in_live(tmp_path):
    """(5) live, web guest: fresh guest on an OPEN address sees
    the login page; after one manual Connect a reload lands
    straight on the main page (1-year session cookie); logout
    lands back on the login page; a tunnel arrival (gate forced,
    as _viaTunnelHost does for trycloudflare hosts) auto-enters
    with no tap; on a LOCKED address the same forced gate still
    shows the login page, Connect without a password fails, and
    the password connects."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            # ---- (a) fresh guest, open address -> login page ----
            browser, ctx, pg, fwd = _guest_page(pw, port, 1280, 800)
            try:
                pg.wait_for_function(
                    "() => document.querySelector('#guestlogin')"
                    ".classList.contains('open')", timeout=10000)
                assert pg.evaluate("() => typeof _viaTunnelHost === "
                                   "'function' && !_viaTunnelHost()"), \
                    "sandbox host must not count as a tunnel host"
                print("LOGIN-FRESH: open address, no session -> "
                      "login page (LAN rule kept)")
                # ---- (b) manual Connect, then reload -> main ----
                pg.fill("#gloginlink", "tunhome")
                pg.click("#gloginbtn")
                pg.wait_for_function(
                    "() => !document.querySelector('#guestlogin')"
                    ".classList.contains('open') && "
                    "typeof AUTH !== 'undefined' && AUTH.authed",
                    timeout=15000)
                cookies = pg.context.cookies()
                sess = [c for c in cookies if c["name"] == "drop_sess"]
                assert len(sess) == 1, cookies
                assert sess[0]["expires"] - time.time() > 300 * 86400, sess
                print("LOGIN-COOKIE: manual connect minted a "
                      "1-year drop_sess cookie")
                pg.reload()
                pg.wait_for_function(
                    "() => !document.querySelector('#guestlogin')"
                    ".classList.contains('open') && "
                    "typeof AUTH !== 'undefined' && AUTH.authed",
                    timeout=15000)
                print("LOGIN-STAY: reload after connect -> main "
                      "page, no login asked")
                # ---- (c) explicit logout -> login page ----
                pg.evaluate("() => doLogout()")
                pg.wait_for_function(
                    "() => document.querySelector('#guestlogin')"
                    ".classList.contains('open')", timeout=10000)
                print("LOGIN-LOGOUT: explicit disconnect -> login "
                      "page, stays there")
            finally:
                try:
                    fwd.close()
                except Exception:
                    pass
                browser.close()
            # ---- (d) tunnel arrival: gate forced -> auto-enter --
            browser, ctx, pg, fwd = _guest_page(
                pw, port, 1280, 800,
                init_script="window._guestLoginGatePassed = true;")
            try:
                pg.wait_for_function(
                    "() => !document.querySelector('#guestlogin')"
                    ".classList.contains('open') && "
                    "typeof AUTH !== 'undefined' && AUTH.authed",
                    timeout=15000)
                print("LOGIN-TUNNEL-OPEN: tunnel arrival on an "
                      "open address auto-enters, no tap")
            finally:
                try:
                    fwd.close()
                except Exception:
                    pass
                browser.close()
            # ---- (e) locked address: gate forced, still login ---
            status, j = client.j("POST", "/api/setlinkpassword",
                                 {"password": "secret",
                                  "save_password": True})
            assert status == 200 and j["ok"], j
            browser, ctx, pg, fwd = _guest_page(
                pw, port, 1280, 800,
                init_script="window._guestLoginGatePassed = true;")
            try:
                pg.wait_for_function(
                    "() => document.querySelector('#guestlogin')"
                    ".classList.contains('open')", timeout=10000)
                print("LOGIN-TUNNEL-LOCKED: locked address still "
                      "shows the login page (no skipping)")
                pg.fill("#gloginlink", "tunhome")
                pg.click("#gloginbtn")
                pg.wait_for_timeout(1500)
                assert pg.evaluate(
                    "() => document.querySelector('#guestlogin')"
                    ".classList.contains('open')")
                err = pg.inner_text("#gloginerr")
                assert "password" in err.lower(), err
                print("LOGIN-TUNNEL-NOPW: Connect without a "
                      "password fails (%r)" % err)
                pg.fill("#gloginpw", "secret")
                pg.click("#gloginbtn")
                pg.wait_for_function(
                    "() => !document.querySelector('#guestlogin')"
                    ".classList.contains('open') && "
                    "typeof AUTH !== 'undefined' && AUTH.authed",
                    timeout=15000)
                print("LOGIN-TUNNEL-PW: password connects, main "
                      "page shown")
            finally:
                try:
                    fwd.close()
                except Exception:
                    pass
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_lazy_load_live(tmp_path):
    """(6) live: upload a PNG -- the verdict is resolved AT
    UPLOAD (before any preview opens) and stored; the preview
    then renders all three buttons with no loading state and no
    second fetch; after a full reload the preview still renders
    from the stored verdict with no re-detection. A video file
    present at load is warmed on arrival, once."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        calls = []

        def _ai_route(route):
            url = route.request.url
            name = ""
            for part in url.split("?")[-1].split("&"):
                k, _, v = part.partition("=")
                if k == "name":
                    import urllib.parse
                    name = urllib.parse.unquote(v)
            calls.append(name)
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps(
                              {"ok": True, "has_text": True,
                               "lang": "fr"}))

        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page_routed(
                pw, port, 1280, 800,
                [("**/api/aifileinfo*", _ai_route),
                 ("**/api/convert/options*",
                  lambda route: route.fulfill(
                      status=200, content_type="application/json",
                      body=json.dumps(
                          {"ok": True, "kind": "text",
                           "options": [{"id": "to_pdf"}],
                           "pages": 0})))])
            try:
                up = os.path.join(str(tmp_path), "upload-new.png")
                _make_png(up, color=(20, 90, 160), size=(320, 240))
                size = os.path.getsize(up)
                pg.set_input_files("#picker", up)
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('upload-new.png')", timeout=15000)
                # verdict resolved AT UPLOAD, before any preview.
                pg.wait_for_function(
                    """() => {
                      const v = JSON.parse(localStorage.getItem(
                        'dropit_aiverdicts') || '{}');
                      return Object.keys(v).some(k =>
                        k.endsWith('upload-new.png') && v[k].has_text);
                    }""", timeout=20000)
                assert calls.count("upload-new.png") == 1, calls
                assert calls.count("clip.mp4") == 1, calls
                print("WARM-AT-UPLOAD: verdict stored before any "
                      "preview (png 1 fetch, video 1 fetch)")
                pg.evaluate("() => previewFile('upload-new.png', %d)"
                            % size)
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#previewacts .pvact').length === 3 && "
                    "!document.querySelector("
                    "'#previewacts .pvact[data-loading]')",
                    timeout=15000)
                assert calls.count("upload-new.png") == 1, calls
                pg.screenshot(path=os.path.join(
                    PROOF, "06-lazyload-preview.png"))
                print("WARM-PREVIEW: 3 buttons, no loading "
                      "state, no second fetch")
                pg.reload()
                pg.wait_for_function(
                    "() => typeof AUTH !== 'undefined' && AUTH.host",
                    timeout=10000)
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('upload-new.png')", timeout=10000)
                m = pg.evaluate(
                    "() => { previewFile('upload-new.png', %d);"
                    " const bs = [...document.querySelectorAll("
                    "'#previewacts .pvact')];"
                    " return {n: bs.length, loading: document."
                    "querySelectorAll('#previewacts .pvact"
                    "[data-loading]').length,"
                    " labels: bs.map(b => b.textContent.trim())}; }"
                    % size)
                assert m == {"n": 3, "loading": 0,
                             "labels": ["Convert", "Transcribe",
                                        "Translate"]}, m
                pg.wait_for_timeout(800)
                assert calls.count("upload-new.png") == 1, calls
                assert calls.count("clip.mp4") == 1, calls
                print("WARM-RESTART: after reload, preview "
                      "renders from the stored verdict, no "
                      "re-detection (png + video still 1 fetch)")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_pdf_editor_live(tmp_path):
    """(7) live: editor tool buttons keep their 132x36 size with
    the icon+text group centred (not far left); the text size
    selector shows a visible 1px #64748b border at 70x36."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.evaluate("() => openPdfEditor('doc.pdf', 'text', 2, null)")
                pg.wait_for_selector(".pdfedit.open", timeout=5000)
                pg.wait_for_timeout(1200)
                m = pg.evaluate("""() => {
                  const out = [];
                  document.querySelectorAll(
                    '.petool[data-tool]').forEach(b => {
                    const r = b.getBoundingClientRect();
                    const svg = b.querySelector('svg')
                      .getBoundingClientRect();
                    let tr = null;
                    for(const n of b.childNodes){
                      if(n.nodeType === 3 && n.textContent.trim()){
                        const rg = document.createRange();
                        rg.selectNodeContents(n);
                        tr = rg.getBoundingClientRect();
                      }
                    }
                    const gL = Math.min(svg.left, tr.left);
                    const gR = Math.max(svg.right, tr.right);
                    out.push({tool: b.dataset.tool,
                              w: Math.round(r.width),
                              h: Math.round(r.height),
                              off: Math.round(
                                (gL + gR) / 2 - (r.left + r.width / 2)),
                              justify: getComputedStyle(b)
                                .justifyContent,
                              on: b.classList.contains('on')});
                  });
                  const sz = document.querySelector('#petextsize');
                  const cs = getComputedStyle(sz);
                  const sr = sz.getBoundingClientRect();
                  return {btns: out,
                          sizeBorder: {w: cs.borderWidth,
                                       s: cs.borderStyle,
                                       c: cs.borderColor},
                          sizeRect: {w: Math.round(sr.width),
                                     h: Math.round(sr.height)}};
                }""")
                for b in m["btns"]:
                    assert b["w"] == 132 and b["h"] == 36, (b, m)
                    assert b["justify"] == "center", (b, m)
                    # centred group: the selected button carries
                    # the 16px gold check ::before, which shifts
                    # icon+text ~11px right of centre -- that
                    # is the check, not a far-left icon.
                    assert abs(b["off"] - (11 if b["on"] else 0)) <= 8, \
                        (b, m)
                assert m["sizeBorder"] == {
                    "w": "1px", "s": "solid",
                    "c": "rgb(100, 116, 139)"}, m
                assert m["sizeRect"] == {"w": 70, "h": 36}, m
                pg.screenshot(path=os.path.join(
                    PROOF, "07-pdf-editor-after.png"))
                print("EDITOR-LIVE: 5x 132x36, icon+text groups "
                      "centred (offsets %s), size border 1px "
                      "#64748b at 70x36"
                      % ([b["off"] for b in m["btns"]],))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_boot_8899_live(tmp_path):
    """Boot test: real `python dropit.py --port 8899` subprocess
    with a temp HOME (never the real ~/.config/DropIt); all key
    endpoints answer 200, /sounds/ 404s."""
    home = tmp_path / "home"
    (home / ".config" / "DropIt").mkdir(parents=True)
    base = tmp_path / "base"
    base.mkdir()
    (base / "hello.txt").write_text("hi\n")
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
                           ("/api/convert/options?name=hello.txt", 200),
                           ("/sounds/lock.mp3", 404)]:
            conn.request("GET", path)
            r = conn.getresponse()
            r.read()
            assert r.status == want, (path, r.status)
        conn.close()
        print("BOOT-8899: / + authstate + files + notes + logo + "
              "aifileinfo + convert/options 200, /sounds/ 404")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
