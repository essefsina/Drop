"""Drop v3.1.11 -- WEB/DESKTOP track (round 69).

  1. D PDF EDITOR LAYOUT, refined like Essef's reference images:
     toolbar strip [Text to add...] [Save edit] [4 colour dots]
     [B] [I] [font] [size] on one row, all the same height;
     page/zoom block: Prev / Page X of N / Next on top, Zoom - /
     100% / Zoom + below, columns aligned (Zoom + directly below
     Next); Undo/Redo on row 2 right under Erase and Edit Pages;
     ALL toolbar buttons strictly the same size (132x36).
  2. BOLD (and italic) work on ALL fonts in the SAVED PDF:
     the server font map resolves each face to its real
     bold/italic file, aliases display names (Serif, Mono,
     Courier New), and never silently embeds the regular face
     under a "-Bold"/"-Italic" name.
  3. AUTO-SAVE text edits: click anywhere outside the text or
     press ESC saves the updated text. ESC means SAVE -- never
     discard, never close without saving. Save edit stays.
  4. ERASER unchanged (tap deletes ONE stroke at a time; no
     drag-erase / cursor / thickness) PLUS highlights: tapping
     a highlight deletes that highlight. Hint text updated.
  5. NAME LINK MUST ACTUALLY OPEN (top priority): _mdns_serve
     now MULTICASTS responses to 224.0.0.251:5353 per RFC 6762
     (unicast only for QU-bit queries), TTL 255, group joined
     on the LAN interface, unsolicited announcements on start /
     rename, name re-read per query.
  6. QR BUTTON: the Tunneling Setup QR is a real 30x30 button
     now -- the SAME size as the blue copy button beside it --
     pointer cursor, opens the big tunnel-QR pop-up; same for
     the timer pill's QR button and the tunnel-on pop-up's QR.
  7. EDIT PAGES replaces Delete Pages (purple, edit icon): a
     Merge-style page grid -- delete (at least one page stays),
     add pictures/PDFs (pictures become pages, a PDF's pages get
     added in), reorder by dragging; a multi-page PDF animates
     open a sub-view of its pages, each deletable/reorderable.
     Server: rebuild_pages action (PyMuPDF insert/delete/move,
     text stays real text); the old delete_pages server action
     and undo support keep working under the new UI.

SANDBOX LIMITS, stated honestly: the sandbox blocks ALL UDP
sends (every sendto -> EPERM), so no real multicast packet can
reach the responder here -- item 5 is proven by (a) the real
server binding UDP :5353, (b) the REAL _mdns_serve loop driven
with a stubbed transport (only the socket is stubbed; the
loop, the per-query name re-read, the multicast destination,
the QU-bit branch and the announcement are all real code),
and (c) _mdns_reply / _mdns_announce_packet unit cases. The
on-the-wire exchange with a real Windows resolver, and the
name link actually opening in Edge on Essef's PC, still need
his on-device confirmation. Android Chrome cannot resolve
.local at all (platform limit) -- the QR (LAN IP URL) stays
the opener that works there.
"""
import ast
import http.client
import json
import os
import queue
import re
import socket
import struct
import subprocess
import sys
import urllib.parse
import threading
import time
from types import SimpleNamespace
from unittest import mock

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dropit as D  # noqa: E402
import dropit_convert as CV  # noqa: E402
from test_convert_round61 import _fixtures  # noqa: E402
from test_tunnel_round58 import STUB_URL, _write_stub  # noqa: E402
from test_tunnel_round60 import (  # noqa: E402
    _clip_hook, _inproc_server, _inproc_teardown, _lan_url, _qr_bytes)

PROOF = "/home/hatch/workspace/dropit-proof-round69"
os.makedirs(PROOF, exist_ok=True)
SRC = open(os.path.join(os.path.dirname(__file__), "..", "dropit.py"),
           encoding="utf-8").read()
CV_SRC = open(os.path.join(os.path.dirname(__file__), "..",
                          "dropit_convert.py"), encoding="utf-8").read()
PAGE = D.PAGE

_CHROME = os.path.expanduser(
    "~/.cache/ms-playwright/chromium-1248/chrome-linux64/chrome")


def _launch(pw, **kw):
    args = list(kw.pop("args", []) or [])
    args.append("--no-proxy-server")
    kw["args"] = args
    if os.path.isfile(_CHROME):
        return pw.chromium.launch(executable_path=_CHROME, **kw)
    return pw.chromium.launch(**kw)


def _interpreted_page():
    tree = ast.parse(SRC)
    for node in ast.walk(tree):
        if (isinstance(node, ast.Assign) and len(node.targets) == 1
                and getattr(node.targets[0], "id", "") == "PAGE"):
            return node.value.value
    raise AssertionError("PAGE assignment not found")


def _udp_bound_on(port):
    want = ":%04X" % port
    try:
        for line in open("/proc/net/udp").read().splitlines()[1:]:
            parts = line.split()
            if len(parts) >= 2 and parts[1].endswith(want):
                return True
    except OSError:
        pass
    return False


def _mdns_query_bytes(name, qtype, qclass=1):
    qname = b"".join(bytes([len(l)]) + l.encode()
                     for l in name.split(".")) + b"\x00"
    return (struct.pack(">HHHHHH", 0x1234, 0, 1, 0, 0, 0) + qname
            + struct.pack(">HH", qtype, qclass))


def _parse_mdns(resp):
    """-> (qdcount, [(rtype, rdata), ...]) answer records."""
    qd = (resp[4] << 8) | resp[5]
    an = (resp[6] << 8) | resp[7]
    off = 12
    for _ in range(qd):
        while True:
            ln = resp[off]
            if ln == 0:
                off += 1
                break
            if ln & 0xC0 == 0xC0:
                off += 2
                break
            off += 1 + ln
        off += 4
    recs = []
    for _ in range(an):
        if resp[off] & 0xC0 == 0xC0:
            off += 2
        else:
            while resp[off] != 0:
                off += 1 + resp[off]
            off += 1
        rtype = (resp[off] << 8) | resp[off + 1]
        rdlen = (resp[off + 8] << 8) | resp[off + 9]
        rdata = resp[off + 10:off + 10 + rdlen]
        off += 10 + rdlen
        recs.append((rtype, rdata))
    return qd, recs


