# Drop freemium gating plan

**Status:** plan only — no app code was changed. All file/function references
were verified by grep against the v3.1.19 tree (`~/workspace/dropit/`).

**The split (Essef, Nov 29, 2026)**
- FREE: file sharing only, upload capped at 5 Mbps.
- PAID: address changing, AI search (Sparkle), PDF tools, tunneling,
  plus uncapped upload speed (marketed as up to 100+ Mbps on local Wi-Fi).

## 0. Ground rules

- **The PC is the licensed seat.** The license lives on the host PC. A guest
  phone uses whatever the host PC is licensed for — if the host is free, the
  guest gets 402s on paid endpoints; if the host is Pro, the guest gets the
  paid features through that PC. No per-phone licensing in v1.
- **Server-side enforcement is required.** Every paid feature is gated in
  the server dispatch (`dropit.py`, `do_GET` line 15404 / `do_POST` line
  16554), following the existing `_require_host()` / `_can_perm()` pattern.
  Hiding buttons in the UI is presentation only — the web UI is served by
  the PC itself, and anyone can call endpoints directly (curl, the APK, a
  browser). A gate that lives only in JS is not a gate.
- **Error contract:** a locked paid endpoint answers
  `{"ok": false, "code": "license_required", "message": "..."}` with
  HTTP **402**. The UI turns `license_required` into an upgrade prompt,
  never a silent failure or a generic error.
- **Free must stay genuinely usable.** File sharing, notes, download,
  preview (PDF/image/docx/xlsx viewing), and the login/password system are
  free and ungated. Only the five items below are paid.

## 1. License-key system

### Key format
- `DROP1-XXXX-XXXX-XXXX-XXXX` — four groups of four Crockford base32
  characters (no 0/O, 1/I/L, so keys are typable over the phone).
  First group is the key ID; the last group is a checksum.
- Keys are **not** random strings the server looks up. Each key carries an
  offline-verifiable signature (see below).

