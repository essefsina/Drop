"""Drop v3.1.6 -- WEB/SERVER track (round 64).

  1. Merge PDF window: "Drag the cards..." + "pick at least 2..."
     texts gone, "Choose files..." bar gone; a "+" tile (rounded
     border, "choose files to merge (minimum 2)") beside the cards
     opens the native picker (same v3.1.5 staging flow).
  2. Tunneling Setup window: renamed; Current Address first (own
     per-address colour); Address Security second (Locked/Unlocked
     + clickable lock button mirroring the pill); "Change it from
     Address Setup."; copy icon beside the QR.
  3. Menu tunnel card readable in light mode (link + note).
  4. Translate: model cached in memory after first load (both
     NLLB and opus-mt paths) -- first translate loads, second
     (different text) is fast with no reload; log line proves it.
  5. Conversion-done window: save-location question + suggestion
     gone; Save sits directly under the file info.
  7a. Convert 403s carry reason=download_permission_off so a
     client can tell "permission off" from "no convert support".

Live browser screenshots for 1/2/3/5 live in
~/workspace/dropit-proof-round64/ (see proof_round64_shots.py).
"""
import ast
import json
import os
import re
import subprocess
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dropit as D  # noqa: E402
import dropit_mt as MT  # noqa: E402
from test_convert_round61 import _fixtures, _live_server  # noqa: E402
from test_link_folders import Client, _flip_role  # noqa: E402
from test_link_round15 import _open_guest  # noqa: E402
from test_tunnel_round60 import _inproc_server, _inproc_teardown  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round64"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
MT_SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit_mt.py"),
              encoding="utf-8").read()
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


# ------------------------------------------------------------ static
def test_version_is_3_1_6():
    assert D.VERSION == "3.1.6", D.VERSION


