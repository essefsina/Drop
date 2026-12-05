"""Local file conversion for Drop - on-device, no accounts, no cloud.

Engine (all local, all bundled or auto-fetched once):
  images ......... Pillow (bundled)
  PDF merge/crop . pypdf (bundled, pure Python)
  PDF render/edit, Word <-> PDF text ... PyMuPDF / python-docx (bundled)
  video .......... ffmpeg - system binary, or a static Windows build
                   auto-fetched once from GitHub releases into the app
                   config dir (same auto-fetch pattern as cloudflared)

Nothing here uploads anything. Converted files land in a per-job temp
folder under the app data dir and are served once for download; the
caller decides where to save them.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
PDF_EXTS = {".pdf"}
# NOTE: ".doc" is deliberately NOT here. python-docx cannot open the
# legacy binary .doc format (PackageNotFoundError), and the Windows
# target has no LibreOffice to fall back on -- offering "Convert to
# PDF" for a .doc would fail on click. .docx only.
DOCX_EXTS = {".docx"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v", ".3gp"}

_FFMPEG_WIN_URL = (
    "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest/"
    "ffmpeg-master-latest-win64-gpl.zip"
)


def kind_for(name: str) -> str:
    ext = os.path.splitext(name or "")[1].lower()
    if ext in IMAGE_EXTS:
        return "image"
    if ext in PDF_EXTS:
        return "pdf"
    if ext in DOCX_EXTS:
        return "docx"
    if ext in VIDEO_EXTS:
        return "video"
    return "other"


def _opt(oid: str, label: str, icon: str, to: str) -> dict:
    return {"id": oid, "label": label, "icon": icon, "to": to}


class _StoppedError(RuntimeError):
    """Raised when the user stops a conversion (cancel event set)."""


def _check_cancel(cancel) -> None:
    if cancel is not None and cancel.is_set():
        raise _StoppedError("stopped")


def _hidden_popen_kwargs() -> dict:
    """No visible console window for ffmpeg on Windows -- the
    black terminal that popped up while converting (v3.1.4).
    Same CREATE_NO_WINDOW + DETACHED_PROCESS + STARTUPINFO /
    SW_HIDE pattern dropit.py uses for cloudflared. Linux/macOS
    are untouched (these kwargs are Windows-only)."""
    if sys.platform == "win32":
        kw = {"creationflags": (subprocess.CREATE_NO_WINDOW
                                | subprocess.DETACHED_PROCESS)}
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = subprocess.SW_HIDE
        kw["startupinfo"] = si
        return kw
    return {}


def options_for(name: str, multi: bool = False) -> list:
    """Convert options for one file (multi=True: a multi-file selection).
    Merge is offered for single files too (v3.1.4): Convert ->
    Merge PDF opens the merge builder, where more files are
    picked -- the delete-bar Convert entry point is gone.
    v3.1.21 (6): a file is NEVER offered a conversion to its OWN
    format -- a JPG offers PNG/WebP/PDF/Merge (no JPG), a PNG no
    PNG, a WebP no WebP, and an MP4 no MP4 (keep Compress +
    Audio). PDF has no PDF->PDF and docx only to_pdf (fine).
    v3.1.21 (7): pictures also get Compress... (opens the
    compression window) and Upscale 2x (Lanczos, not AI).
    v3.1.21 (9): the PDF "Edit PDF" option is GONE from here --
    Edit moved out to its own button beside Convert."""
    kind = kind_for(name)
    if kind == "image":
        ext = os.path.splitext(name or "")[1].lower().lstrip(".")
        own = {"jpeg": "jpg"}.get(ext, ext)  # .jpeg is JPG
        opts = []
        for oid, label, fmt in (("to_png", "PNG", "png"),
                                ("to_jpg", "JPG", "jpg"),
                                ("to_webp", "WebP", "webp")):
            if fmt != own:
                opts.append(_opt(oid, label, "image", fmt))
        opts.append(_opt("to_pdf", "PDF", "pdf", "pdf"))
        opts.append(_opt("merge_pdf", "Merge to PDF", "merge", "pdf"))
        opts.append(_opt("compress_img", "Compress...",
                         "compress", "compress"))
        opts.append(_opt("upscale", "Upscale 2x", "image", "upscale"))
        return opts
    if kind == "pdf":
        return [
            _opt("to_jpg", "JPG", "image", "jpg"),
            _opt("to_png", "PNG", "image", "png"),
            _opt("to_docx", "Word", "doc", "docx"),
            _opt("merge_pdf", "Merge PDFs", "merge", "pdf"),
        ]
    if kind == "docx":
        return [_opt("to_pdf", "PDF", "pdf", "pdf")]
    if kind == "video":
        ext = os.path.splitext(name or "")[1].lower().lstrip(".")
        opts = []
        if ext != "mp4":
            opts.append(_opt("to_mp4", "MP4", "video", "mp4"))
        opts.append(_opt("compress", "Compress", "compress", "mp4"))
        opts.append(_opt("to_audio", "Audio (MP3)", "audio", "mp3"))
        return opts
    return []


def _stem(path: str) -> str:
    return os.path.splitext(os.path.basename(path))[0]


def _out_name(src: str, to: str, suffix: str = "") -> str:
    return _stem(src) + suffix + "." + to


def _report(progress, value: float) -> None:
    if progress is None:
        return
    try:
        progress(max(0.0, min(100.0, float(value))))
    except Exception:
        pass


# ---------------------------------------------------------------- images ----
# ------------------------------------------------- picture compress / upscale / edit ----
# v3.1.21 (7): picture compression, upscale and the picture
# editor, all local Pillow work. Quality guard (7f): the lowest
# level never drops below quality 55 and resampling is always
# Lanczos, so heavy compression shrinks the file a lot without
# ever turning it blurry/unseeable. Upscale is Lanczos
# resampling too -- NOT AI upscaling; no model is used and none
# is claimed. Levels are QUALITY levels: High keeps the most
# detail (largest file), Low the least.
_COMPRESS_LEVELS = {
    # level: (jpeg/webp quality, max long-side px or None = keep)
    "high": (88, None),
    "medium": (70, 1920),
    "low": (55, 1280),
}
_COMPRESS_ORDER = ("high", "medium", "low")


def _unique_out(out_dir: str, src: str, to: str, suffix: str = "") -> str:
    """Output path that never overwrites an existing file: a
    second compress/upscale/edit of the same picture gains -2,
    -3, ... instead of clobbering the first copy (or a user file
    that happens to share the -compressed name)."""
    out = os.path.join(out_dir, _out_name(src, to, suffix))
    if not os.path.exists(out):
        return out
    n = 2
    while True:
        cand = os.path.join(
            out_dir, _out_name(src, to, "%s-%d" % (suffix, n)))
        if not os.path.exists(cand):
            return cand
        n += 1


def _image_format(src: str) -> str:
    ext = os.path.splitext(src or "")[1].lower()
    return {"jpg": "JPEG", "jpeg": "JPEG", "png": "PNG",
            "webp": "WEBP", "bmp": "BMP", "gif": "GIF"}.get(
                ext.lstrip("."), "JPEG")


def _fit_within(img, max_side):
    if not max_side:
        return img
    w, h = img.size
    longest = max(w, h)
    if longest <= max_side:
        return img
    from PIL import Image
    scale = max_side / float(longest)
    return img.resize((max(1, int(w * scale)), max(1, int(h * scale))),
                      Image.LANCZOS)


def _save_image_bytes(img, fmt: str, quality: int) -> bytes:
    from PIL import Image
    buf = io.BytesIO()
    im = img
    if fmt == "JPEG" and im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        if im.mode == "P":
            im = im.convert("RGBA")
        bg.paste(im, mask=im.split()[-1]
                 if im.mode in ("RGBA", "LA") else None)
        im = bg
    elif fmt == "JPEG" and im.mode != "RGB":
        im = im.convert("RGB")
    if fmt == "JPEG":
        im.save(buf, "JPEG", quality=quality, optimize=True)
    elif fmt == "WEBP":
        im.save(buf, "WEBP", quality=quality)
    elif fmt == "PNG":
        im.save(buf, "PNG", optimize=True)
    else:
        im.save(buf, fmt)
    return buf.getvalue()


def _compress_variant(img, fmt: str, level: str, width=None,
                      height=None) -> dict:
    """One real compression of img: resize to fit width x height
    (either may be None = keep that side, both None = level's own
    cap) then save to a temp buffer and MEASURE the bytes. No
    estimates -- the sizes shown in the window are these bytes."""
    from PIL import Image
    quality, cap = _COMPRESS_LEVELS[level]
    im = img
    if width or height:
        w, h = im.size
        tw = int(width) if width else w
        th = int(height) if height else h
        scale = min(tw / float(w), th / float(h), 1.0)
        if scale < 1.0:
            im = im.resize((max(1, int(w * scale)),
                            max(1, int(h * scale))), Image.LANCZOS)
    else:
        im = _fit_within(im, cap)
    data = _save_image_bytes(im, fmt, quality)
    return {"bytes": len(data), "width": im.size[0],
            "height": im.size[1], "quality": quality}


def compress_estimates(src: str, width=None, height=None) -> dict:
    """Real post-compression sizes for every level of one picture,
    computed for THAT file (compress to temp buffers, measure).
    width/height: a resolution choice from the window (None =
    the level's own cap)."""
    from PIL import Image
    with Image.open(src) as img:
        img.load()
        fmt = _image_format(src)
        out = {"original_bytes": os.path.getsize(src),
               "width": img.size[0], "height": img.size[1],
               "format": fmt, "levels": {}}
        for level in _COMPRESS_ORDER:
            out["levels"][level] = _compress_variant(
                img, fmt, level, width, height)
    return out


def compress_image(src: str, level: str = "medium", out_dir: str = "",
                   width=None, height=None, progress=None) -> str:
    """Compress one picture at a quality level (+ optional
    resolution) and write it next to the conversion outputs.
    Same format as the source; name gains -compressed."""
    from PIL import Image
    level = level if level in _COMPRESS_LEVELS else "medium"
    os.makedirs(out_dir, exist_ok=True)
    _report(progress, 10)
    with Image.open(src) as img:
        img.load()
        fmt = _image_format(src)
        _report(progress, 60)
        out = _unique_out(
            out_dir, src, os.path.splitext(src)[1].lstrip(".") or "jpg",
            "-compressed")
        im = img
        if width or height:
            w, h = im.size
            tw = int(width) if width else w
            th = int(height) if height else h
            scale = min(tw / float(w), th / float(h), 1.0)
            if scale < 1.0:
                im = im.resize((max(1, int(w * scale)),
                                max(1, int(h * scale))),
                               Image.LANCZOS)
        else:
            im = _fit_within(im, _COMPRESS_LEVELS[level][1])
        with open(out, "wb") as fh:
            fh.write(_save_image_bytes(
                im, fmt, _COMPRESS_LEVELS[level][0]))
    _report(progress, 100)
    return out


def upscale_image(src: str, factor: int = 2, out_dir: str = "",
                  progress=None) -> str:
    """Upscale one picture with Pillow Lanczos resampling (NOT an
    AI model -- no model is used or claimed). factor 2 by
    default; the long side is capped at 8000 px so a phone photo
    cannot explode into a gigapixel file."""
    from PIL import Image
    factor = max(2, min(4, int(factor or 2)))
    os.makedirs(out_dir, exist_ok=True)
    _report(progress, 10)
    with Image.open(src) as img:
        img.load()
        fmt = _image_format(src)
        w, h = img.size
        scale = factor
        if max(w, h) * scale > 8000:
            scale = 8000.0 / max(w, h)
        im = img.resize((max(1, int(w * scale)),
                         max(1, int(h * scale))), Image.LANCZOS)
        _report(progress, 60)
        out = _unique_out(
            out_dir, src, os.path.splitext(src)[1].lstrip(".") or "jpg",
            "-upscaled%dx" % factor)
        with open(out, "wb") as fh:
            fh.write(_save_image_bytes(
                im, fmt, 92 if fmt == "JPEG" else 90))
    _report(progress, 100)
    return out


def _image_font(size_px: int):
    from PIL import ImageFont
    for cand in ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                 "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(cand, max(8, int(size_px)))
        except Exception:  # noqa: BLE001 - fall through to default
            pass
    try:
        return ImageFont.truetype("DejaVuSans.ttf", max(8, int(size_px)))
    except Exception:  # noqa: BLE001 - bitmap fallback
        return ImageFont.load_default()


def _hex_rgb(s: str, default=(0, 0, 0)) -> tuple:
    try:
        s = (s or "").lstrip("#")
        return (int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16))
    except Exception:  # noqa: BLE001 - bad colour string
        return default


