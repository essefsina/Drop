"""v3.1.5 (B): Merge PDF native picker -- server staging area.

POST /api/convert/stage (multipart file upload for web/APK, or
JSON {"paths": [...]} host-only for D) stores picked files under
merge_stage/<token>/ and returns staged names
("stage:<token>:<name>") that /api/convert, /api/convert/options
and /api/convert/pdfpage accept like ordinary shared-file names.
GET /api/convert/stagefile serves a staged image for the merge
preview. Staged inputs are deleted when the merge job finishes.
"""
import http.client
import io
import json
import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import dropit as D  # noqa: E402
from test_convert_round61 import (  # noqa: E402
    _inproc_teardown, _live_server, _poll_job)

PROOF = "/home/hatch/workspace/dropit-proof-round63"
os.makedirs(PROOF, exist_ok=True)


def _multipart(files):
    """Build a multipart/form-data body. files: [(field, name, bytes)]."""
    boundary = "----dropit-test-315"
    out = io.BytesIO()
    for field, name, data in files:
        out.write(("--%s\r\n" % boundary).encode())
        out.write(('Content-Disposition: form-data; name="%s"; '
                   'filename="%s"\r\n' % (field, name)).encode())
        out.write(b"Content-Type: application/octet-stream\r\n\r\n")
        out.write(data)
        out.write(b"\r\n")
    out.write(("--%s--\r\n" % boundary).encode())
    return boundary, out.getvalue()


def _post_multipart(port, path, body, boundary):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    conn.request("POST", path, body=body, headers={
        "Content-Type": "multipart/form-data; boundary=%s" % boundary})
    resp = conn.getresponse()
    raw = resp.read()
    conn.close()
    return resp.status, json.loads(raw.decode() or "{}")


def _get_bytes(port, path):
    """Raw GET returning (status, bytes) -- for binary endpoints."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=30)
    conn.request("GET", path)
    resp = conn.getresponse()
    raw = resp.read()
    status = resp.status
    conn.close()
    return status, raw


def _img_bytes(color, fmt="PNG", size=(200, 120)):
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, fmt)
    return buf.getvalue()


def _pdf_bytes(text="staged pdf"):
    import fitz
    doc = fitz.open()
    p = doc.new_page()
    p.insert_text((72, 72), text, fontsize=20)
    data = doc.tobytes()
    doc.close()
    return data


def test_stage_multipart_then_merge(tmp_path):
    """Upload two files from OUTSIDE the shared folder, merge them
    by staged name, and confirm the staged inputs are gone after
    the job finishes."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        outside = tmp_path / "outside"
        outside.mkdir()
        a = _img_bytes((200, 30, 30))
        b = _pdf_bytes("staged pdf page")
        boundary, body = _multipart([
            ("file", "from-phone.png", a),
            ("file", "from-phone.pdf", b)])
        status, j = _post_multipart(port, "/api/convert/stage",
                                    body, boundary)
        assert status == 200 and j["ok"], j
        assert len(j["staged"]) == 2, j
        assert j["staged"][0]["name"] == "from-phone.png"
        assert j["staged"][0]["staged"].startswith("stage:")
        assert j["staged"][1]["staged"].startswith("stage:")
        token = j["token"]
        staged_names = [s["staged"] for s in j["staged"]]
        # staged names resolve for options + pdfpage + stagefile
        status, oj = client.j(
            "GET", "/api/convert/options?name=" + staged_names[1])
        assert status == 200 and oj["ok"] and oj["kind"] == "pdf", oj
        assert oj["pages"] == 1, oj
        status, raw = _get_bytes(
            port, "/api/convert/stagefile?name=" + staged_names[0])
        assert status == 200 and raw[:8] == b"\x89PNG\r\n\x1a\n", raw[:16]
        # merge the staged pair
        status, mj = client.j("POST", "/api/convert", {
            "names": staged_names, "option": "merge_pdf"})
        assert status == 200 and mj["ok"], mj
        s = _poll_job(client, mj["job"], timeout=60)
        assert s["done"] and not s["error"], s
        assert s["out_name"].endswith(".pdf"), s
        status, pdf = _get_bytes(port, "/api/convert/dl?job=" + mj["job"])
        assert status == 200 and pdf[:5] == b"%PDF-", pdf[:16]
        # staged inputs are deleted once the job finishes
        stage_dir = os.path.join(D._data_dir(), "merge_stage", token)
        assert not os.path.exists(stage_dir), stage_dir
        print("STAGE-MERGE: multipart stage + merge ok, staged dir "
              "cleaned after the job")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_stage_json_paths_host_only(tmp_path):
    """D path: JSON {"paths": [...]} stages local files without a
    round-trip; the same staged names merge."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        outside = tmp_path / "outside"
        outside.mkdir()
        p1 = outside / "local-a.png"
        p1.write_bytes(_img_bytes((30, 60, 200)))
        p2 = outside / "local-b.png"
        p2.write_bytes(_img_bytes((30, 200, 60)))
        status, j = client.j("POST", "/api/convert/stage",
                             {"paths": [str(p1), str(p2)]})
        assert status == 200 and j["ok"], j
        assert [s["name"] for s in j["staged"]] == [
            "local-a.png", "local-b.png"], j
        staged_names = [s["staged"] for s in j["staged"]]
        status, mj = client.j("POST", "/api/convert", {
            "names": staged_names, "option": "merge_pdf"})
        assert status == 200 and mj["ok"], mj
        s = _poll_job(client, mj["job"], timeout=60)
        assert s["done"] and not s["error"], s
        print("STAGE-PATHS: host JSON staging + merge ok")
    finally:
        _inproc_teardown(client, srv, old_home)


def test_stage_rejects_bad_kind_and_unknown(tmp_path):
    """A .txt file is not mergeable (400, nothing staged); a
    stagefile for an unknown token 404s."""
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    try:
        boundary, body = _multipart([
            ("file", "notes.txt", b"hello")])
        status, j = _post_multipart(port, "/api/convert/stage",
                                    body, boundary)
        assert status == 400, j
        assert j.get("error") == "bad_file", j
        status, raw = _get_bytes(
            port,
            "/api/convert/stagefile?name=stage:0123456789abcdef:x.png")
        assert status == 404, raw
        # JSON mode: a missing local path is a 400, not a stage
        status, j = client.j("POST", "/api/convert/stage",
                             {"paths": ["/tmp/does-not-exist-315.png"]})
        assert status == 400, j
        print("STAGE-REJECT: bad kind + unknown token + missing path ok")
    finally:
        _inproc_teardown(client, srv, old_home)
