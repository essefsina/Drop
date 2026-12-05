"""v3.1.5 keep-alive regressions (found by r53
test_pw_flow_login_screen, Nov 17, 2026):

1. A local `import secrets` inside do_POST's /api/convert/stage
   branch made `secrets` a LOCAL of the whole do_POST function,
   so /api/login crashed with UnboundLocalError (and /api/connect's
   token-minting paths would have too) -- the browser saw
   ERR_EMPTY_RESPONSE and the guest login never completed.
2. /api/logout (and a few other POST branches) never read the
   request body, so the client's "{}" stayed in the stream and the
   NEXT request on the kept-alive connection parsed as
   "{}GET /api/authstate" -> 501. Under HTTP/1.0 this was
   invisible (fresh connection per request).

This test replays the exact guest-login sequence on ONE
keep-alive connection (through the _Fwd guest forwarder, as
the browser does) and asserts every step answers 200 with no
501 and the login mints a token.
"""
import http.client
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from test_convert_round61 import _live_server, _inproc_teardown  # noqa: E402
from test_link_round34 import _Fwd  # noqa: E402


def _req(conn, method, path, body=None, headers=None):
    hdrs = dict(headers or {})
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        hdrs["Content-Type"] = "application/json"
    conn.request(method, path, body=data, headers=hdrs)
    r = conn.getresponse()
    raw = r.read()
    try:
        j = json.loads(raw.decode() or "{}")
    except ValueError:
        j = {}
    return r.status, j, r.getheader("Set-Cookie")


def test_guest_login_sequence_on_one_keepalive_connection(tmp_path):
    client, base, port, srv, old_home, folder = _live_server(tmp_path)
    fwd = None
    try:
        s, j = client.j("POST", "/api/setlink", {
            "name": "locky", "password": "pw-locky",
            "save_password": True})
        assert s == 200 and j["ok"], j
        fwd = _Fwd(port)
        conn = http.client.HTTPConnection(
            "127.0.0.3", fwd.port, timeout=10)
        # 1. logout (posts "{}") -- must not poison the connection.
        st, j, _ = _req(conn, "POST", "/api/logout", {})
        assert st == 200, j
        # 2. the very next request on the same socket must parse
        # cleanly (was 501 "{}GET" before the logout body drain).
        st, j, _ = _req(conn, "GET", "/api/authstate")
        assert st == 200, j
        assert j.get("locked") is True, j
        # 3. connect to the locked address -> authed False.
        st, cj, _ = _req(conn, "POST", "/api/connect",
                         {"link": "locky"})
        assert st == 200 and cj["ok"], cj
        assert cj.get("authed") is False and cj.get("locked"), cj
        # 4. login with the password -> mints a token (was
        # UnboundLocalError / empty response before the fix).
        st, lj, cookie = _req(conn, "POST", "/api/login",
                              {"password": "pw-locky"})
        assert st == 200 and lj["ok"], lj
        assert lj.get("token"), lj
        assert cookie and "drop_sess=" in cookie, cookie
        # 5. second connect on the same socket -> authed.
        st, cj, _ = _req(conn, "POST", "/api/connect",
                         {"link": "locky"},
                         headers={"Cookie": cookie})
        assert st == 200 and cj["ok"], cj
        assert cj.get("authed") is not False, cj
        # 6. authstate on the same socket still answers.
        st, j, _ = _req(conn, "GET", "/api/authstate",
                        headers={"Cookie": cookie})
        assert st == 200, j
        conn.close()
        print("KEEPALIVE-LOGIN: logout/connect/login/connect all 200 "
              "on one connection, token minted")
    finally:
        if fwd:
            fwd.close()
        _inproc_teardown(client, srv, old_home)