def apply_image_edits(src: str, actions: list, out_dir: str = "",
                      progress=None) -> str:
    """Apply picture-editor actions to a copy of one picture.
    Actions use NORMALISED 0..1 coordinates (fractions of the
    image size), so the editor's display size never matters:
      text: {type, x, y, text, size (fraction of width),
             color, bold}
      highlight: {type, x, y, w, h, color} (translucent rect)
      draw: {type, points: [[x, y], ...], color, width
             (fraction of width)}
    Erase never reaches here -- the editor deletes the touched
    stroke/highlight/text from the action list client-side, so
    the server only ever paints what is left. Output gains
    -edited; same format as the source."""
    from PIL import Image, ImageDraw
    os.makedirs(out_dir, exist_ok=True)
    _report(progress, 10)
    with Image.open(src) as img:
        img.load()
        fmt = _image_format(src)
        base = img.convert("RGBA") if img.mode in ("RGBA", "LA", "P") \
            else img.convert("RGB")
        w, h = base.size
        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        od = ImageDraw.Draw(overlay)
        d = ImageDraw.Draw(base)
        for a in (actions or []):
            if not isinstance(a, dict):
                continue
            t = a.get("type")
            if t == "text" and a.get("text"):
                px = float(a.get("x", 0)) * w
                py = float(a.get("y", 0)) * h
                size = max(8, int(float(a.get("size", 0.03)) * w))
                font = _image_font(
                    size * 2 if a.get("bold") else size)
                d.text((px, py), str(a["text"]),
                       fill=_hex_rgb(a.get("color"), (0, 0, 0)),
                       font=font)
            elif t == "highlight":
                x0 = float(a.get("x", 0)) * w
                y0 = float(a.get("y", 0)) * h
                x1 = x0 + float(a.get("w", 0)) * w
                y1 = y0 + float(a.get("h", 0)) * h
                r, g, b = _hex_rgb(a.get("color"), (250, 204, 21))
                od.rectangle([x0, y0, x1, y1], fill=(r, g, b, 90))
            elif t == "draw":
                pts = [(float(p[0]) * w, float(p[1]) * h)
                       for p in (a.get("points") or [])
                       if isinstance(p, (list, tuple)) and len(p) >= 2]
                if len(pts) >= 2:
                    wd = max(1, int(float(a.get("width", 0.004)) * w))
                    d.line(pts, fill=_hex_rgb(a.get("color"),
                                              (239, 68, 68)),
                           width=wd, joint="curve")
        if overlay.getbbox():
            base = Image.alpha_composite(base.convert("RGBA"),
                                         overlay)
            if fmt != "PNG":
                base = base.convert("RGB")
        _report(progress, 70)
        out = _unique_out(
            out_dir, src, os.path.splitext(src)[1].lstrip(".") or "jpg",
            "-edited")
        with open(out, "wb") as fh:
            fh.write(_save_image_bytes(
                base, fmt, 92 if fmt == "JPEG" else 90))
    _report(progress, 100)
    return out


