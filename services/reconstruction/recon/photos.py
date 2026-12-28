"""Step 1: open the uploads safely and make them comparable."""
import io
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageOps

from .errors import ReconstructionError

MAX_SIDE = 1600
MAX_PIXELS = 60_000_000  # refuses decompression bombs, allows 48 MP phones
MIN_SIDE = 320
PHONE_FOCAL_35MM = 26.0  # typical main camera, used when EXIF has no focal length


@dataclass
class Photo:
    name: str
    rgb: np.ndarray  # HxWx3 uint8
    focal_px: float
    focal_known: bool
    slot: str | None = None  # guided position, e.g. "front_left"
    from_video: bool = False  # then neighbours in the list are neighbours in the walk
    turned: float = 0.0  # video: how far the backdrop had slid by then, + towards the car's own left

    @property
    def size(self):
        return self.rgb.shape[1], self.rgb.shape[0]


def _focal_35mm(img: Image.Image) -> float | None:
    try:
        value = img.getexif().get_ifd(0x8769).get(0xA405)  # FocalLengthIn35mmFilm
        return float(value) if value and 8 <= float(value) <= 300 else None
    except Exception:  # malformed EXIF must never sink a job
        return None


def load_photo(data: bytes, name: str, slot: str | None = None) -> Photo:
    try:
        img = Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP"))
        if img.width * img.height > MAX_PIXELS:
            raise ReconstructionError(f"{name} is too large. Use photos under 60 megapixels.")
        focal35 = _focal_35mm(img)
        img = ImageOps.exif_transpose(img).convert("RGB")
    except ReconstructionError:
        raise
    except Exception as exc:
        raise ReconstructionError(f"{name} could not be opened. Use JPEG, PNG or WebP photos.") from exc
    if min(img.size) < MIN_SIDE:
        raise ReconstructionError(f"{name} is too small. Photos need at least {MIN_SIDE} px on each side.")
    img.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    # "35 mm equivalent" is defined on the 43.27 mm diagonal of a 36x24 frame.
    diag = float(np.hypot(*img.size))
    return Photo(name, np.asarray(img), (focal35 or PHONE_FOCAL_35MM) / 43.27 * diag, focal35 is not None, slot)
