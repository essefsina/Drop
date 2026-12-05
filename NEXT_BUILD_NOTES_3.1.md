# Drop — Notes for next build (v3.1)
Saved Nov 8, 2026 ~12:23 AM PT from Essef (voice call). DO NOT BUILD YET — notes only, build when he says go. UPDATE Nov 15, 2026: Essef said 'Start working' on item 1 (tunneling) — build in progress in the Drop chat; other items still notes-only.

Drop v3.0 is STABLE and docked. These items are for the NEXT build, not now:

## 1. Set Up Your Addresses — replace the lock icon with a tunneling icon (updated Nov 15, 2026, voice call — FIRST v3.1 item, work one at a time)
- In the Set Up Your Addresses menu (Links window), remove the lock icon and replace it with a tunneling icon.
- Clicking the tunneling icon turns on tunneling for that address.
- (Supersedes the earlier Nov 8 note about removing the lock button on PC web — the lock goes, a tunneling icon takes its place instead.)
- The copied tunnel link must be clean — no :8000 in it. The port stays hidden behind the tunnel; the tunnel URL is the link anyone opens (decided Nov 15, 2026, voice call).
- If the tunnel session is time-limited (15 minutes), show a live countdown timer right next to Upload — in the empty space beside the UPLOAD tab, in line with it (Essef's screenshot pins it: red circle in the space right of the UPLOAD tab, file workspace/user/media_library/image/b8/b86abdb564b3e219a21c9c290f567db9c5c9304edb0e7b5b348605f3b15a9ad3.png) — with the tunnel icon next to it, counting down dynamically from 15:00 to 0:00. (Decided Nov 15, 2026 — supersedes the popup-window idea: a popup would force itself to the front and block everything. NOT at the bottom near Upload. Also NOT next to the address pill — the file-sending loader/animation sits right there — and NOT a countdown ring around the icon.)
- Tunneling permissions (Nov 15, 2026, voice call): turning on tunneling shows the timer plus a pop-up message that tunneling is on and anyone with the link can access the host's localhost and files. Tunneling enforces the same permissions as Set Up Your Addresses — download files, upload files, delete files, add/edit notes, delete notes, star notes — and they must actually work, not just display. The host sets them per individual link in Set Up Your Addresses; the tunnel follows that link's settings live (checked = allowed, unchecked = denied), not a one-time static copy.
- 'Set Up Tunneling' window (Nov 15, 2026, voice call — full flow): the lock icon is replaced by the tunneling icon; clicking the tunnel icon opens a pop-up window titled 'Set Up Tunneling'. It is a smaller window designed like Set Up Your Addresses, but it is a different window. Contents: open address / closed address (copies those settings from Set Up Your Addresses), folder, current address, permissions — and nothing else. NO password setup, NO new address, NO new password fields: tunneling goes to other users and they must not be able to enter a new address or password. The window shows a short message: tunneling will be active for 15 minutes, and anyone will be able to access my files and download the files, if allowed. (Note: this is the settings window that opens on click — it does not replace the live countdown timer, which stays in the circled spot next to the UPLOAD tab. The earlier 'no popup' objection was about a timer popup forced to the front blocking everything.)

## 2. PC web — shorten the address pill
- Reduce the length of the address pill on PC web (the top pill showing the address).
- Shorter, but the address text must still fit/read cleanly — reduce padding/width, do not truncate the address into unreadability.

## Future features (mentioned, not yet specified)
- Run Drop in offline mode without getting disconnected.
- Other upcoming features to come from Essef later.

## 4. File conversion via the Spark button (added Nov 8, 2026 ~2:51 AM PT, voice call — big feature, question only, NOT approved to build)
- Essef asked: is it possible to convert files from the Spark (✨) button? Examples: JPG → PNG, JPG → PDF, PDF → JPG, Word → PDF, PDF → Word.
- Feasibility (for the build brief, not a promise): image conversions (JPG ↔ PNG) and JPG → PDF are straightforward locally; PDF → JPG needs page rendering; Word → PDF needs a converter (e.g. LibreOffice); PDF → Word is the hardest — layout/text reconstruction, never perfect.
- Parked as an idea for a future build; he has NOT said build it.
- Related conversion ideas (Nov 8 ~2:53 AM PT, voice call): video → audio (extract the audio track), audio → text (transcription — already fast on APK), image compression, pulling audio from a video clip for notes. Same status: ideas only, not approved to build.

## 5. Video summarize + speaker separation, Zoom-style (added Nov 8, 2026 ~2:54 AM PT, voice call — idea/question only, NOT approved to build)
- Essef asked: what if Drop could take a video, summarize it, and separate speakers — like Zoom meeting transcription.
- Feasibility: yes, locally on the PC — extract audio → transcribe (faster-whisper, already in the stack) → speaker diarization (separate who said what) → local LLM summary. Long videos are heavy (processing time, model size); speaker accuracy depends on audio quality and overlapping speech.
- NOTE: video features were PARKED by Essef Nov 6, 2026 ("Not right now") — no video transcription/summarization. UPDATE Nov 8 ~2:55 AM PT: he named speaker separation as the thing to do — "Let's do speaker separation. Maybe transcription from the video by taking the audio" — and said "that we could plan for future." So this is now a PLANNED future feature (plan it, do NOT build yet): priority order — (1) speaker separation, (2) video → audio → transcription. Still no build until he explicitly says go.

## 3. Notes storage — hide/encrypt notes on disk (added Nov 8, 2026 ~2:50 AM PT, voice call)
- Essef found his notes saved in plain readable JSON files in Drop's folder on his C drive — anyone opening them can read his notes, which compromises security.
- Next build should encapsulate the notes store so it is not easily accessible/readable in plain text — encrypt it (or otherwise obscure it) so opening the file directly reveals nothing useful.
- Must keep notes working exactly as now in the app (read/write/search/star/delete) — only the on-disk form changes.

## 7. Faster boot / cold-start loading (added Nov 10, 2026 ~11:06 PM PT, voice call — question only, NOT approved to build)
- Essef's complaint: every time he clicks to open the app, booting is slow. He wants the app to open much faster as soon as he double-clicks it.
- His warning: the last time lazy-loading was tried, it broke — the app kept reloading and reloading and reloading and made the whole thing slow. Any fix must NOT repeat that reload loop.
- Agreed approach (for the build brief, not a promise): show the file list instantly from the saved build (files first), load the AI model once in the background only after files appear, keep it in memory, and never re-scan old files or rebuild the list unless a file actually changes — AI second, only when search/sparkle is used.
- He also asked whether adding the convert features (§4) would make the app heavier — answer given: same size on disk, only the load timing changes.
- Status: idea/priority for the next build; Drop is docked, do NOT build yet.

## 6. Remote sharing via a localhost tunnel (added Nov 8, 2026 ~4:40 PM PT, voice call — question/idea only, NOT approved to build)
- Essef saw a video about sharing localhost with another user remotely for ~15 minutes and asked if it would work for Drop: could people see his files, upload files, copy text, and could he share files with them.
- How it works (no Drop changes needed): Drop already runs as a local web server on his PC; a tunnel tool (e.g. Cloudflare Tunnel, ngrok, VS Code port forwarding) gives it a temporary public link. Guests opening the link see the normal Drop web page and can view/download/upload/copy text per the address permissions — same as on WiFi.
- The 15 minutes is not fixed — it depends on the tool: Cloudflare Tunnel free stays up as long as the PC is on; ngrok free ~2 hours per session with a new link each time; VS Code lasts while the session is open.
- Requirement: the PC must be on and the Drop desktop app running — the tunnel is only a bridge to his machine; if Drop closes or the PC shuts down, the link goes dead. Address password recommended before sharing the link.
- Possible future feature (idea only): a built-in "Share remotely" button in Drop that starts a tunnel and copies the link. He has NOT said build it; Drop is docked.

## 8. Set Up Your Address does not actually change the address (noted Nov 15, 2026, voice call — before the tunneling-icon work)
- Essef's observation: changing the address in Set Up Your Addresses only renames the folders — it does not actually change the address. The address looks hard-coded (10.0.1.x).
- That was not the plan. The plan: your own HTTP link that anyone can access on the web.
- This is why the tunneling icon (§1) matters — tunneling is what produces that public HTTP link.
- Fix (Nov 15, 2026, voice call): the link must be dynamic, not hard-coded. Copy Address copies the live current link, and pasting that link in a browser must open the host's page — the localhost/files for that address.

## §9 (next update — NOT this build, Essef Nov 16, 2026 voice call): bigger/better translation engine
- Current: local Helsinki opus-mt (Xenova ONNX, onnxruntime), ~110 MB per language pair, downloaded once on first use from Hugging Face, cached under <data_dir>/mt_models/. Detection offline (common-words + Unicode script ranges).
- Problems Essef reported: translation renders poorly; Japanese and some other languages not detected (Japanese detection needs kana chars — kanji-only text gets read as Chinese; languages without a dedicated pair fall back to mul-en).
- Essef's call: "I do want a bigger better one. But for next update." — do NOT fold into the v3.1.2 round. Candidate for the following update: a bigger multilingual model (e.g. NLLB) — heavier download, needs a real change to dropit_mt.py. Still local, no cloud, no account (Drop's rule).
- §9 UPDATE (Essef Nov 16, 2026 voice call, ~10:25 AM PT — MOVED INTO v3.1.3): "the best translation model that should work just like Google Translate without flying off through the cloud... still have to be offline and done locally." Shipped in v3.1.3 as Meta NLLB-200-distilled-600M (Xenova ONNX int8, one ~910 MB pack, auto-fetched once) — see dropit_mt.py. Verified live: JA/KO/ZH/AR/BN/TH/VI/ES/DE/FR all natural; opus-mt kept as fallback. Honest limit: still not Google-level on every sentence (greedy decode, 600M params), kanji-only Japanese with no marker word still reads as Chinese, and first translate downloads ~910 MB once.