def _convert_image(src: str, to: str, out_dir: str, progress=None) -> str:
    from PIL import Image

    _report(progress, 10)
    img = Image.open(src)
    if img.mode in ("RGBA", "LA", "P") and to in ("jpg", "pdf"):
        bg = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        bg.paste(img, mask=img.split()[-1] if img.mode in ("RGBA", "LA") else None)
        img = bg
    elif img.mode != "RGB" and to in ("jpg", "pdf"):
        img = img.convert("RGB")
    out = os.path.join(out_dir, _out_name(src, to))
    _report(progress, 55)
    if to == "pdf":
        img.save(out, "PDF", resolution=150.0)
    elif to == "jpg":
        img.save(out, "JPEG", quality=92)
    elif to == "png":
        img.save(out, "PNG")
    elif to == "webp":
        img.save(out, "WEBP", quality=90)
    elif to == "bmp":
        img.save(out, "BMP")
    else:
        raise ValueError("unsupported image target: %s" % to)
    _report(progress, 100)
    return out


def _merge_src_to_pdf(src: str, tmpdir: str, idx: int, edits=None,
                      cancel=None) -> str:
    """Render one merge input to a stand-alone PDF file in tmpdir:
    a PDF stays a PDF (with per-file edits applied first), an
    image becomes one page sized to the picture, a Word doc is
    rendered to PDF pages. Returns the temp PDF path."""
    kind = kind_for(src)
    if kind == "pdf":
        acts = (edits or {}).get(os.path.basename(src)) or []
        if acts:
            out = apply_pdf_edits(src, acts, tmpdir, None, cancel)
            return out
        return src
    if kind == "image":
        fitz = _fitz()
        if fitz is None:
            raise RuntimeError("PDF engine (PyMuPDF) is not installed")
        from PIL import Image

        png = os.path.join(tmpdir, "img-%d.png" % idx)
        im = Image.open(src)
        if im.mode in ("RGBA", "LA", "P"):
            bg = Image.new("RGB", im.size, (255, 255, 255))
            if im.mode == "P":
                im = im.convert("RGBA")
            bg.paste(im, mask=im.split()[-1]
                     if im.mode in ("RGBA", "LA") else None)
            im = bg
        elif im.mode != "RGB":
            im = im.convert("RGB")
        im.save(png, "PNG")
        pix = fitz.Pixmap(png)
        try:
            # cap the longer side at A4 height (842 pt) so a phone
            # photo does not become a 4000 pt page
            scale = min(1.0, 842.0 / max(1, max(pix.w, pix.h)))
            doc = fitz.open()
            try:
                page = doc.new_page(width=pix.w * scale,
                                    height=pix.h * scale)
                page.insert_image(page.rect, pixmap=pix)
                out = os.path.join(tmpdir, "img-%d.pdf" % idx)
                doc.save(out, garbage=4, deflate=True)
                return out
            finally:
                doc.close()
        finally:
            pix = None
    if kind == "docx":
        return _docx_to_pdf(src, tmpdir, None, cancel)
    raise ValueError("cannot merge this file type: %s"
                     % os.path.basename(src))


# ------------------------------------------------------------------- PDF ----
def _fitz():
    try:
        import fitz  # PyMuPDF
        return fitz
    except Exception:
        return None


def render_pdf_page(src: str, page: int, out_path: str, dpi: int = 150) -> str:
    fitz = _fitz()
    if fitz is None:
        raise RuntimeError("PDF engine (PyMuPDF) is not installed")
    doc = fitz.open(src)
    try:
        if page < 0 or page >= len(doc):
            raise ValueError("page out of range")
        pix = doc[page].get_pixmap(dpi=dpi)
        pix.save(out_path)
    finally:
        doc.close()
    return out_path


def pdf_page_count(src: str) -> int:
    fitz = _fitz()
    if fitz is None:
        from pypdf import PdfReader
        return len(PdfReader(src).pages)
    doc = fitz.open(src)
    try:
        return len(doc)
    finally:
        doc.close()


def _pdf_to_images(src: str, to: str, out_dir: str, progress=None,
                   cancel=None) -> str:
    fitz = _fitz()
    if fitz is None:
        raise RuntimeError("PDF engine (PyMuPDF) is not installed")
    doc = fitz.open(src)
    try:
        n = len(doc)
        paths = []
        for i in range(n):
            _check_cancel(cancel)
            pix = doc[i].get_pixmap(dpi=150)
            p = os.path.join(out_dir, "%s-p%d.%s" % (_stem(src), i + 1, to))
            pix.save(p)
            paths.append(p)
            _report(progress, 10 + 80 * (i + 1) / max(1, n))
    finally:
        doc.close()
    if len(paths) == 1:
        _report(progress, 100)
        return paths[0]
    zpath = os.path.join(out_dir, _stem(src) + "-pages.zip")
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in paths:
            zf.write(p, os.path.basename(p))
            os.unlink(p)
    _report(progress, 100)
    return zpath


def _merge_all(srcs: list, out_dir: str, progress=None, cancel=None,
               edits=None) -> str:
    """Merge PDF / image / Word files into one PDF, in order (v3.1.4:
    mixed kinds in one merge -- each input is rendered to PDF
    pages first via _merge_src_to_pdf, then concatenated with
    PyMuPDF, which keeps each PDF's pages and annotations)."""
    fitz = _fitz()
    if fitz is None:
        raise RuntimeError("PDF engine (PyMuPDF) is not installed")
    out_doc = fitz.open()
    tmpdir = tempfile.mkdtemp(prefix="drop-merge-", dir=out_dir)
    try:
        total = max(1, len(srcs))
        for i, s in enumerate(srcs):
            _check_cancel(cancel)
            pdf = _merge_src_to_pdf(s, tmpdir, i, edits, cancel)
            _check_cancel(cancel)
            d = fitz.open(pdf)
            try:
                out_doc.insert_pdf(d)
            finally:
                d.close()
            _report(progress, 10 + 80 * (i + 1) / total)
        out = os.path.join(out_dir, _stem(srcs[0]) + "-merged.pdf")
        out_doc.save(out, garbage=4, deflate=True)
        _report(progress, 100)
        return out
    finally:
        out_doc.close()
        shutil.rmtree(tmpdir, ignore_errors=True)


