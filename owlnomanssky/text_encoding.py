"""Read and write text files without losing characters across UTF-8 / Windows code pages."""

from __future__ import annotations

import ctypes
import sys

from .i18n import system_language


def _system_codepage() -> str:
    if sys.platform == "win32":
        return f"cp{ctypes.windll.kernel32.GetACP()}"
    return "cp1250" if system_language() == "pl" else "cp1252"


def decode_text(raw: bytes) -> tuple[str, str]:
    """Return (text, encoding), where encoding turns the text back into the same bytes."""
    try:
        return raw.decode("utf-8-sig"), "utf-8"
    except UnicodeDecodeError:
        pass
    for encoding in (_system_codepage(), "cp1252"):
        try:
            text = raw.decode(encoding)
            if text.encode(encoding) == raw:
                return text, encoding
        except (UnicodeError, LookupError):
            continue
    return raw.decode("latin-1"), "latin-1"


def encode_text(text: str, encoding: str) -> bytes:
    try:
        return text.encode(encoding)
    except UnicodeEncodeError:
        return text.encode("utf-8")
