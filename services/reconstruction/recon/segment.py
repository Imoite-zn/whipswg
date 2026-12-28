"""Step 2: cut the subject out of every photo.

A salient-object network (IS-Net or the much smaller U2-Net-P) marks the main
subject. Its output is a grey map, which we threshold and tidy.
"""
import os
from pathlib import Path

import cv2
import numpy as np

from .errors import ReconstructionError

MODEL_DIR = Path(os.environ.get("RECON_MODEL_DIR", Path(__file__).parent.parent / "models"))
# file name -> (input side, mean, std)
MODELS = {
    "isnet-general-use.onnx": (1024, (0.5, 0.5, 0.5), (1.0, 1.0, 1.0)),
    "u2netp.onnx": (320, (0.485, 0.456, 0.406), (0.229, 0.224, 0.225)),
}


class Segmenter:
    def __init__(self):
        import onnxruntime as ort

        for name, spec in MODELS.items():
            path = MODEL_DIR / name
            if path.exists():
                self.side, self.mean, self.std = spec
                self.session = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
                self.name = name
                return
        raise RuntimeError(f"No cut-out model in {MODEL_DIR}. Run scripts/fetch_models.py first.")

    def __call__(self, rgb: np.ndarray) -> np.ndarray:
        h, w = rgb.shape[:2]
        x = cv2.resize(rgb, (self.side, self.side), interpolation=cv2.INTER_AREA).astype(np.float32)
        x = (x / max(float(x.max()), 1e-6) - self.mean) / self.std
        x = x.transpose(2, 0, 1)[None].astype(np.float32)
        out = self.session.run(None, {self.session.get_inputs()[0].name: x})[0].squeeze()
        out = (out - out.min()) / max(float(out.max() - out.min()), 1e-6)
        return clean_mask(cv2.resize(out, (w, h), interpolation=cv2.INTER_LINEAR) > 0.5)


def clean_mask(mask: np.ndarray) -> np.ndarray:
    """Keep the largest blob and fill its holes (see-through windows are car)."""
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8))
    if n <= 1:
        return np.zeros_like(mask, bool)
    blob = (labels == 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))).astype(np.uint8)
    contours, _ = cv2.findContours(blob, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    out = np.zeros_like(blob)
    cv2.drawContours(out, contours, -1, 1, cv2.FILLED)
    return out.astype(bool)


def mask_problem(mask: np.ndarray) -> str | None:
    """Why a mask cannot be used, or None if it is fine."""
    area = mask.mean()
    if area < 0.01:
        return "the subject was not found"
    if area > 0.92:
        return "the subject fills the whole frame"
    border = np.concatenate([mask[0], mask[-1], mask[:, 0], mask[:, -1]])
    if border.mean() > 0.10:
        return "the subject is cut off by the edge of the photo"
    return None


def usable(photos, masks):
    """Split photos into usable (photo, mask) pairs and readable warnings."""
    good, warnings = [], []
    for photo, mask in zip(photos, masks):
        problem = mask_problem(mask)
        if problem:
            warnings.append(f"{photo.name} was skipped: {problem}.")
        else:
            good.append((photo, mask))
    if len(good) < 4:
        raise ReconstructionError(
            "Fewer than 4 photos could be used. Step back so the whole subject fits, with space around it. "
            + " ".join(warnings)
        )
    return good, warnings
