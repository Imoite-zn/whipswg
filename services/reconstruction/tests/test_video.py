"""Picking stills from a walk-around video."""
import cv2
import numpy as np
import pytest

from recon.errors import ReconstructionError
from recon.video import choose, load_video


def _film(path, seconds=6, fps=30, size=(640, 480), blurred=(), still=0):
    """A camera sliding along a long picture. `still` seconds of standing first."""
    rng = np.random.default_rng(0)
    wide = cv2.GaussianBlur(rng.integers(0, 255, (size[1], 4000, 3), np.uint8), (0, 0), 12)
    wide = cv2.normalize(wide, None, 0, 255, cv2.NORM_MINMAX)
    out = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
    for i in range(int(seconds * fps)):
        x = int(max(0, i - still * fps) * 8)
        frame = wide[:, x:x + size[0]].copy()
        out.write(cv2.blur(frame, (25, 1)) if i in blurred else frame)
    out.release()
    return path


def test_stills_are_spread_sharp_and_in_order(tmp_path):
    blurred = set(range(0, 180)) - set(range(0, 180, 8))
    photos = load_video(_film(tmp_path / "a.mp4", blurred=blurred), 10)
    assert 8 <= len(photos) <= 10
    assert photos[0].slot == "front" and all(p.slot is None for p in photos[1:])
    assert all(p.from_video for p in photos)
    slid = [p.turned for p in photos]
    assert abs(slid[-1]) > 100 and np.all(np.diff(slid) * np.sign(slid[-1]) > 0)


def test_standing_still_does_not_use_up_stills(tmp_path):
    moving = [p.turned for p in load_video(_film(tmp_path / "a.mp4", seconds=10, still=5), 10)]
    assert sum(abs(t) < 5 for t in moving) <= 4  # by the clock it would be 5 or more


def test_sharpest_neighbour_wins():
    sharp = np.ones(100)
    sharp[[3, 52, 97]] = 9
    assert choose(list(range(100)), np.arange(100.0), sharp, 3) == [3, 52, 97]


@pytest.mark.parametrize("film,said", [({"seconds": 0.3}, "too short"), ({"size": (320, 240)}, "too small")])
def test_bad_videos_are_explained(tmp_path, film, said):
    with pytest.raises(ReconstructionError, match=said):
        load_video(_film(tmp_path / "a.mp4", **film))


def test_a_long_video_is_refused(tmp_path, monkeypatch):
    monkeypatch.setattr("recon.video.MAX_SECONDS", 2)
    with pytest.raises(ReconstructionError, match="too long"):
        load_video(_film(tmp_path / "a.mp4", seconds=3))


def test_not_a_video(tmp_path):
    (tmp_path / "a.mp4").write_bytes(b"hello")
    with pytest.raises(ReconstructionError, match="could not be opened"):
        load_video(tmp_path / "a.mp4")
