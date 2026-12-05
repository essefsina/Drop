"""Local translation for DropIt - on-device, no accounts, no cloud.

Pipeline (v3.1.3):
  1. Offline language detect (common-words + script ranges).
  2. English: return the text unchanged.
  3. Otherwise: Meta's NLLB-200-distilled-600M (Xenova ONNX export),
     ONE model for 200 languages, downloaded once on first use
     (~910 MB, kept under <data_dir>/mt_models/) and translated
     with onnxruntime. Replaces the old per-language opus-mt pairs
     as the primary engine: opus-mt rendered poorly, missed
     Japanese (kanji-only text read as Chinese) and fell back to
     the weak mul-en pair for languages without a dedicated model.
  4. Fallback: if the NLLB pack cannot be fetched/loaded (no disk
     space, no network), the old Xenova opus-mt pair for the
     language is used instead, exactly as before.

Only needs onnxruntime + tokenizers + numpy (already bundled for AI search).
"""
from __future__ import annotations

from collections.abc import Callable
import json
import os
import re
import shutil
import threading
import urllib.request

_TIMEOUT = 30
_DL_TIMEOUT = 600
_CHUNK_TOKENS = 400

# --- local language detection ---------------------------------------------
# Common words per language (lowercase). Script ranges handled separately.
_COMMON = {
    "en": "the be to of and a in that have i it for not on with he as you do at is are was were this these those will would can could should has had been who what when where why how which their there then than they we our us your my me him her his she its an or but if so no yes all any some such only own same other into over after before between through during above below up down out off again further once here both each few more most nor too very just now don hello world thanks please good morning day man woman child house water bread",
    "es": "el la de que y a en un ser se no haber por con su para como estar tener los las del al lo le les me te nos os mi mis tu tus su sus este esta estos estas ese esa esos esas aquí hay más muy pero porque cuando donde cual cuales quien quienes cuyo cuya cuyos cuyas también tan tanto toda todo todos nada algo alguien siempre nunca jamás hoy ayer mañana ahora después antes durante entre hacia hasta desde sobre bajo tras durante mediante según sin sobre tras hola gracias favor buenos días mundo amigo casa agua está son",
    "fr": "le de un être et à il avoir ne je son que se qui ce dans en du elle au aux des les des du de la le les un une des du de la le la les un une et est sont était étaient être avoir avait avaient faire fait font allons allez ils elles nous vous ils elles on y en plus moins très bien mal oui non pas plus moins aussi ainsi donc car comme quand où comment pourquoi parce que lequel laquelle lesquels lesquelles dont duquel desquels bonjour tout tous toute toutes monde merci avec pour sur bon bonne jour nuit homme femme enfant maison eau pain fromage vin",
    "de": "der die und in den von zu das mit sich des auf für ist im dem nicht ein eine einer eines einem einen als auch es an werden aus bei nach wird noch war waren haben hatte hatten sein sind war waren wurde wurden werden kann können muss müssen soll sollen will wollen darf dürfen mag mögen möchte möchten aber oder wenn dann denn doch nur schon noch sehr mehr weniger hier dort wo wohin woher warum wie was wer wen wem wessen welche welcher welches hallo danke bitte guten morgen welt mann frau kind haus wasser brot gut",
    "it": "il di che e la per un in è con non si una da come dei al del allo alla ai agli dal dallo dalla dai dagli nel nello nella nei negli sul sullo sulla sui sugli dal dello dalla dai dagli del dello della dei degli un uno una che chi cui dove quando perché come quanto quale quali quanto tutto tutti tutta tutte molto poco più meno bene male sì no forse sempre mai oggi ieri domani adesso dopo prima durante tra fra verso fino da a di in con su per tra fra ciao grazie prego buongiorno mondo uomo donna bambino casa acqua pane vino",
    "pt": "o de a e do da em um para com não uma os no se na por mais como mas foi ao ele dela dele isto isso aquilo aqui aí ali agora hoje ontem amanhã depois antes durante entre até desde sobre sob trás muito pouco mais menos bem mal sim não talvez sempre nunca hoje ontem amanhã olá obrigado obrigada favor bom dia mundo homem mulher criança casa água pão vinho são",
    "nl": "de het een van en in op dat is te voor met als zijn er aan door over tegen onder tussen naar uit om tot al niet geen wel zou zullen kunnen moeten mogen willen worden werd werden heeft hadden zijn was waren hallo dank bedankt goedemorgen wereld man vrouw kind huis water brood goed",
    "ru": "и в не на я быть он с а как по это она к у ты из мы вы они меня тебя себя нас вас их его её наш ваш их это то эти этот эта привет спасибо пожалуйста здравствуйте мир человек женщина ребёнок дом вода хлеб да нет хорошо",
    "hi": "और है के में से पर यह वह नहीं को ने का की तो भी अब जब तब क्या क्यों कैसे कहाँ कौन किस जिसे नमस्ते धन्यवाद कृपया दुनिया आदमी औरत बच्चा घर पानी रोटी अच्छा",
    "bn": "এবং হয় এর মধ্যে থেকে পর এই তা না কে কি কেন কিভাবে কোথায় নমস্কার ধন্যবাদ দয়া বিশ্ব মানুষ মহিলা শিশু বাড়ি পানি রুটি ভালো",
    "tr": "bir ve bu için de da ne ile çok olarak değil mi mu mü mı merhaba teşekkürler lütfen dünya adam kadın çocuk ev su ekmek iyi gün",
    "pl": "i w nie na z do się o jest jak że ale czy to tam gdzie kiedy cześć dziękuję proszę dzień dobry świat mężczyzna kobieta dziecko dom woda chleb tak dobrze",
    # v3.1.3 (NLLB): extra Latin-script languages the new engine
    # covers. Each word here must occur in NO other list -- the
    # detector needs a strict winner, so a word shared by two
    # languages (e.g. "du" in French/Swedish/Danish/Norwegian)
    # ties the score and detects nothing. Scandinavian and
    # Catalan lists are therefore short on purpose: only the
    # words that separate them survive.
    "sv": "aldrig alltid att av barn bra bröd det din efter för före genom god han har hej hon hus idag igår imorgon inte ja jag kan kunde kvinna lite mellan mig min morgon mycket nej nu och ska skulle som tack till under var vara vatten vi vill världen är över",
    "da": "af altid brød dag før gennem godmorgen går hun ikke jeg kunne kvinde lidt mand meget mellem og skal til vand verden vil være",
    "no": "aldri etter gjennom hei kvinne meg mellom nå takk vann veldig",
    "fi": "aikana aina ei eilen ennen että huomenna huomenta huono hyvin hyvä hyvää hän joka jälkeen kiitos koskaan kuin kuka kun lapsi leipä läpi maailma mies miksi mikä milloin minä missä miten nainen nuo nyt nämä olen olla paljon talo tuo tämä tänään varten vesi vähän välillä yksi yli",
    "cs": "ahoj ano by byl byla byli bylo během chléb co dnes dobrý dítě děkuji dům hodně jsem jsi jsme jsou jste kde kdo kdy která které který mezi muž málo nikdy potom prosím protože proč před přes skrz svět také teď velmi voda včera vždy zítra že žena",
    "hu": "ahol akkor amikor az azért csak egy előtt férfi fölött gyerek ha hogy hogyan holnap ház igen jó kenyér kevés kérem köszönöm közben között ma melyik mert milyen mindig mint miért nagyon napot nem nő soha sok szia tegnap után világ volt víz át és",
    "ro": "acum apă azi bun bună bărbat care casă cel cine copil cum când cât că după femeie foarte fost lume mereu mult mulțumesc mâine niciodată peste prin puțin pâine rog sunt timpul unde ziua în înainte între și",
    "id": "ada adalah air akan anak antara atas baik banyak besok bisa boleh dan dari dengan dunia halo hari harus ini itu juga kami kamu kasih ke kemarin kita kurang lebih mau melalui mereka pada pagi pernah pria roti rumah sangat saya sebagai sebelum sedikit sekarang selalu selama selamat setelah sudah terima tidak tolong untuk wanita ya yang",
    "vi": "anh bao buổi bánh bây bạn cho chào chúng chị có cũng cảm của giới giờ giữa hôm hơn họ khi không luôn là muốn mì nay ngày nhiều nhà như nước nữ phải phụ qua rất sau sáng sẽ thế thể trong trên trước trẻ tôi tốt từ và vâng với xin ít ông đàn đã đến ơn",
    "ca": "abans ahir aigua alguna algú amb aquest aquesta aquestes aquests ara avui cap cosa demà després dona durant els ens gràcies hi ho home li molt més món nen pa perquè però plau quan quin quina quines quins res seu sota també tant teu tota tots",
}
_COMMON_SETS = {l: set(w.split()) for l, w in _COMMON.items()}