def _pdf_crop(src: str, margins: dict, out_dir: str, progress=None) -> str:
    from pypdf import PdfReader, PdfWriter

    left = float(margins.get("left", 0) or 0)
    top = float(margins.get("top", 0) or 0)
    right = float(margins.get("right", 0) or 0)
    bottom = float(margins.get("bottom", 0) or 0)
    page_no = margins.get("page")
    r = PdfReader(src)
    w = PdfWriter()
    for i, pg in enumerate(r.pages):
        if page_no is None or int(page_no) == i:
            box = pg.mediabox
            pg.mediabox.lower_left = (box.left + left, box.bottom + bottom)
            pg.mediabox.upper_right = (box.right - right, box.top - top)
        w.add_page(pg)
        _report(progress, 10 + 80 * (i + 1) / max(1, len(r.pages)))
    out = os.path.join(out_dir, _out_name(src, "pdf", "-cropped"))
    with open(out, "wb") as fh:
        w.write(fh)
    _report(progress, 100)
    return out


def _pdf_to_docx(src: str, out_dir: str, progress=None, cancel=None) -> str:
    fitz = _fitz()
    if fitz is None:
        raise RuntimeError("PDF engine (PyMuPDF) is not installed")
    from docx import Document

    doc = fitz.open(src)
    out_doc = Document()
    try:
        n = len(doc)
        for i in range(n):
            _check_cancel(cancel)
            text = doc[i].get_text("text")
            for line in text.splitlines():
                out_doc.add_paragraph(line)
            if i < n - 1:
                out_doc.add_page_break()
            _report(progress, 10 + 80 * (i + 1) / max(1, n))
    finally:
        doc.close()
    out = os.path.join(out_dir, _out_name(src, "docx"))
    out_doc.save(out)
    _report(progress, 100)
    return out


def _docx_to_pdf(src: str, out_dir: str, progress=None, cancel=None) -> str:
    fitz = _fitz()
    if fitz is None:
        raise RuntimeError("PDF engine (PyMuPDF) is not installed")
    from docx import Document

    d = Document(src)
    pdf = fitz.open()
    page = pdf.new_page(width=595, height=842)  # A4, points
    x0, y0, x1 = 72, 72, 595 - 72
    y = y0
    total = max(1, len(d.paragraphs))
    for i, para in enumerate(d.paragraphs):
        _check_cancel(cancel)
        txt = para.text
        if not txt:
            y += 8
            continue
        style = (para.style.name or "").lower()
        if style.startswith("heading 1"):
            size, font, gap = 20, "hebo", 10
        elif style.startswith("heading 2"):
            size, font, gap = 16, "hebo", 8
        elif style.startswith("heading 3"):
            size, font, gap = 13, "hebo", 6
        else:
            size, font, gap = 11, "helv", 4
        rect = fitz.Rect(x0, y, x1, 842 - 72)
        used = page.insert_textbox(rect, txt, fontsize=size, fontname=font)
        if used < 0:  # did not fit: new page and retry
            page = pdf.new_page(width=595, height=842)
            y = y0
            rect = fitz.Rect(x0, y, x1, 842 - 72)
            used = page.insert_textbox(rect, txt, fontsize=size, fontname=font)
            if used < 0:
                used = 0
        # advance by the height the textbox consumed: fitz returns
        # the UNUSED height, so consumed = rect.height - returned.
        consumed = rect.height - (used if used >= 0 else 0)
        y += consumed + gap
        if y > 842 - 90:
            page = pdf.new_page(width=595, height=842)
            y = y0
        _report(progress, 10 + 80 * (i + 1) / total)
    for table in d.tables:
        for row in table.rows:
            line = " | ".join(c.text for c in row.cells)
            if not line.strip():
                continue
            rect = fitz.Rect(x0, y, x1, 842 - 72)
            used = page.insert_textbox(rect, line, fontsize=10, fontname="helv")
            if used < 0:
                page = pdf.new_page(width=595, height=842)
                y = y0
                rect = fitz.Rect(x0, y, x1, 842 - 72)
                used = page.insert_textbox(rect, line, fontsize=10, fontname="helv")
            y += (rect.height - (used if used >= 0 else 0)) + 4
            if y > 842 - 90:
                page = pdf.new_page(width=595, height=842)
                y = y0
    out = os.path.join(out_dir, _out_name(src, "pdf"))
    pdf.save(out, garbage=4, deflate=True)
    pdf.close()
    _report(progress, 100)
    return out


def _hex_color(s: str, default=(0, 0, 0)) -> tuple:
    try:
        s = (s or "").lstrip("#")
        if len(s) == 6:
            return (int(s[0:2], 16) / 255, int(s[2:4], 16) / 255,
                    int(s[4:6], 16) / 255)
    except Exception:
        pass
    return default


def _text_fontname(font, bold, italic):
    """v3.1.8: the editor's font choice (helv/Times/Courier) plus
    bold/italic map onto PyMuPDF's Base-14 font names. v3.1.9:
    five more fonts (Arial, Times New Roman, Georgia, Verdana,
    Trebuchet MS) resolve to real TTF files on the host -- see
    _text_font; this wrapper keeps the old Base-14-only call."""
    return _text_font(font, bold, italic)[0]


