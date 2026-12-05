# Drop — P2P tunnelling sketch (torrent-style, Cloudflare as fallback)

Saved Nov 25, 2026, at Essef's request. Sketch / plan only — NOT built, and
nothing in the current tunnelling code is touched.

## The question

Can Drop's remote access (today: Cloudflare quick tunnel, random
trycloudflare link, 15-minute deadline) work peer-to-peer instead — the way
BitTorrent connects two peers directly, with no relay in the middle?

Short answer: yes, when the network allows it — and it fits Drop's
"no cloud, no account" rule even better than Cloudflare. But it cannot fully
replace the relay, because direct connections fail exactly on the networks
where the tunnel matters most (phone on mobile data). The honest shape is a
hybrid: try direct first, fall back to the Cloudflare link.

## How torrent does it (the model)

1. **Discovery** — peers find each other without a central server: a tracker,
   or the DHT (distributed hash table). A peer announces "I'm here" under a
   hash; the other side looks that hash up.
2. **NAT traversal** — both sides are usually behind a router. Each learns its
   own public address/port (via STUN) and both try to punch a hole through
   their NATs at the same time (UDP hole punching). When both NATs cooperate,
   the packets meet and a direct connection opens.
3. **Transfer** — direct peer-to-peer streams, piece-based, resumable.

## The three pieces Drop would need

### 1. Discovery without a server

Options, simplest first:

- **QR pairing (simplest, zero third party).** The PC shows a QR code
  containing a one-time connection offer (public key + ICE candidates). The
  phone scans it and connects back. No server of any kind is involved. Cost:
  the two devices must be near each other once to pair (or the code is sent
  another way). After pairing, the phone can reconnect remotely.
- **DHT (most torrent-like).** The PC publishes its address under a hash
  derived from the Drop address; the phone looks it up. Needs public DHT
  bootstrap nodes (no account, just public infrastructure) and a DHT
  implementation on both sides.
- **Local mDNS already exists** for same-WiFi. P2P is only about the remote
  case, so LAN behaviour does not change.

### 2. NAT traversal

