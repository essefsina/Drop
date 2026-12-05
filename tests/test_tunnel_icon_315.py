"""v3.1.5 (E): the tunnel arch icon in the Set Up Your Addresses
card must be BIGGER (24px inside the 36px button) while keeping
proportions correct -- square viewBox, preserveAspectRatio, even
padding. Only the icon size changes; nothing else in the card
moves.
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


def test_tunnel_icon_bigger(tmp_path):
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser, pg = _pc_page(pw, port, 1280, 800)
            try:
                pg.click("#menubtn")
                pg.wait_for_selector("#sidebar.open, #sidebar", timeout=5000)
                pg.wait_for_timeout(600)
                m = pg.evaluate("""() => {
                  const btn = document.querySelector('#sblock');
                  const svg = btn ? btn.querySelector('svg') : null;
                  if(!svg) return null;
                  const r = svg.getBoundingClientRect();
                  const b = btn.getBoundingClientRect();
                  return {svgW: Math.round(r.width), svgH: Math.round(r.height),
                    btnW: Math.round(b.width), btnH: Math.round(b.height),
                    viewBox: svg.getAttribute('viewBox'),
                    preserve: svg.getAttribute('preserveAspectRatio')};
                }""")
                assert m is not None, "no #sblock svg found"
                assert m["svgW"] == 24 and m["svgH"] == 24, m
                assert m["btnW"] == 36 and m["btnH"] == 36, m
                assert m["viewBox"] and " " in m["viewBox"], m
                pg.screenshot(path="%s/07-tunnel-icon.png" % PROOF)
                print("TUNNEL-ICON: %s" % m)
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