## §10 (next update — NOT this build, Essef Nov 16, 2026 voice call): file conversion
- Essef: "Oh, and the conversion. File conversion." — queued alongside §9 (bigger translation engine) for the NEXT update, not the v3.1.2 round.
- Scope is the §4 idea: convert via the Spark (✨) button — JPG→PNG, JPG→PDF, PDF→JPG, Word→PDF, PDF→Word. Feasibility from §4: image conversions and JPG→PDF straightforward locally; PDF→JPG needs page rendering; Word→PDF needs a converter (e.g. LibreOffice); PDF→Word hardest, never perfect. Still local, no cloud, no account (Drop's rule).

## §10 update (Essef Nov 16, 2026 voice call, dictating the flow): Convert lives in the Spark (✨) menu
- The Spark button's menu gets a NEW option called "Convert" (alongside Transcribe/Translate). Essef was mid-dictation on what happens after tapping Convert — flow not yet fully specified; do not build until he finishes describing it.

## §10 update (Essef Nov 16, 2026 voice call — Convert flow, dictated):
- Tapping Convert shows options based on what THAT file can convert to. JPG → PNG and other formats; PNG → JPG, PDF, and so on. Word and PDF compatibility too — as much compatibility as possible for converting.
- Also PDF tools in the same area: PDF merging, cropping PDF, editing PDF.
- Still queued for the NEXT update (not the v3.1.2 round). Still local, no cloud, no account.

## §10 update (Essef Nov 16, 2026 voice call — Convert popup design):
- Convert gets its OWN logo/icon in the Sparkle menu, matching the style of the Transcribe and other Sparkle icons.
- Clicking Convert opens a NEW POP-UP WINDOW. Each option inside has its own icon — colourful, classic, futuristic, elegant. The window must be well designed and work in BOTH light and dark settings.
- It must ACTUALLY convert the files — every conversion discussed (images, Word/PDF, PDF merge/crop/edit, video convert/compress/audio) must really work, not placeholders.
- Multi-select merge: select several pictures first (checkboxes), then Convert → merge to PDF, in the order picked.
- PDF edit options show ONLY for PDF files (never for JPG/PNG). Merge into PDF still offered for images.
- Video Convert options: convert to MP4, compress (file size / lower resolution), video → audio. Only shown for video files.
- PDF editor: built-in, local — add text, highlight, crop pages, draw/erase. Simple, not full Word-style editing.
- Still queued for the NEXT update (not the v3.1.2 round). Still local, no cloud, no account.

## §10 CORRECTION (Essef Nov 16, 2026 voice call): Convert moves to the CURRENT update
- "Yeah, so this will be for current update actually." — Convert (the whole §10 spec) is now part of the CURRENT update (v3.1.3), NOT the next update. The bigger translation engine (§9) STAYS for the next update.

## §10 update (Essef Nov 16, 2026 voice call — Convert pop-up layering):
- The Convert pop-up window must open ON TOP — never behind other UI, never unclickable, never unviewable. Highest z-index, always in front and clickable.

## §10 update (Essef Nov 16, 2026 voice call — Convert progress):
- After clicking Convert (choosing a conversion), it shows a PROGRESS BAR while the conversion runs — real progress, not a spinner.

## §10 update (Essef Nov 16, 2026 voice call — converted file destination, AGREED):
- When a conversion finishes, it ASKS where to save the converted file, with the original file's folder suggested as the default — one click to keep it next to the source file.

## §10 update (Essef Nov 16, 2026 voice call — Convert windows stay simple):
- No unnecessary messages or text inside the Convert windows. Simplifying is the key — options and icons only, minimal words.

## §11 (Essef Nov 16, 2026 voice call): QR code for the tunneling link
- The tunneling link needs a QR code too (like the LAN address QR). Otherwise sharing with someone in person is hard without copying the long random link — they should just scan the QR with their phone camera and open the link. Goes with the upcoming build (Convert update).

## §11 update (Essef Nov 16, 2026 voice call — tunnel QR placement):
- QR goes RIGHT BESIDE "Set Up Tunneling" in the window — in the title row at the top of the Set Up Tunneling window, clearly visible. Essef left the exact spot to us ("I can't really tell") — put it in the header row beside the title so it can't be missed.

## §11 update (Essef Nov 16, 2026 voice call — QR + timer pill):
- QR appears in the window the timer pill opens: clicking the countdown pill (D) opens Set Up Tunneling, and the QR is right there beside the title in that same window. So timer → window → QR, all in one place.

## §11 update (Essef Nov 16, 2026 voice call — QR beside the timer, no stop button there):
- NO stop button beside the timer pill. Instead, a QR goes beside the timer (QR icon/button that shows the tunnel link's QR). Stopping the tunnel still happens from the Set Up Tunneling window — just no stop button next to the timer itself.

## §12 (Essef Nov 16, 2026 voice call — v3.1.2 feedback, fix in next build):
- Uploading pill placement on MOBILE WEB + APK is incorrect in v3.1.2 — it sits too high in the slogan spot. Move it A BIT LOWER (same spot, just lower). D pill stays where it is (untouched).

## §12 update (Essef Nov 16, 2026 voice call — pill vs Share Text card):
- The uploading pill on mobile web + APK is kind of MERGED with the Share Text card below it — no clear separation. Fix: move it a bit lower AND make sure it sits clearly separate from the Share Text card (its own space, not touching/merging with that card).

## §12 update (Essef Nov 16, 2026 voice call — pill final placement):
- Do NOT resize the cards. Do NOT bring back the scroller (would look ugly).
- Make the pill a LITTLE THICKER and place it LOWER — right above the bottom tab-bar pill (Upload / Notes / Files / Search), just above that bar. Centred.

## §13 (Essef Nov 16, 2026 voice call — APPROVED for the CURRENT build, v3.1.3): upload-complete drop-in animation
- After an upload completes, the uploading pill slides/drops down into Shared Files and merges into the new file row as the file appears — a smooth animation (pill flies to the row, row fades in). Feasible front-end animation (animate pill to the new row's position, then reveal the row).
- Essef first asked if it's possible — yes. Then, same call: "Current bill. So make sure work on all the things we talked about for now. These are all the updates. For the current build." — that approves the animation for the current build (v3.1.3), web version.

## §14 (Essef Nov 16, 2026 voice call — CURRENT build, v3.1.3): water-drop sound for successfully sent files
- The lock sound and the send-file sound are too similar — they use the same sound effect.
- Use a DIFFERENT sound effect for successfully sent files: a water drop. On ALL platforms.
- The lock sound stays as it is — only the sent-file success sound changes.

## §14 (Essef Nov 16, 2026 voice call — v3.1.3 wording fix, Set Up Tunneling window):
- Current text (dropit.py lines 4404, 8971-8972): "Copied from Set Up Your Addresses — change it there, not here." (Address row subtext, plus the locked/open JS variants).
- REFINED wording: "Change it in Set Up Your Addresses." (locked variant: "Locked — guests need the password. Change it in Set Up Your Addresses."). Shorter, cleaner, same meaning. Apply in the v3.1.3 build.

## §15 (Essef Nov 16, 2026 voice call — v3.1.3, Set Up Tunneling window fixes):
- "Turn On Tunneling" button must be SOLID BLUE (#277ff0) with WHITE text — like Send Text / Open and the other buttons.
- Set Up Tunneling has NO light-mode compatibility: in light mode the checkbox text disappears. Fix light mode so all checkbox labels/text in the window stay visible (dark text on light background, matching the app's light theme).

## §16 (Essef Nov 16, 2026 voice call — v3.1.3, tunnel-on pop-up light mode):
- The "Tunneling is on" pop-up message also has NO light-mode compatibility. Give it proper light mode too (readable text, light background, matching the app's light theme) — same fix as §15's window.

## §16 update (Essef Nov 16, 2026 voice call — tunnel-on pop-up QR):
- The "Tunneling is on" pop-up ALSO gets the QR code — placed somewhere good in the pop-up so it's easy to read and clearly visible (e.g. beside/below the link, big enough to scan at a glance).

## §17 (Essef Nov 16, 2026 voice call — v3.1.3, timer light mode):
- The countdown timer pill also has NO light-mode compatibility — it looks really weird in light mode. Give the timer pill proper light mode (readable amber/dark text on a light chip, matching the app's light theme) on all surfaces.
