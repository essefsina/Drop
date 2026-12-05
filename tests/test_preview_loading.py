"""v3.1.5 (preview immediate-render): the preview action row must
render IMMEDIATELY when a preview opens -- Convert enabled at
once, Transcribe/Translate as disabled loading buttons (own
colour + icon + spinner inside) -- and resolve once the shared
/api/aifileinfo fetch returns. Same for the Sparkle popup's
Convert row.

The verdict fetch is artificially slowed with CDP network latency
so the loading window is observable even on localhost.
doc.pdf has English text, so the resolved state is: Transcribe
enabled, Translate hidden (English), Convert enabled.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from test_convert_round61 import _live_server, _inproc_teardown  # noqa: E402
from test_link_round46 import _pc_page  # noqa: E402

PROOF = "/home/hatch/workspace/dropit-proof-round63"
os.makedirs(PROOF, exist_ok=True)
# _live_server swaps HOME to a tmp dir; Playwright must still find
# its browsers under the real HOME.
os.environ["PLAYWRIGHT_BROWSERS_PATH"] = "/home/hatch/.cache/ms-playwright"


def _slow_network(pg, latency_ms=1200):
    """CDP latency on every request from now on -- the verdict
    fetch then takes ~2x latency, so the loading window is
    observable. (A route handler that time.sleep()s blocks the
    sync API's own thread, so the sample taken "during" the
    delay actually lands after it -- CDP throttling does not
    have that problem.)"""
    cdp = pg.context.new_cdp_session(pg)
    cdp.send("Network.enable")
    cdp.send("Network.emulateNetworkConditions", {
        "offline": False, "latency": latency_ms,
        "downloadThroughput": -1, "uploadThroughput": -1})
    return cdp


def _acts_state(pg):
    return pg.evaluate("""() => {
      const row = document.querySelector('#previewacts');
      if(!row) return null;
      const grab = (sel) => {
        const b = row.querySelector(sel);
        if(!b) return null;
        return {disabled: b.disabled, loading: !!b.querySelector('.aiload'),
                label: b.textContent.trim()};
      };
      return {visible: row.offsetParent !== null,
        convert: grab('.pvact.convert'),
        transcribe: grab('.pvact.transcribe'),
        translate: grab('.pvact.translate')};
    }""")


def test_preview_actions_render_immediately_then_resolve(tmp_path):
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                _slow_network(pg, 1200)
                pg.click("#files .frow[data-frow='doc.pdf'] .fname")
                pg.wait_for_selector("#previewacts", timeout=5000)
                pg.wait_for_timeout(400)
                state = _acts_state(pg)
                assert state["visible"], state
                # Convert enabled at once (no verdict needed).
                assert state["convert"] and not state["convert"]["disabled"], state
                # Transcribe/Translate present as disabled loading buttons.
                assert state["transcribe"] and state["transcribe"]["disabled"] \
                    and state["transcribe"]["loading"], state
                assert state["translate"] and state["translate"]["disabled"] \
                    and state["translate"]["loading"], state
                pg.screenshot(path="%s/03-preview-loading.png" % PROOF)
                print("PREVIEW-LOADING: %s" % state)
                # Wait for the delayed verdict to resolve.
                pg.wait_for_function(
                    "() => { const b = document.querySelector("
                    "'#previewacts .pvact.transcribe');"
                    " return b && !b.disabled; }", timeout=20000)
                pg.wait_for_timeout(300)
                state = _acts_state(pg)
                assert state["transcribe"] and not state["transcribe"]["disabled"], state
                # English text -> Translate hidden; Convert stays.
                assert state["translate"] is None, state
                assert state["convert"] and not state["convert"]["disabled"], state
                # No close button re-added.
                assert pg.evaluate(
                    "() => !document.querySelector('#previewclose')"
                    " && !document.querySelector('#previewclose2')")
                pg.screenshot(path="%s/04-preview-resolved.png" % PROOF)
                print("PREVIEW-RESOLVED: %s" % state)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


def test_sparkle_convert_row_loads_immediately(tmp_path):
    """Sparkle popup: the Convert row appears at once in a loading
    state (client-side convKind is non-empty for doc.pdf) and
    resolves to a real Convert button once /api/convert/options
    answers."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                _slow_network(pg, 1200)
                pg.click("#files .frow[data-frow='doc.pdf'] [data-ai]")
                pg.wait_for_selector(".aipop", timeout=5000)
                pg.wait_for_timeout(400)
                state = pg.evaluate("""() => {
                  const rows = [...document.querySelectorAll('.aipop button')];
                  return rows.map(b => ({t: b.textContent.trim(),
                    loading: !!b.querySelector('.aiload'),
                    disabled: b.disabled}));
                }""")
                conv = [r for r in state if "Convert" in r["t"]]
                assert conv, state
                assert conv[0]["loading"], state
                pg.screenshot(path="%s/05-sparkle-convert-loading.png" % PROOF)
                pg.wait_for_function(
                    "() => { const b = [...document.querySelectorAll("
                    "'.aipop button')].find(x => x.textContent.includes('Convert'));"
                    " return b && !b.querySelector('.aiload'); }", timeout=20000)
                pg.wait_for_timeout(300)
                state = pg.evaluate("""() => {
                  const rows = [...document.querySelectorAll('.aipop button')];
                  return rows.map(b => ({t: b.textContent.trim(),
                    loading: !!b.querySelector('.aiload'),
                    disabled: b.disabled}));
                }""")
                conv = [r for r in state if "Convert" in r["t"]]
                assert conv and not conv[0]["loading"], state
                pg.screenshot(path="%s/06-sparkle-convert-resolved.png" % PROOF)
                print("SPARKLE-CONVERT: loading then resolved")
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
