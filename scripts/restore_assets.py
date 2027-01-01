"""Restore binary brand assets from text (.b64) copies.

The logo PNGs are stored as base64 text under assets/brand/. That keeps the
whole repository uploadable as UTF-8 text (for example via GitHub's API)
while the deployed site still serves real PNG files. The encoded copies live
outside core/static so they are never published as static files.
Run automatically by build.sh / Dockerfile before collectstatic.
"""
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENCODED_DIR = ROOT / "assets" / "brand"
IMG_DIR = ROOT / "core" / "static" / "core" / "img"


def main() -> None:
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    restored = 0
    for encoded in sorted(ENCODED_DIR.glob("*.png.b64")):
        target = IMG_DIR / encoded.name[: -len(".b64")]
        data = base64.b64decode("".join(encoded.read_text().split()))
        if not target.exists() or target.read_bytes() != data:
            target.write_bytes(data)
            restored += 1
    print(f"Brand assets ready ({restored} restored).")


if __name__ == "__main__":
    main()
