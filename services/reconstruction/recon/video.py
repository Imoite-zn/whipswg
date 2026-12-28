"""Turns one walk-around video into a set of good still photos.

A 25 second video holds about 750 pictures, most of them near-copies and some
blurred. We pick about 24: evenly spread along the walk, and the sharpest of
their neighbours. Spread follows how far the picture *moved*, not the clock, so
standing still or walking unevenly does no harm.
"""
import cv2
import numpy as np

from .errors import ReconstructionError
from .photos import MAX_PIXELS, MAX_SIDE, MIN_SIDE, Photo

MAX_SECONDS = 90
LOOKS_PER_SECOND = 8  # how many pictures a second are considered
VIDEO_FOCAL_35MM = 28.0  # phones crop a little when filming; files do not say how much


def _open(path):
    cap = cv2.VideoCapture(str(path), cv2.CAP_FFMPEG)
    if not cap.isOpened():
        raise ReconstructionError("The video could not be opened. Use an MP4 or MOV video from your phone.")
    return cap


def _survey(path):
    """Looks through the video once, at thumbnail size.

    Returns frame numbers, how far the view had moved by then, how far the backdrop
    had slid sideways, and sharpness.
    """
    cap = _open(path)
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        fps = fps if 1 <= fps <= 300 else 30.0
        w, h = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if w * h > MAX_PIXELS:
            raise ReconstructionError("The video is too large. Film in 1080p or 4K.")
        if min(w, h) < MIN_SIDE:
            raise ReconstructionError(f"The video is too small. It needs at least {MIN_SIDE} px on each side.")
        every = max(1, round(fps / LOOKS_PER_SECOND))
        numbers, travelled, slid, sharp, before, i = [], [], [], [], None, 0
        while cap.grab():
            if i > MAX_SECONDS * fps:
                raise ReconstructionError(f"The video is too long. Keep it under {MAX_SECONDS} seconds.")
            if i % every == 0:
                ok, frame = cap.retrieve()
                if ok:
                    grey = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                    grey = cv2.resize(grey, None, fx=640 / max(w, h), fy=640 / max(w, h), interpolation=cv2.INTER_AREA)
                    small = cv2.resize(grey, None, fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)
                    step, slide = 0.0, 0.0
                    if before is not None:
                        flow = cv2.calcOpticalFlowFarneback(before, small, None, 0.5, 3, 15, 2, 5, 1.1, 0)
                        step = float(np.median(np.linalg.norm(flow, axis=2)))
                        # The top of the picture is mostly backdrop.
                        slide = float(np.median(flow[: len(flow) // 4, :, 0]))
                    before = small
                    numbers.append(i)
                    travelled.append((travelled[-1] if travelled else 0.0) + step)
                    slid.append((slid[-1] if slid else 0.0) + slide)
                    sharp.append(float(cv2.Laplacian(grey, cv2.CV_32F).var()))
            i += 1
    finally:
        cap.release()
    return numbers, np.array(travelled), slid, np.array(sharp)


def choose(numbers, travelled, sharp, count):
    """Splits the walk into `count` equal stretches and takes the sharpest frame of each."""
    if len(numbers) <= count:
        return list(numbers)
    # A little clock time is mixed in, for walls so plain that no movement shows.
    way = travelled / max(travelled[-1], 1e-6) + 0.15 * np.linspace(0, 1, len(numbers))
    middle = np.linspace(0, way[-1], count)
    reach = 0.35 * way[-1] / (count - 1)
    picks = set()
    for m in middle:
        near = np.flatnonzero(np.abs(way - m) <= reach)
        near = near if len(near) else np.array([np.argmin(np.abs(way - m))])
        picks.add(int(near[np.argmax(sharp[near])]))
    return [numbers[i] for i in sorted(picks)]


def load_video(path, count=24) -> list[Photo]:
    """The chosen frames as photos. The first one is marked as the front."""
    numbers, travelled, slid, sharp = _survey(path)
    if len(numbers) < 6:
        raise ReconstructionError("The video is too short. Film one slow walk around the car.")
    wanted, photos, i = set(choose(numbers, travelled, sharp, count)), [], 0
    slid = dict(zip(numbers, slid))
    cap = _open(path)
    try:
        while len(photos) < len(wanted) and cap.grab():
            if i in wanted:
                ok, frame = cap.retrieve()
                if ok:
                    scale = min(1.0, MAX_SIDE / max(frame.shape[:2]))
                    if scale < 1:
                        frame = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    focal = VIDEO_FOCAL_35MM / 43.27 * float(np.hypot(*rgb.shape[:2]))
                    photos.append(Photo(f"Frame {len(photos) + 1}", rgb, focal, False, None if photos else "front", True, slid[i]))
            i += 1
    finally:
        cap.release()
    return photos
