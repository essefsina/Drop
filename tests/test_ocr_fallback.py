"""v3.1.5 (H): Translate must detect Arabic and Bengali.

Proven failure (Nov 17, 2026): the default RapidOCR models
(Chinese/English) return an EMPTY string for Arabic and Bengali
pictures, so file_has_text is False, no AI button appears, and
the Translate row never shows -- even though detect_lang on clean
text and the NLLB translation itself both handle ar/bn fine.
Fix: when the default OCR returns empty, fall back to Indra OCR
(ONNX, local, 80+ languages incl. Arabic + Bengali) before the
image is recorded as having no text.

Skips (with a printed reason) when the Noto fonts, the Indra
package, or the cached Indra models are not present in the
sandbox -- the live verification (server + real NLLB) covers
the download path separately.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

AR_TEXT = "هذا اختبار للترجمة من العربية إلى الإنجليزية"
BN_TEXT = "এটি বাংলা থেকে ইংরেজিতে অনুবাদের একটি পরীক্ষা"
EN_TEXT = "This is a test of translation from English to English"

AR_FONT = "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf"
BN_FONT = "/usr/share/fonts/truetype/noto/NotoSansBengali-Regular.ttf"
EN_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
NLLB_PACK = "/home/hatch/workspace/tmp-mt-test/nllb600"
INDRA_CACHE = os.path.expanduser(
    "~/.cache/huggingface/hub/models--datalab-to--indra-ocr")


def _render(tmp_path):
    """Render the three fixture images; None when a font is missing."""
    from PIL import Image, ImageDraw, ImageFont
    out = {}
    for tag, text, fontpath in (("ar", AR_TEXT, AR_FONT),
                                ("bn", BN_TEXT, BN_FONT),
                                ("en", EN_TEXT, EN_FONT)):
        if not os.path.isfile(fontpath):
            return None
        f = ImageFont.truetype(fontpath, 44)
        im = Image.new("RGB", (1200, 220), "white")
        d = ImageDraw.Draw(im)
        d.text((30, 70), text, font=f, fill="black")
        p = str(tmp_path / (tag + ".png"))
        im.save(p)
        out[tag] = p
    return out


def _indra_available():
    try:
        import indra_ocr  # noqa: F401
    except ImportError:
        return False
    return os.path.isdir(INDRA_CACHE)


def test_default_ocr_is_empty_for_ar_bn(tmp_path):
    """Documents the gap: stock RapidOCR reads nothing at all
    from Arabic / Bengali pictures (English reads fine)."""
    fixtures = _render(tmp_path)
    if fixtures is None:
        pytest.skip("Noto fonts missing in this sandbox")
    sys.path.insert(0, "/home/hatch/workspace/dropit")
    import dropit_ai
    for tag in ("ar", "bn"):
        ocr = dropit_ai._get_ocr()
        arr = dropit_ai._ocr_image_array(fixtures[tag])
        with dropit_ai._ocr_lock:
            res, _ = ocr(arr if arr is not None else fixtures[tag])
        # Same 0.70 confidence floor _run_ocr applies: the raw
        # engine may return a low-confidence garbage fragment
        # (e.g. 'rlyL"ec"yi' at 0.53 for Arabic), but nothing
        # survives the floor -- the effective text is empty.
        kept = [t[1] for t in (res or [])
                if len(t) > 1 and t[1]
                and (t[2] if len(t) > 2
                     and isinstance(t[2], (int, float)) else 1.0) >= 0.70]
        assert not kept, (tag, res)
    print("OCR-GAP: stock RapidOCR returns nothing usable for ar/bn")


def test_fallback_reads_ar_bn_and_detects(tmp_path):
    """The Indra fallback reads both scripts; detect_lang then
    reports ar / bn, so the Translate row can appear."""
    if not _indra_available():
        pytest.skip("indra-ocr package or cached models not present")
    fixtures = _render(tmp_path)
    if fixtures is None:
        pytest.skip("Noto fonts missing in this sandbox")
    sys.path.insert(0, "/home/hatch/workspace/dropit")
    import dropit_ai
    import dropit_mt
    for tag, want_text, want_lang in (("ar", AR_TEXT, "ar"),
                                      ("bn", BN_TEXT, "bn")):
        txt = dropit_ai._run_ocr(fixtures[tag])
        assert txt.strip(), (tag, "fallback OCR returned empty")
        assert dropit_mt.detect_lang(txt) == want_lang, (tag, txt)
        # the OCR text must match the rendered sentence closely
        # (a word or two may differ on a weak CPU run, but the
        # script and the meaning must survive).
        assert want_text.split()[0] in txt, (tag, txt)
        print("OCR-FALLBACK %s: %r -> lang %s" % (tag, txt, want_lang))
    # English still goes through the fast default path unchanged.
    txt = dropit_ai._run_ocr(fixtures["en"])
    assert "translation" in txt.lower(), txt
    assert dropit_mt.detect_lang(txt) == "en", txt


def test_file_has_text_true_for_ar_bn(tmp_path):
    """file_has_text (the AI-button gate) is True for both
    pictures, so Transcribe/Translate appear."""
    if not _indra_available():
        pytest.skip("indra-ocr package or cached models not present")
    fixtures = _render(tmp_path)
    if fixtures is None:
        pytest.skip("Noto fonts missing in this sandbox")
    sys.path.insert(0, "/home/hatch/workspace/dropit")
    import dropit_ai
    folder = str(tmp_path / "shared")
    os.makedirs(folder, exist_ok=True)
    data_dir = str(tmp_path / "data")
    os.makedirs(data_dir, exist_ok=True)
    import shutil
    for tag in ("ar", "bn"):
        shutil.copy(fixtures[tag], os.path.join(folder, tag + ".png"))
        assert dropit_ai.file_has_text(folder, data_dir, tag + ".png"), tag
    print("HAS-TEXT: ar.png + bn.png both eligible for AI actions")


def test_translate_ocr_text_to_english(tmp_path):
    """End-to-end: OCR text in ar/bn translates to English
    through NLLB (skipped when the cached pack is absent)."""
    if not _indra_available():
        pytest.skip("indra-ocr package or cached models not present")
    if not os.path.isfile(os.path.join(
            NLLB_PACK, "encoder_model_quantized.onnx")):
        pytest.skip("cached NLLB pack not present")
    fixtures = _render(tmp_path)
    if fixtures is None:
        pytest.skip("Noto fonts missing in this sandbox")
    sys.path.insert(0, "/home/hatch/workspace/dropit")
    import dropit_ai
    import dropit_mt
    data_dir = str(tmp_path / "mtdata")
    pack = os.path.join(data_dir, "mt_models",
                        "nllb-200-distilled-600M")
    os.makedirs(pack, exist_ok=True)
    for remote, local in (("encoder_model_quantized.onnx", "encoder.onnx"),
                          ("decoder_model_quantized.onnx", "decoder.onnx"),
                          ("tokenizer.json", "tokenizer.json"),
                          ("config.json", "config.json"),
                          ("generation_config.json",
                           "generation_config.json")):
        src = os.path.join(NLLB_PACK, remote)
        dst = os.path.join(pack, local)
        if not os.path.exists(dst):
            os.symlink(src, dst)
    for tag in ("ar", "bn"):
        txt = dropit_ai._run_ocr(fixtures[tag])
        assert txt.strip(), tag
        r = dropit_mt.translate_to_english(txt, data_dir)
        assert r.get("ok"), (tag, r)
        assert r.get("src") == tag, (tag, r)
        assert "test" in r["text"].lower(), (tag, r)
        print("TRANSLATE %s: %r -> %r" % (tag, txt, r["text"]))
