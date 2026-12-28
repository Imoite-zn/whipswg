"""Routes for the catalogue approach: find a car, read photos, build."""
import json

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel

from . import catalogue, features
from .api import read_photos, save_video
from .build import BuildSpec, build, build_id
from .parts import PARTS, fits
from .video import load_video

router = APIRouter(prefix="/v1")
public = APIRouter(prefix="/v1")


def _car(car_id: str):
    entry = catalogue.open_catalogue().get(car_id)
    if not entry:
        raise HTTPException(404, "That car is not in the catalogue.")
    return entry


def _describe(e: catalogue.CarEntry) -> dict:
    return {
        "id": e.id, "make": e.make, "model": e.model, "trim": e.trim, "name": e.name,
        "year_from": e.year_from, "year_to": e.year_to, "size_m": e.manifest["size_m"], "credit": e.credit,
        "carbon_hood": e.manifest["roles"].get("hood", 0) > 0,
        "addons": [{"id": i, "type": t, "name": n} for i, (t, n, _) in PARTS.items() if fits(i, e.manifest)],
    }


@router.get("/cars")
def cars():
    """Everything in the catalogue, for suggestions while typing."""
    return [{k: v for k, v in _describe(e).items() if k in ("id", "make", "model", "trim", "name", "year_from", "year_to")}
            for e in catalogue.open_catalogue().entries()]


@router.get("/cars/match")
def match(make: str, model: str, trim: str = "", year: int | None = None):
    entry, how = catalogue.best_match(catalogue.open_catalogue().entries(), make, model, trim, year)
    return {"match": how, "car": _describe(entry) if entry else None}


VIDEO_STILLS = 8  # enough to see every side


@router.post("/cars/{car_id}/read-photos")
async def read(car_id: str, photos: list[UploadFile] = File([]), video: UploadFile | None = File(None), slots: str = Form("[]")):
    """Send photos or one walk-around video. Neither is kept."""
    if video and photos:
        raise HTTPException(422, "Send a video or photos, not both.")
    entry = await run_in_threadpool(_car, car_id)
    if video:
        path = await save_video(video)
        try:
            opened = await run_in_threadpool(load_video, path, VIDEO_STILLS)
        finally:
            path.unlink(missing_ok=True)
    else:
        opened = await read_photos(photos, slots)
    return await run_in_threadpool(features.read, opened, entry.manifest, entry.name)


class BuildRequest(BaseModel):
    car_id: str
    spec: BuildSpec


def _built(entry, spec: BuildSpec) -> str:
    bid = build_id(entry.id, entry.glb_sha256, spec)
    folder = catalogue.data_dir() / "builds"
    recipe = folder / f"{bid}.json"
    if not recipe.exists():
        catalogue.write_atomically(recipe, json.dumps({"car_id": entry.id, "spec": spec.model_dump()}).encode())
    if not (folder / f"{bid}.glb").exists():
        data = build(catalogue.open_catalogue().glb(entry), entry.manifest, spec)
        catalogue.write_atomically(folder / f"{bid}.glb", data)
    return bid


@router.post("/builds")
def make_build(req: BuildRequest):
    return {"model_url": f"/v1/builds/{_built(_car(req.car_id), req.spec)}.glb", "spec": req.spec}


@public.get("/builds/{bid}.glb")
def get_build(bid: str):
    """Opened by the 3D viewer. The long random-looking id is the key."""
    if len(bid) != 32 or not all(c in "0123456789abcdef" for c in bid):
        raise HTTPException(404, "Not found.")
    folder = catalogue.data_dir() / "builds"
    glb, recipe = folder / f"{bid}.glb", folder / f"{bid}.json"
    if not glb.exists():
        if not recipe.exists():
            raise HTTPException(404, "Not found.")
        # Finished files may be cleared to save space. Make it again.
        saved = json.loads(recipe.read_text())
        if _built(_car(saved["car_id"]), BuildSpec(**saved["spec"])) != bid:
            raise HTTPException(410, "The base model has changed. Open the car again to rebuild it.")
    return FileResponse(glb, media_type="model/gltf-binary", headers={"Cache-Control": "public, max-age=31536000, immutable"})
