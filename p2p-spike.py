#!/usr/bin/env python3
"""Drop P2P Phase 0 spike -- throwaway hole-punch test (v3.1.18 (8)).

A minimal WebRTC peer on the PC (aiortc) + the phone's browser as the
other peer. One data channel, one ping + one small payload across it.
NOT part of Drop: no dropit import, no tunnel change, own port
(8898). Run it, test it, delete it if the idea dies.

Flow (manual copy-paste signalling -- no signalling server exists
yet, and the phone on mobile data cannot reach this PC at all):
  1. PC:  python p2p-spike.py            (needs: pip install aiortc)
          opens http://<lan-ip>:8898/ -- the PC console section.
  2. PC console: [Get offer] -> copy the offer code.
  3. Phone: open the SAME page (on Wi-Fi first, so it loads),
     paste the offer into the Phone section -> [Make answer]
     -> copy the answer code back to the PC console -> [Send answer].
  4. Watch PC console status: channel open + ping RTT + payload
     time. That is the whole result.

See P2P_SPIKE_PROCEDURE.md for the runs (Wi-Fi control first,
then mobile data) and what to report back.
"""
import argparse
import base64
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from aiortc import (RTCConfiguration, RTCIceServer,
                        RTCPeerConnection, RTCSessionDescription)
except ImportError:  # noqa: BLE001
    raise SystemExit(
        "aiortc is not installed. Install it first:\n"
        "    pip install aiortc\n"
        "(then run this script again with the same Python)")

HERE = os.path.dirname(os.path.abspath(__file__))
HTML_PATH = os.path.join(HERE, "p2p-spike.html")
STUN = "stun:stun.l.google.com:19302"
PAYLOAD_BYTES = 256 * 1024


class _Spike:
    """One PC-side peer at a time. Reset on every new offer.

    All aiortc objects live on ONE dedicated event-loop thread:
    aiortc reads the current event loop when a peer is built, so
    constructing it on a request thread (which has no loop) fails.
    Every aiortc call goes through run_coroutine_threadsafe /
    call_soon_threadsafe onto that loop.
    """

    def __init__(self):
        import asyncio
        self.lock = threading.Lock()
        self.pc = None
        self.channel = None
        self.log = []
        self.ping_ms = None
        self.payload = {}
        self._test_seq = 0
        self._ping_sent = 0.0
        self._test_start = 0.0
        self._test_acked = 0
        self._loop = asyncio.new_event_loop()
        threading.Thread(target=self._loop.run_forever,
                         daemon=True).start()

    def _note(self, msg):
        line = "%s %s" % (time.strftime("%H:%M:%S"), msg)
        self.log.append(line)
        print("[spike]", line, flush=True)

    def reset(self):
        import asyncio
        pc = self.pc
        if pc is not None:
            try:
                fut = asyncio.run_coroutine_threadsafe(pc.close(),
                                                       self._loop)
                fut.result(timeout=5)
            except Exception:  # noqa: BLE001 - best effort
                pass
        self.pc = None
        self.channel = None
        self.ping_ms = None
        self.payload = {}
        self._test_acked = 0

    def new_offer(self):
        import asyncio
        self.reset()

        async def _setup():
            pc = RTCPeerConnection(
                configuration=RTCConfiguration(
                    iceServers=[RTCIceServer(urls=STUN)]))
            ch = pc.createDataChannel("drop-spike")

            @ch.on("open")
            def _on_open():
                self._note("data channel OPEN")
                self._ping_sent = time.time()
                try:
                    ch.send("ping %d" % int(self._ping_sent * 1000))
                except Exception:  # noqa: BLE001
                    pass

            @ch.on("message")
            def _on_msg(msg):
                if isinstance(msg, str) and msg.startswith("pong "):
                    try:
                        sent = int(msg.split()[1]) / 1000.0
                    except (ValueError, IndexError):
                        return
                    self.ping_ms = round(
                        (time.time() - sent) * 1000.0, 1)
                    self._note("pong RTT %s ms" % self.ping_ms)
                elif isinstance(msg, str) and msg.startswith("got "):
                    try:
                        n = int(msg.split()[1])
                    except (ValueError, IndexError):
                        return
                    dt = time.time() - self._test_start
                    self.payload = {"bytes": n,
                                    "seconds": round(dt, 2),
                                    "kbps": (round(n / dt / 1024.0, 1)
                                             if dt > 0 else None)}
                    self._note("payload ack: %d bytes in %s s "
                               "(%s KB/s)" % (n, self.payload["seconds"],
                                              self.payload["kbps"]))

            offer = await pc.createOffer()
            await pc.setLocalDescription(offer)
            # Wait for ICE gathering so the offer carries all
            # candidates (host + srflx) -- hole punching needs them.
            deadline = time.time() + 8
            while (pc.iceGatheringState != "complete"
                   and time.time() < deadline):
                await asyncio.sleep(0.2)
            return pc, ch, pc.localDescription

        fut = asyncio.run_coroutine_threadsafe(_setup(), self._loop)
        pc, ch, desc = fut.result(timeout=15)
        self.pc = pc
        self.channel = ch
        self._note("offer ready (iceGathering=%s)"
                   % pc.iceGatheringState)
        return {"type": desc.type, "sdp": desc.sdp}

    def set_answer(self, answer):
        import asyncio
        if self.pc is None:
            raise ValueError("no offer yet -- Get offer first")
        desc = RTCSessionDescription(sdp=answer["sdp"],
                                     type=answer["type"])
        fut = asyncio.run_coroutine_threadsafe(
            self.pc.setRemoteDescription(desc), self._loop)
        fut.result(timeout=15)
        self._note("answer set, waiting for ICE")
        return True

    def send_payload(self, nbytes):
        if self.channel is None or self.channel.readyState != "open":
            raise ValueError("channel is not open yet")
        self._test_start = time.time()
        self._test_acked = 0
        chunk = b"x" * 16384
        sent = 0
        while sent < nbytes:
            piece = chunk[:min(len(chunk), nbytes - sent)]
            # send() must run on the loop thread
            self._loop.call_soon_threadsafe(self.channel.send, piece)
            sent += len(piece)
        self._note("sent %d bytes" % sent)
        return sent

    def status(self):
        pc = self.pc
        if pc is None:
            return {"ok": True, "peer": False}
        def _cands(desc):
            if desc is None:
                return []
            out = []
            for line in desc.sdp.splitlines():
                if line.startswith("a=candidate:"):
                    parts = line.split()
                    typ = ""
                    if "typ" in parts:
                        typ = parts[parts.index("typ") + 1]
                    out.append({"type": typ, "line": line[:120]})
            return out
        return {"ok": True, "peer": True,
                "connectionState": pc.connectionState,
                "iceConnectionState": pc.iceConnectionState,
                "iceGatheringState": pc.iceGatheringState,
                "channel": (self.channel.readyState
                            if self.channel else None),
                "ping_ms": self.ping_ms,
                "payload": self.payload,
                "local_candidates": _cands(pc.localDescription),
                "remote_candidates": _cands(pc.remoteDescription),
                "log": self.log[-30:]}


