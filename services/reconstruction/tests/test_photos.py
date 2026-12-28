import io

import numpy as np
import pytest
from fastapi import APIRouter, UploadFile
from fastapi.testclient import TestClient
from PIL import Image

from recon import api
from recon.errors import ReconstructionError
from recon.photos import MAX_SIDE, load_photo
from recon.segment import clean_mask, mask_problem, usable


def jpeg(size=(800, 600), focal35=None, orientation=None):
    img, buf, exif = Image.new("RGB", size, (200, 30, 30)), io.BytesIO(), Image.Exif()
    if focal35:
        exif.get_ifd(0x8769)[0xA405] = focal35
    if orientation:
        exif[0x0112] = orientation
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()


def test_big_photos_are_shrunk_and_focal_length_follows():
    p = load_photo(jpeg((4000, 3000), focal35=26), "a")
    assert p.size == (MAX_SIDE, 1200) and p.focal_known
    assert p.focal_px == pytest.approx(26 / 43.27 * 2000)


def test_sideways_phone_photos_are_turned_upright():
    assert load_photo(jpeg((800, 600), orientation=6), "a").size == (600, 800)


@pytest.mark.parametrize("data", [b"", b"not a photo", jpeg((100, 100))])
def test_bad_photos_give_a_readable_error(data):
    with pytest.raises(ReconstructionError, match="Photo 1"):
        load_photo(data, "Photo 1")


def test_mask_cleaning_keeps_the_car_and_fills_windows():
    m = np.zeros((100, 100), bool)
    m[30:70, 20:80] = True
    m[40:50, 40:50] = False  # a see-through window
    m[5:8, 5:8] = True  # a speck
    out = clean_mask(m)
    assert out[45, 45] and not out[6, 6]
    assert mask_problem(out) is None


def test_unusable_photos_are_named():
    ok = np.zeros((100, 100), bool)
    ok[30:70, 20:80] = True
    photos = [load_photo(jpeg(), f"Photo {i}") for i in range(5)]
    good, warnings = usable(photos, [ok, ok, ok, ok, np.zeros((100, 100), bool)])
    assert len(good) == 4 and "Photo 4" in warnings[0]
    with pytest.raises(ReconstructionError, match="Step back"):
        usable(photos[:4], [ok, ok, ok, ~ok])


@pytest.fixture
def client(monkeypatch):
    app = api.create_app()
    r = APIRouter()

    @r.post("/echo")
    async def echo(photos: list[UploadFile], slots: str = "[]"):
        return [p.slot for p in await api.read_photos(photos, slots)]

    app.include_router(r, dependencies=[api.Depends(api.require_token)])
    return TestClient(app)


def test_upload_rules(client, monkeypatch):
    def send(data, slots="[]", **kw):
        return client.post("/echo", params={"slots": slots}, files=[("photos", ("x.jpg", data))], **kw)

    assert send(jpeg(), '["front"]').json() == ["front"]
    assert send(jpeg()).json() == [None]
    assert send(jpeg(), '["roof"]').status_code == 422
    bad = send(b"junk")
    assert bad.status_code == 422 and "could not be opened" in bad.json()["detail"]
    monkeypatch.setattr(api, "MAX_PHOTO_BYTES", 10)
    assert send(jpeg()).status_code == 413


def test_token_is_enforced_when_set(client, monkeypatch):
    monkeypatch.setenv("RECON_API_TOKEN", "secret")
    files = [("photos", ("x.jpg", jpeg()))]
    assert client.post("/echo", files=files).status_code == 401
    assert client.post("/echo", files=files, headers={"Authorization": "Bearer secret"}).status_code == 200


def test_phone_viewer_may_load_models_in_production(monkeypatch):
    monkeypatch.setenv("RECON_CORS_ORIGINS", "https://rideswg.example")
    c = TestClient(api.create_app())

    def allowed(origin):
        return c.get("/health", headers={"Origin": origin}).headers.get("access-control-allow-origin")

    assert allowed("http://127.0.0.1:43121") and allowed("https://rideswg.example")
    assert allowed("https://evil.example") is None
