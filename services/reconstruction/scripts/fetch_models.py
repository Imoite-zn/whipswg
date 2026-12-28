"""Downloads the cut-out networks (both Apache-2.0) and checks their hashes.

    python scripts/fetch_models.py          # IS-Net, 179 MB, best edges
    python scripts/fetch_models.py --small  # U2-Net-P, 5 MB, rougher edges
"""
import hashlib
import sys
import urllib.request
from pathlib import Path

BASE = "https://github.com/danielgatis/rembg/releases/download/v0.0.0/"
FILES = {
    "isnet-general-use.onnx": "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a",
    "u2netp.onnx": "309c8469258dda742793dce0ebea8e6dd393174f89934733ecc8b14c76f4ddd8",
}


def main():
    name = "u2netp.onnx" if "--small" in sys.argv else "isnet-general-use.onnx"
    folder = Path(__file__).resolve().parent.parent / "models"
    folder.mkdir(exist_ok=True)
    data = urllib.request.urlopen(BASE + name).read()
    if hashlib.sha256(data).hexdigest() != FILES[name]:
        sys.exit(f"{name} does not match its known hash, so it was not saved.")
    (folder / name).write_bytes(data)
    print(f"Saved {folder / name}")


if __name__ == "__main__":
    main()