def _script_lang(text: str) -> str | None:
    """Identify the language of non-Latin scripts via Unicode ranges.

    Judged by share of *letters* (not raw characters), so mixed content —
    e.g. a product photo whose OCR mixes English brand words with Chinese
    text — still detects correctly when the foreign script is a real
    presence (>= 25% of letters). Returns None for Latin text.
    """
    han = kana = hangul = arabic = hebrew = 0
    cyrillic = greek = deva = beng = thai = armenian = georgian = 0
    # v3.1.3: kanji-only Japanese has no kana to tell it from
    # Chinese, so track Japanese-only kanji (never used in Chinese)
    # and Ukrainian-only Cyrillic letters (і ї є ґ) as tiebreakers.
    ja_only = uk_only = 0
    _JA_ONLY_KANJI = set("々〆峠辻凛凪榊込働畑匂枠栃欅辻噂遙")
    _UK_ONLY_CYR = set("іїєґІЇЄҐ")
    letters = 0
    for c in text:
        if not c.isalpha():
            continue
        letters += 1
        o = ord(c)
        if c in _JA_ONLY_KANJI:
            ja_only += 1
        if c in _UK_ONLY_CYR:
            uk_only += 1
        if 0x3040 <= o <= 0x30FF:
            kana += 1
        elif 0x4E00 <= o <= 0x9FFF:
            han += 1
        elif 0xAC00 <= o <= 0xD7A3:
            hangul += 1
        elif 0x0600 <= o <= 0x06FF or 0x0750 <= o <= 0x077F:
            arabic += 1
        elif 0x0590 <= o <= 0x05FF:
            hebrew += 1
        elif 0x0400 <= o <= 0x04FF:
            cyrillic += 1
        elif 0x0370 <= o <= 0x03FF:
            greek += 1
        elif 0x0900 <= o <= 0x097F:
            deva += 1
        elif 0x0980 <= o <= 0x09FF:
            beng += 1
        elif 0x0E00 <= o <= 0x0E7F:
            thai += 1
        elif 0x0530 <= o <= 0x058F:
            armenian += 1
        elif 0x10A0 <= o <= 0x10FF:
            georgian += 1
    if letters < 4:
        return None

    def share(n):
        return n / letters

    if kana >= 2 and share(kana + han) >= 0.25:
        return "ja"  # kana exists only in Japanese
    if share(hangul) >= 0.25:
        return "ko"
    if share(han) >= 0.25:
        # Kanji-only text: Japanese-only kanji, or words that are
        # Japanese (日本語 = "Japanese language", 私 = "I", 今日/明日,
        # 頑張, 桜, 電車...) mark it Japanese. Bare kanji with no
        # marker (e.g. 日本国憲法) stays Chinese -- genuinely
        # ambiguous even for a reader without context.
        if ja_only >= 1:
            return "ja"
        for _w in ("日本語", "私", "僕", "俺", "頑張", "桜", "寿司",
                   "漫画", "今日", "明日", "昨日", "先生", "先輩",
                   "電車", "新幹線"):
            if _w in text:
                return "ja"
        return "zh"
    if share(arabic) >= 0.25:
        return "ar"
    if share(hebrew) >= 0.25:
        return "he"
    if share(cyrillic) >= 0.25:
        if uk_only >= 2:
            return "uk"  # і/ї/є/ґ occur in Ukrainian, not Russian
        return "ru"
    if share(greek) >= 0.25:
        return "el"
    if share(deva) >= 0.25:
        return "hi"
    if share(beng) >= 0.25:
        return "bn"
    if share(thai) >= 0.25:
        return "th"
    if share(armenian) >= 0.25:
        return "hy"
    if share(georgian) >= 0.25:
        return "ka"
    return None

