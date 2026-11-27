"""Fetch and prepare static TrueType Noto Sans KR (Regular 400 & Bold 700) + SIL OFL 1.1 license.

Why static TrueType (.ttf) instead of CFF (.otf) or variable TTF:
- Folio uses `pdf-lib` v1.17.1 + `@pdf-lib/fontkit` v1.1.1 with `{ subset: true }`.
- Static TrueType (`glyf` outlines) embeds, subsets, and generates `ToUnicode` CMaps
  reliably across pdf.js, Microsoft Edge, Chrome PDFium, and Adobe Acrobat Reader
  without CFF subroutine or variable-axis fallback issues.
"""
from __future__ import annotations

import hashlib
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets" / "fonts" / "noto-sans-kr"

OFL_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanskr/OFL.txt"
# Requesting CSS2 with an older Android/TTF User-Agent causes Google Fonts to return
# full static TrueType (.ttf) files (one file per weight, NOT sliced unicode-range woff2).
CSS_URL_400 = "https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@400"
CSS_URL_700 = "https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@700"
TTF_UA = "Mozilla/5.0 (Linux; U; Android 4.1.1; en-us; Nexus S Build/JRO03E) AppleWebKit/534.30 (KHTML, like Gecko) Version/4.0 Mobile Safari/534.30"


def fetch_bytes(url: str, ua: str = "ToolBox-Font-Prep/1.0") -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read()


def resolve_static_ttf_url(css_url: str) -> str:
    css = fetch_bytes(css_url, ua=TTF_UA).decode("utf-8")
    matches = re.findall(r"url\((https://fonts\.gstatic\.com/[^)]+\.ttf)\)", css)
    if not matches:
        raise RuntimeError(f"Could not find static .ttf URL in CSS response:\n{css}")
    return matches[0]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ofl_bytes = fetch_bytes(OFL_URL)
    (OUT_DIR / "OFL.txt").write_bytes(ofl_bytes)

    reg_url = resolve_static_ttf_url(CSS_URL_400)
    bold_url = resolve_static_ttf_url(CSS_URL_700)

    reg_bytes = fetch_bytes(reg_url)
    bold_bytes = fetch_bytes(bold_url)

    # Verify TrueType signature (0x00010000)
    for label, b in (("Regular", reg_bytes), ("Bold", bold_bytes)):
        if b[:4] != b"\x00\x01\x00\x00":
            raise RuntimeError(f"{label} font does not have TrueType 0x00010000 header: {b[:4]!r}")

    reg_path = OUT_DIR / "NotoSansKR-Regular.ttf"
    bold_path = OUT_DIR / "NotoSansKR-Bold.ttf"
    reg_path.write_bytes(reg_bytes)
    bold_path.write_bytes(bold_bytes)

    manifest = {
        "family": "Noto Sans KR",
        "license": "SIL Open Font License 1.1 (OFL-1.1)",
        "license_file": "OFL.txt",
        "files": {
            "NotoSansKR-Regular.ttf": {
                "source_url": reg_url,
                "size_bytes": len(reg_bytes),
                "sha256": sha256_hex(reg_bytes),
            },
            "NotoSansKR-Bold.ttf": {
                "source_url": bold_url,
                "size_bytes": len(bold_bytes),
                "sha256": sha256_hex(bold_bytes),
            },
        },
    }
    (OUT_DIR / "FONT_MANIFEST.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(manifest, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