class _GatedUdp:
    """Stand-in UDP socket for driving the REAL _mdns_serve
    loop: the test feeds queries one at a time and reads the
    replies _mdns_serve sends. Only the transport is stubbed
    (the sandbox blocks every UDP sendto with EPERM); the loop,
    the per-query name re-read, the multicast destination and
    the QU-bit branch are all real. setsockopt calls are
    recorded so the test can prove the group join / TTL /
    multicast interface."""

    def __init__(self):
        self.sent = []
        self.sets = []
        self._q = queue.Queue()

    def setsockopt(self, *a):
        self.sets.append(a)

    def bind(self, *a):
        pass

    def recvfrom(self, n):
        item = self._q.get()
        if item is None:
            raise SystemExit("script exhausted")
        # v3.1.18 (7): the queued item carries its SOURCE
        # address -- the production loop branches on the source
        # PORT (RFC 6762 section 6.7: a query from a port other
        # than 5353 is a legacy unicast querier and gets a
        # unicast reply), so the stub must model it. Default is
        # the old fixed ephemeral source.
        return item

    def sendto(self, data, addr):
        self.sent.append((data, addr))

    def feed(self, data, addr=("192.0.2.99", 54321)):
        self._q.put((data, addr))

    def stop(self):
        self._q.put(None)


def _make_pdf(folder, name, pages, prefix):
    import fitz
    doc = fitz.open()
    for i in range(pages):
        p = doc.new_page(width=612, height=792)
        p.insert_text((72, 100), "%s %d" % (prefix, i + 1),
                      fontsize=20, fontname="helv")
    doc.save(os.path.join(folder, name))
    doc.close()
    return os.path.join(folder, name)


def _make_png(path, color=(200, 30, 30), size=(400, 300)):
    from PIL import Image
    Image.new("RGB", size, color).save(path)
    return path


# ---------------------------------------------------------------- static

def test_version_is_3_1_11():
    assert D.VERSION == "3.1.11", D.VERSION
    assert 'VERSION = "3.1.11"' in SRC
    print("VERSION: 3.1.11")


def test_page_valid():
    """Interpreted PAGE: scripts node-check, zero lone
    surrogates, UTF-8 encodes (AGENTS.md guardrail)."""
    page = _interpreted_page()
    scripts = re.findall(r"<script>(.*?)</script>", page, re.S)
    assert scripts
    for i, s in enumerate(scripts):
        open("/tmp/r69_script_%d.js" % i, "w",
             encoding="utf-8").write(s)
        r = subprocess.run(["node", "--check",
                            "/tmp/r69_script_%d.js" % i],
                           capture_output=True, text=True)
        assert r.returncode == 0, r.stderr[:500]
    assert not [c for c in page if 0xD800 <= ord(c) <= 0xDFFF]
    page.encode("utf-8")
    print("PAGE-VALID: %d script blocks node-clean, no surrogates"
          % len(scripts))


# ---------------------------------------------------------------- fonts (2)

def test_fonts_bold_italic_all_faces():
    """Item 2, server proof: save a PDF with bold / italic /
    bold+italic text in EVERY font and check the EMBEDDED font
    (span flags + embedded face name) -- the web preview faking
    bold via fontWeight is not proof. All 12 faces must carry
    the bold bit (16) / italic bit (2) when asked, and the
    regular face when not."""
    import fitz
    base = "/tmp/r69_base.pdf"
    doc = fitz.open()
    doc.new_page(width=612, height=792)
    doc.save(base)
    doc.close()
    fonts = ["helv", "ti", "cour", "arial", "tnr", "georgia",
             "verdana", "trebuchet", "serif", "mono",
             "Courier New", "Times New Roman"]
    got = []
    for font in fonts:
        for bold, ital in [(False, False), (True, False),
                           (False, True), (True, True)]:
            acts = [{"type": "text", "page": 0, "x": 72, "y": 100,
                     "text": "T", "size": 14, "color": "#000000",
                     "bold": bold, "italic": ital, "font": font}]
            out = CV.apply_pdf_edits(base, acts, "/tmp")
            d = fitz.open(out)
            spans = d[0].get_text("dict")["blocks"][0]["lines"][0]["spans"]
            s = spans[0]
            d.close()
            os.remove(out)
            flags = s["flags"]
            assert bool(flags & 16) == bold, (font, bold, ital, s)
            assert bool(flags & 2) == ital, (font, bold, ital, s)
            if bold:
                assert "Bold" in s["font"], (font, s)
            if ital:
                assert ("Italic" in s["font"]
                        or "Oblique" in s["font"]), (font, s)
            got.append("%s b%d i%d -> %s" % (font, bold, ital, s["font"]))
    print("FONTS: %d combos ok:\n  %s" % (len(got), "\n  ".join(got)))
    # aliases resolve to the right family, not Helvetica
    assert CV._text_font("serif", True, False)[0] in (
        "TimesNewRoman-Bold", "tibo")
    assert CV._text_font("mono", True, False)[0] == "cobo"
    assert CV._text_font("Courier New", False, True)[0] == "coit"
    # a host with NO styled file at all must still render bold /
    # italic: with the file search forced to miss, the map falls
    # back to the Base-14 bold/italic face -- never the regular
    # face under a "-Bold" name (the v3.1.10 bug).
    with mock.patch.object(CV, "_find_font_file",
                           return_value=None):
        assert CV._text_font("georgia", True, False) == ("tibo", None)
        assert CV._text_font("georgia", False, True) == ("tiit", None)
        assert CV._text_font("verdana", True, True) == ("hebi", None)
        assert CV._text_font("arial", True, False) == ("hebo", None)


# ------------------------------------------------------- rebuild_pages (7)