def detect_lang(text: str | None) -> str | None:
    """Return the ISO-639-1 language code for the text, or None if unsure.

    Runs fully offline. Non-Latin scripts are identified by Unicode ranges
    (definitive); Latin scripts fall back to common-word frequency scoring.
    Returns None for empty text or when no language has a clear majority —
    callers treat that as "unknown", never as English.
    """
    t = (text or "").strip().lower()
    if not t:
        return None
    sl = _script_lang(t)
    if sl:
        return sl
    words = re.findall(r"[a-z\u00c0-\u024f\u1e00-\u1eff]{2,}", t)
    if not words:
        return None
    scores = {}
    for lang, common in _COMMON_SETS.items():
        scores[lang] = sum(1 for w in words if w in common)
    best = max(scores, key=scores.get)
    # need a clear signal; short text gets a break (1 hit is a hint)
    ranked = sorted(scores.values(), reverse=True)
    nwords = len(words)
    if ranked[0] >= 2 and ranked[0] > ranked[1]:
        return best
    if nwords <= 12 and ranked[0] == 1 and ranked[1] == 0:
        return best
    return None


# --- local ONNX translation -----------------------------------------------
# Xenova's ONNX exports of Helsinki-NLP opus-mt. Quantized variants keep each
# pair around ~110 MB. Pairs without a dedicated model fall back to mul-en.
_PAIR_FALLBACK = {"pt": "mul", "hi": "mul", "bn": "mul"}
_HF = "https://huggingface.co"
_PAIR_FILES = (
    "onnx/encoder_model_quantized.onnx",
    "onnx/decoder_model_quantized.onnx",
    "tokenizer.json",
    "config.json",
    "generation_config.json",
)

_lock = threading.RLock()  # RLock, not Lock: _get_pair_mt holds the
# lock while _ensure_pair downloads, and the download progress callback
# re-acquires it. A plain Lock deadlocks on every first-use pack
# download (verified live, 2026-10-31). Sole v2.7.82 change kept in
# the v2.7.83 revert; everything else from 2.7.82 was removed.
_sessions = {}  # pair -> _PairMT
# v3.1.6: session key -> pack signature at the last FAILED model
# construction. A pack whose files load but whose model cannot be
# built (corrupt/partial files, wrong tokenizer) used to be
# re-constructed -- tokenizer load + ONNX session attempts -- on
# EVERY translate before falling back, i.e. Translate "loaded"
# every time while Transcribe reused its cached model. Now a
# failed construction is remembered until the pack files change
# (re-download / repair), so the next call goes straight to the
# fallback instead of paying another failed load.
_failed_sigs = {}  # session key -> _pack_sig(directory)
_PACK_LOCAL_FILES = ("encoder.onnx", "decoder.onnx", "tokenizer.json",
                     "config.json", "generation_config.json")


def _pack_sig(directory: str) -> tuple:
    """(name, size, mtime) per pack file -- cheap, no file reads.

    Two signatures match only when no pack file changed, so a
    re-download or repair always retries the construction."""
    sig = []
    for name in _PACK_LOCAL_FILES:
        try:
            st = os.stat(os.path.join(directory, name))
            sig.append((name, st.st_size, st.st_mtime_ns))
        except OSError:
            sig.append((name, None, None))
    return tuple(sig)
