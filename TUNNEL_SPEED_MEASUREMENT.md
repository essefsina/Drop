# Tunnel speed — measurement procedure (v3.1.18 (9))

**The complaint:** everything through the tunnel feels slow on
mobile data / mobile web — not just files. A 5 MB file takes
minutes; page loads and API calls feel slow too.

**What 3.1.18 delivers:** measurement, not a fix. No throughput
behaviour changed and no speed number is promised here. The
server now records per-request timing (tunnel vs LAN) and
exposes it at `GET /api/tunnel/timing` (host-only). The live
measurement still needs Essef's phone + PC — this doc is how
to run it and what numbers to capture.

## The instrumentation (already in the build)

- Every request records: method, path group (`/dl/*`,
  `/api/authstate`, `/api/tunnel/status`, …), tunnel vs LAN
  (Cloudflare headers / trycloudflare host), HTTP status,
  request bytes, wall time in ms. Last 500 requests, in memory
  only — nothing on disk, no body bytes kept.
- Slow requests (> 2 s) also go to the server log as
  `[tun-timing] slow GET /dl/* via=tunnel 3400 ms status=200`.
- `GET /api/tunnel/timing` (host-only — open it in the desktop
  app or from the PC) returns:
  - `groups`: per path group, `tunnel` vs `lan` — request
    count, avg / p50 / p95 / max ms.
  - `uploads`: POST `/api/upload` count, total bytes,
    average KB/s.
  - `recent`: the last 20 requests with their timings.
  - `count`: how many requests are in the ring.

## Before measuring

1. On the PC, run a speed test (e.g. speedtest.net) and write
   down: home download, home **upload** (the tunnel is capped
   by home upload on the way back), and ping.
2. Make one 5 MB test file (any file — e.g. a photo or video
   trimmed to ~5 MB). Use the SAME file for all three runs.
3. Note the phone: Wi-Fi or mobile data, carrier, signal bars.

## The three runs (same 5 MB file, same phone)

Do them back to back so the network does not change underneath:

| Run | How | What to time |
|-----|-----|--------------|
| A — local Wi-Fi | Phone on home Wi-Fi, tunnel OFF, open the LAN link | Upload the 5 MB file (start → done), then open the Files tab and note how long the page takes to feel usable |
| B — tunnel on Wi-Fi | Same Wi-Fi, tunnel ON, open the tunnel link | Same upload, same page-load feel |
| C — tunnel on mobile data | Wi-Fi OFF, mobile data ON, open the tunnel link | Same upload, same page-load feel |

For each run capture:

- Upload time for the 5 MB file (seconds) — from tapping
  send/upload to the file appearing / the progress finishing.
- Page-load feel: time from opening the link to the Files tab
  showing files (rough seconds, or "instant / ~2 s / ~10 s").
- Any error, retry, or stall (note where it stuck: upload
  progress, file list, login?).

## After the three runs

1. On the PC, open `http://127.0.0.1:8000/api/tunnel/timing`
   (or the PC's LAN address — host-only, so it must be the PC
   browser / desktop app) and save the JSON.
2. Report back, per run (A / B / C): upload seconds, page-load
   feel, stalls — plus the timing JSON, plus the PC speed-test
   numbers from "Before measuring".

## How to read the result

- **A fast, B slow:** the tunnel path itself is the bottleneck
  (Cloudflare hop), not the phone or the PC.
- **A slow, B slow:** the PC / home upload / phone is the
  bottleneck — the tunnel is not the story.
- **A and B fast, C slow:** mobile-data upload is the
  bottleneck (budget carriers often upload under 1 Mbps — a
  5 MB file is 40 megabits, so ~40 s at 1 Mbps before any
  tunnel overhead). The tunnel cannot fix the carrier.
- **`/api/authstate` and page loads slow in `groups.tunnel`
  but fast in `groups.lan`:** the tunnel adds latency to
  every request, not just file transfers — matches the
  "everything feels slow" report and points at the relay hop.
- **Uploads `avg_kbps` in the timing JSON vs the PC speed
  test:** if the tunnel upload KB/s is far below home upload,
  the relay is throttling; if it matches home upload, the
  home connection is the cap.

## Cheap things to try later (NOT in this build)

- `cloudflared` protocol flag: `quic` vs `http2` — a
  one-flag change, only worth trying once the measurement
  says the tunnel hop is the bottleneck.
- The P2P direct path (Phase 0 spike first) — a direct
  connection removes the relay hop entirely when it connects.

## What is NOT measured yet

- The phone's own radio / carrier speed (run a speed test on
  the phone on mobile data too — that number decides whether
  the carrier is the cap).
- Cloudflare edge latency separately from home upload (the
  tunnel-vs-LAN split is the closest the server can get
  without an external probe).