# v3.1.9: the text tool's five extra fonts. PyMuPDF's Base-14
# set has only three text faces (helv/tiro/cour), so the new
# ones are real TTF files resolved on the host at edit time:
# the named Windows/macOS font first, then the metric-compatible
# Liberation face, then DejaVu as a last resort. Each entry is
# (display name, CSS preview stack, Base-14 fallback, {style:
# [candidate file names in priority order]}). Style keys are
# "" (regular), "b", "i", "bi".
#
# v3.1.11: two fixes here. (1) A style with no file on this host
# used to fall back to the family's REGULAR file while keeping
# the "-Bold"/"-Italic" name -- the saved PDF embedded the
# regular face, so bold/italic did nothing (Georgia / Verdana /
# Trebuchet italic on hosts without those files: their "i"/"bi"
# lists ended in the regular DejaVu file). The italic lists now
# end in a real italic face (Liberation), and _text_font falls
# back to the Base-14 bold/italic face instead of the regular
# TTF, so bold/italic always render. (2) The APK sends display
# names ("Serif", "Mono", "Courier New") -- see
# _TEXT_FONT_ALIASES below; they used to fall through to
# Helvetica, the wrong family entirely.
_TEXT_FONTS = {
    "arial": ("Arial", "Arial, Helvetica, sans-serif", "helv", {
        "": ["arial.ttf", "Arial.ttf",
             "LiberationSans-Regular.ttf", "DejaVuSans.ttf"],
        "b": ["arialbd.ttf", "Arial Bold.ttf",
              "LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"],
        "i": ["ariali.ttf", "Arial Italic.ttf",
              "LiberationSans-Italic.ttf"],
        "bi": ["arialbi.ttf", "Arial Bold Italic.ttf",
               "LiberationSans-BoldItalic.ttf"],
    }),
    "tnr": ("Times New Roman", "'Times New Roman', Times, serif",
            "tiro", {
        "": ["times.ttf", "Times New Roman.ttf",
             "LiberationSerif-Regular.ttf", "DejaVuSerif.ttf"],
        "b": ["timesbd.ttf", "Times New Roman Bold.ttf",
              "LiberationSerif-Bold.ttf", "DejaVuSerif-Bold.ttf"],
        "i": ["timesi.ttf", "Times New Roman Italic.ttf",
              "LiberationSerif-Italic.ttf"],
        "bi": ["timesbi.ttf", "Times New Roman Bold Italic.ttf",
               "LiberationSerif-BoldItalic.ttf"],
    }),
    "georgia": ("Georgia", "Georgia, 'Times New Roman', serif",
                "tiro", {
        "": ["georgia.ttf", "Georgia.ttf", "DejaVuSerif.ttf"],
        "b": ["georgiab.ttf", "Georgia Bold.ttf",
              "DejaVuSerif-Bold.ttf"],
        "i": ["georgiai.ttf", "Georgia Italic.ttf",
              "LiberationSerif-Italic.ttf"],
        "bi": ["georgiaz.ttf", "Georgia Bold Italic.ttf",
               "LiberationSerif-BoldItalic.ttf"],
    }),
    "verdana": ("Verdana", "Verdana, Geneva, sans-serif", "helv", {
        "": ["verdana.ttf", "Verdana.ttf", "DejaVuSans.ttf"],
        "b": ["verdanab.ttf", "Verdana Bold.ttf",
              "DejaVuSans-Bold.ttf"],
        "i": ["verdanai.ttf", "Verdana Italic.ttf",
              "LiberationSans-Italic.ttf"],
        "bi": ["verdanaz.ttf", "Verdana Bold Italic.ttf",
               "LiberationSans-BoldItalic.ttf"],
    }),
    "trebuchet": ("Trebuchet MS",
                  "'Trebuchet MS', Verdana, sans-serif", "helv", {
        "": ["trebuc.ttf", "Trebuchet MS.ttf", "DejaVuSans.ttf"],
        "b": ["trebucbd.ttf", "Trebuchet MS Bold.ttf",
              "DejaVuSans-Bold.ttf"],
        "i": ["trebucit.ttf", "Trebuchet MS Italic.ttf",
              "LiberationSans-Italic.ttf"],
        "bi": ["trebucbi.ttf", "Trebuchet MS Bold Italic.ttf",
               "LiberationSans-BoldItalic.ttf"],
    }),
}

# v3.1.11: display names clients send, normalised to a
# _TEXT_FONTS key or a Base-14 key. The web editor sends the
# short keys (helv/ti/arial/...); the APK sends display names
# ("Serif", "Mono", "Courier New", "Times New Roman", ...).
# Unknown values still fall through to Helvetica.
_TEXT_FONT_ALIASES = {
    "serif": "tnr", "times": "ti", "times new roman": "tnr",
    "timesnewroman": "tnr",
    "mono": "cour", "monospace": "cour", "courier": "cour",
    "courier new": "cour", "couriernew": "cour",
    "sans": "arial", "sans-serif": "arial", "sansserif": "arial",
    "helvetica": "helv",
    "trebuchet ms": "trebuchet", "trebuchetms": "trebuchet",
}

_TEXT_FONT_SHORT = {
    "arial": "Arial", "tnr": "TimesNewRoman",
    "georgia": "Georgia", "verdana": "Verdana",
    "trebuchet": "TrebuchetMS",
}

_FONT_FILE_CACHE = {}


def _bundled_fonts_dir():
    """The app's own fonts/ folder (next to this file from
    source; inside _MEIPASS when frozen by PyInstaller --
    build.bat passes --add-data "fonts;fonts"). Liberation
    stand-ins, searched LAST: system fonts always win."""
    try:
        here = os.path.dirname(os.path.abspath(__file__))
    except NameError:
        return None
    d = os.path.join(here, "fonts")
    return d if os.path.isdir(d) else None


def _find_font_file(names):
    """First existing file among names, searched in the host's
    font dirs (Windows Fonts, macOS Fonts, Linux fontconfig
    trees). Returns the full path or None.

    v3.1.12 (item 7): the bundled fonts/ folder is searched
    LAST. Bold/italic must never depend on what a host PC
    happens to have in its Fonts folder -- on Essef's Windows
    PC the v3.1.11 fix never landed in the running (frozen)
    exe, and a host with no styled file at all used to fall
    back to the family's regular file under a "-Bold" name
    (bold silently did nothing). System files still win when
    present; the bundled Liberation stand-ins only fill gaps,
    and the Base-14 bold/italic face is still the last
    resort (see _text_font)."""
    import glob
    key = tuple(names)
    if key in _FONT_FILE_CACHE:
        return _FONT_FILE_CACHE[key]
    found = None
    dirs = []
    if sys.platform == "win32":
        root = os.environ.get("SystemRoot", r"C:\Windows")
        dirs.append(os.path.join(root, "Fonts"))
        local = os.environ.get("LOCALAPPDATA", "")
        if local:
            dirs.append(os.path.join(
                local, "Microsoft", "Windows", "Fonts"))
    elif sys.platform == "darwin":
        dirs += ["/Library/Fonts",
                 os.path.expanduser("~/Library/Fonts"),
                 "/System/Library/Fonts"]
    else:
        dirs += ["/usr/share/fonts",
                 "/usr/local/share/fonts",
                 os.path.expanduser("~/.fonts"),
                 os.path.expanduser("~/.local/share/fonts")]
    _bundled = _bundled_fonts_dir()
    if _bundled:
        dirs.append(_bundled)
    for name in names:
        for d in dirs:
            cand = os.path.join(d, name)
            if os.path.isfile(cand):
                found = cand
                break
            # Linux trees nest by family (truetype/liberation/):
            # glob one level deep under the font roots.
            hits = sorted(glob.glob(
                os.path.join(d, "**", name), recursive=True))
            if hits:
                found = hits[0]
                break
        if found:
            break
    _FONT_FILE_CACHE[key] = found
    return found