_dl_progress = {}  # pair -> {"file": str, "done": int, "total": int|None}


class InsufficientDiskSpace(OSError):
    """Raised when the disk can't fit a translation-pack download."""


def _mb(n: int) -> str:
    """Bytes -> '123 MB', for logs and user-facing messages."""
    return "%d MB" % (n / 1048576)


def _check_space(dest: str, need_bytes: int) -> None:
    """Raise InsufficientDiskSpace when dest's disk can't fit need_bytes.

    Skips the check when free space can't be determined - the download
    itself will surface any real filesystem error.
    """
    try:
        free = shutil.disk_usage(os.path.dirname(os.path.abspath(dest))).free
    except OSError:
        return
    if free < need_bytes:
        raise InsufficientDiskSpace(
            "need %s free, only %s available" % (_mb(need_bytes), _mb(free)))


def download_progress() -> dict[str, dict[str, str | int | None]]:
    """Snapshot of any in-flight translation-pack downloads.

    Returns {pair: {"file": str, "done": int, "total": int|None}} —
    an empty dict when idle. Polled by the UI so a first-use pack
    download shows real progress instead of a frozen loading state.
    """
    with _lock:
        return {p: dict(s) for p, s in _dl_progress.items()}


def _pair_dir(data_dir: str | None, pair: str) -> str:
    """Directory the ONNX files for one language pair live in (created)."""
    d = os.path.join(data_dir or ".", "mt_models", pair)
    os.makedirs(d, exist_ok=True)
    return d


def _download(url: str, dest: str, timeout: int = _DL_TIMEOUT,
              progress: Callable[[int, int | None], None] | None = None) -> None:
    """Download a file, optionally reporting progress.

    Interrupted downloads resume: bytes already sitting in
    `<dest>.part` are continued with an HTTP Range request instead of
    being restarted from zero. If the server ignores the Range request,
    the partial file is discarded and the download restarts cleanly.
    The file only appears at `dest` once the download completes.

    progress(done_bytes, total_bytes_or_None) is called before the first
    chunk and after every chunk so the UI can show bytes downloaded.

    Raises urllib errors and OSError on network / filesystem failures,
    and InsufficientDiskSpace when the destination disk can't fit the
    remaining bytes (checked before the first byte is written).
    """
    part = dest + ".part"
    start = os.path.getsize(part) if os.path.isfile(part) else 0
    headers = {"User-Agent": "Mozilla/5.0"}
    if start:
        headers["Range"] = "bytes=%d-" % start
    try:
        r = urllib.request.urlopen(
            urllib.request.Request(url, headers=headers), timeout=timeout)
    except urllib.error.HTTPError as e:
        # 416 = our partial file is already the whole file - done.
        if start and e.code == 416:
            os.replace(part, dest)
            if progress:
                progress(start, start)
            return
        raise
    with r:
        status = getattr(r, "status", 200)
        resumed = bool(start) and status == 206
        if start and not resumed:
            # Server ignored the Range request - start over.
            start = 0
        try:
            if resumed:
                # Content-Range looks like "bytes 100-199/1000".
                total = int(r.headers.get("Content-Range", "").rsplit("/", 1)[1])
            else:
                total = int(r.headers.get("Content-Length") or 0)
            total = total or None
        except (TypeError, ValueError, IndexError):
            total = None
        done = start
        print("[dropit_mt] downloading %s (%s)%s" %
              (os.path.basename(dest),
               _mb(total) if total else "size unknown",
               " - resuming at %s" % _mb(start) if start else ""))
        if total:
            # Fail fast with a clear message instead of dying mid-download.
            _check_space(dest, total - done)
        with open(part, "ab" if start else "wb") as f:
            if not resumed:
                # Fresh "wb" truncates on open anyway; this clears a stale
                # partial file when the server ignored our Range request.
                f.truncate(0)
            if progress:
                progress(done, total)
            while True:
                chunk = r.read(1024 * 256)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    os.replace(part, dest)


def _ensure_pair(pair: str, data_dir: str | None) -> str:
    """Download + cache one translation pair from Hugging Face.

    Skips files already on disk, repairs tokenizer.json's precompiled
    normalizer (rejected by the Rust tokenizers loader), and verifies
    every expected file landed. Returns the pair directory.

    Raises RuntimeError when a pair file is missing after the download,
    urllib errors on network failure.
    """
    repo = f"Xenova/opus-mt-{pair}-en"
    d = _pair_dir(data_dir, pair)
    names = {
        "onnx/encoder_model_quantized.onnx": "encoder.onnx",
        "onnx/decoder_model_quantized.onnx": "decoder.onnx",
        "tokenizer.json": "tokenizer.json",
        "config.json": "config.json",
        "generation_config.json": "generation_config.json",
    }
    for remote, local in names.items():
        dest = os.path.join(d, local)
        if os.path.isfile(dest) and os.path.getsize(dest) > 0:
            continue

        def _report(done, total, _pair=pair, _local=local):
            with _lock:
                _dl_progress[_pair] = {"file": _local, "done": done,
                                       "total": total}

        try:
            _download(f"{_HF}/{repo}/resolve/main/{remote}", dest,
                      progress=_report)
        finally:
            with _lock:
                _dl_progress.pop(pair, None)
    # Xenova's tokenizer.json ships a null precompiled normalizer that the
    # Rust tokenizers loader rejects - drop it once at download time.
    tj = os.path.join(d, "tokenizer.json")
    try:
        with open(tj, encoding="utf-8") as f:
            td = json.load(f)
        norm = td.get("normalizer")
        if isinstance(norm, dict) and norm.get("precompiled_charsmap") is None:
            td["normalizer"] = None
            with open(tj, "w", encoding="utf-8") as f:
                json.dump(td, f)
    except Exception:
        pass
    for local in names.values():
        p = os.path.join(d, local)
        if not os.path.isfile(p) or os.path.getsize(p) == 0:
            raise RuntimeError(f"pair file missing: {local}")
    return d


