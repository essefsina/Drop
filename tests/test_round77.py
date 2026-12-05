"""Drop v3.1.19 -- WEB/DESKTOP track (round 77).

  1. LOCK/UNLOCK SOUNDS: recorded door-lock clicks
     (sounds/lock.mp3 0.4s, sounds/unlock.mp3 the same click
     reversed + slowed 0.7x, 0.56s), PRELOADED at boot, played on
     EVERY lock/unlock path (top pill, tunnel lock button, Set
     Password save) via playLockSound; the old WebAudio click is
     only the fallback when the file cannot play.
  2. UPLOAD-COMPLETE SOUND: sounds/upload-done.mp3 (1.77s),
     preloaded, played ONCE when the last file of a batch
     finishes (and at least one file sent) -- not per file, not
     when the pill appears.
  3. TUNNEL: dimmed .tunsub under Duration DELETED; .tunmsg back
     to the 3.1.17 text with the number following the Duration
     pick live; .tunon banner drops the "Anyone with the link..."
     sentence; single scrolling .tunbox with His D scrollbar
     (8px, #2a3560 thumb / #b6c2d4 light, transparent track) and
     the X pinned via a sticky .tunhead row INSIDE the box.
  4. PREVIEW BUTTONS (mockup-buttons-v7): 40px tall, 8px row
     gaps, 13px font, 16px icons, all three FIXED 112px wide,
     black icons + white text in BOTH themes, Convert icon-text
     gap 8px vs Transcribe/Translate 2px, colours unchanged,
     Translate keeps the GLOBE icon (A/text icon cancelled).
     LOAD ONCE: the Transcribe/Translate verdict (has_text/lang)
     is resolved once per file and cached in localStorage for
     the file's lifetime; a reopen -- even after a restart --
     renders from cache instantly with no loading state and no
     fetch; re-detect only when the file's size/mtime changes.

SUPERSEDES (3.1.18, round 76): test_tunmsg_text_static (the
short 3.1.18 sentence is replaced by the 3.1.17 text),
test_tunnel_x_structure_static + test_tunnel_x_pinned_live (the
.tunscroll split + absolute X are replaced by the single
scrolling box + sticky header), test_preview_buttons_css_static
+ test_preview_buttons_live (50px / 132-149-140px / dark text
are replaced by 40px / 112px fixed / white text + black icons).
"""
import ast
import hashlib
import json
import os
import re
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.dirname(__file__))

import dropit as D  # noqa: E402
from test_convert_round61 import _live_server, _inproc_teardown  # noqa: E402
from test_link_round46 import _pc_page  # noqa: E402
from test_round73 import _r73_files  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round77"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
PAGE = D.PAGE
ROOT = os.path.join(os.path.dirname(__file__), "..")

_TUNMSG = ("<b>%d minutes:</b> Tunneling will be active for %d "
           "minutes. Anyone with the link will be able to access "
           "and download your files, if allowed.")

_SOUNDS = {
    "lock.mp3": "freesound_community-lock-the-door-46014-0.4s.mp3",
    "unlock.mp3": ("freesound_community-lock-the-door-46014-0.4s-"
                   "reversed-0.7x.mp3"),
    "upload-done.mp3": "universfield-level-up-03-199576-1.2x.mp3",
}


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


