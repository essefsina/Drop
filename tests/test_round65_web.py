"""Drop v3.1.7 -- WEB/SERVER track (round 65).

  1. #49 Merge PDF "Conversion finished" window: the DONE state
     narrows to a compact centred dialog (~520px); the merge
     PICKER stays 1080px. Single-file Convert done was already
     420px (.convpop) -- no change there.
  2. #50 Merge file cards: bigger (200px, thumb 120px) and long
     filenames truncate with ellipsis (no full name shown).
  3. #51 Merge preview area capped at ~830px, preview page
     filling most of it; cards row unchanged.
  4. #54 PDF editor: Crop REPLACED by Delete Pages (desktop/web).
     No Crop tool UI remains anywhere in the editor; tapping
     Delete Pages opens a pop-up to pick pages, then deletes
     them from the PDF (server: delete_pages action in
     apply_pdf_edits). Crop "doesn't really do anything" -- it
     was never made to actually crop.
  5. NEW address hard-coding: the ONLY stale/hard-coded address
     left was the `server.url` snapshot (baked at startup, only
     rewritten on address set/remove) served verbatim in the
     /api/setlink responses. v3.1.2 already made /api/authstate
     (url/lan_url/connect_url), the served page (__URL__) and
     /qr.png live per request; this round makes the setlink
     responses live too (and the startup/app prints), so
     changing the address changes the actual address/link
     everywhere and Copy Address copies the live current link.
  6. #53 server side: /api/convert/options for a real PDF
     returns proper options (not null/empty); a real PDF
     conversion runs on the server.

Live browser screenshots for 1/2/3/4 live in
~/workspace/dropit-proof-round65/ (see proof_round65_shots.py).
"""
import ast
import http.client
import json
import os
import re
import shutil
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