### Issuance (no license server to run)
- Keys are minted offline by a small `license_keygen.py` kept **off the
  public repo** (Essef's PC only). It holds an Ed25519 **private** key and
  outputs `key + signature(key_id + plan)` where plan is `pro`.
- The app ships only the Ed25519 **public** key, embedded in `dropit.py`.
  Verification is local: `verify(public_key, key_id + plan, signature)`.
- Selling flow: Gumroad / Lemon Squeezy delivers the key after payment
  (manual batch upload of pre-generated keys, or their license-key APIs).
  No server, no running cost, no single point of failure.
- **Private-key hygiene:** the private key must never be committed to the
  public repo. If it leaks, anyone can mint keys. Keep it in one place
  (Essef's PC + an encrypted backup), never in the tree.

### Activation — online once is NOT required
- Pure-offline design (recommended for v1, because Drop is local-first):
  the user pastes the key in Settings → License; the app verifies the
  signature locally with the embedded public key and saves the receipt.
  No network call at all, so activation works on a plane and never
  depends on Essef's infrastructure being up.
- Trade-off, stated plainly: **revocation is impossible offline.** A
  refunded or leaked key keeps working. Mitigations for v1: per-key IDs,
  small batches, and a blocklist shipped inside app updates (checked at
  startup when online, ignored when offline). True revocation / seat
  counting needs an online activation server — that's v2, not v1.

### Storage and reinstall
- Stored in `config.json` — `_config_path()`, `dropit.py:262`, which is
  `<data_dir>/config.json`; `_data_dir()`, `dropit.py:171`, is
  `%APPDATA%\DropIt` on Windows and `~/.config/DropIt` elsewhere.
  New keys: `license: {key_id, key, signature, plan: "pro",
  activated_at}`. Writes go through the existing atomic
  `_save_config()` (`dropit.py:301`, tmp file + `os.replace`).
- The license receipt is a signed claim, not a secret — but keep the raw
  key stored too, so the user can see / re-enter it.
- **Reinstall:** the installer folder (`{localappdata}\DropIt`,
  `dropit.iss` `DefaultDirName`) and the data dir (`%APPDATA%\DropIt`)
  are **different** folders, and `dropit.iss` `[InstallDelete]` wipes
  only the install folder — so `config.json` (and the license) survives
  an upgrade install. A full uninstall + manual data wipe loses it; the
  user just re-enters the key. Keys are re-usable on reinstall — no
  seat-count enforcement in v1 (see the sharing caveat in §6).

### New endpoints (host-only, same pattern as `/api/permissions`)
- `POST /api/license/activate` `{key}` — verify the signature locally;
  on success save to `config.json` and return
  `{"ok": true, "plan": "pro", "key_id": "..."}`; on failure 400
  `{"ok": false, "code": "invalid_license"}`. Gate with
  `_require_host()` (`dropit.py:15140`).
- License state is exposed through `/api/authstate` (see §4) — no
  separate status endpoint needed in v1.

### Verification helper (new, `dropit.py`, near `_require_host`)
- `_is_licensed()` — reads `cfg["license"]`, verifies the stored
  signature against the embedded public key, caches the boolean for the
  process lifetime (re-checked when the license changes). Every gated
  handler calls it first and returns 402 when false. Cache invalidation:
  clear the cache inside the activate handler after saving.

## 2. Feature gates

### 2.1 Address changing (paid)
**What it is:** renaming / creating the custom link name (the `.local`
name, QR code, and folder identity). The first link a user sets up stays
free; changing it afterwards is paid.

**Code location**
- `dropit.py`, `do_POST`, `elif path in ("/api/linkname", "/api/setlink")`
  (~line 16899). Host-only via `_require_host()`. Validates with
  `_validate_address_name()` (`:560`), sanitises with
  `_sanitise_address()` (`:528`), persists with `_address_entry()` /
  `_remember_address()` + `_save_config()`.
- Related (not gated): `GET /api/linkhistory` (`:15845`),
  `GET /api/addressinfo` (`:15627`), `POST /api/address/remove`
  (~`:17547`), `POST /api/setlinkfolder` (`:17065`),
  `POST /api/setlinkpassword` (`:16856`) — removing an address, viewing
  history, and setting a password stay free.

**Gate insertion point**
- Inside the `/api/setlink` branch, after the `_require_host()` check
  and after name validation, before any mutation: if not
  `_is_licensed()` **and** the requested name differs from the current
  address (`_current_address(cfg)`, `:571`), return 402
  `license_required`. Re-saving the **same** name (no change, e.g. a
  password-only save) must stay free — compare names first.
- Server-side only; the web JS posts to `/api/setlink` (`dropit.py`
  JS ~line 12974) and the APK link screen calls the same endpoint, so
  one gate covers all surfaces.
- UI: when `licensed` is false, the rename field shows a lock + upgrade
  prompt instead of accepting a new name. The first-time setup flow is
  untouched.

### 2.2 AI search / Sparkle (paid)
**What it is:** keyword + semantic file search, the Sparkle popup
(Transcribe / Translate), and the translation-pack machinery.

**Code locations (all server-side, `dropit.py` dispatch)**
- `GET /api/aisearch` (`:16210`) → `dropit_ai.search_files_timed()`
  (`dropit_ai.py:964`).
- `GET /api/aistatus` (`:16225`) → `dropit_ai.index_status()`
  (`dropit_ai.py:1307`).
- `GET /api/aicheck`, `GET /api/aiocr` (→ `dropit_ai.ocr_image()`,
  `dropit_ai.py:1264`, plus `dropit_mt.detect_lang()`,
  `dropit_mt.py:165`), `GET /api/aifiletext` (→
  `dropit_ai.full_text()`, `dropit_ai.py:491`), `GET /api/aifileinfo`
  (`:16297`) → `dropit_ai.ai_eligible()` (`dropit_ai.py:1323`) +
  `dropit_ai.extract_text()` (`:532`) + `dropit_mt.detect_lang()`.
  `/api/aifileinfo` is the verdict that drives the Sparkle popup.
- `POST /api/aitranslate` (`:17918`) → `dropit_mt.translate_to_english()`
  (`dropit_mt.py:730`); already rate-limited by `_ait_allowed()`
  (`dropit.py` ~`:140-166`, 10 per 60 s per IP, loopback exempt).
- `POST /api/aitranslate/stream` (`:17937`) →
  `dropit_mt.iter_chunk_translations()` (`dropit_mt.py:793`).
- `GET /api/aidl_progress` (`:17897`) → `dropit_mt.download_progress()`
  (`dropit_mt.py:269`); `GET /api/mtpacks` (`:16523`) →
  `dropit_mt.pack_info()` (`:879`); `POST /api/mtpacks/clear` (`:17907`)
  → `dropit_mt.clear_packs()` (`:899`).
- **There is no dedicated transcribe endpoint.** `aiRun(name,
  "transcribe")` (JS `:11034`) just calls `GET /api/aifiletext` and
  shows the extracted text. Transcription (OCR + cached text,
  `_transcribe_cache_get/put`, `dropit_ai.py:116-149`) is therefore
  gated at `/api/aifiletext`, not at a transcribe endpoint.
- Background indexing: after every upload the server starts
  `dropit_ai.build_index()` in a thread (`dropit.py` ~`:17760`,
  `dropit_ai.py:605`). Gate that call too — on a free license, don't
  burn CPU/battery building an index nobody can query.

**Gate insertion points**
- At the top of each endpoint above (after the existing auth check):
  if not `_is_licensed()`, return 402 `license_required`. This is
  eleven small insertions in the same dispatch, all following the
  existing `_can_perm()` 403 pattern.
- The search models (MiniLM + CLIP under `ai_model/`) run locally and
  cost Essef nothing per query — the gate is a business rule, not cost
  control. The models can stay bundled in the free build; they simply
  never get called without a license.
- UI: the Sparkle (✨) icon stays visible; on an unlicensed host it
  opens the upgrade prompt instead of Transcribe/Translate. The Search
  box stays visible; the first search attempt on a free host returns
  the upgrade prompt. `aiRun()` (JS `:11034`) must map
  `license_required` to that prompt. The APK calls the same endpoints
  (`DropItClient.kt:783` aisearch, `:879` aifileinfo, `:909`
  aitranslate, `:939` aitranslate/stream), so the server gate covers
  it — the APK only needs to render the 402 as an upgrade prompt.

### 2.3 PDF tools (paid)
**What it is:** converting files (image/PDF/Office/video), merging PDFs,
  the PDF editor (add text, highlight, erase, delete pages), and staged
  conversion.

**Code locations**
- Server (`dropit.py` dispatch → `dropit_convert.py`):
  - `GET /api/convert/options` (`:15973`) →
    `dropit_convert.options_for()` (`dropit_convert.py:88`).
  - `GET /api/convert/status` (`:16017`), `GET /api/convert/dl`
    (`:16035`).
  - `GET /api/convert/pdfinfo` (`:16062`),
    `GET /api/convert/pdfpage` (`:16101`) →
    `dropit_convert.render_pdf_page()` (`:233`).
  - `GET /api/convert/stagefile` (`:16162`).
  - `POST /api/convert/stage` (`:17992`), `POST /api/convert`
    (`:18104`) → `dropit_convert.convert_file()` (`:1124`) /
    `convert_merge()` (`:1155`), `POST /api/convert/stop` (`:18196`),
    `POST /api/convert/discard` (`:18222`),
    `POST /api/convert/pdfedit` (`:18247`) →
    `dropit_convert.apply_pdf_edits()` (`:738`).
- APK native (on-device, never touches the PC):
  `OfflineConvert.kt` (`run()` `:270`, `mergeToPdf()` `:198`,
  `deletePages()` `:239`, `pdfToImages()` `:159`) and `PdfBoxEdit.kt`
  (`applyEdits()` `:134`). The APK also calls the PC's
  `POST /api/convert/pdfedit` (`DropItClient.kt:1201`).

**Gate insertion points**
- Server: gate the **mutation** endpoints — `/api/convert`,
  `/api/convert/stage`, `/api/convert/stop`, `/api/convert/discard`,
  `/api/convert/pdfedit`, and `/api/convert/options` (the options list
  is what drives the Convert UI). Return 402 when unlicensed.
- **Deliberately not gated:** `/api/convert/pdfpage` and
  `/api/convert/pdfinfo`. They render PDF pages as images for the
  *preview* (mobile web PDF preview uses them), and preview is part of
  free file sharing. The editor uses the same endpoints to show pages,
  but it cannot save anything without `/api/convert/pdfedit`, so
  leaving preview free does not leak the paid feature.
  `/api/docx/` and `/api/xlsx/` previews are view-only and also stay
  free.
- APK native: the gate must live **in the Kotlin code** — the PC cannot
  stop on-device PdfBox work. The APK reads the host's license from
  `/api/authstate` (it already fetches it, `DropItClient.kt:186`) and
  disables Convert / PDF-edit entry points when the host is unlicensed,
  showing the upgrade prompt instead. Offline case: the APK caches the
  last-known host license (SharedPreferences) with a 7-day grace
  period; past that, native PDF tools lock until the phone talks to the
  PC again. Known bypass: a user could keep a once-licensed phone
  offline — accepted for v1.

### 2.4 Tunneling (paid)
**What it is:** the Cloudflare Tunnel that exposes the PC on a public
`https://*.trycloudflare.com` URL so the phone can reach it away from
home Wi-Fi.

**Code locations**
- `_TunnelManager` (`dropit.py:14444`): `start(port, ttl)` (`:14495`),
  `stop()` (`:14522`), `status()` (`:14471`), `_launch()` (`:14556` —
  finds/downloads cloudflared via `_find_cloudflared()` `:14373` /
  `_download_cloudflared()` `:14388`, launches
  `cloudflared tunnel --url http://localhost:PORT`, parses the URL with
  `_TUNNEL_URL_RE` `:14348`). Durations `_TUNNEL_TTLS = (5, 7, 10, 15
  min)` (`:14347`).
- Dispatch: `POST /api/tunnel/start` + `POST /api/tunnel/stop`
  (~`:17437`, host-only via `_require_host()`); `GET
  /api/tunnel/status` (`:15933`) → `_tunnel_status()` (`:14673`);
  `GET /api/tunnel/timing` (host-only, per-request tunnel-vs-LAN
  timings — see `TUNNEL_SPEED_MEASUREMENT.md`).

**Gate insertion point**
- At the top of the `/api/tunnel/start` branch, after the host check
  and before `_TUNNEL.start(...)`: if not `_is_licensed()`, return 402
  `license_required`. One insertion.
- **Not gated:** `/api/tunnel/status` (read-only — reporting
  "tunnel off" is harmless, and the UI needs it to render the locked
  state) and `/api/tunnel/stop` (stopping must always work, including
  for a tunnel started before a license lapsed).
- UI: Tunneling Setup (web) and the APK tunnel screen show an upgrade
  prompt and a disabled Start button when unlicensed. The tunnel URL
  reaches guests through `/api/authstate` `connect_url` — no separate
  gate needed, since the tunnel can't exist without a licensed start.
- Note: the 15-minute default and the 5/7/10/15-minute picker stay
  exactly as they are — duration is not a paid tier, tunneling itself
  is.

### 2.5 Upload speed throttle (free: 5 Mbps, paid: uncapped)
**What it is:** the only speed limit in the product. Free uploads run
at 5 Mbps; a licensed host uploads at line speed.

**Code location — one choke point**
- `do_POST`, `elif path == "/api/upload"` (`dropit.py` ~`:17718`).
  Current flow: `_can_perm("upload_files")` → 403 if forbidden; then
  `body = self.rfile.read(length)` — the **entire** multipart body is
  read into memory in one blocking read; `parse_multipart(body, _bnd)`
  (`:14266`) yields `(filename, content)` pairs; each is written with
  `open(dest, "wb")` + `f.write(content)`; then a background
  `dropit_ai.build_index()` is kicked off.
- Every surface funnels through this one handler — host web uploads,
  guest uploads, and APK uploads (`uploadOne()` in the APK posts
  multipart to `/api/upload`). One gate covers all of them. There is
  no chunked/resumable upload endpoint; this is the only upload path
  (verified by grep).

**Throttle design**
- Replace the single `self.rfile.read(length)` with a paced chunked
  read **when unlicensed**: read in 64 KiB chunks and pace to
  5 Mbps = 625,000 bytes/s (sleep `chunk_bytes / 625000` minus time
  already spent, per chunk). Accumulate into the same `body` buffer so
  everything downstream — the closing-boundary completeness check, the
  cancelled-upload discard, `parse_multipart`, the writes, the
  background index — is unchanged.
- When licensed, read exactly as today (no pacing).
- Numbers: a 10 MB file takes ~17 s free, ~1 s on fast Wi-Fi paid.
  A 100 MB file takes ~160 s free — the server must not kill the
  socket mid-read (build-time check: confirm no read timeout is set on
  the handler; `ThreadingHTTPServer` serves each request on its own
  thread, so a slow throttled read blocks only that thread).
- Per-request, not global: two phones uploading at once each get
  5 Mbps. Acceptable for v1; a global token bucket is a follow-up if
  Essef wants a hard 5 Mbps total.
- The throttle back-pressures the sender over TCP, so the phone's
  upload visibly stalls at 5 Mbps — that is the intended user-visible
  effect. No client change is needed on any surface.
- Downloads (`/dl/`, `/api/files`) are **not** throttled — the plan
  caps upload only.
- Verification: `GET /api/tunnel/timing` already records POST
  `/api/upload` bytes + average KB/s (host-only). A free upload should
  read ~625 KB/s there; use it to prove the throttle works.

## 3. How free/paid state reaches the UI

- **Single source of truth:** `GET /api/authstate` (`dropit.py`
  `:15681`) — it already returns the `can_*` permission flags, `host`,
  `authed`, `role`, `address_name`, `url`, `connect_url`, `lan_url`.
  Add three fields: `licensed` (bool), `plan` (`"free"` | `"pro"`),
  `upload_mbps_cap` (`5` | `0` = uncapped). Every UI already re-reads
  authstate on load and on connect, so no new polling is needed.
- **Web / desktop:** the desktop app (`app.py`) is a native window
  around the same served PAGE, so the web UI work covers desktop too.
  JS rules: Sparkle ✨ → upgrade prompt when `!licensed`; Convert /
  Transcribe / Translate buttons → upgrade modal on `license_required`;
  Tunneling Setup start button → disabled + upgrade note; address
  rename field → locked with upgrade prompt; a small "Free — uploads
  capped at 5 Mbps" line in Settings, driven by `upload_mbps_cap`.
  All AI/Convert/Tunnel JS must map the 402 `license_required`
  response to the upgrade prompt (never a raw error toast).
- **APK:** `DropItClient.kt:186` already parses `/api/authstate` —
  add the three fields to its `AuthState` model; `MainActivity.kt`
  already re-reads authstate every 5 s for permissions, so the
  licensed state refreshes the same way. Server-side features
  (search, translate, convert-via-PC, tunnel) are enforced by the PC;
  the APK only renders the 402 as an upgrade prompt. Native features
  (offline convert, PdfBox edit) are gated in Kotlin per §2.3.

## 4. Speed honesty — what the plan must not promise

- **100+ Mbps is a local-Wi-Fi/LAN number only.** Uncapped means line
  speed; on a good local network that is 100+ Mbps. It is not a
  guaranteed rate.
- **Never promise it for tunneling.** The tunnel path is slow by
  construction: a 5 MB file takes minutes on mobile data
  (`TUNNEL_SPEED_MEASUREMENT.md`), and Cloudflare's free tier plus
  phone data cap throughput. Paid marketing must say "full local
  speed" and describe tunneling as remote access with variable speed.
- The free 5 Mbps cap is per-upload-request (§2.5). The paid tier
  removes the cap; it does not add a faster network.

## 5. Caveats and limits (say these plainly)

- **The source is already public.** The repo is public and the zips
  ship 109 `.py` files. The paid build must be distributed
  installer-only (DropIt-Setup.exe, frozen exe, no `.py` files) — the
  installer path already does this (`dropit.iss` ships only
  `dist\DropIt.exe`). What is already public cannot be taken back.
- **Open-source DRM is soft.** The license-check code itself lives in
  the public repo, so a determined user could remove the checks and
  rebuild. A frozen exe can also be unpacked (bytecode, not readable
  source). This stops casual sharing, not a determined cracker. The
  paid product's real value is convenience + the signed installer +
  support, not unbreakable DRM.
- **Keys are shareable in v1.** No seat counting, no revocation. One
  bought key can be passed to friends. Seat limits / revocation need
  the v2 online activation server.
- **Guests ride the host's license.** That is the intended model (the
  PC is the seat), but note it: a free host's guests get nothing paid,
  and a Pro host's guests get everything paid while connected.

## 6. Suggested build order

1. License core: `_is_licensed()` helper + `POST /api/license/activate`
   + the three `/api/authstate` fields + Settings → License UI.
   (No feature changes yet — verify free/pro flips end to end.)
2. Upload throttle (one handler, one choke point) + verify with
   `/api/tunnel/timing` (~625 KB/s free, line speed licensed).
3. Tunnel gate (one insertion) + AI gates (eleven insertions, all the
   same shape) + address-change gate (name-differs check).
4. PDF gates (server mutations + APK native Kotlin gates with the
   7-day cached-license grace period).
5. UI polish: upgrade prompts on every locked surface, "Free — 5 Mbps"
   line in Settings.
6. Distribution: installer-only paid builds (no source in the
   download); private keygen script kept off the repo.
7. Tests (extend the restored suite): free → 402 on each paid
   endpoint; licensed → 200; throttle rate within ±10% of 5 Mbps;
   same-name setlink stays free; tunnel stop always works.

## Appendix — gated endpoint inventory

| Feature | Endpoint | Method | Gate |
|---|---|---|---|
| Address change | `/api/linkname`, `/api/setlink` | POST | 402 if unlicensed and name differs |
| AI search | `/api/aisearch` | GET | 402 if unlicensed |
| AI status | `/api/aistatus` | GET | 402 if unlicensed |
| AI check/OCR/text/verdict | `/api/aicheck`, `/api/aiocr`, `/api/aifiletext`, `/api/aifileinfo` | GET | 402 if unlicensed |
| Translate | `/api/aitranslate`, `/api/aitranslate/stream` | POST | 402 if unlicensed |
| Translate packs | `/api/aidl_progress`, `/api/mtpacks`, `/api/mtpacks/clear` | GET/POST | 402 if unlicensed |
| PDF convert | `/api/convert`, `/api/convert/stage`, `/api/convert/stop`, `/api/convert/discard`, `/api/convert/options` | POST/GET | 402 if unlicensed |
| PDF edit | `/api/convert/pdfedit` | POST | 402 if unlicensed |
| PDF preview (free) | `/api/convert/pdfpage`, `/api/convert/pdfinfo` | GET | no gate |
| Tunnel | `/api/tunnel/start` | POST | 402 if unlicensed |
| Tunnel status/stop (free) | `/api/tunnel/status`, `/api/tunnel/stop` | GET/POST | no gate |
| Upload throttle | `/api/upload` | POST | pace to 5 Mbps if unlicensed |
| License | `/api/license/activate` | POST | host-only |
| License state | `/api/authstate` | GET | exposes `licensed`, `plan`, `upload_mbps_cap` |

## Build scope addition (Essef, Nov 29, 2026, ~4:49 AM PT)

- **PyArmor obfuscation is part of the next build (v3.1.20).** Encrypt at build time on the Windows PC (an obfuscate step in the build before PyInstaller); source stays plain readable Python on disk. Keep an unencrypted build alongside for readable crash reports. Updates work the same as now: edit source, build (which encrypts), ship the new setup file.
- The v3.1.20 build as a whole is PARKED until Essef says go — do not start it on this note alone.

## Model change (Essef, Nov 29, 2026, ~4:58 AM PT) — two versions, machine-locked license

- **Two builds, not one gated build.** Free build = basic file sharing only, installer-only (no source in the download). Paid build = all features (address changing, Sparkle/AI search, PDF tools, tunneling, unlimited speed) + license required.
- **Paid code must live in a private repo.** Free code can stay public on GitHub. Paid features are already public in the repo today — going forward they move private; already-public code cannot be taken back.
- **Machine-specific license, but it TRANSFERS on a new motherboard** — the customer keeps the software. Design consequence: the hardware fingerprint must tolerate a motherboard change (e.g. match on remaining components, or allow a small number of reactivations on new hardware) instead of permanently voiding the key. A transfer/reset flow is required; an unlimited-transfer design would let one key spread to many machines, so the plan should set a reasonable transfer limit.
- **A fresh Windows install on the same machine must NOT look like a new machine.** Reinstalling Windows wipes `config.json`, so the customer re-enters the same key — and because the fingerprint is hardware, not Windows, it must still match and the machine must still count as licensed. A Windows reinstall consumes no transfer and needs no reset flow.
