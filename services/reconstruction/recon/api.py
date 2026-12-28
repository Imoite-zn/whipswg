"""The web API shell: who may call, what may be uploaded, how errors look.

Each feature adds its own routes in a `routes_*.py` file.
"""
import json
import os
import secrets
import tempfile
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .errors import ReconstructionError
from .photos import Photo, load_photo
from .slots import SLOTS

MAX_PHOTOS = 60
MAX_PHOTO_BYTES = 25 * 1024 * 1024
MAX_VIDEO_BYTES = 400 * 1024 * 1024
FEATURES = ("routes_scan", "routes_catalogue")


def require_token(request: Request):
    """Checks the bearer token when RECON_API_TOKEN is set."""
    expected = os.environ.get("RECON_API_TOKEN")
    if expected and not secrets.compare_digest(request.headers.get("authorization", "").encode(), f"Bearer {expected}".encode()):
        raise HTTPException(401, "Sign in again to use the 3D service.")


async def read_photos(files: list[UploadFile], slots: str) -> list[Photo]:
    """`slots` is a JSON list as long as `files`; null means "no fixed position"."""
    try:
        names = json.loads(slots or "[]")
        assert isinstance(names, list) and all(n is None or n in SLOTS for n in names)
    except (ValueError, AssertionError, TypeError):
        raise HTTPException(422, "Unknown photo position.") from None
    if not files:
        raise HTTPException(422, "Add at least one photo.")
    if len(files) > MAX_PHOTOS:
        raise HTTPException(413, f"Send at most {MAX_PHOTOS} photos.")
    names += [None] * (len(files) - len(names))
    photos = []
    for i, (f, slot) in enumerate(zip(files, names)):
        data = await f.read(MAX_PHOTO_BYTES + 1)
        label = f"Photo {i + 1}" + (f" ({slot.replace('_', ' ')})" if slot else "")
        if len(data) > MAX_PHOTO_BYTES:
            raise HTTPException(413, f"{label} is over {MAX_PHOTO_BYTES // 2**20} MB.")
        photos.append(load_photo(data, label, slot))
    return photos


async def save_video(upload: UploadFile) -> Path:
    """Copies the video to a temporary file. Whoever calls this must delete it."""
    fd, name = tempfile.mkstemp(prefix="rideswg-", suffix=".video")
    path, size = Path(name), 0
    try:
        with os.fdopen(fd, "wb") as out:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > MAX_VIDEO_BYTES:
                    raise HTTPException(413, f"The video is over {MAX_VIDEO_BYTES // 2**20} MB. Film in 1080p, or make it shorter.")
                out.write(chunk)
    except BaseException:
        path.unlink(missing_ok=True)
        raise
    return path


def create_app() -> FastAPI:
    app = FastAPI(title="RideSwg 3D service")
    origins = [o for o in os.environ.get("RECON_CORS_ORIGINS", "").split(",") if o]
    # Localhost is always allowed: on phones, the 3D viewer's page is served from
    # inside the phone itself. No cookies are used, so this gives nothing away.
    app.add_middleware(CORSMiddleware, allow_origins=origins, allow_methods=["*"], allow_headers=["*"],
                       allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?")

    @app.exception_handler(ReconstructionError)
    async def readable(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    found = [f for f in FEATURES if find_spec(f"recon.{f}")]

    @app.get("/health")
    def health():
        return {"ok": True, "features": [f.removeprefix("routes_") for f in found]}

    for feature in found:
        module = import_module(f"recon.{feature}")
        app.include_router(module.router, dependencies=[Depends(require_token)])
        # Links opened by the 3D viewer, which cannot send a token.
        app.include_router(module.public)
    return app
