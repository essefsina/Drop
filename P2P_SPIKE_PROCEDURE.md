# Drop P2P Phase 0 spike — procedure (v3.1.18 (8))

**What this proves:** whether a direct WebRTC connection opens
between the PC and the phone on the networks Essef actually uses.
That one answer decides the whole P2P idea: if direct works on
home Wi-Fi but not on mobile data, the design is direct-first
with the Cloudflare tunnel as fallback (the sketch's hybrid).
If direct fails everywhere, P2P is dead and the tunnel stays.

**What this is:** a throwaway test. `p2p-spike.py` (PC peer,
aiortc) + `p2p-spike.html` (phone peer, plain browser WebRTC).
It touches nothing in Drop — no `dropit.py` change, no tunnel
change, own port (8898). Delete both files if the idea dies.

## Setup (once, on the PC)

1. Open a terminal in the `dropit` folder.
2. `pip install aiortc` — once (if it says already installed, skip).
   If `python` is not on PATH, use the same Python that builds Drop.
3. Run: `python p2p-spike.py`
4. It prints a PC console URL like `http://10.0.0.85:8898/` —
   open that in the **PC browser**. Leave the terminal running.

## Run 1 — control: phone on home Wi-Fi (should work)

1. Phone on **home Wi-Fi** (same Wi-Fi as the PC), mobile data OFF.
2. On the phone, open the same spike URL
   (`http://10.0.0.85:8898/` — the address the PC printed).
   The page loads because the phone is on the same Wi-Fi.
3. PC console: click **1. Get offer** → copy the offer code
   (send it to yourself in any chat, or type it into the phone).
4. Phone: paste the offer code into the **Phone** section →
   **Make answer** → copy the answer code back.
5. PC console: paste the answer code → **2. Send answer**.
6. Watch the PC status line (updates every second). Then click
   **3. Send 256 KB test**.

**Success looks like:** `connection=connected`, `ice=connected`,
`channel=open`, a `ping=… ms` number, and a payload line like
`payload=262144B in 0.4s (640 KB/s)`. Note the ping and the
payload time.

## Run 2 — the real question: phone on mobile data

1. On the phone, **open the spike page first while still on
   Wi-Fi** (it must load before you switch — on mobile data the
   phone cannot reach the PC's LAN address at all).
2. **Turn Wi-Fi OFF** on the phone so it is on mobile data only.
   Keep the spike page open.
3. PC console: **1. Get offer** again (fresh offer) → copy the
   code to the phone the same way as before (any chat to yourself).
4. Phone: paste the offer → **Make answer** → copy the answer
   back → PC console: **2. Send answer**.
5. Watch the status for **up to 60 seconds** (hole punching can
   be slow). Then **3. Send 256 KB test** if the channel opened.

**Success looks like:** same as Run 1 — `channel=open`, ping,
payload time. **Failure looks like:** `ice=failed` /
`ice=disconnected` / `connection=failed`, or stuck on
`ice=checking` for 60 s with no channel. Both outcomes are
useful — report exactly what happened.

## What to report back

Copy/paste (or screenshot) the PC console status line for each
run, plus:

- Run 1 (Wi-Fi): pass/fail, ping ms, payload KB/s.
- Run 2 (mobile data): pass/fail, ping ms, payload KB/s,
  and the final `connection=` / `ice=` values if it failed.
- The log lines under the status (they list the candidate
  types: `host` / `srflx` / `relay` — which kinds each side saw).
- Phone model / Android version, carrier, and whether the
  phone was on Wi-Fi or data for each run.

## Sandbox note (why the spike was not fully proven here)

The build sandbox blocks ALL UDP sends (`sendto` → EPERM,
even to loopback), and WebRTC data channels need UDP — so the
channel could not open in the sandbox at all. What WAS
verified there: the server runs, the offer generates (ICE
gathering completes), the phone page builds an answer from it,
the answer is accepted, and ICE starts (`connecting`). The
actual channel-open + ping + payload test can only happen on
real networks — that is the whole point of this spike, and
why it needs his phone + PC.

## If it fails

- **Fails on mobile data, works on Wi-Fi:** expected — the
  likely outcome (carrier-grade NAT). P2P becomes
  direct-first-on-Wi-Fi with the Cloudflare tunnel as the
  fallback. Nothing is lost; the tunnel keeps working.
- **Fails on Wi-Fi too:** check the PC firewall (the spike
  needs UDP out/in like any WebRTC call) and that the PC and
  phone are on the same network. If it still fails, say so —
  that kills the idea before any build time is spent on it.
- **STUN unreachable:** the page uses public Google STUN
  (`stun.l.google.com:19302`, no account) only to learn each
  side's public address. If that host is blocked, the offer /
  answer will have `host` candidates only and the data run
  cannot punch through — the log will show it.

## What the spike does NOT prove (still open)

- **Pairing method** — the spike uses manual copy-paste of
  offer/answer codes. The real build still needs Essef's pick:
  typed answer code, DHT answer, or a one-time relay bootstrap
  (see `P2P_TUNNEL_SKETCH.md`, Phase 1).
- **Phase 1 scope** — full Drop API over the data channel, or
  file bytes only. Undecided until after the spike results.
- **aiortc inside the frozen exe** — the spike runs from
  source Python; bundling the WebRTC stack into `build.bat` /
  PyInstaller is a separate validation step.
- **Go / no-go** — Essef decides after seeing the Run 1 +
  Run 2 results.