def test_rebuild_pages_server():
    """Item 7, server proof: delete + reorder + add PDF pages
    + add a picture page, in one rebuild; text added on the
    rebuilt numbering lands on the right page; an empty rebuild
    is refused; the old delete_pages action still works; a
    delete_pages in the same list as a rebuild is subsumed."""
    import fitz
    _make_pdf("/tmp", "r69_base4.pdf", 4, "ORIG")
    _make_pdf("/tmp", "r69_staged.pdf", 2, "STAGED")
    _make_png("/tmp/r69_pic.png")
    resolver = {"stage:tok1:staged.pdf": "/tmp/r69_staged.pdf",
                "stage:tok1:pic.png": "/tmp/r69_pic.png"}.get
    acts = [{"type": "rebuild_pages", "pages": [
                {"src": "orig", "page": 2},
                {"src": "stage", "name": "stage:tok1:staged.pdf",
                 "page": 1},
                {"src": "orig", "page": 0},
                {"src": "stage", "name": "stage:tok1:pic.png",
                 "page": 0},
                {"src": "stage", "name": "stage:tok1:staged.pdf",
                 "page": 0}]},
            {"type": "text", "page": 0, "x": 72, "y": 200,
             "text": "NOTE1", "size": 14, "color": "#000000",
             "bold": True, "italic": False, "font": "arial"},
            {"type": "delete_pages", "pages": [0]}]
    out = CV.apply_pdf_edits("/tmp/r69_base4.pdf", acts, "/tmp",
                             stage_resolver=resolver)
    d = fitz.open(out)
    texts = [p.get_text().strip().replace("\n", " | ") for p in d]
    assert len(d) == 5, texts
    assert texts[0].startswith("ORIG 3") and "NOTE1" in texts[0], texts
    assert texts[1].startswith("STAGED 2"), texts
    assert texts[2].startswith("ORIG 1"), texts
    assert texts[3] == "", texts  # the picture page
    assert texts[4].startswith("STAGED 1"), texts
    # the picture page is really an image page, sized to fit
    assert d[3].rect.width <= 596 and d[3].rect.height <= 843
    assert d[3].get_images(), "picture page has no image"
    # text stayed real text, bold face embedded
    note = [s for b in d[0].get_text("dict")["blocks"]
            for l in b.get("lines", [])
            for s in l["spans"] if s["text"].strip() == "NOTE1"]
    assert note and note[0]["flags"] & 16, note
    d.close()
    os.remove(out)
    with pytest.raises(RuntimeError):
        CV.apply_pdf_edits("/tmp/r69_base4.pdf",
                           [{"type": "rebuild_pages", "pages": []}],
                           "/tmp", stage_resolver=resolver)
    out2 = CV.apply_pdf_edits(
        "/tmp/r69_base4.pdf",
        [{"type": "delete_pages", "pages": [1, 3]}], "/tmp")
    d2 = fitz.open(out2)
    assert len(d2) == 2
    assert "ORIG 1" in d2[0].get_text()
    assert "ORIG 3" in d2[1].get_text()
    d2.close()
    os.remove(out2)
    print("REBUILD: 5pp reorder+delete+add ok; empty refused; "
          "delete_pages still works; rebuild subsumes delete_pages")


def test_set_pages_apk_alias():
    """Coordinator fix (v3.1.11 integration): the APK sends
    {"type":"set_pages","pages":[{"orig":N} |
    {"file":"stage:<tok>:<f>","page":j}]} while the web editor
    sends rebuild_pages. The server must accept the APK shape
    as an alias and rebuild identically -- orig + staged PDF
    page + staged picture, text still real text."""
    import fitz
    _make_pdf("/tmp", "r69_base3.pdf", 3, "ORIG")
    _make_pdf("/tmp", "r69_staged2.pdf", 2, "ADDED")
    _make_png("/tmp/r69_pic2.png")
    resolver = {"stage:tok:doc.pdf": "/tmp/r69_staged2.pdf",
                "stage:tok:pic.png": "/tmp/r69_pic2.png"}.get
    acts = [{"type": "set_pages", "pages": [
                {"orig": 2},
                {"file": "stage:tok:pic.png"},
                {"file": "stage:tok:doc.pdf", "page": 0},
                {"orig": 0}]}]
    out = CV.apply_pdf_edits("/tmp/r69_base3.pdf", acts, "/tmp",
                             stage_resolver=resolver)
    d = fitz.open(out)
    texts = [p.get_text().strip() for p in d]
    assert len(d) == 4, texts
    assert texts[0].startswith("ORIG 3"), texts
    assert texts[1] == "", texts  # the picture page
    assert d[1].get_images(), "picture page has no image"
    assert texts[2].startswith("ADDED 1"), texts
    assert texts[3].startswith("ORIG 1"), texts
    d.close()
    os.remove(out)
    print("SET_PAGES: APK wire format rebuilds identically to "
          "rebuild_pages (4pp, text real)")


# --------------------------------------------- pdfinfo + stage endpoints (7)

def test_pdfinfo_and_stage_endpoints(tmp_path):
    """Item 7, HTTP proof: /api/convert/stage stages a PDF and
    an image; /api/convert/pdfinfo reports kind + page count;
    /api/convert/pdfpage renders a staged PDF page;
    /api/convert/stagefile serves the staged image."""
    from test_link_round2 import _raw  # noqa
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r69stage"})
        assert status == 200 and auth["ok"], auth
        import io
        import fitz
        doc = fitz.open()
        for i in range(2):
            p = doc.new_page(width=612, height=792)
            p.insert_text((72, 100), "STAGE %d" % (i + 1), fontsize=20)
        pdf_bytes = doc.tobytes()
        doc.close()
        from PIL import Image
        buf = io.BytesIO()
        Image.new("RGB", (300, 200), (30, 120, 200)).save(buf, "PNG")
        png_bytes = buf.getvalue()
        boundary = "----r69boundary"
        body = b""
        for fn, data, ct in [("two.pdf", pdf_bytes, "application/pdf"),
                             ("pic.png", png_bytes, "image/png")]:
            body += ("--%s\r\nContent-Disposition: form-data; "
                     "name=\"file\"; filename=\"%s\"\r\n"
                     "Content-Type: %s\r\n\r\n" % (boundary, fn, ct)
                     ).encode() + data + b"\r\n"
        body += ("--%s--\r\n" % boundary).encode()
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        conn.request("POST", "/api/convert/stage", body,
                     {"Content-Type":
                      "multipart/form-data; boundary=" + boundary})
        r = conn.getresponse()
        j = json.loads(r.read())
        conn.close()
        assert r.status == 200 and j["ok"], j
        staged = {s["name"]: s["staged"] for s in j["staged"]}
        assert staged["two.pdf"].startswith("stage:"), staged
        status, info = client.j(
            "GET", "/api/convert/pdfinfo?name=" +
            urllib.parse.quote(
                staged["two.pdf"]))
        assert status == 200 and info["ok"], info
        assert info["kind"] == "pdf" and info["pages"] == 2, info
        status, info2 = client.j(
            "GET", "/api/convert/pdfinfo?name=" +
            urllib.parse.quote(
                staged["pic.png"]))
        assert status == 200 and info2["ok"], info2
        assert info2["kind"] == "image" and info2["pages"] == 1, info2
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=15)
        conn.request("GET", "/api/convert/pdfpage?name=" +
                     urllib.parse.quote(
                         staged["two.pdf"]) + "&page=1")
        r = conn.getresponse()
        assert r.status == 200 and r.getheader("Content-Type") == \
            "image/png", r.status
        assert len(r.read()) > 1000
        conn.request("GET", "/api/convert/stagefile?name=" +
                     urllib.parse.quote(
                         staged["pic.png"]))
        r = conn.getresponse()
        assert r.status == 200 and r.read() == png_bytes, r.status
        conn.close()
        print("PDFINFO/STAGE: staged pdf 2pp + image 1pp; pdfpage "
              "renders staged page; stagefile serves image")
    finally:
        _inproc_teardown(client, srv, old_home)


