"""Verify bundled PP-OCRv5 models or restore them from their pinned releases."""
import argparse
import hashlib
from pathlib import Path
from urllib.request import urlopen

MODELS = {
    "PP-OCRv5_mobile_det": ("0d63e78e2b680928f6b1747d76a08db6e645efb7", [
        "05feef1acb00aa4cd7362b15f7f501fc4f99d7b1fa73c1c871e0c7b1504b0f5c",
        "afa1820cb16c1fd0dad589d0f8b389139061c1ef6d68019685fd07be997dda5b",
        "98069072e1b6b37d727fd9d9f11725faa46d6ea0de012f2ed26caea011c37699",
    ]),
    "korean_PP-OCRv5_mobile_rec": ("c02ecaf1f22bfd1c618cce154fd19185b47e663a", [
        "562404e3c590c50c93778d5f0a94df21b47b5ab8f3ea6d47c7f8a7930c3bc844",
        "cac3e5f12cf04aaa77f6a5bc704e4e736ef2908476551891d84b41b4e9090462",
        "f757fa1c40e99edcf27e9cce879b93eb2a51fa46f5ef39095689b8c37dd75998",
    ]),
}
ROOT = Path(__file__).resolve().parents[1] / "models/ocr"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--restore", action="store_true", help="Download missing or invalid files")
    args = parser.parse_args()
    for name, (revision, hashes) in MODELS.items():
        folder = ROOT / name
        for filename, expected in zip(("inference.json", "inference.pdiparams", "inference.yml"), hashes):
            path = folder / filename
            if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
                continue
            if not args.restore:
                raise SystemExit(f"Missing or invalid file: {path}. Run again with --restore to download it.")
            folder.mkdir(parents=True, exist_ok=True)
            url = f"https://huggingface.co/PaddlePaddle/{name}/resolve/{revision}/{filename}"
            with urlopen(url, timeout=120) as response:
                data = response.read()
            if hashlib.sha256(data).hexdigest() != expected:
                raise RuntimeError(f"Checksum mismatch for {name}/{filename}")
            temporary = path.with_suffix(path.suffix + ".part")
            temporary.write_bytes(data)
            temporary.replace(path)
        print(f"Verified {name}")


if __name__ == "__main__":
    main()