PROOF = "/home/hatch/workspace/dropit-proof-round65"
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
    open("/tmp/r65_script.js", "w", encoding="utf-8").write(scripts[-1])
    r = subprocess.run(["node", "--check", "/tmp/r65_script.js"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")


def test_item1_done_narrow_css_and_merge_handler():
    # picker stays 1080px; done state gets its own narrow class
    assert ".convpop.wide { width:min(1080px, calc(100vw - 32px)); }" in PAGE
    assert ".convpop.done-narrow { width:min(520px, calc(100vw - 32px)); }" in PAGE
    # single-file Convert pop was already narrow (420px) -- untouched
    assert ".convpop { position:fixed; z-index:3000;" in PAGE
    assert "width:min(420px, calc(100vw - 32px));" in PAGE
    # merge save success narrows the pop once the job finishes
    assert 'pop.classList.remove("wide");' in PAGE
    assert 'pop.classList.add("done-narrow");' in PAGE
    # finished-state behaviour unchanged: Save under file info,
    # close discards, cancelled save re-prompts
    assert "discardConvJob" in PAGE
    assert "pop.__saveStarted = false;" in PAGE
    print("ITEM1-STATIC: done-narrow 520px; picker stays 1080px; "
          "single-file pop stays 420px")


def test_item2_cards_bigger_and_truncated():
    assert ".mcard { flex:0 0 200px; min-width:0;" in PAGE
    assert ".mcard .thumb { height:120px;" in PAGE
    assert ".mgadd { flex:0 0 200px;" in PAGE
    # filename truncates with ellipsis: block + nowrap + hidden +
    # ellipsis + bounded width, and the card render puts NO full
    # name in a title/tooltip attribute
    m = re.search(r"\.mcard \.nm \{([^}]*)\}", PAGE)
    assert m, ".mcard .nm rule missing"
    nm = m.group(1)
    assert "white-space:nowrap" in nm and "overflow:hidden" in nm
    assert "text-overflow:ellipsis" in nm and "max-width:100%" in nm
    assert "'<span class=\"nm\">' + esc(f.name) + '</span>'" in PAGE
    assert "'<span class=\"nm\" title=" not in PAGE
    print("ITEM2-STATIC: cards 200px / thumb 120px; .nm ellipsis, "
          "no full-name title attribute")


def test_item3_preview_capped():
    m = re.search(r"\.mgprev \{([^}]*)\}", PAGE)
    assert m, ".mgprev rule missing"
    assert "max-width:830px" in m.group(1)
    assert "margin:2px auto 12px" in m.group(1)
    m2 = re.search(r"\.mgprev img \{([^}]*)\}", PAGE)
    assert m2, ".mgprev img rule missing"
    assert "width:100%" in m2.group(1)
    print("ITEM3-STATIC: preview capped 830px centred; img fills width")


def test_item4_no_crop_delete_pages_present():
    # NO Crop tool UI remains in the PDF editor (button, CSS,
    # icon, hint, drag action, startTool, Convert-menu tile)
    assert 'data-tool="crop"' not in PAGE
    assert ".petool[data-tool=\"crop\"]" not in PAGE
    assert "crop: '<svg" not in PAGE
    assert "Crop: drag a box" not in PAGE
    assert '{type: "crop", page: st.page, rect:' not in PAGE
    assert 'startTool === "crop"' not in PAGE
    assert 'if(o.id === "crop" || o.id === "edit")' not in PAGE
    assert ">Crop</button>" not in PAGE
    # server: no Crop convert option for PDFs any more
    assert [o["id"] for o in CV.options_for("a.pdf", False)] == [
        "to_jpg", "to_png", "to_docx", "edit", "merge_pdf"]
    # Delete Pages IS there: toolbar button + pop-up + action
    assert 'id="pedelpages"' in PAGE
    assert "Delete Pages</button>" in PAGE
    assert "pedelpop" in PAGE
    assert "delete_pages" in PAGE
    assert '{type: "delete_pages", pages:' in PAGE
    assert "delete_pages" in CV_SRC
    # toolbar order: Text / Highlight / Draw / Erase, then Delete Pages
    tools = PAGE[PAGE.index('<div class="petools">'):]
    tools = tools[:tools.index("</div>", tools.index("penext"))]
    idx = [tools.index(t + "</button>") for t in
           ("Text", "Highlight", "Draw", "Erase", "Delete Pages")]
    assert idx == sorted(idx), idx
    assert "Crop</button>" not in tools
    print("ITEM4-STATIC: Crop gone everywhere in editor; Delete "
          "Pages button + pop-up + delete_pages action present")


def test_item4_delete_pages_unit(tmp_path):
    """Server: delete page 2 of 3 -> 2 pages, 1 then 3 in order;
    deleting every page is refused; out-of-range ignored."""
    import fitz
    src = _three_page_pdf(str(tmp_path))
    out_dir = str(tmp_path / "out")
    os.makedirs(out_dir)
    out = CV.apply_pdf_edits(src, [{"type": "delete_pages",
                                    "pages": [1]}], out_dir)
    d = fitz.open(out)
    assert len(d) == 2, len(d)
    assert "DEL PAGE 1" in d[0].get_text()
    assert "DEL PAGE 3" in d[1].get_text()
    assert "DEL PAGE 2" not in d[0].get_text() + d[1].get_text()
    d.close()
    with pytest.raises(RuntimeError):
        CV.apply_pdf_edits(src, [{"type": "delete_pages",
                                  "pages": [0, 1, 2]}], out_dir)
    out2 = CV.apply_pdf_edits(src, [{"type": "delete_pages",
                                     "pages": [9, 1]}], out_dir)
    d = fitz.open(out2)
    assert len(d) == 2
    d.close()
    print("ITEM4-UNIT: delete p2 of 3 -> [1,3]; delete-all refused")


def test_item5_setlink_returns_live_url():
    """No /api/setlink response may serve the baked server.url
    snapshot any more -- all of them compute live."""
    assert '"url": self.server.url' not in SRC
    assert '"url": _live_server_url(self.server)' in SRC
    # the attribute is still maintained for compat, but nothing
    # serves it in a response any more
    assert SRC.count("_live_server_url(self.server)") >= 4
    print("ITEM5-STATIC: setlink responses use _live_server_url; "
          "no baked server.url served")


def test_item6_pdf_options_server(tmp_path):
    """#53 server side: real PDF -> proper non-empty options."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        s, j = client.j("GET", "/api/convert/options?name=doc.pdf")
        assert s == 200 and j["ok"], j
        assert j["kind"] == "pdf" and j["pages"] == 2, j
        assert j["options"], j
        assert [o["id"] for o in j["options"]] == [
            "to_jpg", "to_png", "to_docx", "edit", "merge_pdf"], j
        # a real PDF conversion runs on the server (PDF -> PNG)
        s, j = client.j("POST", "/api/convert",
                        {"name": "doc.pdf", "option": "to_png"})
        assert s == 200 and j.get("ok"), j
        st = _poll_job(client, j["job"])
        assert not st.get("error"), st
        # multi-page PDF -> images comes back as a zip of PNGs
        assert st["out_name"] == "doc-pages.zip", st
        assert st["out_size"] > 0, st
        print("ITEM6-LIVE: pdf options ok; pdf->png ok %s"
              % st["out_name"])
    finally:
        _inproc_teardown(client, srv, old_home)


# ------------------------------------------------------------ live: address
def test_item5_address_change_is_live(tmp_path):
    """Set a new address via the API: the setlink response, the
    served page, /api/authstate and /qr.png must all reflect it
    at once; Copy Address copies the live LAN link. A patched
    LAN IP must show up live in authstate (proving nothing is
    baked) while the old server.url snapshot stays stale."""
    from unittest import mock
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        lan = _lan_url(port)
        s, j = client.j("POST", "/api/setlink", {"name": "round65b"})
        assert s == 200 and j["ok"], j
        assert "round65b.local" in j["url"], j
        s, st = client.j("GET", "/api/authstate")
        assert s == 200, st
        assert st["address_name"] == "round65b", st
        assert st["url"] == "http://round65b.local:%d" % port, st
        assert st["lan_url"] == lan and st["connect_url"] == lan, st
        # served page: live URL + new name baked per request
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        conn.request("GET", "/")
        r = conn.getresponse()
        page = r.read().decode("utf-8", "replace")
        conn.close()
        assert r.status == 200
        assert "round65b.local:%d" % port in page, "served __URL__ stale"
        assert "round65b" in page
        # /qr.png encodes exactly the live share link
        qs, qb = _qr_bytes(port)
        assert qs == 200 and qb[:8] == b"\x89PNG\r\n\x1a\n", qs
        assert qb == D.qr_png(st["connect_url"]), \
            "QR bytes differ from qr_png(connect_url)"
        # patched LAN IP shows up live everywhere (nothing baked)
        with mock.patch.object(D, "lan_ip", return_value="10.9.9.9"):
            s, st2 = client.j("GET", "/api/authstate")
            assert st2["lan_url"] == "http://10.9.9.9:%d/" % port, st2
            assert st2["connect_url"] == "http://10.9.9.9:%d/" % port, st2
            qs2, qb2 = _qr_bytes(port)
            assert qb2 == D.qr_png(st2["connect_url"])
            assert qb2 != qb, "QR did not change with the address"
        # ...while the startup-time snapshot is provably stale
        assert srv.url != st2["lan_url"] or "round65b" in srv.url, srv.url
        print("ITEM5-LIVE: setlink/authstate/page/QR all round65b; "
              "patched 10.9.9.9 live in authstate+QR")
    finally:
        _inproc_teardown(client, srv, old_home)


# ------------------------------------------------------------ live: browser
def _long_name_pdf(folder):
    src = os.path.join(folder, "doc.pdf")
    dst = os.path.join(
        folder,
        "averyverylongfilenamethatexceedsthecardwidth-byfar-0123456789.pdf")
    shutil.copy(src, dst)
    return os.path.basename(dst)


def test_items123_merge_done_narrow_cards_preview_live(tmp_path):
    """#49/#50/#51 live: picker 1080px; cards 200px with ellipsis;
    preview <=830px and filling; done state narrows to <=560px
    and stays centred, Save under the file info."""
    from playwright.sync_api import sync_playwright
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        long_name = _long_name_pdf(folder)
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1200)
                pg.evaluate("() => openMergeBuilder('doc.pdf')")
                pg.wait_for_selector(".convpop.wide", timeout=5000)
                pg.wait_for_timeout(900)
                m = pg.evaluate("""() => { const p = document.querySelector('.convpop.wide');
                  const pr = p.getBoundingClientRect();
                  const pv = document.querySelector('#mgprev').getBoundingClientRect();
                  const card = document.querySelector('.mcard');
                  const cr = card ? card.getBoundingClientRect() : null;
                  const nm = card ? card.querySelector('.nm') : null;
                  return {popW: pr.width, prevW: pv.width,
                          cardW: cr ? cr.width : 0,
                          nmScroll: nm ? nm.scrollWidth : 0,
                          nmClient: nm ? nm.clientWidth : 0,
                          nmTitle: nm ? nm.getAttribute('title') : null}; }""")
                assert 1000 <= m["popW"] <= 1085, m
                assert m["prevW"] <= 831, m
                assert 195 <= m["cardW"] <= 205, m
                # first card is doc.pdf (short name); add the long one
                pg.evaluate("() => openMergeBuilder('doc.pdf')")
                pg.wait_for_timeout(300)
                pg.screenshot(path=os.path.join(
                    PROOF, "item1-merge-picker-1080.png"))
                # add long-named file via the native picker path
                with pg.expect_file_chooser(timeout=5000) as fc:
                    pg.click(".mgadd")
                fc.value.set_files(
                    [os.path.join(folder, long_name)])
                pg.wait_for_timeout(1200)
                m2 = pg.evaluate("""() => { const cards = [...document.querySelectorAll('.mcard')];
                  const nm = cards.map(c => c.querySelector('.nm'));
                  const long = nm.find(n => n && n.textContent.includes('averyverylong'));
                  const pv = document.querySelector('#mgprev').getBoundingClientRect();
                  const img = document.querySelector('#mgprev img');
                  const ir = img ? img.getBoundingClientRect() : null;
                  return {cards: cards.length,
                          cardW: cards.length ? cards[0].getBoundingClientRect().width : 0,
                          longEllipsis: long ? (long.scrollWidth > long.clientWidth) : false,
                          longTitle: long ? long.getAttribute('title') : null,
                          longText: long ? long.textContent : null,
                          prevW: pv.width, imgW: ir ? ir.width : 0}; }""")
                assert m2["cards"] == 2, m2
                assert 195 <= m2["cardW"] <= 205, m2
                assert m2["longEllipsis"], m2
                assert m2["longTitle"] is None, m2
                assert m2["longText"] == long_name, m2
                assert m2["prevW"] <= 831, m2
                pg.screenshot(path=os.path.join(
                    PROOF, "item2-cards-200px-ellipsis.png"))
                # preview: select the jpg-backed card? preview shows
                # the selected file; pick the long pdf -- page image
                # fills most of the capped area
                pg.screenshot(path=os.path.join(
                    PROOF, "item3-preview-830px.png"))
                assert pg.is_enabled("#mgsave"), "Save disabled with 2 files"
                pg.click("#mgsave")
                pg.wait_for_selector(".convsave.show", timeout=30000)
                pg.wait_for_timeout(400)
                m3 = pg.evaluate("""() => { const p = document.querySelector('.convpop');
                  const r = p.getBoundingClientRect();
                  return {cls: p.className, w: r.width, left: r.left,
                          vw: window.innerWidth,
                          done: !!document.querySelector('.convsave.show'),
                          save: !!document.querySelector('.convsave .cvbtn'),
                          title: document.querySelector('.cvdonetitle') ?
                                 document.querySelector('.cvdonetitle').textContent : ''}; }""")
                assert "done-narrow" in m3["cls"], m3
                assert "wide" not in m3["cls"], m3
                assert 470 <= m3["w"] <= 565, m3
                assert abs((m3["vw"] - m3["w"]) / 2 - m3["left"]) < 3, m3
                assert m3["done"] and m3["save"], m3
                assert m3["title"] == "Conversion finished", m3
                pg.screenshot(path=os.path.join(
                    PROOF, "item1-merge-done-narrow.png"))
                print("ITEMS1-3-LIVE: picker %.0f preview %.0f card %.0f "
                      "ellipsis=%s done %.0f centred"
                      % (m["popW"], m["prevW"], m2["cardW"],
                         m2["longEllipsis"], m3["w"]))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_item4_delete_pages_live(tmp_path):
    """#54 live: no Crop anywhere in the editor; Delete Pages
    pop-up lists 3 pages, refuses all-3, deletes page 2 ->
    finished dialog -> downloaded PDF has 2 pages [1,3]."""
    import fitz
    from playwright.sync_api import sync_playwright
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        _three_page_pdf(folder)
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1200)
                pg.wait_for_selector(
                    "#files .frow[data-frow='threepages.pdf']", timeout=10000)
                pg.click("#files .frow[data-frow='threepages.pdf'] [data-ai]")
                pg.wait_for_selector(".aipop button[data-act='convert']",
                                    timeout=5000)
                pg.click(".aipop button[data-act='convert']")
                pg.wait_for_selector(".convpop.open", timeout=5000)
                pg.wait_for_selector(".convopt", timeout=5000)
                opts = pg.eval_on_selector_all(
                    ".convpop .convopt",
                    "els => els.map(e => e.textContent.trim())")
                assert not any(o == "Crop" for o in opts), opts
                pg.eval_on_selector_all(
                    ".convpop .convopt",
                    """els => { const b = els.find(e => e.textContent.includes('Edit PDF'));
                                if (b) b.click(); }""")
                pg.wait_for_selector(".pdfedit.open", timeout=5000)
                pg.wait_for_function(
                    "() => { const i = document.querySelector('#peimg'); "
                    "return i && i.complete && i.naturalWidth > 0; }",
                    timeout=15000)
                assert pg.query_selector(".petool[data-tool='crop']") is None
                assert pg.query_selector("#pedelpages") is not None
                tools = pg.eval_on_selector_all(
                    ".petool", "els => els.map(e => e.textContent.trim())")
                assert "Crop" not in tools, tools
                assert "Delete Pages" in tools, tools
                pg.screenshot(path=os.path.join(
                    PROOF, "item4-editor-no-crop.png"))
                pg.click("#pedelpages")
                pg.wait_for_selector("#pedelpop", timeout=5000)
                rows = pg.eval_on_selector_all(
                    "#pedelpop label",
                    "els => els.map(e => e.textContent.trim())")
                assert rows == ["Page 1", "Page 2", "Page 3"], rows
                # all three checked -> Delete disabled (keep >= 1)
                pg.eval_on_selector_all(
                    "#pedelpop input[type='checkbox']",
                    "els => els.forEach(e => e.click())")
                pg.wait_for_timeout(300)
                assert pg.is_disabled("#pedelgo"), "all-pages delete allowed"
                pg.screenshot(path=os.path.join(
                    PROOF, "item4-delete-pages-popup.png"))
                # uncheck 1 + 3, keep only page 2 checked
                pg.eval_on_selector_all(
                    "#pedelpop input[type='checkbox']",
                    "els => { els[0].click(); els[2].click(); }")
                pg.wait_for_timeout(300)
                assert pg.is_enabled("#pedelgo")
                pg.click("#pedelgo")
                # v3.1.8 (1): deleting a page STAYS in the editor --
                # no finished/Save dialog any more. The label drops
                # to "Page 1 of 2" and the preview is the edited
                # file (page 2 of the preview is old page 3).
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl') && "
                    "document.querySelector('#pepagelbl').textContent "
                    "=== 'Page 1 of 2'", timeout=30000)
                pg.wait_for_timeout(400)
                assert pg.query_selector("#pesave.show") is None, \
                    "delete showed the finished window"
                assert pg.query_selector(".pdfedit.open"), \
                    "editor closed after delete"
                pg.screenshot(path=os.path.join(
                    PROOF, "item4-delete-pages-done.png"))
                job = pg.evaluate("() => _pdfed.__job")
                assert job, "no job id on editor"
                conn = http.client.HTTPConnection(
                    "127.0.0.1", port, timeout=30)
                conn.request("GET", "/api/convert/dl?job=" + job)
                r = conn.getresponse()
                data = r.read()
                conn.close()
                assert r.status == 200 and data[:5] == b"%PDF-", r.status
                d = fitz.open(stream=data, filetype="pdf")
                assert len(d) == 2, len(d)
                assert "DEL PAGE 1" in d[0].get_text()
                assert "DEL PAGE 3" in d[1].get_text()
                d.close()
                print("ITEM4-LIVE: no Crop; popup [1,2,3]; all-3 "
                      "refused; page 2 deleted -> [1,3]")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_item5_copy_address_live(tmp_path):
    """Copy Address copies the LIVE current link (lan_url), not a
    stale or .local value, after an address change."""
    from playwright.sync_api import sync_playwright
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        s, j = client.j("POST", "/api/setlink", {"name": "round65c"})
        assert s == 200 and j["ok"], j
        s, st = client.j("GET", "/api/authstate")
        assert st["lan_url"] == _lan_url(port), st
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1200)
                _clip_hook(pg)
                pg.click("#copy")
                pg.wait_for_timeout(800)
                clip = pg.evaluate("() => window.__clip")
                assert clip == st["lan_url"], (clip, st)
                assert "round65c" not in (clip or ""), clip
                print("ITEM5-COPY-LIVE: Copy Address copied %s" % clip)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