# ---------------------------------------------------------------- mDNS (5)

def test_mdns_reply_unit():
    """Item 5, unit proof: A + SRV + ANY answers, wrong name
    silent, case-insensitive match, correct TTLs, and the
    QU-bit detector (unicast only when the bit is set)."""
    lan = D.lan_ip()
    a = D._mdns_reply(_mdns_query_bytes("r69home.local", 1),
                      b"r69home.local", lan, 8123)
    assert a is not None
    qd, recs = _parse_mdns(a)
    assert qd == 1 and len(recs) == 1 and recs[0][0] == 1
    assert recs[0][1] == socket.inet_aton(lan), recs
    srv = D._mdns_reply(_mdns_query_bytes("r69home.local", 33),
                        b"r69home.local", lan, 8123)
    qd, recs = _parse_mdns(srv)
    assert len(recs) == 1 and recs[0][0] == 33
    assert struct.unpack(">H", recs[0][1][4:6])[0] == 8123, recs
    anyr = D._mdns_reply(_mdns_query_bytes("r69home.local", 255),
                         b"r69home.local", lan, 8123)
    qd, recs = _parse_mdns(anyr)
    assert sorted(t for t, _ in recs) == [1, 33], recs
    assert D._mdns_reply(_mdns_query_bytes("other.local", 1),
                         b"r69home.local", lan, 8123) is None
    assert D._mdns_reply(_mdns_query_bytes("R69HOME.LOCAL", 1),
                         b"r69home.local", lan, 8123) is not None
    # flags 0x8400 (QR+AA), TTL 120 on every record
    assert anyr[2:4] == b"\x84\x00", anyr[:4]
    assert D._mdns_query_wants_unicast(
        _mdns_query_bytes("r69home.local", 1, qclass=0x8001)) is True
    assert D._mdns_query_wants_unicast(
        _mdns_query_bytes("r69home.local", 1, qclass=1)) is False
    # announcement packet: no question, A + SRV, full names
    pkt = D._mdns_announce_packet(b"r69home.local", lan, 8123)
    qd, recs = _parse_mdns(pkt)
    assert qd == 0 and sorted(t for t, _ in recs) == [1, 33], recs
    assert recs[0][1] == socket.inet_aton(lan)
    print("MDNS-UNIT: A/SRV/ANY/case/QU-bit/announce ok")


def test_mdns_multicast_response(tmp_path):
    """Item 5, loop proof with a stubbed transport (the sandbox
    blocks every real UDP sendto with EPERM): the REAL
    _mdns_serve loop (a) joins 224.0.0.251 on the LAN interface
    with TTL 255, (b) announces A+SRV on start, (c) MULTICASTS
    its reply to 224.0.0.251:5353 for a plain multicast query,
    (d) UNICASTS back to the querier only for a QU-bit query,
    (e) re-reads server.address_name per query, so a rename is
    live at once and the old name goes silent. Plus: the real
    server process holds UDP :5353 after boot."""
    from types import SimpleNamespace
    client, base, port, srv, old_home = _inproc_server(tmp_path)
    try:
        lan = D.lan_ip()
        status, j = client.j("POST", "/api/setlink",
                             {"name": "r69home"})
        assert status == 200 and j["ok"], j
        assert _udp_bound_on(5353), \
            "no UDP socket bound to :5353 after server boot"
        fake = SimpleNamespace(address_name="r69home",
                               server_address=("0.0.0.0", port))
        gated = _GatedUdp()
        real_socket = socket.socket
        real_select = D.select.select

        def _factory(*a, **k):
            if (a[:3] == (socket.AF_INET, socket.SOCK_DGRAM,
                          socket.IPPROTO_UDP)):
                return gated
            return real_socket(*a, **k)

        def _fake_select(rlist, wlist, xlist, timeout=0):
            if rlist and isinstance(rlist[0], _GatedUdp):
                return ([rlist[0]] if not rlist[0]._q.empty()
                        else [], [], [])
            return real_select(rlist, wlist, xlist, timeout)

        th = threading.Thread(target=D._mdns_serve, args=(fake,),
                              daemon=True)
        with mock.patch.object(D.socket, "socket",
                               side_effect=_factory), \
                mock.patch.object(D.select, "select",
                                  side_effect=_fake_select):
            th.start()
            deadline = time.time() + 5
            while len(gated.sent) < 1 and time.time() < deadline:
                time.sleep(0.1)
            assert gated.sent, "no announcement sent on start"
            pkt, dest = gated.sent[0]
            assert dest == ("224.0.0.251", 5353), dest
            qd, recs = _parse_mdns(pkt)
            assert qd == 0 and sorted(t for t, _ in recs) == [1, 33]
            # socket setup: TTL 255, multicast out the LAN iface,
            # group joined on the LAN iface (not INADDR_ANY)
            import socket as _s
            assert (_s.IPPROTO_IP, _s.IP_MULTICAST_TTL, 255) in \
                gated.sets, gated.sets
            assert (_s.IPPROTO_IP, _s.IP_MULTICAST_IF,
                    _s.inet_aton(lan)) in gated.sets, gated.sets
            mreqs = [a for a in gated.sets
                     if a[1] == _s.IP_ADD_MEMBERSHIP]
            assert mreqs and mreqs[0][2] == struct.pack(
                "4s4s", _s.inet_aton("224.0.0.251"),
                _s.inet_aton(lan)), mreqs
            # (c) plain multicast query -> MULTICAST reply.
            # v3.1.18 (7): a REAL multicast querier sends FROM
            # port 5353 -- the feed carries that source port
            # explicitly, because a query from any other port
            # is a legacy unicast querier (RFC 6762 section
            # 6.7) and gets a unicast reply instead.
            n0 = len(gated.sent)
            gated.feed(_mdns_query_bytes("r69home.local", 255),
                       ("192.0.2.99", 5353))
            deadline = time.time() + 5
            while len(gated.sent) <= n0 and time.time() < deadline:
                time.sleep(0.1)
            assert len(gated.sent) > n0, "no reply to QM query"
            resp, dest = gated.sent[-1]
            assert dest == ("224.0.0.251", 5353), dest
            qd, recs = _parse_mdns(resp)
            assert sorted(t for t, _ in recs) == [1, 33], recs
            assert recs[0][1] == socket.inet_aton(lan)
            # (d) QU-bit query -> UNICAST reply to the querier
            n1 = len(gated.sent)
            gated.feed(_mdns_query_bytes("r69home.local", 1,
                                         qclass=0x8001))
            deadline = time.time() + 5
            while len(gated.sent) <= n1 and time.time() < deadline:
                time.sleep(0.1)
            assert len(gated.sent) > n1, "no reply to QU query"
            resp, dest = gated.sent[-1]
            assert dest == ("192.0.2.99", 54321), dest
            # (e) rename: new name answers, old name silent
            fake.address_name = "r69second"
            n2 = len(gated.sent)
            gated.feed(_mdns_query_bytes("r69second.local", 1))
            deadline = time.time() + 5
            while len(gated.sent) <= n2 and time.time() < deadline:
                time.sleep(0.1)
            assert len(gated.sent) > n2, "renamed name silent"
            n3 = len(gated.sent)
            gated.feed(_mdns_query_bytes("r69home.local", 1))
            time.sleep(1.0)
            assert len(gated.sent) == n3, \
                "old name still answered after rename"
            gated.stop()
        print("MDNS-LOOP: announce + multicast QM reply + unicast "
              "QU reply + rename-follows ok; live :5353 bound")
    finally:
        _inproc_teardown(client, srv, old_home)


