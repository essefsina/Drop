"""v3.1.5 regression: the Merge PDF flow must NOT show the PDF edit
tools (Text / Highlight / Crop / Draw / Erase + "Edit the selected
PDF") -- removed at Essef's word Nov 16, 2026, reversing the v3.1.4
"edit while merging" request. The STANDALONE single-PDF editor
keeps all five tools exactly as they are.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))

from test_convert_round61 import _live_server, _inproc_teardown  # noqa: E402
from test_link_round46 import _pc_page  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round63"
os.makedirs(PROOF, exist_ok=True)


def _pw():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"
    from playwright.sync_api import sync_playwright
    return sync_playwright()


def test_merge_flow_has_no_edit_tools(tmp_path):
    """Merge builder (Sparkle -> Convert -> Merge to PDF, 2 files):
    no #mgtools row, no .petool buttons, no 'Edit the selected PDF'
    text anywhere in the builder."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        with _pw() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.wait_for_timeout(1500)
                pg.wait_for_selector("#files .frow[data-frow='photo.jpg']",
                                    timeout=10000)
                pg.click("#files .frow[data-frow='photo.jpg'] [data-ai]")
                pg.wait_for_selector(".aipop button[data-act='convert']",
                                     timeout=5000)
                pg.click(".aipop button[data-act='convert']")
                pg.wait_for_selector(".convpop.open", timeout=5000)
                pg.wait_for_selector(".convopt", timeout=5000)
                pg.click(".convopt:has-text('Merge to PDF')")
                pg.wait_for_selector(".convpop.wide.open", timeout=5000)
                pg.wait_for_selector(".mcard", timeout=5000)
                # v3.1.5 (B): the checkbox list is gone -- the
                # native file picker is a hidden <input type=file>
                # on web. Feed it the second fixture directly.
                assert pg.query_selector("#mglist") is None
                assert pg.query_selector("#mgfile") is not None
                pg.set_input_files("#mgfile",
                                  [os.path.join(folder, "photo2.png")])
                pg.wait_for_selector(".mcard >> nth=1", timeout=5000)
                assert pg.query_selector("#mgtools") is None, \
                    "#mgtools row still present in the merge builder"
                assert pg.query_selector(".convpop.wide .petool") is None, \
                    "edit tool button still present in the merge builder"
                assert "Edit the selected PDF" not in pg.inner_text(".convpop.wide"), \
                    "'Edit the selected PDF' label still in the merge builder"
                assert pg.is_disabled("#mgsave") is False
                pg.screenshot(path=os.path.join(
                    PROOF, "01-merge-no-tools.png"), full_page=True)
                print("MERGE-NO-TOOLS: builder shows cards+preview+Save, "
                      "no Text/Highlight/Crop/Draw/Erase row")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_standalone_editor_keeps_all_tools(tmp_path):
    """Standalone Edit PDF (Sparkle -> Convert -> Edit PDF on doc.pdf):
    all five tools still present and visible."""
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
                labels = pg.eval_on_selector_all(
                    ".pdfedit .petool[data-tool]",
                    "els => els.map(e => e.textContent.trim())")
                assert labels == ["Text", "Highlight", "Crop", "Draw",
                                  "Erase"], labels
                pg.screenshot(path=os.path.join(
                    PROOF, "02-editor-tools-kept.png"), full_page=True)
                print("EDITOR-TOOLS-KEPT: %s" % (labels,))
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
