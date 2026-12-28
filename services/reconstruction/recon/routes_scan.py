"""Routes for the scan approach: start a scan, follow it, fetch the model."""
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from . import car_sizes
from .api import read_photos, save_video
from .fit import Spot, fit
from .jobs import Busy, Jobs

router = APIRouter(prefix="/v1/scans")
public = APIRouter(prefix="/v1/scans")


@lru_cache
def _jobs(root: str) -> Jobs:
    return Jobs(Path(root))


def jobs() -> Jobs:
    return _jobs(os.path.join(os.environ.get("RECON_DATA_DIR", str(Path(__file__).parent.parent / "data")), "scans"))


def _known(job_id: str) -> str:
    if not re.fullmatch(r"[0-9a-f]{32}", job_id):
        raise HTTPException(404, "That scan was not found.")
    return job_id


@router.post("", status_code=202)
async def start(photos: list[UploadFile] = File([]), video: UploadFile | None = File(None), slots: str = Form("[]"),
                kind: Literal["car", "part"] = Form("car"), length_m: float | None = Form(None, ge=0.02, le=20),
                make: str = Form("", max_length=60), model: str = Form("", max_length=60),
                year: int | None = Form(None, ge=1880, le=2100)):
    """Send one walk-around video, or at least 4 photos.

    Make, model and year look up the car's real size, which corrects the scan.
    """
    if video and photos:
        raise HTTPException(422, "Send a video or photos, not both.")
    opened, path = [], None
    if video:
        path = await save_video(video)
    else:
        opened = await read_photos(photos, slots)
        if len(opened) < 4:
            raise HTTPException(422, "Add at least 4 photos, from different sides.")
    more = {}
    if kind == "car" and make.strip() and model.strip():
        known = car_sizes.find(make, model, year)
        more = {"car": known} if known else {"note": car_sizes.advice(make, model, year)}
    try:
        return jobs().start(opened, kind, length_m, path, **more)
    except Exception as exc:
        if path:
            path.unlink(missing_ok=True)
        if isinstance(exc, Busy):
            raise HTTPException(503, "Many scans are running. Try again in a few minutes.") from None
        raise


@router.get("/{job_id}")
def status(job_id: str):
    state = jobs().get(_known(job_id))
    if not state:
        raise HTTPException(404, "That scan was not found.")
    return state


class FitRequest(BaseModel):
    part_id: str
    spot: Spot
    turn_deg: float = Field(0, ge=-180, le=180)
    raise_cm: float = Field(0, ge=-50, le=50)
    forward_cm: float = Field(0, ge=-100, le=100)


@router.post("/{job_id}/parts")
def add_part(job_id: str, req: FitRequest):
    """A copy of the scanned car with a scanned part on it."""
    files = [jobs().model(_known(i)) for i in (job_id, req.part_id)]
    states = [jobs().get(i) for i in (job_id, req.part_id)]
    if None in files or None in states:
        raise HTTPException(404, "That scan was not found.")
    if (states[0]["kind"], states[1]["kind"]) != ("car", "part"):
        raise HTTPException(422, "Choose a scanned car and a scanned part.")
    made = fit(files[0].read_bytes(), files[1].read_bytes(), req.spot, req.turn_deg, req.raise_cm / 100, req.forward_cm / 100)
    return jobs().store(made, kind="car", paint=states[0].get("paint"), size_m=states[0].get("size_m"), warnings=[])


@router.delete("/{job_id}", status_code=204)
def delete(job_id: str):
    jobs().delete(_known(job_id))


@public.get("/{job_id}/model.glb")
def model(job_id: str):
    """Opened by the 3D viewer. The long random id is the key."""
    path = jobs().model(_known(job_id))
    if not path:
        raise HTTPException(404, "That scan was not found.")
    return FileResponse(path, media_type="model/gltf-binary", headers={"Cache-Control": "public, max-age=31536000, immutable"})