# ------------------------------------------------------- layout static (1/4/7)

def test_editor_layout_static():
    """Items 1/4/7, static proof: Edit Pages (purple, edit
    icon) replaces Delete Pages; the toolbar is two grids
    (tools 5 cols, Undo col 4 / Redo col 5 row 2; page/zoom
    3 cols with Zoom + row 2 col 3 directly below Next row 1
    col 3); the text strip is one row [field][Save edit][4
    dots][B][I][font][size] at one height; the eraser hint
    covers highlights and no drag-erase/cursor/thickness
    language exists; every .petool is 132x36."""
    assert 'id="peeditpages"' in PAGE
    assert ".petool#peeditpages { background:#7c3aed;" in PAGE
    assert 'id="pedelpages"' not in PAGE
    assert ">Delete Pages</button>" not in PAGE
    assert ".petoolsgrid { display:grid; grid-template-columns:repeat(5, 132px);" in PAGE
    assert ".petoolsgrid #peundo { grid-column:4; grid-row:2; }" in PAGE
    assert ".petoolsgrid #peredo { grid-column:5; grid-row:2; }" in PAGE
    assert ".pepagezoom { display:grid; grid-template-columns:repeat(3, 132px);" in PAGE
    assert ".pepagezoom #penext { grid-column:3; grid-row:1; }" in PAGE
    assert ".pepagezoom #pezoomin { grid-column:3; grid-row:2; }" in PAGE
    assert ".pepagezoom #pezoomout { grid-column:1; grid-row:2; }" in PAGE
    assert 'id="petextadd" type="button">Save edit</button>' in PAGE
    assert 'textContent = "Save edit"' in PAGE
    assert 'textContent = "Add"' not in PAGE
    # v3.1.12 item 8: the font dropdown is exactly the 7
    # canonical fonts (CANONICAL_FONTS.md) -- "Serif"/"Mono"
    # generics and "Times" are gone from the picker (server
    # aliases still resolve them for pre-3.1.12 actions).
    assert '<option value="helv">Helvetica</option>' in PAGE
    assert '<option value="arial">Arial</option>' in PAGE
    assert '<option value="tnr">Times New Roman</option>' in PAGE
    assert '<option value="georgia">Georgia</option>' in PAGE
    assert '<option value="verdana">Verdana</option>' in PAGE
    assert '<option value="trebuchet">Trebuchet MS</option>' in PAGE
    assert '<option value="cour">Courier New</option>' in PAGE
    assert '<option value="ti">' not in PAGE
    assert '<option value="serif">' not in PAGE
    assert '<option value="mono">' not in PAGE
    assert ".peopt #petextin { flex:1 1 100px;" in PAGE
    assert ".peopt #petextfont { width:150px; height:36px;" in PAGE
    assert ".peopt #petextsize { width:70px; height:36px;" in PAGE
    assert ".pechip.pefmt { width:36px; height:36px;" in PAGE
    assert "Tap a drawn stroke or a highlight to erase it" in PAGE
    assert "Tap a drawn stroke to erase it &mdash; one stroke at a time" not in PAGE
    # eraser: the cancelled real-eraser plan must not exist as
    # implementation -- no eraser thickness / width / cursor
    # state, no dot group for erase. (The code comment
    # documents the cancellation by name; that is not an
    # implementation.)
    ed_js = PAGE[PAGE.index("function openPdfEditor"):]
    assert "eraseWidth" not in ed_js
    assert "eraserWidth" not in ed_js
    assert "eraseThickness" not in ed_js
    assert 'data-group="erase"' not in PAGE
    assert "eraserCursor" not in ed_js
    assert "function saveTextEdit()" in PAGE
    assert 'e.key !== "Escape"' in PAGE
    assert "openEditPagesPop" in PAGE and "rebuild_pages" in PAGE
    assert "peeditpop" in PAGE and "peesubgrid" in PAGE
    assert '"/api/convert/stage"' in PAGE
    assert '"/api/convert/pdfinfo?name="' in PAGE
    assert ".petool { display:inline-flex" in PAGE
    assert "width:132px; height:36px;" in PAGE
    print("LAYOUT-STATIC: Edit Pages purple; grids placed; "
          "text strip one row; eraser hint + no real-eraser; "
          "auto-save + rebuild wiring present")


