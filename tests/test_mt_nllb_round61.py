"""Drop v3.1.3 -- NLLB translation upgrade (replaces opus-mt as primary).

Covers, without any model download:
  - every language detect_lang can return has an NLLB code
  - kanji-only Japanese detection (marker words / Japanese-only kanji)
  - Ukrainian Cyrillic-letter detection
  - the new Latin languages' common-word detection
  - the decoder seed [eos_id, eng_Latn] (seeding with the target
    token alone loops "is is is..." forever -- found live Nov 16)
  - opus-mt fallback when the NLLB pack cannot load, and the
    no_space passthrough

One live test translates real Japanese through the cached NLLB
pack; it SKIPS unless the pack is already on disk (set
DROPIT_TEST_MT_DIR to a data dir holding
mt_models/nllb-200-distilled-600M/, or use the app's default data
dir). It never downloads the ~910 MB pack itself.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import dropit_mt as MT


def test_nllb_codes_cover_detected():
    """Every code detect_lang can return must map to an NLLB code,
    and every mapped code must be a real FLORES-200 code (no
    invented ones -- ara_Arab does NOT exist; Arabic is arb_Arab)."""
    assert MT._NLLB_CODES["ar"] == "arb_Arab"
    assert "ara_Arab" not in MT._NLLB_CODES.values()
    # all languages in the common-word lists + all script langs
    for lang in list(MT._COMMON_SETS) + [
            "ja", "ko", "zh", "ar", "he", "el", "th", "hy", "ka", "uk"]:
        assert lang in MT._NLLB_CODES, lang
    assert MT._NLLB_CODES["zh"] == "zho_Hans"


def test_detect_kanji_japanese():
    """Kanji-only Japanese with a marker word/kanji reads Japanese;
    kana text still does; bare kanji with no marker stays Chinese
    (genuinely ambiguous -- documented, not a bug)."""
    assert MT.detect_lang("日本語の勉強は難しいです。") == "ja"
    assert MT.detect_lang("日本語能力試験") == "ja"
    assert MT.detect_lang("私の名前は田中です") == "ja"
    assert MT.detect_lang("今日は天気がいいです") == "ja"
    assert MT.detect_lang("桜がきれいです") == "ja"
    assert MT.detect_lang("今日は天気がいいので、公園に散歩に行きました。") == "ja"
    assert MT.detect_lang("今天天气很好，我去公园散步了。") == "zh"
    assert MT.detect_lang("北京大学") == "zh"
    assert MT.detect_lang("日本国憲法第九条") == "zh"  # no marker: ambiguous


def test_detect_ukrainian():
    """Cyrillic with і/ї/є/ґ is Ukrainian, not Russian."""
    assert MT.detect_lang("Дякую, світ дуже гарний і я щасливий") == "uk"
    assert MT.detect_lang("Спасибо, мир очень красивый") == "ru"


def test_detect_new_latin_languages():
    """The v3.1.3 extra Latin languages detect from common words."""
    assert MT.detect_lang("hej, tack för brödet") == "sv"
    assert MT.detect_lang("godmorgen, en kvinde drikker vand") == "da"
    assert MT.detect_lang("hei, takk for brødet") == "no"
    assert MT.detect_lang("kiitos, maailma on kaunis") == "fi"
    assert MT.detect_lang("děkuji, svět je krásný") == "cs"
    assert MT.detect_lang("köszönöm, a világ szép") == "hu"
    assert MT.detect_lang("mulțumesc, lume frumoasă") == "ro"
    assert MT.detect_lang("terima kasih, dunia ini indah") == "id"
    assert MT.detect_lang("cảm ơn, thế giới thật đẹp") == "vi"
    assert MT.detect_lang("gràcies, el món és bonic") == "ca"


def test_nllb_decoder_seed(monkeypatch):
    """_translate_chunk must seed the decoder with
    [eos_id, eng_Latn] -- decoder_start first, then the forced-BOS
    target token. Seeding with [eng_Latn] alone makes NLLB loop
    ("is is is...") forever; this test pins the seed."""
    import numpy as np

    seen = {}

    class FakeTok:
        def encode(self, s):
            class E:
                ids = [256047, 11, 12, 2]
            return E()

        def token_to_id(self, code):
            return {"jpn_Jpan": 256079, "eng_Latn": 256047}[code]

        def decode(self, ids, skip_special_tokens=True):
            return "DECODED"

    class FakeSess:
        def __init__(self, kind):
            self.kind = kind

        def run(self, outs, feeds):
            if self.kind == "enc":
                return [np.zeros((1, 4, 1024), dtype=np.float32)]
            seen["dec_input_ids"] = list(feeds["input_ids"][0])
            # first step: EOS immediately, so one decoder call
            logits = np.zeros((1, 1, 300000), dtype=np.float32)
            logits[0, 0, 2] = 99.0
            return [logits]

    mt = MT._NllbMT.__new__(MT._NllbMT)
    mt._np = np
    mt.tok = FakeTok()
    mt.pad_id = 1
    mt.eos_id = 2
    mt.tgt_id = 256047
    mt.enc = FakeSess("enc")
    mt.dec = FakeSess("dec")
    assert mt._translate_chunk("日本語", "jpn_Jpan") == "DECODED"
    assert seen["dec_input_ids"] == [2, 256047], seen


def test_opus_fallback_when_nllb_unavailable(monkeypatch):
    """NLLB load failure falls back to the opus-mt pair; a disk-space
    failure surfaces as no_space instead of falling back."""
    class FakePair:
        def translate(self, text):
            return "FALLBACK OK"

    monkeypatch.setattr(MT, "_get_nllb_mt",
                        lambda data_dir: (_ for _ in ()).throw(
                            RuntimeError("no network")))
    monkeypatch.setattr(MT, "_get_pair_mt",
                        lambda pair, data_dir: FakePair())
    r = MT.translate_to_english("Hoy hace buen tiempo.")
    assert r == {"ok": True, "text": "FALLBACK OK", "src": "es"}, r

    def _no_space(data_dir):
        raise MT.InsufficientDiskSpace("full")

    monkeypatch.setattr(MT, "_get_nllb_mt", _no_space)
    r = MT.translate_to_english("Hoy hace buen tiempo.")
    assert r == {"ok": False, "message": "no_space"}, r


def test_translate_english_shortcircuit():
    assert MT.translate_to_english("Hello world") == {
        "ok": True, "text": "Hello world", "src": "en",
        "message": "already_english"}
    assert MT.translate_to_english("   ") == {"ok": False, "message": "empty"}


def _nllb_pack_dir():
    root = os.environ.get("DROPIT_TEST_MT_DIR") or os.path.join(
        os.path.expanduser("~"), ".config", "DropIt")
    d = os.path.join(root, "mt_models", MT._NLLB_DIRNAME)
    if os.path.isfile(os.path.join(d, "encoder.onnx")):
        return root
    return None


@pytest.mark.slow
def test_live_nllb_japanese():
    """Real Japanese through the real cached NLLB pack. Skips
    unless the pack is already on disk -- never downloads it."""
    data_dir = _nllb_pack_dir()
    if data_dir is None:
        pytest.skip("NLLB pack not cached; set DROPIT_TEST_MT_DIR")
    r = MT.translate_to_english(
        "今日は天気がいいので、公園に散歩に行きました。"
        "そこで友達に会って、一緒にコーヒーを飲みました。",
        data_dir=data_dir)
    assert r["ok"], r
    assert r["src"] == "ja", r
    low = r["text"].lower()
    assert "park" in low and "weather" in low, r
    assert "is is is" not in low, r