SPIKE = _Spike()


class _Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):  # quieter logs
        pass

    def _send_json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        return json.loads(self.rfile.read(n).decode() or "{}")

    def do_GET(self):
        if self.path in ("/", "/p2p-spike.html"):
            try:
                with open(HTML_PATH, "rb") as fh:
                    body = fh.read()
            except OSError:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/spike/status":
            self._send_json(SPIKE.status())
            return
        self.send_response(404)
        self.end_headers()

    def do_POST(self):
        try:
            if self.path == "/spike/offer":
                desc = SPIKE.new_offer()
                code = base64.b64encode(
                    json.dumps(desc).encode()).decode()
                self._send_json({"ok": True, "offer": desc,
                                 "code": code})
                return
            if self.path == "/spike/answer":
                body = self._read_json()
                raw = body.get("code") or ""
                try:
                    answer = json.loads(
                        base64.b64decode(raw).decode())
                except Exception:  # noqa: BLE001 - fall back to raw JSON
                    answer = body.get("answer") or {}
                SPIKE.set_answer(answer)
                self._send_json({"ok": True})
                return
            if self.path == "/spike/test":
                body = self._read_json()
                n = int(body.get("bytes") or PAYLOAD_BYTES)
                sent = SPIKE.send_payload(n)
                self._send_json({"ok": True, "sent": sent})
                return
        except Exception as exc:  # noqa: BLE001 - report, never hang
            self._send_json({"ok": False, "error": str(exc)}, 500)
            return
        self.send_response(404)
        self.end_headers()


def _lan_ip():
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(
        description="Drop P2P Phase 0 spike (throwaway test)")
    ap.add_argument("--port", type=int, default=8898)
    args = ap.parse_args()
    srv = ThreadingHTTPServer(("0.0.0.0", args.port), _Handler)
    print("P2P spike running (throwaway test, NOT Drop).")
    print("  PC console: http://%s:%d/" % (_lan_ip(), args.port))
    print("  Phone: open that URL on Wi-Fi first, then follow")
    print("  P2P_SPIKE_PROCEDURE.md. Ctrl+C to stop.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