def test_qr_static():
    """Item 6, static proof: the Tunneling Setup QR is a
    button (#tunqrbtn2) the same size as the copy button,
    both wired to the same big-QR pop-up opener; the timer
    pill QR and the tunnel-on pop-up QR open it too."""
    assert 'id="tunqrbtn2"' in PAGE
    assert ".tunbox h4 .tunqrbtn2 { flex:none; width:30px; height:30px;" in PAGE
    assert ".tunbox h4 .tunqrcopy { flex:none; width:30px; height:30px;" in PAGE
    assert "function openTunQrPop()" in PAGE
    assert '_tunQrBtn2' in PAGE and 'openTunQrPop();' in PAGE
    assert '_tunPopQr' in PAGE
    assert ".tunpopqr { display:block; width:140px; height:140px;" in PAGE
    assert "cursor:pointer; }" in PAGE
    print("QR-STATIC: tunqrbtn2 30x30 == tunqrcopy 30x30; all "
          "three QR surfaces open the big-QR pop-up")


# ---------------------------------------------------------------- live (1/3/4/7)

def _open_editor(pg, port):
    pg.goto("http://127.0.0.1:%d/" % port)
    pg.wait_for_timeout(1500)
    pg.wait_for_selector(
        "#files .frow[data-frow='fourpages.pdf']", timeout=10000)
    pg.click("#files .frow[data-frow='fourpages.pdf'] [data-ai]")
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


def _canvas_box(pg):
    return pg.evaluate(
        "() => { const r = document.querySelector('#pecv')"
        ".getBoundingClientRect(); return {x: r.x, y: r.y, "
        "w: r.width, h: r.height}; }")