- UDP hole punching with STUN to learn each side's public address. Public
  STUN servers need no account (e.g. Google's), but they are a third party
  you briefly ask "what's my address?".
- Success rate: good on home Wi-Fi, poor on mobile data (carrier-grade NAT)
  and symmetric NATs. There is no trick that makes hole punching work
  everywhere — when it fails, there is no direct connection, full stop.

### 3. Transport (what actually moves the files)

Pure BitTorrent (libtorrent) does **not** fit on its own: a torrent moves file
bytes, but Drop is an HTTP API — browse files, notes, permissions, convert,
search. The transport has to carry the API too. The realistic choices:

- **WebRTC data channels (recommended).** Encrypted by default (DTLS),
  works in any browser, native on Android. The phone's browser already
  speaks it; the PC side needs a WebRTC stack (e.g. `aiortc` in Python).
  The existing Drop HTTP API can run over the data channel, so the app
  logic barely changes — only the pipe changes.
- **libp2p streams.** DHT + NAT traversal + streams in one library, but the
  mature implementations are Go/Rust; the Python one is thinner.
- **Raw BitTorrent.** Only for raw file bytes; the API would still need a
  second channel. Not recommended.

## Security — nothing gets weaker

The tunnel today enforces the same 6 permissions, the address password, and
the 15-minute link expiry. P2P must keep all three:

- **Address password** still gates entry (checked over the encrypted
  channel, before any file listing).
- **The 6 permissions** still enforced server-side, per address.
- **Expiry** becomes an ephemeral keypair per session: the "link" becomes a
  one-time pairing code / QR instead of a URL, and it dies the same way.
- **Authentication:** the QR code carries the PC's key fingerprint, so the
  phone knows it is talking to the right PC (trust on first use). Without
  that check, a direct connection is easier to impersonate than a
  Cloudflare link.

## Fallback — Cloudflare stays

When hole punching fails, the app falls back to the current Cloudflare link
automatically. The user sees one "remote access" switch; under the hood it
tries direct first, relay if needed. The 15-minute relay deadline stays.
The UI should show which path is live (e.g. a "Direct" vs "Relay" pill),
so a slow transfer has an honest explanation.

## What changes in the app

- **PC:** a P2P listener alongside the HTTP server (WebRTC via `aiortc`, or
  libp2p). Publishes presence (DHT entry or QR offer). Serves the same API
  over the data channel.
- **APK / web:** a WebRTC client that tries direct, then falls back to the
  tunnel link. No new account, no new screen — the same Connect flow.
- **UI:** one status pill (Direct / Relay) and the existing timer (relay
  only). Nothing else moves.
- **LAN path:** untouched. mDNS + direct LAN HTTP stay exactly as they are.

## Costs and risks (honest)

- **Build size: medium-large.** New transport, signalling, NAT traversal,
  and testing across real networks (home Wi-Fi, mobile data, hotel Wi-Fi).
  Weeks, not a day. Phased: QR pairing + WebRTC direct first, DHT
  discovery second, automatic fallback + status UI third. Cloudflare stays
  throughout.
- **Reliability:** direct works on most home Wi-Fi and fails on many mobile
  networks — the fallback is load-bearing, not optional.
- **Speed/privacy upside:** direct is faster (no relay hop, no Cloudflare
  bandwidth limits) and fully private when it connects.
- **Dependencies:** a WebRTC stack on the PC (`aiortc`), public STUN for
  candidate discovery (no account). No domain, no account, no paid service.
- **New failure modes:** hole-punch timing, STUN reachability, battery/data
  behaviour on the phone — all need real-device testing, which the sandbox
  cannot do.

## Verdict

Possible, worth doing as a hybrid, not as a replacement. Direct-first with
Cloudflare fallback keeps the "always works" guarantee while making the
common case faster and more private — and it removes Cloudflare from the path
whenever the network allows. But it is a project of its own, and it must not
disturb the tunnelling that works today until the P2P path is proven on real
networks.

---

## Implementation plan

Added Nov 25, 2026, at Essef's request. Plan only — nothing here is built,
and the current tunnelling code stays untouched until a phase is approved.

### Phase 0 — spike: prove hole punching on his real networks (first)

Before building anything, answer the one question the whole idea depends on:
can the PC and the phone actually connect directly on the networks he uses?

- A throwaway test, not a feature: a tiny Python WebRTC peer on the PC
  (`aiortc` — pure Python, pip-installable, the natural fit since the server
  is already Python) and the phone's browser as the other peer. One data
  channel, one small file sent across.
- Test it on: home Wi-Fi, phone on mobile data, a cafe/hotel Wi-Fi. The
  sandbox cannot test this (it blocks the UDP traffic hole punching needs),
  so his real phone + PC are the testbed.
- Also validate in the spike: `aiortc` + its dependencies inside the frozen
  exe — `build.bat` / PyInstaller must still produce a working exe with the
  WebRTC stack bundled.
- If direct fails on mobile data (the likely outcome — carrier-grade NAT),
  that does not kill the idea; it fixes the design: the fallback is
  load-bearing, and Phase 1 targets home Wi-Fi first.

### Phase 1 — QR pairing + direct WebRTC (the core build)

1. **Pairing (signalling).** WebRTC needs an offer and an answer exchanged
   before the connection opens. A QR code is one-way, so the answer has to
   get back somehow. Honest options:
   - The phone displays a short answer code and he types it into the PC
     app (zero infrastructure, clunky, like Bluetooth pairing).
   - The phone publishes its answer in a DHT entry and the PC polls for it
     (no typing, but needs Phase 2's DHT early).
   - The first exchange goes through the existing Cloudflare link once,
     then the connection upgrades to direct (pragmatic; touches the relay
     only for signalling, never for file bytes).
   - Essef picks one. The QR carries the PC's key fingerprint either way,
     so the phone knows it is talking to the right PC.
2. **Transport.** The data channel carries the Drop API, not just file
   bytes. That means a transport layer in the clients: every `/api/*` call
   goes through either `fetch()` (LAN / relay, as today) or the data
   channel (direct). The PC side runs the same handlers behind a small
   bridge that de-serialises channel messages into API calls.
   - Possible smaller slice: direct for file bytes only, control plane
     (file list, notes, permissions) stays on the relay. Less work, but a
     split model — decide before building.
3. **Auth, unchanged.** Address password checked over the encrypted
   channel before any listing; the 6 permissions enforced server-side per
   address; the pairing code is one-time and expires like today's link.
4. **APK side.** Kotlin WebRTC client (`org.webrtc`) with the same
   transport abstraction as the web UI. Adds some MB to the APK — size is
   not an issue per his standing rule.

### Phase 2 — DHT discovery (remote, no pairing step)

- The PC publishes its presence under a hash of the address in a public DHT
  (Mainline DHT); the phone looks the hash up, then offer/answer are
  exchanged as DHT values. No pairing step, no server, no account.
- Needs a DHT client in Python on the PC and in Kotlin on the phone, plus
  public bootstrap nodes (no account). This is the hardest phase — the
  mature DHT code lives in native libraries (libtorrent), and wiring one
  into both surfaces is the riskiest piece of the whole project.

### Phase 3 — automatic fallback + status UI

- Connection manager: try direct with a short timeout (~5–10 s); on
  failure, use the Cloudflare tunnel exactly as today. One "remote access"
  switch for the user; the app picks the path.
- UI: a Direct / Relay pill so a slow transfer has an honest explanation.
  The 15-minute timer stays for relay only; direct sessions get their own
  expiry tied to the pairing code.
- The tunnel code itself does not change — only the caller that chooses
  between the two paths. Tunnelling keeps working throughout all phases.

### What does not change, in any phase

- LAN path, mDNS, address/password/permissions model.
- No account, no domain, no paid service. The only third party is public
  STUN (no account — it just tells each side its own public address, the
  same thing any website sees).

### Rough size

- Phase 0 spike: a day or two, plus his real-network testing.
- Phase 1: the big one — transport layer, pairing, PC + APK WebRTC. In
  Drop's usual cadence, a few build rounds over 1–3 weeks.
- Phase 2: another chunk, and the riskiest.
- Phase 3: a build round or two.

### Decisions Essef needs to make before Phase 1

1. Pairing: typed answer code, DHT answer, or one-time relay bootstrap?
2. Phase 1 scope: full API over the data channel, or file bytes only?
3. Go / no-go after the Phase 0 spike results on his real networks.