def _text_font(font, bold, italic):
    """(fontname, fontfile) for insert_textbox. Base-14 faces
    return (name, None); the five v3.1.9 faces return a short
    display name plus the resolved TTF path (embedded by
    PyMuPDF -- the custom fontname is what makes the file win
    over the Base-14 default). Unknown values fall back to
    Helvetica; a TTF face with no file on this host falls back
    to its Base-14 equivalent.

    v3.1.11: display-name aliases ("Serif", "Mono", "Courier
    New", ...) are normalised first. And a MISSING bold/italic
    file no longer falls back to the family's regular file
    (which embedded the regular face under a "-Bold"/"-Italic"
    name, so bold/italic silently did nothing in the saved
    PDF); it falls back to the Base-14 face for the requested
    weight/slant, so bold/italic always render."""
    raw = str(font or "helv").strip().lower()
    font = _TEXT_FONT_ALIASES.get(raw, raw)
    base = {"helv": "helv", "ti": "tiro", "cour": "cour"}.get(
        font, "helv")
    if font not in _TEXT_FONTS:
        if base == "helv":
            return {"": "helv", "b": "hebo", "i": "heit",
                    "bi": "hebi"}[
                ("b" if bold else "") + ("i" if italic else "")], None
        if base == "tiro":
            return {"": "tiro", "b": "tibo", "i": "tiit",
                    "bi": "tibi"}[
                ("b" if bold else "") + ("i" if italic else "")], None
        return {"": "cour", "b": "cobo", "i": "coit",
                "bi": "cobi"}[
            ("b" if bold else "") + ("i" if italic else "")], None
    key = str(font)
    _label, _css, fallback, styles = _TEXT_FONTS[key]
    style = ("b" if bold else "") + ("i" if italic else "")
    path = _find_font_file(styles.get(style) or [])
    if path is None:
        # No file for this style on this host at all: the
        # Base-14 face for the weight/slant renders instead of
        # the regular TTF (which would look unbolded /
        # unitalicised despite the "-Bold"/"-Italic" name).
        _fb = {"helv": "helv", "tiro": "ti", "cour": "cour"}.get(
            fallback, "helv")
        return _text_font(_fb, bold, italic)
    short = _TEXT_FONT_SHORT[key]
    suffix = {"": "", "b": "-Bold", "i": "-Italic",
              "bi": "-BoldItalic"}[style]
    return short + suffix, path


def _rebuild_pages(doc, entries, stage_resolver, fitz):
    """v3.1.11 (Edit Pages): build a new document from an
    ordered entry list -- [{src:"orig", page:i} | {src:"stage",
    name:"stage:<token>:<file>", page:j}]. Original pages are
    copied losslessly (insert_pdf keeps text real text); a
    staged PDF contributes its pages the same way; a staged
    picture becomes a new page sized to fit it (max A4,
    aspect kept). Entries that do not resolve are skipped; an
    empty result is the caller's error, not a silent empty PDF.
    `stage_resolver` maps a staged name to a real path (the
    server passes _convert_src_path); None means staged
    entries cannot resolve."""
    newdoc = fitz.open()
    staged_docs = {}
    try:
        for e in entries or []:
            e = e or {}
            try:
                pno = int(e.get("page", 0))
            except (TypeError, ValueError):
                continue
            if e.get("src") == "orig":
                if 0 <= pno < len(doc):
                    newdoc.insert_pdf(doc, from_page=pno,
                                      to_page=pno)
            elif e.get("src") == "stage":
                nm = str(e.get("name") or "")
                path = stage_resolver(nm) if stage_resolver else None
                if not path or not os.path.isfile(path):
                    continue
                if kind_for(nm) == "pdf":
                    if nm not in staged_docs:
                        staged_docs[nm] = fitz.open(path)
                    sdoc = staged_docs[nm]
                    if 0 <= pno < len(sdoc):
                        newdoc.insert_pdf(sdoc, from_page=pno,
                                          to_page=pno)
                elif kind_for(nm) == "image":
                    imgdoc = fitz.open(path)
                    try:
                        r = imgdoc[0].rect
                        w, h = r.width, r.height
                    finally:
                        imgdoc.close()
                    if w <= 0 or h <= 0:
                        continue
                    sc = min(595 / w, 842 / h)
                    page = newdoc.new_page(
                        width=w * sc, height=h * sc)
                    page.insert_image(page.rect, filename=path)
    finally:
        for sdoc in staged_docs.values():
            try:
                sdoc.close()
            except Exception:  # noqa: BLE001 - best effort
                pass
    return newdoc