def test_editor_live(tmp_path):
    """Items 1/3/4/7, live browser: layout measurements (all
    .petool 132x36; Undo under Erase, Redo under Edit Pages;
    Zoom + directly below Next; text strip one row, same
    mid-line); text add + click-outside auto-save + ESC
    auto-save; eraser deletes a highlight (stroke untouched);
    Edit Pages: delete, add a 2-page PDF + a picture, sub-view
    delete, drag-free reorder via the move buttons, Done, then
    Apply & Save -- the downloaded PDF has the new order with
    the text annotation remapped to its page."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    from pathlib import Path
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r69edit"})
        assert status == 200 and auth["ok"], auth
        folder = os.path.join(str(base), "r69edit")
        os.makedirs(folder, exist_ok=True)
        _fixtures(folder)
        _make_pdf(folder, "fourpages.pdf", 4, "EDIT PAGE")
        added_pdf = _make_pdf(str(tmp_path), "added.pdf", 2, "ADDED")
        pic = _make_png(str(tmp_path / "pic.png"))
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = _launch(pw)
            try:
                ctx = browser.new_context(
                    viewport={"width": 1280, "height": 900})
                pg = ctx.new_page()
                _open_editor(pg, port)
                # ---- item 1: layout measurements
                sizes = pg.evaluate(
                    "() => [...document.querySelectorAll('.petool')]"
                    ".map(b => { const r = b.getBoundingClientRect(); "
                    "return Math.round(r.width) + 'x' + "
                    "Math.round(r.height); })")
                assert len(set(sizes)) == 1 and sizes[0] == "132x36", \
                    sizes
                geom = pg.evaluate("""() => {
                  const r = s => { const e = document.querySelector(s);
                    const b = e.getBoundingClientRect();
                    return {x: b.x, y: b.y, w: b.width, h: b.height,
                            top: b.top, bottom: b.bottom,
                            mid: b.top + b.height / 2}; };
                  return {erase: r('.petool[data-tool="erase"]'),
                          editp: r('#peeditpages'),
                          undo: r('#peundo'), redo: r('#peredo'),
                          prev: r('#peprev'), next: r('#penext'),
                          zout: r('#pezoomout'), zin: r('#pezoomin'),
                          zlbl: r('#pezoomlbl'), plbl: r('#pepagelbl')};
                }""")
                assert geom["undo"]["top"] >= geom["erase"]["bottom"] - 1
                assert abs(geom["undo"]["x"] - geom["erase"]["x"]) <= 1
                assert abs(geom["redo"]["x"] - geom["editp"]["x"]) <= 1
                assert geom["redo"]["top"] >= geom["editp"]["bottom"] - 1
                assert geom["zin"]["top"] >= geom["next"]["bottom"] - 1
                assert abs(geom["zin"]["x"] - geom["next"]["x"]) <= 1
                assert abs(geom["zout"]["x"] - geom["prev"]["x"]) <= 1
                # the two middle-column labels are centred in the
                # same column: their CENTRES align (their left
                # edges differ because "Page 1 of 4" is wider
                # than "100%")
                assert abs((geom["zlbl"]["x"] + geom["zlbl"]["w"] / 2) -
                           (geom["plbl"]["x"] + geom["plbl"]["w"] / 2)) <= 1
                strip = pg.evaluate("""() => {
                  const r = s => { const e = document.querySelector(s);
                    const b = e.getBoundingClientRect();
                    return {top: b.top, h: b.height,
                            mid: b.top + b.height / 2}; };
                  return {field: r('#petextin'), add: r('#petextadd'),
                          dot: r('.pedots[data-group="text"] .pedot'),
                          b: r('#petextbold'), i: r('#petextitalic'),
                          font: r('#petextfont'),
                          size: r('#petextsize')};
                }""")
                mids = [v["mid"] for v in strip.values()]
                assert max(mids) - min(mids) <= 1.5, strip
                for k in ("field", "add", "b", "i", "font", "size"):
                    assert strip[k]["h"] == 36, (k, strip[k])
                assert pg.inner_text("#petextadd") == "Save edit"
                assert pg.inner_text("#peeditpages") == "Edit Pages"
                pg.screenshot(path=os.path.join(
                    PROOF, "01-editor-layout.png"))
                # ---- item 3: add text, click-outside auto-saves
                box = _canvas_box(pg)
                pg.mouse.click(box["x"] + box["w"] * 0.5,
                               box["y"] + box["h"] * 0.3)
                pg.wait_for_timeout(300)
                pg.fill("#petextin", "AUTO-ONE")
                pg.mouse.click(box["x"] + box["w"] * 0.2,
                               box["y"] + box["h"] * 0.8)
                pg.wait_for_selector(".peannot", timeout=5000)
                assert pg.inner_text(".peannot") == "AUTO-ONE"
                assert "1 change" in pg.inner_text("#pestat")
                # ---- item 3: ESC auto-saves an edit (never discards)
                pg.click(".peannot")
                pg.wait_for_timeout(300)
                pg.fill("#petextin", "AUTO-ONE-EDITED")
                pg.keyboard.press("Escape")
                pg.wait_for_timeout(400)
                assert pg.inner_text(".peannot") == "AUTO-ONE-EDITED"
                assert "1 change" in pg.inner_text("#pestat")
                assert pg.query_selector(".pdfedit.open"), \
                    "ESC closed the editor (must only save)"
                pg.screenshot(path=os.path.join(
                    PROOF, "02-autosave.png"))
                # ---- item 4: eraser deletes a HIGHLIGHT, one tap
                pg.click(".petool[data-tool='highlight']")
                pg.wait_for_timeout(300)
                box = _canvas_box(pg)
                pg.mouse.move(box["x"] + box["w"] * 0.2,
                              box["y"] + box["h"] * 0.2)
                pg.mouse.down()
                pg.mouse.move(box["x"] + box["w"] * 0.8,
                              box["y"] + box["h"] * 0.25, steps=8)
                pg.mouse.up()
                pg.wait_for_timeout(300)
                assert "2 change" in pg.inner_text("#pestat")
                pg.click(".petool[data-tool='erase']")
                pg.wait_for_timeout(300)
                box = _canvas_box(pg)
                pg.mouse.click(box["x"] + box["w"] * 0.5,
                               box["y"] + box["h"] * 0.22)
                pg.wait_for_timeout(400)
                assert "1 change" in pg.inner_text("#pestat"), \
                    pg.inner_text("#pestat")
                assert pg.query_selector(".peannot"), \
                    "eraser took the text too"
                pg.screenshot(path=os.path.join(
                    PROOF, "03-eraser-highlight.png"))
                # ---- item 7: Edit Pages
                pg.click("#peeditpages")
                pg.wait_for_selector("#peeditpop", timeout=5000)
                assert len(pg.query_selector_all(
                    "#peegrid > .peeunit > .peecard")) == 4
                pg.screenshot(path=os.path.join(
                    PROOF, "04-editpages.png"))
                # delete orig page 2
                pg.locator("#peegrid > .peeunit > .peecard").nth(1).locator(
                    ".peedel").click()
                pg.wait_for_timeout(400)
                assert len(pg.query_selector_all(
                    "#peegrid > .peeunit > .peecard")) == 3
                # add a 2-page PDF + a picture: grid grows live
                pg.set_input_files("#peeaddin", [added_pdf, pic])
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#peegrid > .peeunit > .peecard').length === 5",
                    timeout=15000)
                assert pg.locator(".peecard.peefilecard").count() == 1
                assert "2 pages" in pg.inner_text(
                    ".peecard.peefilecard .peelbl")
                pg.screenshot(path=os.path.join(
                    PROOF, "05-editpages-added.png"))
                # sub-view: click the file card, delete one page
                pg.locator(".peecard.peefilecard").click()
                pg.wait_for_selector(".peesubgrid", timeout=5000)
                assert len(pg.query_selector_all(
                    ".peesubgrid .peecard")) == 2
                pg.screenshot(path=os.path.join(
                    PROOF, "06-editpages-subview.png"))
                pg.locator(".peesubgrid .peecard").first.locator(
                    ".peedel").click()
                pg.wait_for_timeout(400)
                assert pg.query_selector(".peesubgrid") is None
                assert len(pg.query_selector_all(
                    "#peegrid > .peeunit > .peecard")) == 5
                # reorder: move the first card down one. Orig page 2
                # was deleted above, so the card that comes first
                # after moving Page 1 down is Page 3.
                first_before = pg.locator(
                    "#peegrid > .peeunit > .peecard").first.locator(
                        ".peelbl").inner_text()
                assert first_before.startswith("Page 1"), first_before
                pg.locator("#peegrid > .peeunit > .peecard").first.locator(
                    ".peemv button").nth(1).click()
                pg.wait_for_timeout(400)
                first_after = pg.locator(
                    "#peegrid > .peeunit > .peecard").first.locator(
                        ".peelbl").inner_text()
                assert first_after.startswith("Page 3"), first_after
                # Cancel restores, then redo the same moves quickly
                pg.click("#peecancel")
                pg.wait_for_timeout(800)
                assert pg.inner_text("#pepagelbl") == "Page 1 of 4"
                pg.click("#peeditpages")
                pg.wait_for_selector("#peeditpop", timeout=5000)
                pg.locator("#peegrid > .peeunit > .peecard").nth(1).locator(
                    ".peedel").click()
                pg.wait_for_timeout(300)
                pg.set_input_files("#peeaddin", [added_pdf, pic])
                pg.wait_for_function(
                    "() => document.querySelectorAll("
                    "'#peegrid > .peeunit > .peecard').length === 5",
                    timeout=15000)
                pg.locator(".peecard.peefilecard").click()
                pg.wait_for_selector(".peesubgrid", timeout=5000)
                pg.locator(".peesubgrid .peecard").first.locator(
                    ".peedel").click()
                pg.wait_for_timeout(300)
                pg.locator("#peegrid > .peeunit > .peecard").first.locator(
                    ".peemv button").nth(1).click()
                pg.wait_for_timeout(300)
                pg.click("#peedone")
                pg.wait_for_function(
                    "() => document.querySelector('#pepagelbl') && "
                    "document.querySelector('#pepagelbl').textContent "
                    "=== 'Page 1 of 5'", timeout=30000)
                # the preview image lands only when the Done rebuild
                # job returns (~1s); earlier in-flight preview jobs
                # can swap the src first, so just let it settle
                pg.wait_for_timeout(3000)
                assert pg.query_selector("#peeditpop") is None
                pg.screenshot(path=os.path.join(
                    PROOF, "07-after-editpages-done.png"))
                # Apply & Save -> downloaded PDF, new order
                with pg.expect_download(timeout=30000) as dl:
                    pg.click("#peapply")
                dl.value.save_as(os.path.join(
                    PROOF, "edited-download.pdf"))
                assert dl.value.suggested_filename.endswith(
                    "-edited.pdf")
                pg.wait_for_timeout(1200)
                assert pg.query_selector(".pdfedit.open") is None
                import fitz
                d = fitz.open(os.path.join(
                    PROOF, "edited-download.pdf"))
                assert len(d) == 5, len(d)
                texts = [p.get_text() for p in d]
                assert "EDIT PAGE 3" in texts[0], texts
                assert "EDIT PAGE 1" in texts[1], texts
                assert "AUTO-ONE-EDITED" in texts[1], texts
                assert "EDIT PAGE 4" in texts[2], texts
                assert "ADDED 2" in texts[3], texts
                assert texts[4].strip() == "", texts
                assert d[4].get_images(), "picture page lost"
                d.close()
                print("EDITOR-LIVE: layout + click-outside/ESC "
                      "auto-save + eraser-highlight + Edit Pages "
                      "(delete/add/sub-view/reorder/Cancel/Done) + "
                      "saved 5pp in the new order")
                ctx.close()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)


# ---------------------------------------------------------------- QR live (6)

def test_qr_buttons_live(tmp_path):
    """Item 6, live browser with the stub tunnel on: the
    Tunneling Setup QR button and the blue copy button beside
    it are BOTH 30x30 on the same row; the QR button has a
    pointer cursor and opens the big tunnel-QR pop-up (large
    QR, trycloudflare URL, Copy link + Close); the timer
    pill's QR button and the tunnel-on pop-up's QR open the
    same screen."""
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = \
        "/home/hatch/.cache/ms-playwright"
    from pathlib import Path
    client, base, port, srv, old_home = _inproc_server(Path(tmp_path))
    try:
        status, auth = client.j("POST", "/api/setlink",
                                {"name": "r69qr"})
        assert status == 200 and auth["ok"], auth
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
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = _launch(pw)
            try:
                ctx = browser.new_context(
                    viewport={"width": 1280, "height": 800})
                pg = ctx.new_page()
                pg.goto("http://127.0.0.1:%d/" % port)
                pg.wait_for_timeout(1500)
                pg.wait_for_selector("#tunnelcount:visible",
                                    timeout=15000)
                # Tunneling Setup window: QR + copy, same size
                pg.evaluate("() => openTunnelWin()")
                pg.wait_for_selector("#tunwrap.open", timeout=5000)
                pg.wait_for_function(
                    "() => { const b = document.querySelector"
                    "('#tunqrbtn2'); return b && b.style.display "
                    "!== 'none'; }", timeout=10000)
                pair = pg.evaluate("""() => {
                  const r = s => { const e = document.querySelector(s);
                    const b = e.getBoundingClientRect();
                    const cs = getComputedStyle(e);
                    return {w: b.width, h: b.height, top: b.top,
                            cursor: cs.cursor}; };
                  return {qr: r('#tunqrbtn2'), cp: r('#tunqrcopy')};
                }""")
                assert pair["qr"] == {"w": 30, "h": 30,
                                      "top": pair["cp"]["top"],
                                      "cursor": "pointer"}, pair
                assert pair["cp"]["w"] == 30 and \
                    pair["cp"]["h"] == 30, pair
                assert abs(pair["qr"]["top"] - pair["cp"]["top"]) <= 1
                pg.screenshot(path=os.path.join(
                    PROOF, "08-tunnel-setup-qr-copy.png"))
                # click the Setup QR -> big-QR pop-up
                pg.click("#tunqrbtn2")
                pg.wait_for_selector("#tunqrpopwrap.open",
                                    timeout=5000)
                pg.wait_for_function(
                    "() => document.querySelector('#tunqrpopurl')"
                    ".textContent.includes('trycloudflare.com')",
                    timeout=10000)
                assert STUB_URL in pg.inner_text("#tunqrpopurl")
                assert pg.is_visible("#tunqrpopimg")
                assert pg.is_visible("#tunqrpopcopy")
                assert pg.is_visible("#tunqrpopclose")
                pg.screenshot(path=os.path.join(
                    PROOF, "09-big-qr-popup.png"))
                pg.click("#tunqrpopclose")
                pg.wait_for_timeout(300)
                # timer pill QR -> same pop-up
                pg.evaluate("() => { document.querySelector"
                            "('#tunwrap').classList.remove('open'); }")
                pg.click("#tunnelqrbtn")
                pg.wait_for_selector("#tunqrpopwrap.open",
                                    timeout=5000)
                assert STUB_URL in pg.inner_text("#tunqrpopurl")
                pg.click("#tunqrpopclose")
                pg.wait_for_timeout(300)
                # tunnel-on pop-up QR -> same pop-up
                pg.evaluate("() => showTunnelPop('%s')" % STUB_URL)
                pg.wait_for_selector("#tunpopwrap.open", timeout=5000)
                assert pg.evaluate(
                    "() => getComputedStyle(document.querySelector"
                    "('#tunpopqr')).cursor") == "pointer"
                pg.click("#tunpopqr")
                pg.wait_for_selector("#tunqrpopwrap.open",
                                    timeout=5000)
                assert STUB_URL in pg.inner_text("#tunqrpopurl")
                pg.screenshot(path=os.path.join(
                    PROOF, "10-tunpop-qr-to-bigqr.png"))
                print("QR-LIVE: setup QR 30x30 == copy 30x30, "
                      "pointer; all three QR surfaces open the "
                      "big-QR pop-up with %s" % STUB_URL)
                ctx.close()
            finally:
                browser.close()
    finally:
        _inproc_teardown(client, srv, old_home)