def _md5(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        h.update(f.read())
    return h.hexdigest()


# ------------------------------------------------------------------- static
def test_version_is_3_1_19():
    assert D.VERSION == "3.1.19", D.VERSION
    assert 'VERSION = "3.1.19"' in SRC
    assert '#define MyAppVersion "3.1.19"' in open(
        os.path.join(ROOT, "version.iss"), encoding="utf-8").read()
    vi = open(os.path.join(ROOT, "file_version_info.txt"),
              encoding="utf-8").read()
    assert "filevers=(3, 1, 19, 0)" in vi
    assert "prodvers=(3, 1, 19, 0)" in vi
    assert "u'3.1.19'" in vi
    print("VERSION: 3.1.19 (dropit.py + version.iss + "
          "file_version_info.txt)")


def test_sounds_bundled_static():
    """(1)(2) static: the three MP3s are bundled byte-identical
    to Essef's files, the server allowlists exactly those three
    names under /sounds/, and build.bat bundles sounds/ into
    the frozen exe."""
    for bundled, orig in _SOUNDS.items():
        bp = os.path.join(ROOT, "sounds", bundled)
        op = os.path.join("/home/hatch/workspace/your_files", orig)
        assert os.path.isfile(bp), bp
        assert _md5(bp) == _md5(op), (bundled, "bytes differ")
    assert 'path.startswith("/sounds/")' in SRC
    assert '_snd = {"lock.mp3": "lock.mp3",' in SRC
    assert '"upload-done.mp3": "upload-done.mp3"' in SRC
    assert 'asset_path("sounds/" + _name)' in SRC
    assert '"audio/mpeg"' in SRC
    bat = open(os.path.join(ROOT, "build.bat"), encoding="utf-8").read()
    assert '--add-data "sounds;sounds"' in bat, bat
    print("SOUNDS-BUNDLED: lock/unlock/upload-done byte-identical "
          "to the source files, /sounds/ allowlisted, build.bat "
          "bundles sounds/")


def test_lock_unlock_sounds_static():
    """(1) static: all three sounds are preloaded at boot
    (new Audio + preload auto), playLockSound plays the
    recorded files (lock on lock, unlock on unlock), the
    WebAudio click survives only as _lockClickFallback, and
    every lock/unlock path calls playLockSound."""
    assert '_sndLock = new Audio("/sounds/lock.mp3")' in PAGE
    assert '_sndUnlock = new Audio("/sounds/unlock.mp3")' in PAGE
    assert '_sndUploadDone = new Audio("/sounds/upload-done.mp3")' in PAGE
    assert PAGE.count('preload = "auto"') >= 3, PAGE.count('preload = "auto"')
    assert "function _lockClickFallback(locked){" in PAGE
    assert "function playLockSound(locked){" in PAGE
    m = re.search(r"function playLockSound\(locked\)\{(.*?)\n\}", PAGE, re.S)
    assert m and "_sndLock" in m.group(1) and "_sndUnlock" in m.group(1)
    assert "_lockClickFallback" in m.group(1)
    # every lock/unlock path: onLockIcon (unlock + lock with a
    # stored password) and the Set Password save button.
    assert PAGE.count("playLockSound(") >= 4, PAGE.count("playLockSound(")
    assert "playLockSound(false)" in PAGE
    assert "playLockSound(true)" in PAGE
    # no other lock/unlock entry point exists: /api/addresslock
    # is only posted from onLockIcon.
    assert SRC.count('"/api/addresslock"') == 1 or \
        PAGE.count('"/api/addresslock"') == 2, PAGE.count('"/api/addresslock"')
    print("LOCK-SOUNDS-STATIC: preloaded at boot, recorded files "
          "on every lock/unlock path, WebAudio only as fallback")


def test_upload_done_sound_static():
    """(2) static: playUploadDoneSound plays the preloaded
    chime; uploadFiles calls it exactly when the batch's last
    file finishes AND at least one file sent (anyOk); a
    cancelled batch returns early with no chime."""
    assert "function playUploadDoneSound(){" in PAGE
    m = re.search(r"function playUploadDoneSound\(\)\{(.*?)\n\}", PAGE, re.S)
    assert m and "_sndUploadDone" in m.group(1)
    assert "_upQ.anyOk = false;" in PAGE
    assert "_upQ.anyOk = true;" in PAGE
    assert "if(_upQ.anyOk) playUploadDoneSound();" in PAGE
    assert "if(!_upQ.pending.length){ if(_upQ.anyOk)" in PAGE
    print("UPLOAD-SOUND-STATIC: chime once per finished batch, "
          "only when at least one file sent")


def test_tunnel_static():
    """(3) static: Duration .tunsub gone (the other two stay),
    .tunmsg is the 3.1.17 text, the banner drops its sentence,
    single scrolling .tunbox + sticky .tunhead + D scrollbar,
    no .tunscroll anywhere in the markup."""
    assert "How long the tunnel stays up" not in PAGE
    assert "When the time runs out, the tunnel stops" not in PAGE
    # the other two dimmed lines are untouched
    assert "Change it from Address Setup." in PAGE
    assert "Files shared through this tunnel go to this folder." in PAGE
    assert _TUNMSG % (15, 15) in PAGE
    m = re.search(r"function paintTunMsg\(min\)\{(.*?)\n\}", PAGE, re.S)
    assert m, "paintTunMsg missing"
    assert "innerHTML" in m.group(1), m.group(1)
    assert '"<b>" + min + " minutes:</b> Tunneling will be active for " + min + " minutes. Anyone with the link will be able to access and download your files, if allowed."' in m.group(1), m.group(1)
    assert '<div class="tunon" id="tunonbanner" style="display:none"><b>Tunneling is on.</b> <span class="tuntime" id="tunontime">15:00 left</span></div>' in PAGE
    assert "Anyone with the link can access your files and download them, if allowed." not in PAGE
    assert '<div class="tunscroll">' not in PAGE
    assert ".tunbox .tunscroll" not in PAGE
    assert "overflow-y:auto;" in PAGE
    assert ".tunbox::-webkit-scrollbar { width:8px; }" in PAGE
    assert ".tunbox::-webkit-scrollbar-thumb { background:#2a3560; border-radius:8px; }" in PAGE
    assert ".tunbox::-webkit-scrollbar-track { background:transparent; }" in PAGE
    assert "scrollbar-color:#2a3560 transparent;" in PAGE
    assert "html.light .tunbox::-webkit-scrollbar-thumb { background:#b6c2d4; }" in PAGE
    assert ".tunhead { position:sticky; top:0; z-index:5;" in PAGE
    assert "html.light .tunhead { background:#ffffff; }" in PAGE
    win = re.search(r'<div class="tunwrap" id="tunwrap">(.*?)'
                    r'<div class="tunpopwrap"', PAGE, re.S).group(1)
    assert '<div class="tunhead">' in win
    assert win.index('class="tunhead"') < win.index('id="tuncloseX"')
    assert ".tunhead .lkclosebtn { flex:none; margin-left:8px;" in PAGE
    assert "position:absolute; top:12px; right:12px;" not in win
    print("TUNNEL-STATIC: tunsub gone, 3.1.17 tunmsg, banner "
          "trimmed, single scrolling box + sticky header + D "
          "scrollbar")


def test_preview_buttons_css_static():
    """(4) static: 40px tall, 8px row gaps, 13px font, 16px
    icons, all three FIXED 112px wide, Convert gap 8px vs
    Transcribe/Translate 2px, white text + black icons in both
    themes, colours unchanged, globe Translate icon kept, no
    cancelled A/text icon anywhere."""
    assert ".previewbox .pvacts { display:flex; gap:8px;" in PAGE
    assert "height:40px; width:112px; padding:0 14px; " \
        "box-sizing:border-box; font-size:13px;" in PAGE
    assert "gap:8px; border:0; border-radius:8px; height:40px;" in PAGE
    assert ".previewbox .pvact.transcribe, .previewbox .pvact.translate { gap:2px; }" in PAGE
    assert ".previewbox .pvact svg { width:16px; height:16px;" in PAGE
    assert ".previewbox .pvact.convert { background:#f59e0b; color:#fff; }" in PAGE
    assert ".previewbox .pvact.transcribe { background:#06b6d4; color:#fff; }" in PAGE
    assert ".previewbox .pvact.translate { background:#8b5cf6; color:#fff; }" in PAGE
    assert 'stroke="#000000"' in PAGE
    m = re.search(r"translate: '(<svg.*?</svg>)'", PAGE)
    assert m and 'stroke="#000000"' in m.group(1), m
    assert "M2.8 12h18.4" in m.group(1), "globe icon lost"
    assert "translate-icon" not in PAGE and "translate-icon" not in SRC
    assert ".previewbox .pvact[data-loading] svg { display:none; }" in PAGE
    print("PVACT-STATIC: 40px / 112px fixed / 8px gaps / white "
          "text + black icons / globe kept")


def test_load_once_static():
    """(4) static: the verdict cache is persistent
    (localStorage dropit_aiverdicts, size+mtime stamped,
    stale entries dropped), aiFileInfoCached consults it on
    every call and never serves a stale in-memory promise
    over a dropped entry, and both render paths (preview row
    + AI popup) render from the stored verdict with no
    loading state."""
    for fn in ("function aiVerdictStore(k, name, info){",
               "function aiVerdictStored(k, name){",
               "function aiVerdictDrop(k){",
               "function _noteFileMeta(name, size, mtime){"):
        assert fn in PAGE, fn
    assert '"dropit_aiverdicts"' in PAGE
    assert "_aiInfoInflight" in PAGE
    m = re.search(r"function aiFileInfoCached\(name\)\{(.*?)\n\}",
                  PAGE, re.S)
    assert m, "aiFileInfoCached missing"
    assert "aiVerdictStored(k, name)" in m.group(1)
    assert "aiVerdictStore(k, name, j)" in m.group(1)
    assert "_aiInfoInflight.has(k)" in m.group(1)
    assert "_noteFileMeta(f.name, f.size, f.mtime);" in PAGE
    assert "_noteFileMeta(name, size, null);" in PAGE
    assert "const _cachedVerdict = aiVerdictStored(aiKey(name), name);" in PAGE
    assert PAGE.count("const _cachedVerdict = aiVerdictStored(aiKey(name), name);") == 2, \
        "preview row + AI popup must both read the cache"
    assert "if(_cachedVerdict.has_text) addAct(" in PAGE
    assert "if(_cachedVerdict.has_text) addReal(" in PAGE
    print("LOAD-ONCE-STATIC: persistent verdict cache, "
          "size+mtime invalidation, both render paths cache-first")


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
        p = os.path.join("/home/hatch/tmp-build",
                         "r77-script-%d.js" % i)
        os.makedirs("/home/hatch/tmp-build", exist_ok=True)
        open(p, "w").write(s)
        r = subprocess.run(["node", "--check", p],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr
    print("PAGE-JS: node --check clean on both scripts, 0 "
          "surrogates, UTF-8 ok")


# ------------------------------------------------------------------- live
def _open_tunnel_window(pg):
    pg.click("#menubtn")
    pg.wait_for_timeout(400)
    pg.click("#sblock")
    pg.wait_for_selector("#tunwrap.open", timeout=5000)
    pg.wait_for_timeout(400)


class _FakeProc:
    """Stand-in cloudflared process: alive, never exits."""

    def poll(self):
        return None

    def terminate(self):
        pass

    def kill(self):
        pass

    def wait(self, timeout=None):
        return 0


def _fake_tunnel_on(ttl_seconds=300):
    D._TUNNEL._url = "https://drop-test-123.trycloudflare.com"
    D._TUNNEL._proc = _FakeProc()
    D._TUNNEL._ends_at = time.time() + ttl_seconds
    D._TUNNEL._ttl = ttl_seconds


def _spy_audio(pg):
    pg.evaluate("""() => {
      window.__sndCalls = [];
      const orig = HTMLAudioElement.prototype.play;
      HTMLAudioElement.prototype.play = function(){
        try { window.__sndCalls.push(this.getAttribute('src') || this.currentSrc); } catch(e){}
        return orig.call(this);
      };
    }""")


def test_sounds_endpoints_live(tmp_path):
    """(1)(2) live: the three sounds serve as audio/mpeg with
    the bundled bytes; anything else under /sounds/ 404s
    (including a traversal attempt)."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        for name in ("lock.mp3", "unlock.mp3", "upload-done.mp3"):
            status, raw = client.call("GET", "/sounds/" + name)
            assert status == 200, (name, status)
            want = open(os.path.join(ROOT, "sounds", name),
                        "rb").read()
            assert raw == want, (name, len(raw), len(want))
        for bad in ("nope.mp3", "../dropit.py", "lock.mp3/x",
                    "..%2Fdropit.py"):
            status, _ = client.call("GET", "/sounds/" + bad)
            assert status == 404, (bad, status)
        print("SOUNDS-LIVE: 3 sounds 200 + byte-identical, "
              "unknown/traversal 404")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_lock_unlock_sounds_live(tmp_path):
    """(1) live: real UI clicks -- unlock the top pill (unlock
    click) then re-lock it (lock click) -- each plays the
    recorded file; all three sounds are preloaded (readyState
    >= HAVE_CURRENT_DATA) at boot."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        status, j = client.j("POST", "/api/setlinkpassword",
                             {"password": "secret",
                              "save_password": True})
        assert status == 200 and j["ok"], j
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_function(
                    "() => typeof AUTH !== 'undefined' && AUTH.locked",
                    timeout=10000)
                _spy_audio(pg)
                st = pg.evaluate(
                    "() => [_sndLock.readyState, _sndUnlock.readyState,"
                    " _sndUploadDone.readyState]")
                assert all(s >= 2 for s in st), st
                pg.click("#linklock")
                pg.wait_for_function(
                    "() => typeof AUTH !== 'undefined' && !AUTH.locked",
                    timeout=10000)
                pg.wait_for_timeout(400)
                calls = pg.evaluate("() => window.__sndCalls")
                assert "/sounds/unlock.mp3" in calls, calls
                pg.click("#linklock")
                pg.wait_for_function(
                    "() => typeof AUTH !== 'undefined' && AUTH.locked",
                    timeout=10000)
                pg.wait_for_timeout(400)
                calls = pg.evaluate("() => window.__sndCalls")
                assert "/sounds/lock.mp3" in calls, calls
                print("LOCK-SOUNDS-LIVE: unlock click -> "
                      "unlock.mp3, lock click -> lock.mp3, all "
                      "preloaded (readyState %s)" % (st,))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_upload_done_sound_live(tmp_path):
    """(2) live: one file uploaded through the real picker --
    the upload-done chime plays EXACTLY ONCE (not per file
    pop, not on pill show)."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        up = os.path.join(str(tmp_path), "up-one.txt")
        with open(up, "w") as f:
            f.write("hello upload\n")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                _spy_audio(pg)
                pg.set_input_files("#picker", up)
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('up-one.txt')", timeout=15000)
                pg.wait_for_timeout(500)
                calls = pg.evaluate("() => window.__sndCalls")
                assert calls.count("/sounds/upload-done.mp3") == 1, calls
                print("UPLOAD-SOUND-LIVE: upload-done chime played "
                      "exactly once for the finished batch")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_tunnel_live(tmp_path):
    """(3) live: short viewport so the window scrolls; the X
    rect is identical at the top and after scrolling to the
    bottom, tunnel OFF and ON (sticky header); the message
    follows every Duration pick; the ON banner has no
    "Anyone..." sentence; screenshots to proof."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 500)
            try:
                _open_tunnel_window(pg)
                for minutes in (5, 7, 10, 15):
                    pg.click("#tunddbtn")
                    pg.wait_for_timeout(200)
                    pg.click('#tunddlist button[data-min="%d"]'
                             % minutes)
                    pg.wait_for_timeout(300)
                    txt = pg.inner_text("#tunmsg")
                    assert txt == (_TUNMSG % (minutes, minutes)).replace(
                        "<b>", "").replace("</b>", ""), (minutes, txt)
                print("TUNMSG-LIVE: picks 5/7/10/15 rewrite the "
                      "3.1.17 message exactly")
                for state in ("off", "on"):
                    if state == "on":
                        _fake_tunnel_on(900)
                        pg.wait_for_function(
                            "() => document.querySelector("
                            "'#tunonbanner').style.display !== 'none'",
                            timeout=10000)
                        pg.wait_for_timeout(400)
                        ban = pg.inner_text("#tunonbanner")
                        assert ban.startswith("Tunneling is on."), ban
                        assert "Anyone with the link" not in ban, ban
                        assert re.match(r"^Tunneling is on\. "
                                        r"[0-9]+:[0-9][0-9] left$",
                                        ban), ban
                    # v3.1.19 fix: the Duration-pick loop above
                    # leaves the box scrolled (the dropdown opens
                    # near the bottom), so reset to the true top
                    # before the "top" shot -- otherwise top and
                    # scrolled screenshots are identical.
                    pg.evaluate("() => { document.querySelector("
                                "'.tunbox').scrollTop = 0; }")
                    pg.wait_for_timeout(200)
                    geom = pg.evaluate("""() => {
                      const box = document.querySelector('.tunbox');
                      const x = document.querySelector('#tuncloseX');
                      const xr = x.getBoundingClientRect();
                      const br = box.getBoundingClientRect();
                      return {xTop: xr.top, xRight: xr.right,
                              boxTop: br.top, boxRight: br.right,
                              scrollH: box.scrollHeight,
                              clientH: box.clientHeight,
                              scrollTop: box.scrollTop};
                    }""")
                    assert geom["scrollH"] > geom["clientH"], \
                        (state, geom, "window does not scroll -- the "
                         "sticky-X case is vacuous")
                    assert geom["scrollTop"] == 0, \
                        (state, geom, "top shot is not at the top")
                    pg.screenshot(path=os.path.join(
                        PROOF, "01-tunnel-%s-top.png" % state))
                    pg.evaluate("() => { document.querySelector("
                                "'.tunbox').scrollTop = 99999; }")
                    pg.wait_for_timeout(300)
                    bot = pg.evaluate("""() => {
                      const box = document.querySelector('.tunbox');
                      const x = document.querySelector('#tuncloseX');
                      const xr = x.getBoundingClientRect();
                      const br = box.getBoundingClientRect();
                      return {xTop: xr.top, xRight: xr.right,
                              boxTop: br.top, boxRight: br.right,
                              scrollTop: box.scrollTop};
                    }""")
                    assert bot["scrollTop"] > 0, (state, bot)
                    assert abs(bot["xTop"] - geom["xTop"]) <= 1, \
                        (state, geom, bot)
                    assert abs(bot["xRight"] - geom["xRight"]) <= 1, \
                        (state, geom, bot)
                    pg.screenshot(path=os.path.join(
                        PROOF, "02-tunnel-%s-scrolled.png" % state))
                    print("TUNX-LIVE-%s: X pinned (top %.0f, "
                          "scrolled %.0f, box top %.0f)" %
                          (state.upper(), geom["xTop"], bot["xTop"],
                           bot["boxTop"]))
                    if state == "on":
                        D._TUNNEL.stop()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_preview_buttons_live(tmp_path):
    """(4) live: French text file -> all three buttons settle;
    every button 112px wide, 40px tall, 8px gaps, white text,
    black icons, colours as the mockup -- in dark AND light."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        size = os.path.getsize(os.path.join(folder, "notes-fr.txt"))
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.route("**/api/aifileinfo*",
                         lambda route: route.fulfill(
                             status=200,
                             content_type="application/json",
                             body=json.dumps(
                                 {"ok": True, "has_text": True,
                                  "lang": "fr"})))
                pg.route("**/api/convert/options*",
                         lambda route: route.fulfill(
                             status=200,
                             content_type="application/json",
                             body=json.dumps(
                                 {"ok": True, "kind": "text",
                                  "options": [{"id": "to_pdf"}],
                                  "pages": 0})))
                pg.evaluate("() => previewFile('notes-fr.txt', %d)"
                            % size)
                pg.wait_for_selector("#previewpop.open", timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#previewacts .pvact').length === 3 && "
                    "!document.querySelector("
                    "'#previewacts .pvact[data-loading]')",
                    timeout=15000)
                m = pg.evaluate("""() => {
                  const bs = [...document.querySelectorAll(
                    '#previewacts .pvact')];
                  const btns = bs.map(b => {
                    const r = b.getBoundingClientRect();
                    const cs = getComputedStyle(b);
                    const svg = b.querySelector('svg');
                    return {label: b.textContent.trim(),
                            w: Math.round(r.width),
                            h: Math.round(r.height),
                            left: Math.round(r.left),
                            bg: cs.backgroundColor,
                            color: cs.color,
                            stroke: svg ? svg.getAttribute('stroke') : null,
                            iconW: svg ? Math.round(svg.getBoundingClientRect().width) : null,
                            gap: cs.gap};
                  });
                  return {btns,
                          gaps: [btns[1].left - (btns[0].left + btns[0].w),
                                 btns[2].left - (btns[1].left + btns[1].w)]};
                }""")
                btns = m["btns"]
                assert [b["label"] for b in btns] == [
                    "Convert", "Transcribe", "Translate"], m
                for b in btns:
                    assert b["w"] == 112, (b, m)
                    assert b["h"] == 40, (b, m)
                    assert b["iconW"] == 16, (b, m)
                    assert b["color"] == "rgb(255, 255, 255)", (b, m)
                    assert b["stroke"] == "#000000", (b, m)
                assert btns[0]["gap"] == "8px", m
                assert btns[1]["gap"] == "2px", m
                assert btns[2]["gap"] == "2px", m
                assert m["gaps"] == [8, 8], m["gaps"]
                assert btns[0]["bg"] == "rgb(245, 158, 11)", m
                assert btns[1]["bg"] == "rgb(6, 182, 212)", m
                assert btns[2]["bg"] == "rgb(139, 92, 246)", m
                pg.screenshot(path=os.path.join(
                    PROOF, "03-preview-buttons-dark.png"))
                print("PVACT-LIVE-DARK: 3x 112x40, gaps 8, white "
                      "text + black icons, colours match")
                pg.evaluate("() => document.documentElement.classList"
                            ".add('light')")
                pg.wait_for_timeout(300)
                m2 = pg.evaluate("""() => {
                  const bs = [...document.querySelectorAll(
                    '#previewacts .pvact')];
                  return bs.map(b => ({color: getComputedStyle(b).color,
                    bg: getComputedStyle(b).backgroundColor,
                    stroke: b.querySelector('svg').getAttribute('stroke')}));
                }""")
                for b in m2:
                    assert b["color"] == "rgb(255, 255, 255)", b
                    assert b["stroke"] == "#000000", b
                assert m2[0]["bg"] == "rgb(245, 158, 11)", m2
                assert m2[1]["bg"] == "rgb(6, 182, 212)", m2
                assert m2[2]["bg"] == "rgb(139, 92, 246)", m2
                pg.screenshot(path=os.path.join(
                    PROOF, "04-preview-buttons-light.png"))
                print("PVACT-LIVE-LIGHT: white text + black icons "
                      "hold in light mode too")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_load_once_live(tmp_path):
    """(4) live: the verdict fetch fires ONCE for notes-fr.txt;
    after a full page reload the preview renders all three
    buttons from cache with NO loading state and NO second
    fetch; the ✨ popup does the same; changing the file
    (size+mtime) re-detects exactly once more."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _r73_files(folder)
        path = os.path.join(folder, "notes-fr.txt")
        size = os.path.getsize(path)
        calls = {"n": 0}

        def _ai_route(route):
            calls["n"] += 1
            route.fulfill(status=200, content_type="application/json",
                          body=json.dumps(
                              {"ok": True, "has_text": True,
                               "lang": "fr"}))

        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.route("**/api/aifileinfo*", _ai_route)
                pg.route("**/api/convert/options*",
                         lambda route: route.fulfill(
                             status=200,
                             content_type="application/json",
                             body=json.dumps(
                                 {"ok": True, "kind": "text",
                                  "options": [{"id": "to_pdf"}],
                                  "pages": 0})))
                pg.evaluate("() => previewFile('notes-fr.txt', %d)"
                            % size)
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#previewacts .pvact').length === 3 && "
                    "!document.querySelector("
                    "'#previewacts .pvact[data-loading]')",
                    timeout=15000)
                assert calls["n"] == 1, calls
                stored = pg.evaluate(
                    "() => JSON.parse(localStorage.getItem("
                    "'dropit_aiverdicts') || '{}')")
                assert stored, "verdict was not persisted"
                key = [k for k in stored if k.endswith("notes-fr.txt")]
                assert len(key) == 1, stored
                assert stored[key[0]]["has_text"] is True, stored
                assert stored[key[0]]["lang"] == "fr", stored
                assert stored[key[0]]["size"] == size, stored
                print("LOAD-ONCE-1: first preview fetched once and "
                      "persisted the verdict")
                # ---- restart: full page reload ----
                pg.reload()
                pg.wait_for_function(
                    "() => typeof AUTH !== 'undefined' && AUTH.host",
                    timeout=10000)
                pg.wait_for_function(
                    "() => document.querySelector('#files') && "
                    "document.querySelector('#files').textContent"
                    ".includes('notes-fr.txt')", timeout=10000)
                # synchronous render straight from cache: three
                # real buttons, zero loading state, zero fetch
                m = pg.evaluate(
                    "() => { previewFile('notes-fr.txt', %d);"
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
                assert calls["n"] == 1, calls
                print("LOAD-ONCE-2: after reload, preview renders "
                      "from cache instantly, no fetch, no loading")
                # ---- the ✨ popup reads the same cache ----
                pg.evaluate("""() => {
                  const b = document.createElement('button');
                  document.body.appendChild(b);
                  b.style.cssText = 'position:fixed;left:100px;'
                    + 'top:100px;width:20px;height:20px';
                  openAiPopup('notes-fr.txt', b, null);
                }""")
                pg.wait_for_timeout(500)
                pop = pg.evaluate("""() => {
                  const p = document.querySelector('.aipop');
                  if(!p) return null;
                  return {n: p.querySelectorAll('button').length,
                          loading: p.querySelectorAll(
                            'button[data-loading]').length,
                          labels: [...p.querySelectorAll('button')]
                            .map(b => b.textContent.trim())};
                }""")
                assert pop is not None, "AI popup did not open"
                assert pop["loading"] == 0, pop
                assert "Transcribe" in pop["labels"], pop
                assert "Translate" in pop["labels"], pop
                assert calls["n"] == 1, calls
                pg.evaluate("() => closeAiPopup()")
                print("LOAD-ONCE-3: AI popup renders from cache, "
                      "no loading rows, no fetch")
                # ---- the file changes: re-detect exactly once ----
                with open(path, "a", encoding="utf-8") as f:
                    f.write("\nEncore une phrase en francais.")
                new_size = os.path.getsize(path)
                assert new_size != size
                pg.evaluate("() => loadFiles(true)")
                pg.wait_for_function(
                    "() => _fileMeta['notes-fr.txt'] && "
                    "_fileMeta['notes-fr.txt'].size === %d" % new_size,
                    timeout=10000)
                pg.evaluate("() => previewFile('notes-fr.txt', %d)"
                            % new_size)
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#previewacts .pvact').length === 3 && "
                    "!document.querySelector("
                    "'#previewacts .pvact[data-loading]')",
                    timeout=15000)
                assert calls["n"] == 2, calls
                print("LOAD-ONCE-4: changed file re-detected once "
                      "(fetch #%d)" % calls["n"])
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