def apply_pdf_edits(src: str, actions: list, out_dir: str,
                    progress=None, cancel=None,
                    stage_resolver=None) -> str:
    """Apply editor actions to a COPY of src. Actions:
    {type:text, page, x, y, text, size, color, bold, italic, font}
    {type:highlight, page, search} or {type:highlight, page, rect:[x0,y0,x1,y1], color}
    {type:crop, page, left, top, right, bottom}  (points to trim)
    {type:ink, page, points:[[x,y],...], color, width}
    {type:clear, page}  (remove all annotations on the page)
    {type:delete_pages, pages:[0-based page indices to drop]}
    {type:rebuild_pages, pages:[{src:"orig",page:i} |
      {src:"stage",name:"stage:<tok>:<file>",page:j}]}
    v3.1.7 (#54): delete_pages drops whole pages (at least one
    page must stay). The crop action stays server-side only --
    the editor no longer offers Crop anywhere (it never did
    anything but select an area). v3.1.8: text honours colour /
    bold / italic / font; rect highlights honour colour.
    v3.1.11: rebuild_pages (Edit Pages) rebuilds the document
    from an explicit ordered page list -- deletes, adds and
    reorders in one step. It runs as a pre-pass, so later text /
    highlight / ink actions use the REBUILT page numbering (the
    client remaps them); any delete_pages in the same list is
    subsumed by the rebuild and skipped. `stage_resolver` maps
    a staged name to a real path for added files."""
    fitz = _fitz()
    if fitz is None:
        raise RuntimeError("PDF engine (PyMuPDF) is not installed")
    doc = fitz.open(src)
    try:
        total = max(1, len(actions))
        # Coordinator fix (v3.1.11 integration): the APK sends
        # {"type":"set_pages","pages":[{"orig":N} |
        # {"file":"stage:<tok>:<f>","page":j}]} while the web
        # editor sends rebuild_pages with {src,page} entries.
        # Normalise set_pages into rebuild_pages here so both
        # clients share the one rebuild path below; unknown
        # entry shapes are dropped, never crash the job.
        _norm = []
        for _a in (actions or []):
            if isinstance(_a, dict) and _a.get("type") == "set_pages":
                _pages = []
                for _e in (_a.get("pages") or []):
                    if not isinstance(_e, dict):
                        continue
                    if "orig" in _e:
                        try:
                            _pages.append({"src": "orig",
                                           "page": int(_e["orig"])})
                        except (TypeError, ValueError):
                            continue
                    elif "file" in _e:
                        try:
                            _p = int(_e.get("page") or 0)
                        except (TypeError, ValueError):
                            _p = 0
                        _pages.append({"src": "stage",
                                       "name": str(_e["file"]),
                                       "page": _p})
                    elif "src" in _e:
                        _pages.append(_e)
                _norm.append({"type": "rebuild_pages",
                              "pages": _pages})
            else:
                _norm.append(_a)
        actions = _norm
        # v3.1.11 (Edit Pages): rebuild pre-pass -- the last
        # rebuild_pages action wins; it fully describes the
        # final page order.
        rebuild = None
        for _a in actions:
            if isinstance(_a, dict) and \
                    _a.get("type") == "rebuild_pages":
                rebuild = _a
        has_rebuild = rebuild is not None
        if has_rebuild:
            _entries = rebuild.get("pages") or []
            if not _entries:
                raise RuntimeError("Cannot delete every page")
            _new = _rebuild_pages(doc, _entries, stage_resolver,
                                  fitz)
            if len(_new) < 1:
                _new.close()
                raise RuntimeError("Cannot delete every page")
            doc.close()
            doc = _new
            _report(progress, 10)
        for i, a in enumerate(actions):
            _check_cancel(cancel)
            a = a or {}
            t = a.get("type")
            if t == "rebuild_pages":
                _report(progress, 10 + 80 * (i + 1) / total)
                continue
            if t == "delete_pages":
                if has_rebuild:
                    # Subsumed by the rebuild list -- the
                    # rebuild already describes the final pages.
                    _report(progress, 10 + 80 * (i + 1) / total)
                    continue
                # v3.1.7 (#54): drop whole pages, highest index
                # first so earlier indices stay valid. Refuses
                # to delete every page; out-of-range indices
                # are ignored.
                drop = sorted({int(p) for p in (a.get("pages") or [])
                               if 0 <= int(p) < len(doc)})
                if not drop:
                    raise RuntimeError("No pages to delete")
                if len(drop) >= len(doc):
                    raise RuntimeError("Cannot delete every page")
                for p in reversed(drop):
                    doc.delete_page(p)
                _report(progress, 10 + 80 * (i + 1) / total)
                continue
            page = doc[int(a.get("page", 0))]
            if t == "text":
                x = float(a.get("x", 72)); y = float(a.get("y", 72))
                txt = str(a.get("text", ""))
                size = float(a.get("size", 14) or 14)
                col = _hex_color(str(a.get("color", "#000000")))
                rect = fitz.Rect(x, y, page.rect.width - 36, y + size * 4)
                _fn, _ff = _text_font(a.get("font"), a.get("bold"),
                                     a.get("italic"))
                page.insert_textbox(rect, txt, fontsize=size,
                                    fontname=_fn, fontfile=_ff,
                                    color=col)
            elif t == "highlight":
                q = str(a.get("search", ""))
                rect = a.get("rect")
                if rect and len(rect) == 4:
                    # drag-highlight from the editor: explicit rect
                    annot = page.add_highlight_annot(
                        fitz.Rect(*[float(v) for v in rect]))
                    if a.get("color"):
                        annot.set_colors(
                            stroke=_hex_color(str(a.get("color"))))
                        annot.update()
                elif q:
                    for quad in page.search_for(q):
                        page.add_highlight_annot(quad)
            elif t == "crop":
                r = page.rect
                page.set_cropbox(fitz.Rect(
                    r.x0 + float(a.get("left", 0) or 0),
                    r.y0 + float(a.get("top", 0) or 0),
                    r.x1 - float(a.get("right", 0) or 0),
                    r.y1 - float(a.get("bottom", 0) or 0)))
            elif t == "ink":
                pts = [[float(px), float(py)] for px, py in
                       (a.get("points") or [])]
                if len(pts) >= 2:
                    # PyMuPDF 2.0: add_ink_annot takes only the
                    # points; colour/width go on the annot itself.
                    annot = page.add_ink_annot([pts])
                    annot.set_colors(
                        stroke=_hex_color(str(a.get("color", "#ef4444"))))
                    annot.set_border(width=float(a.get("width", 2) or 2))
                    annot.update()
            elif t == "clear":
                for annot in list(page.annots() or []):
                    page.delete_annot(annot)
            _report(progress, 10 + 80 * (i + 1) / total)
    finally:
        pass
    out = os.path.join(out_dir, _out_name(src, "pdf", "-edited"))
    doc.save(out, garbage=4, deflate=True)
    doc.close()
    _report(progress, 100)
    return out


# ------------------------------------------------------------------ video ----
def _ffmpeg_candidates(data_dir: str) -> list:
    cands = []
    sys_ff = shutil.which("ffmpeg")
    if sys_ff:
        cands.append(sys_ff)
    if data_dir:
        exe = "ffmpeg.exe" if os.name == "nt" else "ffmpeg"
        cands.append(os.path.join(data_dir, "ffmpeg", exe))
    return cands


def find_ffmpeg(data_dir: str, progress=None, cancel=None):
    """Return an ffmpeg path. On Windows, auto-fetch a static
    build once from GitHub releases into <data_dir>/ffmpeg/.
    v3.1.4: the fetch is BOUNDED (15 min) and reports progress
    even without a Content-Length -- an unfetchable ffmpeg used
    to hang the Convert window at 40% forever with no error.
    Raises RuntimeError with the real reason when the fetch
    fails; returns None only when no ffmpeg can exist here."""
    for c in _ffmpeg_candidates(data_dir):
        if c and os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    if os.name != "nt" or not data_dir:
        return None
    # auto-fetch (same pattern as the cloudflared tunnel binary)
    dest_dir = os.path.join(data_dir, "ffmpeg")
    os.makedirs(dest_dir, exist_ok=True)
    exe_path = os.path.join(dest_dir, "ffmpeg.exe")
    if os.path.isfile(exe_path):
        return exe_path
    zip_path = os.path.join(dest_dir, "ffmpeg.zip")
    dl_deadline = time.time() + 900  # 15 min for ~100 MB, then a clear error
    try:
        req = urllib.request.Request(
            _FFMPEG_WIN_URL, headers={"User-Agent": "Drop/convert"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length") or 0)
            done = 0
            with open(zip_path, "wb") as fh:
                while True:
                    _check_cancel(cancel)
                    if time.time() > dl_deadline:
                        raise RuntimeError(
                            "ffmpeg download timed out after 15 minutes "
                            "- check the internet connection and try again")
                    chunk = resp.read(1024 * 256)
                    if not chunk:
                        break
                    fh.write(chunk)
                    done += len(chunk)
                    if total:
                        _report(progress, 40.0 * done / total)
                    else:
                        # no Content-Length: crawl by megabytes so
                        # the bar still moves instead of sitting at 0
                        _report(progress, min(35.0, 40.0 * done / 50000000))
        with zipfile.ZipFile(zip_path) as zf:
            member = None
            for name in zf.namelist():
                if name.endswith("/bin/ffmpeg.exe"):
                    member = name
                    break
            if member is None:
                raise RuntimeError("ffmpeg.exe not in downloaded archive")
            with zf.open(member) as src_fh, open(exe_path, "wb") as dst:
                shutil.copyfileobj(src_fh, dst)
        os.unlink(zip_path)
        return exe_path
    except _StoppedError:
        try:
            os.unlink(zip_path)
        except Exception:
            pass
        raise
    except Exception as exc:  # noqa: BLE001 - surfaced as a clear error
        try:
            os.unlink(zip_path)
        except Exception:
            pass
        raise RuntimeError(
            "Could not download ffmpeg (%s) - check the internet "
            "connection and try again" % exc)


def _video_duration(ffmpeg: str, src: str) -> float:
    try:
        p = subprocess.run([ffmpeg, "-i", src], capture_output=True,
                           text=True, timeout=30,
                           **_hidden_popen_kwargs())
        m = re.search(r"Duration:\s*(\d+):(\d+):([\d.]+)",
                      (p.stderr or "") + (p.stdout or ""))
        if m:
            return (int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]))
    except Exception:
        pass
    return 0.0