def test_page_valid():
    """Interpreted PAGE: last script node --check clean, zero lone
    surrogates, UTF-8 clean (AGENTS.md guardrail)."""
    page = _page_scripts()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    open("/tmp/r64_script.js", "w", encoding="utf-8").write(scripts[-1])
    r = subprocess.run(["node", "--check", "/tmp/r64_script.js"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")


def test_item1_merge_texts_gone_plus_tile_present():
    for gone in ("Drag the cards to choose the page order",
                 "PDF, JPG, PNG or Word — pick at least 2 from your device",
                 ">Choose files…</button>"):
        assert gone not in PAGE, gone
    assert "choose files to merge (minimum 2)" in PAGE
    assert 'class="mgadd"' in PAGE or "mgadd" in PAGE
    assert "pickMergeFiles" in PAGE
    assert "#mgpick" not in PAGE and "mgpicker" not in PAGE
    # tile CSS: rounded border, same footprint as a card
    # (v3.1.7 #50: cards + tile are 200px now, was 160px)
    assert ".mgadd { flex:0 0 200px" in PAGE
    assert "border:2px dashed #277ff0; border-radius:10px" in PAGE
    # kept: drag reorder, per-card remove, order badges, staging
    assert "dragstart" in PAGE and 'class="rm"' in PAGE
    assert "/api/convert/stage" in PAGE
    print("ITEM1-STATIC: removed texts absent; + tile + staging present")


def test_item2_tunnel_window_redesign():
    assert "Tunneling Setup" in PAGE
    assert "Set Up Tunneling" not in PAGE
    assert "Address Security" in PAGE
    assert "Change it from Address Setup." in PAGE
    assert "Change it in Set Up Your Addresses." not in PAGE
    assert 'id="tunsecbtn"' in PAGE and 'id="tunsecval"' in PAGE
    assert 'id="tunqrcopy"' in PAGE and 'id="tunqr"' in PAGE
    # order inside the tunnel window HTML: Current Address first,
    # Address Security second, Folder after
    win = PAGE[PAGE.index('<div class="tunwrap"'):]
    win = win[:win.index('<div class="tunpopwrap"')]
    i_cur = win.index('id="tuncur"')
    i_sec = win.index("Address Security")
    i_fol = win.index('id="tunfolder"')
    assert i_cur < i_sec < i_fol, (i_cur, i_sec, i_fol)
    # Current Address uses the pill's colour helpers
    assert "addressColorForKey(key)" in PAGE
    assert "addressTextColorForKey(key)" in PAGE
    # lock button mirrors the pill: same handler + same animation
    assert "onLockIcon()" in PAGE
    assert '"#linklock", "#tunsecbtn"' in PAGE
    assert "paintTunSecurity" in PAGE and "paintTunCur" in PAGE
    # old Address row gone
    assert 'id="tunaddr"' not in PAGE
    print("ITEM2-STATIC: rename + order + security + QR copy present")


def test_item3_menu_tunnel_card_light_mode():
    assert "html.light #sidebar .tunnelrow .turl { color:#0369a1; }" in PAGE
    assert "html.light #sidebar .tunnelrow .tnote { color:#475569; }" in PAGE
    # dark mode untouched: near-white link + pale note still there
    assert "#sidebar .tunnelrow .turl { flex:1 1 auto; min-width:0; font-size:13px; font-weight:600; color:#f1f5f9;" in PAGE
    assert "#sidebar .tunnelrow .tnote { font-size:12px; color:#94a3b8;" in PAGE
    print("ITEM3-STATIC: light-mode link/note overrides present")


def test_item5_conversion_done_no_save_question():
    for gone in ("Where do you want to save it?",
                 "Suggested: the same folder as the original file"):
        assert gone not in PAGE, gone
    # Save button still wired in wireConvSave, directly under file info
    m = re.search(r"function wireConvSave\(pop, job, outName, srcName\)\{(.*?)\n\}",
                  PAGE, re.S)
    assert m, "wireConvSave not found"
    body = m.group(1)
    assert "cvbtn" in body and ">Save</button>" in body
    assert "<p>" not in body  # no question/suggestion paragraphs left
    assert "discardConvJob" in PAGE  # close still discards the job
    print("ITEM5-STATIC: save question gone; Save button kept")


def test_item7a_reason_field_present():
    assert SRC.count('"reason": "download_permission_off"') == 7, \
        SRC.count('"reason": "download_permission_off"')
    assert '{"ok": False, "error": "no_permission", "reason": "download_permission_off"}' in SRC
    print("ITEM7a-STATIC: reason field on all 7 convert 403s")


def test_item4_translate_cache_and_logging():
    # Both cached loaders keep the model in module-global _sessions
    # and log the one-time load (Transcribe's equivalent: dropit_ai
    # module-global _sess/_tok, _ocr, _indra + transcribe_cache.json).
    assert '_sessions.get("nllb")' in MT_SRC
    assert '_sessions.get(pair)' in MT_SRC
    assert "[dropit_mt] NLLB model loaded" in MT_SRC
    assert "[dropit_mt] opus-mt %s-en model loaded" in MT_SRC
    print("ITEM4-STATIC: both loaders cache in _sessions + log once")


# ------------------------------------------------------------ live: 7a
def test_item7a_convert_guest_perm_off_vs_on(tmp_path):
    """(i) host on 3.1.6: options 200. (ii) guest, download_files
    OFF: options + convert both 403 no_permission with
    reason=download_permission_off. (iii) guest, ON: options 200.
    Permission enforcement itself is unchanged (still 403)."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        # (i) host
        s, j = client.j("GET", "/api/convert/options?name=photo.jpg")
        assert s == 200 and j["ok"] and j["options"], j
        # guest session on the open address
        guest = _open_guest(port, "tunhome")
        _flip_role(os.path.join(str(tmp_path), "home"),
                   guest.cookies["drop_sess"], "guest")
        # host turns download_files OFF for the address
        s, j = client.j("POST", "/api/permissions",
                        {"permissions": {"download_files": False}})
        assert s == 200 and j["permissions"]["download_files"] is False, j
        # (ii) guest, permission OFF
        s, j = guest.j("GET", "/api/convert/options?name=photo.jpg")
        assert s == 403 and j.get("error") == "no_permission", (s, j)
        assert j.get("reason") == "download_permission_off", j
        s, j = guest.j("POST", "/api/convert",
                       {"name": "photo.jpg", "option": "to_png"})
        assert s == 403 and j.get("error") == "no_permission", (s, j)
        assert j.get("reason") == "download_permission_off", j
        # (iii) guest, permission ON
        s, j = client.j("POST", "/api/permissions",
                        {"permissions": {"download_files": True}})
        assert s == 200 and j["permissions"]["download_files"] is True, j
        s, j = guest.j("GET", "/api/convert/options?name=photo.jpg")
        assert s == 200 and j["ok"] and j["options"], j
        print("ITEM7a-LIVE: host 200; guest OFF -> 403 no_permission + "
              "reason=download_permission_off (options + convert); "
              "guest ON -> 200")
    finally:
        _inproc_teardown(client, srv, old_home)


# ------------------------------------------------------------ live: 4
def _seed_mt_models(home):
    """Seed the tmp data dir with the real on-disk opus-mt es pair
    (copied from the sandbox data dir) under BOTH its own name
    and the NLLB pack name. The NLLB-named copies make
    _ensure_nllb see complete files and skip the ~907 MB
    download; _NllbMT then fails fast (no eng_Latn token in the
    es tokenizer), so the call exercises the real opus-mt
    fallback path end to end. Small files are copied, the two
    ~55 MB .onnx files are symlinked."""
    import shutil
    real = "/home/hatch/.config/DropIt/mt_models/es"
    assert os.path.isdir(real), "sandbox es pair missing: " + real
    root = os.path.join(str(home), ".config", "DropIt", "mt_models")
    for dirname in ("es", "nllb-200-distilled-600M"):
        d = os.path.join(root, dirname)
        os.makedirs(d, exist_ok=True)
        for fn in os.listdir(real):
            src = os.path.join(real, fn)
            dst = os.path.join(d, fn)
            if os.path.exists(dst):
                continue
            if fn.endswith(".onnx"):
                os.symlink(src, dst)
            else:
                shutil.copyfile(src, dst)
    return root


def test_item4_translate_loads_once_live(tmp_path):
    """First /api/aitranslate loads the model (seconds), second
    translate of DIFFERENT text is fast with no reload: same
    cached session object, one opus-mt construction, and the
    one-time load line in the log. NLLB path cache is proven by
    construction-count (probe_mt.py) since the 907 MB pack is
    not on disk in the sandbox."""
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        _seed_mt_models(os.path.join(str(tmp_path), "home"))
        status, auth = client.j("POST", "/api/setlink", {"name": "tunhome"})
        assert status == 200 and auth["ok"], auth
        MT._sessions.clear()
        t0 = time.time()
        s1, r1 = client.j("POST", "/api/aitranslate",
                          {"text": "Hola, ¿cómo estás? Hoy hace muy buen "
                                   "tiempo y quiero ir al parque."})
        t1 = time.time() - t0
        assert s1 == 200 and r1.get("ok"), (s1, r1)
        assert "park" in r1["text"].lower(), r1
        assert "es" in MT._sessions, list(MT._sessions.keys())
        first_obj = MT._sessions["es"]
        t0 = time.time()
        s2, r2 = client.j("POST", "/api/aitranslate",
                          {"text": "Gracias por tu ayuda, el libro es muy "
                                   "interesante y la casa es grande."})
        t2 = time.time() - t0
        assert s2 == 200 and r2.get("ok"), (s2, r2)
        assert "book" in r2["text"].lower(), r2
        assert MT._sessions.get("es") is first_obj, "model reloaded!"
        assert t2 < t1, (t1, t2)
        # v3.1.6 negative cache: the broken NLLB pack's failed
        # construction is remembered, so a repeat attempt fails
        # fast instead of re-loading the tokenizer + ONNX sessions.
        assert "nllb" in MT._failed_sigs, MT._failed_sigs
        t0 = time.time()
        with pytest.raises(RuntimeError):
            MT._get_nllb_mt(os.path.join(str(tmp_path), "home",
                                         ".config", "DropIt"))
        t_fail = time.time() - t0
        assert t_fail < 1.0, t_fail
        with open(os.path.join(PROOF, "item4-translate-timings.txt"),
                  "w", encoding="utf-8") as f:
            f.write("first translate (model load): %.2fs -> %r\n"
                    % (t1, r1.get("text")))
            f.write("second translate (different text, cached): %.2fs -> %r\n"
                    % (t2, r2.get("text")))
            f.write("sessions after both calls: %s\n"
                    % sorted(MT._sessions.keys()))
            f.write("same _PairMT object both calls: True\n")
            f.write("repeat failed NLLB construction attempt: %.3fs "
                    "(fast-fail, no reload; first attempt took ~2s)\n"
                    % t_fail)
            f.write("note: NLLB pack (907 MB) not on disk in sandbox; "
                    "NLLB cache proven by construction count (1 build "
                    "for 2 _get_nllb_mt calls) in probe_mt.py; live HTTP "
                    "proves the opus-mt fallback path end to end.\n")
        print("ITEM4-LIVE: call1 %.2fs (load) call2 %.2fs (cached, "
              "same object)" % (t1, t2))
    finally:
        _inproc_teardown(client, srv, old_home)
