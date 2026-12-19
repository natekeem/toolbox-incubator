"""Synthetic QR and EAN-13 fixture and pixel-level code suppression check."""
import io
import json
from pathlib import Path
import sys

import cv2
import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "liteidp/masking-kit"))

from app.services.image_masking import render_plan
from app.services.masking_codes import locate_codes

EAN = "5901234123457"  # Fixed published example number for this fixture.
DIGITS = ["0001101", "0011001", "0010011", "0111101", "0100011",
          "0110001", "0101111", "0111011", "0110111", "0001011"]


def barcode_fixture():
    def inverse(bits):
        return bits.translate(str.maketrans("01", "10"))

    left = [DIGITS[int(n)] if mode == "L" else inverse(DIGITS[int(n)])[::-1]
            for n, mode in zip(EAN[1:7], "LGGLLG")]
    right = [inverse(DIGITS[int(n)]) for n in EAN[7:]]
    bits = "101" + "".join(left) + "01010" + "".join(right) + "101"
    image = Image.new("RGB", (530, 320), "white")
    draw = ImageDraw.Draw(image)
    for index, bit in enumerate(bits):
        if bit == "1":
            x = 72 + 4*index
            draw.rectangle((x, 82, x+3, 238), fill="black")
    return image.resize((330,199), Image.Resampling.BILINEAR)


def qr_fixture():
    encoder = cv2.QRCodeEncoder_create()
    output = Image.new("RGB", (700,370), "white")
    for i, angle in enumerate((0, 22)):
        code = Image.fromarray(encoder.encode(f"SYNTHETIC-QR-{i+1}")).convert("RGB")
        code = code.resize((225,225), Image.Resampling.NEAREST)
        if angle:
            code = code.rotate(angle, expand=True, fillcolor="white")
        output.paste(code, (35+320*i, 36))
    return output


def recognize(image, category):
    grey = np.asarray(image.convert("L"))
    if category == "barcode":
        ok, decoded, _, _ = cv2.barcode_BarcodeDetector().detectAndDecodeWithType(grey)
    else:
        ok, decoded, _, _ = cv2.QRCodeDetector().detectAndDecodeMulti(grey)
    return sum(bool(text) for text in decoded) if ok else 0


def verify():
    output = {}
    for category, image in (("qr_code", qr_fixture()), ("barcode", barcode_fixture())):
        before = recognize(image, category)
        found = locate_codes(image)
        boxes = [bbox for cat, bbox in found if cat == category]
        plan = [dict(bbox=box, color="#000000", category=category, points=None,
                     shape="rectangle", style="solid") for box in boxes]
        raw = io.BytesIO()
        image.save(raw, format="PNG")
        actual = Image.open(io.BytesIO(render_plan(raw.getvalue(), plan)))
        after = recognize(actual, category)
        assert all(actual.crop(box).getextrema() == ((0,0), (0,0), (0,0)) for box in boxes)
        output[category] = {"readable_before": before, "detected_regions": len(boxes), "readable_after": after}
        assert before == (2 if category == "qr_code" else 1), output
        assert len(boxes) >= before and after == 0, output
    return output


if __name__ == "__main__":
    print(json.dumps(verify(), indent=2))