class _PairMT:
    """One loaded opus-mt language pair: tokenizer + encoder/decoder."""

    def __init__(self, directory: str) -> None:
        import numpy as _np  # noqa: F401  (kept local; cheap)
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self._np = _np
        self.tok = Tokenizer.from_file(os.path.join(directory, "tokenizer.json"))
        with open(os.path.join(directory, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        with open(os.path.join(directory, "generation_config.json"), encoding="utf-8") as f:
            gen = json.load(f)
        self.pad_id = cfg["pad_token_id"]
        self.eos_id = cfg["eos_token_id"]
        self.dec_start = gen.get("decoder_start_token_id", self.pad_id)
        so = ort.SessionOptions()
        so.log_severity_level = 3
        self.enc = ort.InferenceSession(
            os.path.join(directory, "encoder.onnx"), sess_options=so,
            providers=["CPUExecutionProvider"])
        self.dec = ort.InferenceSession(
            os.path.join(directory, "decoder.onnx"), sess_options=so,
            providers=["CPUExecutionProvider"])

    def _split(self, text: str) -> list[str]:
        """Split into ~400-token chunks on sentence boundaries.

        Every chunk stays under the encoder's 512-token window. Pure
        function of the tokenizer — no model state involved.
        """
        return _split_text(self.tok, text)

    def _translate_chunk(self, ch: str) -> str:
        """Run encoder/decoder inference on one chunk; no splitting."""
        np = self._np
        e = self.tok.encode(ch)
        ids = e.ids[:512] or [self.pad_id]
        ids_np = np.array([ids], dtype=np.int64)
        mask_np = np.array([[1] * len(ids)], dtype=np.int64)
        hs = self.enc.run(
            ["last_hidden_state"],
            {"input_ids": ids_np, "attention_mask": mask_np})[0]
        out_ids = [self.dec_start]
        max_new = min(512, len(ids) * 2 + 20)
        for _ in range(max_new):
            d_np = np.array([out_ids], dtype=np.int64)
            logits = self.dec.run(
                ["logits"],
                {"input_ids": d_np,
                 "encoder_attention_mask": mask_np,
                 "encoder_hidden_states": hs.astype(np.float32)})[0]
            nxt = int(np.argmax(logits[0, -1]))
            if nxt == self.eos_id:
                break
            out_ids.append(nxt)
        return self.tok.decode(out_ids[1:], skip_special_tokens=True)

    def translate(self, text: str) -> str:
        """Translate text chunk-by-chunk with greedy decoder generation."""
        out_chunks = [self._translate_chunk(ch) for ch in self._split(text)]
        return " ".join(out_chunks).strip()


def _split_text(tok, text: str) -> list[str]:
    """Split into ~400-token chunks on sentence boundaries (shared by
    the opus-mt and NLLB engines; pure function of the tokenizer)."""
    sents = re.split(r"(?<=[.!?\n])\s+", text)
    chunks, cur, cur_n = [], [], 0
    for s in sents:
        n = len(tok.encode(s).ids) or 1
        if cur and cur_n + n > _CHUNK_TOKENS:
            chunks.append(" ".join(cur))
            cur, cur_n = [], 0
        cur.append(s)
        cur_n += n
    if cur:
        chunks.append(" ".join(cur))
    return [c for c in chunks if c.strip()] or [text]


# --- NLLB-200-distilled-600M (primary engine, v3.1.3) ---------------------
# One model, 200 languages (FLORES-200 codes). Xenova ONNX export,
# quantized int8: encoder ~419 MB + decoder ~471 MB + tokenizer
# ~17 MB = ~907 MB on first use. Verified live Nov 16, 2026:
# JA/KO/ZH/AR/BN/TH/VI/ES/DE/FR all translate to natural English
# (e.g. JA "今日は天気がいいので、公園に散歩に行きました" ->
# "Today, because the weather is nice, I went for a walk in the
# park."). The old opus-mt ja-en pair on the same sentences gave
# rougher output ("It was fine today..." / "It's difficult
# Learning Japanese It's hard...").
#
# Two load-bearing details, both found the hard way:
#  - The tokenizer's post-processor prepends eng_Latn and appends
#    EOS by itself, so the source code is set by REPLACING the
#    first id, not by prepending another language token (a double
#    language token makes the model output garbage).
#  - The decoder must be seeded with [eos_id, tgt_lang_id] --
#    decoder_start_token_id FIRST, then the forced-BOS target
#    language token. Seeding with [tgt_lang_id] alone makes the
#    decoder loop ("is is is...", "y y y...") forever.
_NLLB_REPO = "Xenova/nllb-200-distilled-600M"
_NLLB_DIRNAME = "nllb-200-distilled-600M"
_NLLB_NEED_BYTES = 950_000_000  # ~907 MB pack, rounded up
_NLLB_FILES = {
    "onnx/encoder_model_quantized.onnx": "encoder.onnx",
    "onnx/decoder_model_quantized.onnx": "decoder.onnx",
    "tokenizer.json": "tokenizer.json",
    "config.json": "config.json",
    "generation_config.json": "generation_config.json",
}
# ISO-639-1 (what detect_lang returns) -> NLLB FLORES-200 code.
# NOTE: Arabic is arb_Arab (ara_Arab does not exist in the
# tokenizer -- token_to_id returns None and the translate call
# crashes). Chinese defaults to Simplified (zho_Hans); the
# detector cannot tell Hans from Hant.
_NLLB_CODES = {
    "en": "eng_Latn", "es": "spa_Latn", "fr": "fra_Latn",
    "de": "deu_Latn", "it": "ita_Latn", "pt": "por_Latn",
    "nl": "nld_Latn", "ru": "rus_Cyrl", "hi": "hin_Deva",
    "bn": "ben_Beng", "tr": "tur_Latn", "pl": "pol_Latn",
    "sv": "swe_Latn", "da": "dan_Latn", "no": "nob_Latn",
    "fi": "fin_Latn", "cs": "ces_Latn", "hu": "hun_Latn",
    "ro": "ron_Latn", "id": "ind_Latn", "vi": "vie_Latn",
    "ca": "cat_Latn", "uk": "ukr_Cyrl",
    "ja": "jpn_Jpan", "ko": "kor_Hang", "zh": "zho_Hans",
    "ar": "arb_Arab", "he": "heb_Hebr", "el": "ell_Grek",
    "th": "tha_Thai", "hy": "hye_Armn", "ka": "kat_Geor",
}


def _repair_tokenizer(tj: str) -> None:
    """Drop a null precompiled normalizer from tokenizer.json (the
    Rust tokenizers loader rejects it). Shared by both engines."""
    try:
        with open(tj, encoding="utf-8") as f:
            td = json.load(f)
        norm = td.get("normalizer")
        if isinstance(norm, dict) and norm.get("precompiled_charsmap") is None:
            td["normalizer"] = None
            with open(tj, "w", encoding="utf-8") as f:
                json.dump(td, f)
    except Exception:
        pass


def _ensure_nllb(data_dir: str | None) -> str:
    """Download + cache the NLLB pack (same resume/progress pattern
    as _ensure_pair). Returns the pack directory. Raises
    InsufficientDiskSpace when ~950 MB cannot fit, urllib errors on
    network failure."""
    d = _pair_dir(data_dir, _NLLB_DIRNAME)
    missing = [local for local in _NLLB_FILES.values()
               if not (os.path.isfile(os.path.join(d, local))
                       and os.path.getsize(os.path.join(d, local)) > 0)]
    if missing:
        _check_space(os.path.join(d, "encoder.onnx"), _NLLB_NEED_BYTES)
    for remote, local in _NLLB_FILES.items():
        dest = os.path.join(d, local)
        if os.path.isfile(dest) and os.path.getsize(dest) > 0:
            continue

        def _report(done, total, _local=local):
            with _lock:
                _dl_progress[_NLLB_DIRNAME] = {"file": _local, "done": done,
                                               "total": total}

        try:
            _download(f"{_HF}/{_NLLB_REPO}/resolve/main/{remote}", dest,
                      progress=_report)
        finally:
            with _lock:
                _dl_progress.pop(_NLLB_DIRNAME, None)
    _repair_tokenizer(os.path.join(d, "tokenizer.json"))
    for local in _NLLB_FILES.values():
        p = os.path.join(d, local)
        if not os.path.isfile(p) or os.path.getsize(p) == 0:
            raise RuntimeError(f"nllb file missing: {local}")
    return d


class _NllbMT:
    """The NLLB-200-distilled-600M pack: one tokenizer + encoder /
    decoder pair for every supported language."""

    def __init__(self, directory: str) -> None:
        import numpy as _np  # noqa: F401  (kept local; cheap)
        import onnxruntime as ort
        from tokenizers import Tokenizer
        self._np = _np
        self.tok = Tokenizer.from_file(os.path.join(directory, "tokenizer.json"))
        with open(os.path.join(directory, "config.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        self.pad_id = cfg["pad_token_id"]
        self.eos_id = cfg["eos_token_id"]
        self.tgt_id = self.tok.token_to_id("eng_Latn")
        if self.tgt_id is None:
            raise RuntimeError("nllb tokenizer has no eng_Latn token")
        so = ort.SessionOptions()
        so.log_severity_level = 3
        self.enc = ort.InferenceSession(
            os.path.join(directory, "encoder.onnx"), sess_options=so,
            providers=["CPUExecutionProvider"])
        self.dec = ort.InferenceSession(
            os.path.join(directory, "decoder.onnx"), sess_options=so,
            providers=["CPUExecutionProvider"])

    def _split(self, text: str) -> list[str]:
        return _split_text(self.tok, text)

    def _translate_chunk(self, ch: str, src_code: str) -> str:
        """Run encoder/decoder inference on one chunk; no splitting.

        Encoder input: the tokenizer's own ids with the first id
        (the post-processor's default eng_Latn) REPLACED by the
        source language token. Decoder seed: [eos_id, eng_Latn] --
        decoder_start first, then the forced-BOS target token.
        Seeding with the target token alone loops forever.
        """
        np = self._np
        ids = self.tok.encode(ch).ids
        src_id = self.tok.token_to_id(src_code)
        if src_id is None:
            raise RuntimeError("no nllb token for %s" % src_code)
        if ids:
            ids[0] = src_id
        else:
            ids = [src_id]
        ids = ids[:512]
        ids_np = np.array([ids], dtype=np.int64)
        mask_np = np.array([[1] * len(ids)], dtype=np.int64)
        hs = self.enc.run(
            ["last_hidden_state"],
            {"input_ids": ids_np, "attention_mask": mask_np})[0]
        out_ids = [self.eos_id, self.tgt_id]
        max_new = min(512, len(ids) * 2 + 20)
        for _ in range(max_new):
            d_np = np.array([out_ids], dtype=np.int64)
            logits = self.dec.run(
                ["logits"],
                {"input_ids": d_np,
                 "encoder_attention_mask": mask_np,
                 "encoder_hidden_states": hs.astype(np.float32)})[0]
            nxt = int(np.argmax(logits[0, -1]))
            if nxt == self.eos_id:
                break
            out_ids.append(nxt)
        return self.tok.decode(out_ids[2:], skip_special_tokens=True)

    def translate(self, text: str, src_code: str) -> str:
        """Translate text chunk-by-chunk with greedy decoder generation."""
        out_chunks = [self._translate_chunk(ch, src_code)
                      for ch in self._split(text)]
        return " ".join(out_chunks).strip()


def _get_nllb_mt(data_dir: str | None) -> _NllbMT:
    """Thread-safe cached loader: one _NllbMT for the whole app.

    v3.1.6: logs the (one-time) load, so the server log proves
    the model loads once per process and later translates reuse
    it -- Transcribe's models are module-global singletons the
    same way (dropit_ai._sess/_tok, _ocr, _indra). A failed
    construction is remembered (see _failed_sigs) until the pack
    files change, never retried on every call."""
    with _lock:
        mt = _sessions.get("nllb")
        if mt is not None:
            return mt
        directory = _ensure_nllb(data_dir)
        sig = _pack_sig(directory)
        if _failed_sigs.get("nllb") == sig:
            raise RuntimeError("nllb pack failed to load before "
                               "(files unchanged)")
        try:
            mt = _NllbMT(directory)
        except Exception:
            _failed_sigs["nllb"] = sig
            raise
        _sessions["nllb"] = mt
        _failed_sigs.pop("nllb", None)
        print("[dropit_mt] NLLB model loaded "
              "(cached in memory for this session)", flush=True)
        return mt


def _get_pair_mt(pair: str, data_dir: str | None) -> _PairMT:
    """Thread-safe cached loader: one _PairMT per language pair.

    v3.1.6: logs the (one-time) load -- see _get_nllb_mt. A
    failed construction is remembered (see _failed_sigs) until
    the pair files change, never retried on every call."""
    with _lock:
        mt = _sessions.get(pair)
        if mt is not None:
            return mt
        directory = _ensure_pair(pair, data_dir)
        sig = _pack_sig(directory)
        if _failed_sigs.get(pair) == sig:
            raise RuntimeError("opus-mt %s-en pack failed to load "
                               "before (files unchanged)" % pair)
        try:
            mt = _PairMT(directory)
        except Exception:
            _failed_sigs[pair] = sig
            raise
        _sessions[pair] = mt
        _failed_sigs.pop(pair, None)
        print("[dropit_mt] opus-mt %s-en model loaded "
              "(cached in memory for this session)" % pair, flush=True)
        return mt


# --- public API ------------------------------------------------------------
def translate_to_english(text: str | None,
                         data_dir: str | None = None) -> dict[str, object]:
    """Translate any-language text to English, fully on-device.

    Detects the language, then translates with the NLLB-200 pack
    (one ~910 MB download on first use, cached under
    <data_dir>/mt_models/), falling back to the matching Xenova
    opus-mt pair (~110 MB) when the NLLB pack cannot be fetched or
    loaded. Returns one of:
      {"ok": True, "text": ..., "src": "es"}                    — translated
      {"ok": True, "text": ..., "src": "en",
       "message": "already_english"}                             — no work needed
      {"ok": False, "message": "empty"|"no_pair"|"no_space"|"error"} — failure

    Languages without a dedicated model fall back to the mul-en pair;
    when the pair can't be loaded at all (e.g. no network) this returns
    "no_pair" instead of raising, so the UI can show a friendly message.
    """
    text = (text or "").strip()
    if not text:
        return {"ok": False, "message": "empty"}
    src = detect_lang(text)
    if src == "en":
        return {"ok": True, "text": text, "src": "en",
                "message": "already_english"}
    # Primary: one NLLB model for every supported language. Fall
    # back to the old per-language opus-mt pair only when the NLLB
    # pack cannot be fetched or loaded (no space, no network) --
    # never on a translation error, which means "error" either way.
    code = _NLLB_CODES.get(src or "")
    if code:
        try:
            mt = _get_nllb_mt(data_dir)
        except InsufficientDiskSpace:
            return {"ok": False, "message": "no_space"}
        except Exception:
            mt = None
        if mt is not None:
            try:
                out = mt.translate(text, code)
            except Exception:
                return {"ok": False, "message": "error"}
            if not out or out.lower() == text.lower():
                return {"ok": True, "text": text, "src": src or "auto",
                        "message": "already_english"}
            return {"ok": True, "text": out, "src": src or code}
    pair = _PAIR_FALLBACK.get(src, src or "mul")
    try:
        mt = _get_pair_mt(pair, data_dir)
    except InsufficientDiskSpace:
        return {"ok": False, "message": "no_space"}
    except Exception:
        return {"ok": False, "message": "no_pair"}
    try:
        out = mt.translate(text)
    except Exception:
        return {"ok": False, "message": "error"}
    if not out or out.lower() == text.lower():
        return {"ok": True, "text": text, "src": src or "auto",
                "message": "already_english"}
    return {"ok": True, "text": out, "src": src or pair}


def iter_chunk_translations(text: str | None, data_dir: str | None = None):
    """Yield per-chunk translation results for streaming UIs.

    Same pre-flight as translate_to_english (language detection, pair
    download, already-English short-circuit), but yields one dict per
    translated chunk as it finishes instead of one blocking call:

      {"ok": True, "index": 0, "total": 3, "src": "es", "text": "..."}
      ...
      {"ok": True, "done": True, "src": "es", "text": "<full text>"}

    A failure yields a single {"ok": False, "message": ...} dict —
    mid-stream inference failures arrive as one after the chunks that
    already succeeded, so callers should check every yielded dict.
    """
    text = (text or "").strip()
    if not text:
        yield {"ok": False, "message": "empty"}
        return
    src = detect_lang(text)
    if src == "en":
        yield {"ok": True, "done": True, "src": "en",
               "message": "already_english", "text": text}
        return
    # Primary: NLLB; fallback: opus-mt pair (see translate_to_english).
    code = _NLLB_CODES.get(src or "")
    if code:
        try:
            nllb = _get_nllb_mt(data_dir)
        except InsufficientDiskSpace:
            yield {"ok": False, "message": "no_space"}
            return
        except Exception:
            nllb = None
        if nllb is not None:
            chunks = nllb._split(text)
            total = len(chunks)
            out_all: list[str] = []
            for i, ch in enumerate(chunks):
                try:
                    t = nllb._translate_chunk(ch, code)
                except Exception:
                    yield {"ok": False, "message": "error",
                           "index": i, "total": total}
                    return
                out_all.append(t)
                yield {"ok": True, "index": i, "total": total,
                       "src": src or code, "text": t}
            full = " ".join(out_all).strip()
            if not full or full.lower() == text.lower():
                yield {"ok": True, "done": True, "src": src or "auto",
                       "message": "already_english", "text": text}
            else:
                yield {"ok": True, "done": True, "src": src or code,
                       "text": full}
            return
    pair = _PAIR_FALLBACK.get(src, src or "mul")
    try:
        mt = _get_pair_mt(pair, data_dir)
    except InsufficientDiskSpace:
        yield {"ok": False, "message": "no_space"}
        return
    except Exception:
        yield {"ok": False, "message": "no_pair"}
        return
    chunks = mt._split(text)
    total = len(chunks)
    out_all: list[str] = []
    for i, ch in enumerate(chunks):
        try:
            t = mt._translate_chunk(ch)
        except Exception:
            yield {"ok": False, "message": "error",
                   "index": i, "total": total}
            return
        out_all.append(t)
        yield {"ok": True, "index": i, "total": total,
               "src": src or pair, "text": t}
    full = " ".join(out_all).strip()
    if not full or full.lower() == text.lower():
        yield {"ok": True, "done": True, "src": src or "auto",
               "message": "already_english", "text": text}
    else:
        yield {"ok": True, "done": True, "src": src or pair, "text": full}


def pack_info(data_dir: str | None) -> list[dict[str, object]]:
    """List cached translation packs as [{"pair": str, "bytes": int}]."""
    root = os.path.join(data_dir or ".", "mt_models")
    out: list[dict[str, object]] = []
    if os.path.isdir(root):
        for pair in sorted(os.listdir(root)):
            d = os.path.join(root, pair)
            if not os.path.isdir(d):
                continue
            total = 0
            for base, _ds, files in os.walk(d):
                for fn in files:
                    try:
                        total += os.path.getsize(os.path.join(base, fn))
                    except OSError:
                        pass
            out.append({"pair": pair, "bytes": total})
    return out


def clear_packs(data_dir: str | None) -> dict[str, object]:
    """Delete all cached translation packs.

    Returns {"pairs": [...], "bytes": freed}. Loaded sessions are dropped
    too, so the next translation re-downloads its pair on demand.
    """
    packs = pack_info(data_dir)
    freed = sum(p["bytes"] for p in packs)
    shutil.rmtree(os.path.join(data_dir or ".", "mt_models"),
                  ignore_errors=True)
    with _lock:
        _sessions.clear()
        _failed_sigs.clear()  # v3.1.6: a cleared pack retries its load
    return {"pairs": [p["pair"] for p in packs], "bytes": freed}
