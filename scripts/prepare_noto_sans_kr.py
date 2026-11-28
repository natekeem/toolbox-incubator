"""Fetch and prepare the Tool Box Korean + English Static TrueType (.ttf) Font Suite.

Bundled Font Families (all open-source SIL OFL 1.1 / Apache-2.0, static `glyf` outlines):
1. Noto Sans KR (Regular 400, Bold 700) — 표준 본고딕 (한글 + 한자 24,748자)
2. Noto Serif KR (Regular 400, Bold 700) — 공문서·증명서 표준 본명조/바탕 (한글 + 한자 완비)
3. IBM Plex Sans KR (Regular 400, Bold 700) — 현대 오피스 고딕 (맑은 고딕·프리텐다드·산돌고딕 대응)
4. Nanum Gothic (Regular 400, Bold 700) — 나눔고딕 (돋움·굴림·한컴 고딕 대응)
5. Nanum Myeongjo (Regular 400, Bold 700) — 나눔명조 (일반 보고서·계약서 명조 대응)
6. Nanum Gothic Coding (Regular 400, Bold 700) — 한글·영문 고정폭 코딩/표 서체 (돋움체·굴림체·D2Coding 대응)
7. Carlito (Regular 400, Bold 700, Italic 400i, BoldItalic 700i) — Microsoft Calibri 100% 메트릭 호환 영문 오피스 서체
8. Arimo (Regular 400, Bold 700, Italic 400i, BoldItalic 700i) — Arial / Helvetica 100% 메트릭 호환 영문 산세리프
9. Tinos (Regular 400, Bold 700, Italic 400i, BoldItalic 700i) — Times New Roman 100% 메트릭 호환 영문 세리프
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets" / "fonts" / "noto-sans-kr"
FOLIO_FONTS_DIR = ROOT / "upstreams" / "folio" / "public" / "fonts"

OFL_URL = "https://raw.githubusercontent.com/google/fonts/main/ofl/notosanskr/OFL.txt"
TTF_UA = (
    "Mozilla/5.0 (Linux; U; Android 4.1.1; en-us; Nexus S Build/JRO03E) "
    "AppleWebKit/534.30 (KHTML, like Gecko) Version/4.0 Mobile Safari/534.30"
)

# (file_stem, google_family, italic_flag, weight, license_id)
FONT_SPECS = [
    ("NotoSansKR-Regular", "Noto Sans KR", 0, 400, "OFL-1.1"),
    ("NotoSansKR-Medium", "Noto Sans KR", 0, 500, "OFL-1.1"),
    ("NotoSansKR-SemiBold", "Noto Sans KR", 0, 600, "OFL-1.1"),
    ("NotoSansKR-Bold", "Noto Sans KR", 0, 700, "OFL-1.1"),
    ("NotoSerifKR-Regular", "Noto Serif KR", 0, 400, "OFL-1.1"),
    ("NotoSerifKR-Medium", "Noto Serif KR", 0, 500, "OFL-1.1"),
    ("NotoSerifKR-SemiBold", "Noto Serif KR", 0, 600, "OFL-1.1"),
    ("NotoSerifKR-Bold", "Noto Serif KR", 0, 700, "OFL-1.1"),
    ("IBMPlexSansKR-Regular", "IBM Plex Sans KR", 0, 400, "OFL-1.1"),
    ("IBMPlexSansKR-Medium", "IBM Plex Sans KR", 0, 500, "OFL-1.1"),
    ("IBMPlexSansKR-SemiBold", "IBM Plex Sans KR", 0, 600, "OFL-1.1"),
    ("IBMPlexSansKR-Bold", "IBM Plex Sans KR", 0, 700, "OFL-1.1"),
    ("GothicA1-Regular", "Gothic A1", 0, 400, "OFL-1.1"),
    ("GothicA1-Medium", "Gothic A1", 0, 500, "OFL-1.1"),
    ("GothicA1-SemiBold", "Gothic A1", 0, 600, "OFL-1.1"),
    ("GothicA1-Bold", "Gothic A1", 0, 700, "OFL-1.1"),
    ("NanumGothic-Regular", "Nanum Gothic", 0, 400, "OFL-1.1"),
    ("NanumGothic-Bold", "Nanum Gothic", 0, 700, "OFL-1.1"),
    ("NanumMyeongjo-Regular", "Nanum Myeongjo", 0, 400, "OFL-1.1"),
    ("NanumMyeongjo-Bold", "Nanum Myeongjo", 0, 700, "OFL-1.1"),
    ("GowunBatang-Regular", "Gowun Batang", 0, 400, "OFL-1.1"),
    ("GowunBatang-Bold", "Gowun Batang", 0, 700, "OFL-1.1"),
    ("NanumGothicCoding-Regular", "Nanum Gothic Coding", 0, 400, "OFL-1.1"),
    ("NanumGothicCoding-Bold", "Nanum Gothic Coding", 0, 700, "OFL-1.1"),
    ("Carlito-Regular", "Carlito", 0, 400, "OFL-1.1"),
    ("Carlito-Bold", "Carlito", 0, 700, "OFL-1.1"),
    ("Carlito-Italic", "Carlito", 1, 400, "OFL-1.1"),
    ("Carlito-BoldItalic", "Carlito", 1, 700, "OFL-1.1"),
    ("Arimo-Regular", "Arimo", 0, 400, "OFL-1.1"),
    ("Arimo-Bold", "Arimo", 0, 700, "OFL-1.1"),
    ("Arimo-Italic", "Arimo", 1, 400, "OFL-1.1"),
    ("Arimo-BoldItalic", "Arimo", 1, 700, "OFL-1.1"),
    ("Tinos-Regular", "Tinos", 0, 400, "Apache-2.0"),
    ("Tinos-Bold", "Tinos", 0, 700, "Apache-2.0"),
    ("Tinos-Italic", "Tinos", 1, 400, "Apache-2.0"),
    ("Tinos-BoldItalic", "Tinos", 1, 700, "Apache-2.0"),
]


def fetch_bytes(url: str, ua: str = "ToolBox-Font-Prep/2.0") -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=45) as resp:
        return resp.read()


def resolve_static_ttf_url(family: str, ital: int, weight: int) -> str:
    fam_q = urllib.parse.quote_plus(family)
    if ital:
        css_url = f"https://fonts.googleapis.com/css2?family={fam_q}:ital,wght@1,{weight}"
    else:
        css_url = f"https://fonts.googleapis.com/css2?family={fam_q}:wght@{weight}"
    css = fetch_bytes(css_url, ua=TTF_UA).decode("utf-8")
    matches = re.findall(r"url\((https://fonts\.gstatic\.com/[^)]+\.ttf)\)", css)
    if not matches:
        raise RuntimeError(f"Could not find static .ttf URL for {family} ({ital},{weight}):\n{css}")
    return matches[0]


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    if not (OUT_DIR / "OFL.txt").exists():
        (OUT_DIR / "OFL.txt").write_bytes(fetch_bytes(OFL_URL))

    files_meta = {}
    for stem, family, ital, weight, lic in FONT_SPECS:
        fname = f"{stem}.ttf"
        out_path = OUT_DIR / fname
        src_url = resolve_static_ttf_url(family, ital, weight)
        if out_path.exists() and out_path.stat().st_size > 10_000:
            data = out_path.read_bytes()
        else:
            print(f"[prepare_fonts] Downloading {fname} ({family} wght={weight} ital={ital}) ...")
            data = fetch_bytes(src_url)
            if data[:4] not in (b"\x00\x01\x00\x00", b"true"):
                raise RuntimeError(f"{fname} is not a TrueType glyf font (magic={data[:4]!r})")
            out_path.write_bytes(data)

        if FOLIO_FONTS_DIR.exists():
            shutil.copyfile(out_path, FOLIO_FONTS_DIR / fname)

        files_meta[fname] = {
            "family": family,
            "weight": weight,
            "italic": bool(ital),
            "license": lic,
            "source_url": src_url,
            "size_bytes": len(data),
            "sha256": sha256_hex(data),
        }

    manifest = {
        "suite": "Tool Box Korean & English PDF Editing Font Suite",
        "license_file": "OFL.txt",
        "font_count": len(files_meta),
        "files": files_meta,
    }
    (OUT_DIR / "FONT_MANIFEST.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(f"[prepare_fonts] Prepared {len(files_meta)} static TrueType fonts in {OUT_DIR}")


if __name__ == "__main__":
    main()
