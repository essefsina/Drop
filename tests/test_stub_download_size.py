"""Stub installer must reject a truncated download before running it."""
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = (ROOT / "src" / "stub.py").read_text(encoding="utf-8")


def test_stub_verifies_downloaded_size_against_content_length():
    assert "downloaded != total" in SRC
    assert "download incomplete" in SRC


def test_stub_still_rejects_empty_download():
    assert "downloaded file is empty" in SRC