def _video_has_audio(ffmpeg: str, src: str) -> bool:
    """True when ffmpeg lists an audio stream. On any probe
    failure, True -- let ffmpeg itself report the real error."""
    try:
        p = subprocess.run([ffmpeg, "-i", src], capture_output=True,
                           text=True, timeout=30,
                           **_hidden_popen_kwargs())
        return re.search(r"Stream #\d+:\d+.*:\s*Audio:",
                         (p.stderr or "") + (p.stdout or "")) is not None
    except Exception:
        return True


def _run_ffmpeg(ffmpeg: str, args: list, duration: float,
               progress=None, base: float = 40.0, cancel=None,
               on_proc=None) -> None:
    """Run ffmpeg hidden (no console window on Windows) and report
    progress from its -progress pipe. v3.1.4: stderr is drained
    on a thread -- a piped stderr nobody reads fills up and
    stalls ffmpeg mid-encode (phone videos that warn a lot hit
    this) -- and the job is stoppable: the cancel event (or the
    server killing the proc via on_proc) ends the run with
    _StoppedError and no partial output."""
    cmd = [ffmpeg, "-y", "-progress", "pipe:1", "-nostats"] + args
    err_tail = []

    def _drain(stream):
        try:
            for line in stream:
                err_tail.append(line)
                del err_tail[:-40]
        except Exception:  # noqa: BLE001 - drain is best-effort
            pass

    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True,
                            **_hidden_popen_kwargs())
    if on_proc is not None:
        try:
            on_proc(proc)
        except Exception:  # noqa: BLE001 - registration is best-effort
            pass
    threading.Thread(target=_drain, args=(proc.stderr,),
                     daemon=True).start()
    out_ms = 0.0
    t0 = time.time()
    try:
        _check_cancel(cancel)
        for line in proc.stdout or []:
            line = line.strip()
            if line.startswith("out_time_ms="):
                try:
                    out_ms = float(line.split("=", 1)[1]) / 1000000.0
                except Exception:
                    pass
                if duration > 0:
                    _report(progress, base + (100 - base) * min(1.0, out_ms / duration))
            elif duration <= 0 and line.startswith("frame="):
                # duration probe failed: crawl slowly with elapsed
                # time so the bar never sits dead at 40% for a
                # whole encode
                el = time.time() - t0
                _report(progress, base + min(50.0, el * 2.0))
            _check_cancel(cancel)
        proc.wait(timeout=3600)
    finally:
        if proc.poll() is None:
            proc.kill()
        if on_proc is not None:
            try:
                on_proc(None)
            except Exception:  # noqa: BLE001 - best-effort
                pass
    if cancel is not None and cancel.is_set():
        raise _StoppedError("stopped")
    if proc.returncode != 0:
        err = "".join(err_tail)[-400:]
        raise RuntimeError("ffmpeg failed (%s): %s" % (proc.returncode, err))


def _convert_video(src: str, option: str, out_dir: str, data_dir: str,
                   progress=None, cancel=None, on_proc=None) -> str:
    ffmpeg = find_ffmpeg(data_dir, progress, cancel)
    if not ffmpeg:
        raise RuntimeError(
            "Video conversion needs ffmpeg - it could not be found or "
            "downloaded on this PC. Check the internet and try again.")
    _report(progress, 40)
    _check_cancel(cancel)
    dur = _video_duration(ffmpeg, src)
    if option == "to_mp4":
        out = os.path.join(out_dir, _out_name(src, "mp4"))
        _run_ffmpeg(ffmpeg, ["-i", src, "-c:v", "libx264", "-preset", "fast",
                             "-crf", "23", "-c:a", "aac", "-movflags",
                             "+faststart", out], dur, progress,
                    cancel=cancel, on_proc=on_proc)
    elif option == "compress":
        out = os.path.join(out_dir, _out_name(src, "mp4", "-compressed"))
        _run_ffmpeg(ffmpeg, ["-i", src, "-vf",
                             "scale='min(1280,iw)':-2", "-c:v", "libx264",
                             "-preset", "fast", "-crf", "28", "-c:a", "aac",
                             "-b:a", "96k", out], dur, progress,
                    cancel=cancel, on_proc=on_proc)
    elif option == "to_audio":
        if not _video_has_audio(ffmpeg, src):
            raise RuntimeError("This video has no audio track to extract")
        out = os.path.join(out_dir, _out_name(src, "mp3"))
        _run_ffmpeg(ffmpeg, ["-i", src, "-vn", "-c:a", "libmp3lame",
                             "-q:a", "4", out], dur, progress,
                    cancel=cancel, on_proc=on_proc)
    else:
        raise ValueError("unsupported video option: %s" % option)
    _report(progress, 100)
    return out


# ------------------------------------------------------------------ entry ----
def convert_file(src: str, option: str, out_dir: str, data_dir: str = "",
                 progress=None, extra=None, cancel=None, on_proc=None) -> str:
    """Convert one file. extra: dict for crop margins etc."""
    os.makedirs(out_dir, exist_ok=True)
    kind = kind_for(src)
    _report(progress, 5)
    _check_cancel(cancel)
    if kind == "image":
        if option == "to_pdf":
            return _convert_image(src, "pdf", out_dir, progress)
        if option == "upscale":
            factor = 2
            if isinstance(extra, dict):
                try:
                    factor = int(extra.get("factor") or 2)
                except (TypeError, ValueError):
                    factor = 2
            return upscale_image(src, factor, out_dir, progress)
        if option in ("compress", "compress_img"):
            # v3.1.21 (7): the compression window drives this via
            # /api/image/compress, but the Convert job path honours
            # it too (extra: level/width/height).
            ex = extra if isinstance(extra, dict) else {}
            return compress_image(
                src, str(ex.get("level") or "medium"), out_dir,
                ex.get("width"), ex.get("height"), progress)
        return _convert_image(src, option.replace("to_", ""), out_dir,
                              progress)
    if kind == "pdf":
        if option in ("to_jpg", "to_png"):
            return _pdf_to_images(src, option.replace("to_", ""), out_dir,
                                  progress, cancel)
        if option == "to_docx":
            return _pdf_to_docx(src, out_dir, progress, cancel)
        if option == "crop":
            return _pdf_crop(src, extra or {}, out_dir, progress)
        raise ValueError("unsupported pdf option: %s" % option)
    if kind == "docx":
        if option == "to_pdf":
            return _docx_to_pdf(src, out_dir, progress, cancel)
        raise ValueError("unsupported docx option: %s" % option)
    if kind == "video":
        return _convert_video(src, option, out_dir, data_dir, progress,
                              cancel, on_proc)
    raise ValueError("cannot convert this file type")


def convert_merge(srcs: list, out_dir: str, data_dir: str = "",
                  progress=None, cancel=None, edits=None) -> str:
    """Merge several files into one PDF, in the given order:
    PDFs, pictures and Word docs, mixed freely. edits maps a
    file's base name to PDF-editor actions applied to that PDF
    before merging (merge-builder edit tools)."""
    os.makedirs(out_dir, exist_ok=True)
    _report(progress, 5)
    _check_cancel(cancel)
    return _merge_all(srcs, out_dir, progress, cancel, edits or {})
