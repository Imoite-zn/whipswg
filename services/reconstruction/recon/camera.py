"""Pinhole camera with one radial distortion term.

Axes are the computer-vision convention: x right, y down, z forward.
The world is y-up, in arbitrary units until `mesh.to_metres`.
"""
from dataclasses import dataclass

import cv2
import numpy as np

UP = np.array([0.0, 1.0, 0.0])


@dataclass
class Camera:
    f: float
    cx: float
    cy: float
    R: np.ndarray  # world -> camera, 3x3
    t: np.ndarray  # world -> camera, 3
    k1: float = 0.0

    @property
    def center(self) -> np.ndarray:
        return -self.R.T @ self.t

    def project(self, pts: np.ndarray):
        """Returns pixel u, pixel v and depth for Nx3 world points."""
        p = pts @ self.R.T + self.t
        z = p[:, 2]
        safe = np.where(z > 1e-6, z, 1e-6)
        x, y = p[:, 0] / safe, p[:, 1] / safe
        d = 1 + self.k1 * (x * x + y * y)
        return self.f * d * x + self.cx, self.f * d * y + self.cy, z

    def ray(self, u: float, v: float) -> np.ndarray:
        """Unit world-space direction through a pixel (distortion ignored)."""
        d = self.R.T @ np.array([(u - self.cx) / self.f, (v - self.cy) / self.f, 1.0])
        return d / np.linalg.norm(d)

    def transformed(self, s: float, Q: np.ndarray, shift: np.ndarray) -> "Camera":
        """The same camera after the world moves by X' = s * Q @ X + shift."""
        R = self.R @ Q.T
        return Camera(self.f, self.cx, self.cy, R, s * self.t - R @ shift, self.k1)


def look_at(eye, target, f, cx, cy) -> Camera:
    eye, target = np.asarray(eye, float), np.asarray(target, float)
    z = target - eye
    z /= np.linalg.norm(z)
    x = np.cross(z, UP)
    x /= np.linalg.norm(x)
    R = np.stack([x, np.cross(z, x), z])
    return Camera(f, cx, cy, R, -R @ eye)


def sample(img: np.ndarray, u: np.ndarray, v: np.ndarray, border=cv2.BORDER_CONSTANT) -> np.ndarray:
    """Bilinear lookup at N pixel positions. cv2.remap caps maps at 32767 rows."""
    u, v = u.astype(np.float32)[:, None], v.astype(np.float32)[:, None]
    rows = [cv2.remap(img, u[i:i + 30000], v[i:i + 30000], cv2.INTER_LINEAR, borderMode=border)
            for i in range(0, len(u), 30000)]
    return np.concatenate(rows)[:, 0]
