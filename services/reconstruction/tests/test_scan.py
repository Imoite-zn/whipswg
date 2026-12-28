import json
import time
from dataclasses import replace
from types import SimpleNamespace

import numpy as np
import pytest
import trimesh
from fastapi.testclient import TestClient

import synth
from recon import glb, hull, mesh as meshing, routes_scan
from recon.api import create_app
from recon.camera import Camera
from recon.car_sizes import CarSize
from recon.errors import ReconstructionError
from recon.jobs import Jobs
from recon.photos import Photo, load_photo
from recon.pipeline import reconstruct
from recon.reaim import reaim
from recon.slots import SLOTS

CAR = synth.coupe()


@pytest.fixture(scope="module")
def ring():
    """8 guided photos, taken with human wobble, and their true outlines."""
    shots = synth.guided_set(CAR, 6.2, tuple(SLOTS)[:8], size=(640, 480))
    return [load_photo(synth.jpeg(rgb), s, s) for s, rgb, _ in shots], [m for _, _, m in shots]


@pytest.fixture(scope="module")
def scanned(ring):
    photos, masks = ring
    todo = iter(masks)
    seen = []
    r = reconstruct(photos, "car", 4.5, segmenter=lambda rgb: next(todo), progress=lambda s, p: seen.append((s, p)), resolution=96)
    return r, seen


def _load(data):
    return trimesh.load(trimesh.util.wrap_as_stream(data), file_type="glb")


def _materials(data):
    return json.loads(data[20:20 + int.from_bytes(data[12:16], "little")])["materials"]


def test_guided_photos_make_a_car(scanned):
    r, seen = scanned
    assert r.method == "guided" and r.photos_used == 8 and r.agreement > .88
    assert r.size_m[2] == pytest.approx(4.5, abs=.02) and 1.6 < r.size_m[0] < 2.6 and 1.1 < r.size_m[1] < 1.6
    assert [p for _, p in seen] == sorted(p for _, p in seen)
    made = _load(r.glb).to_geometry()
    assert synth.shape_error(CAR, made, 4000)[0] < .035  # of the car's length
    assert made.bounds[0][1] == pytest.approx(0, abs=1e-3)


def test_the_nose_points_forward(scanned):
    v = _load(scanned[0].glb).to_geometry().vertices
    # The coupe's bonnet is lower than its tail, 80% of the way out.
    assert v[v[:, 2] > 1.7][:, 1].max() < v[v[:, 2] < -1.7][:, 1].max() - .05


def test_paint_is_separate_and_red(scanned):
    paint = next(m for m in _materials(scanned[0].glb) if m["name"] == "rs_paint")
    r, g, b, _ = paint["pbrMetallicRoughness"]["baseColorFactor"]
    assert r > 3 * g and r > 3 * b
    assert scanned[0].paint.startswith("#")


@pytest.mark.parametrize("paint", [(200, 30, 30), (235, 235, 235), (25, 60, 160)])
def test_repaint_keeps_shading(paint):
    ball = trimesh.creation.icosphere(4)
    light = (.55 + .45 * ball.vertex_normals[:, 1])[:, None]
    tyre = ball.vertices[:, 1] < -.6
    rgb = np.where(tyre[:, None], 18, np.array(paint) * light)
    ball.visual = trimesh.visual.ColorVisuals(ball, vertex_colors=np.c_[rgb, np.full(len(rgb), 255)].astype(np.uint8))
    is_paint, _ = glb.find_paint(ball.visual.vertex_colors[:, :3] / 255, np.ones(len(rgb)))
    assert is_paint[~tyre].mean() > .8 and is_paint[tyre].mean() < .1
    names = [m["name"] for m in _materials(glb.write(ball, "car")[0])]
    assert names == ["rs_paint", "rs_rest"]
    assert [m["name"] for m in _materials(glb.write(ball, "part")[0])] == ["rs_rest"]


def _cams(n, el, size=(320, 240)):
    out = []
    for i in range(n):
        seen = {}
        look = synth.look_at
        synth.look_at = lambda *a: seen.setdefault("cam", look(*a))
        try:
            _, mask = synth.orbit(CAR, 360 * i / n + el, el, 6.2, size=size)
        finally:
            synth.look_at = look
        out.append((seen["cam"], mask))
    return out


def test_shaky_photos_are_re_aimed():
    shots = _cams(8, 38) + _cams(4, 10)
    cams, masks = [c for c, _ in shots], [m for _, m in shots]
    a = np.radians(4)
    turn = np.array([[np.cos(a), 0, np.sin(a)], [0, 1, 0], [-np.sin(a), 0, np.cos(a)]])
    bad = cams[9]
    cams[9] = Camera(bad.f, bad.cx, bad.cy, turn @ bad.R, turn @ bad.t)
    half = np.array([2.6, 2.6, 2.6])

    def width(c):
        v, _ = hull.carve(c, masks, half, 0.0, 72)
        return np.ptp(v, 0)

    fixed, keep = reaim(cams, masks, range(8), half, 0.0)
    assert keep == list(range(12))
    assert fixed[10] is cams[10], "photos that already fit are left alone"
    truth = width([c for c, _ in shots])
    assert np.abs(width(fixed) - truth).max() < .5 * np.abs(width(cams) - truth).max()


def test_one_bad_outline_is_dropped():
    shots = _cams(10, 25, (240, 180))
    masks = [m for _, m in shots]
    masks[3] = np.roll(masks[3], 40, 1)
    keep = hull.drop_outliers([c for c, _ in shots], masks, np.full(3, 2.6), 0.0)
    assert keep == [0, 1, 2, 4, 5, 6, 7, 8, 9]


def test_too_few_sides_is_explained(ring):
    photos, masks = ring
    todo = iter([masks[0]] * 4)
    front = [load_photo(synth.jpeg(photos[0].rgb), "x", "front") for _ in range(4)]
    with pytest.raises(ReconstructionError, match="4 different sides"):
        reconstruct(front, "car", segmenter=lambda rgb: next(todo))


def test_crooked_front_photo_is_straightened():
    car = CAR.copy()
    car.apply_transform(trimesh.transformations.rotation_matrix(np.radians(8), [0, 1, 0]))
    meshing.to_metres(car, 4.5, True, "car")
    assert car.extents[0] == pytest.approx(CAR.extents[0], abs=.06)


# ---- API ------------------------------------------------------------------
def _files(n=4):
    data = synth.jpeg(np.full((480, 640, 3), 128, np.uint8))
    return [("photos", (f"{i}.jpg", data)) for i in range(n)]


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RECON_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("RECON_API_TOKEN", raising=False)
    routes_scan._jobs.cache_clear()
    return TestClient(create_app())


def _use(monkeypatch, tmp_path, run):
    made = Jobs(tmp_path / "scans", run)
    monkeypatch.setattr(routes_scan, "jobs", lambda: made)
    return made


def _finish(client, job):
    for _ in range(200):
        s = client.get(f"/v1/scans/{job['id']}").json()
        if s["status"] in ("done", "failed"):
            return s
        time.sleep(.02)
    raise AssertionError("never finished")


def test_scan_from_upload_to_model(client, tmp_path, monkeypatch):
    def run(photos, kind, length, progress):
        assert (len(photos), kind, length) == (4, "part", .6)
        progress("shape", .6)
        return SimpleNamespace(corrected=None, glb=b"glTF...", method="guided", photos_used=4, agreement=.9, size_m=[1, 1, 1], warnings=["w"], paint=None)

    _use(monkeypatch, tmp_path, run)
    job = client.post("/v1/scans", files=_files(), data={"kind": "part", "length_m": ".6"})
    assert job.status_code == 202
    done = _finish(client, job.json())
    assert done["status"] == "done" and client.get(done["model_url"]).content == b"glTF..."
    # Another copy of the service, after a restart, still knows it.
    assert Jobs(tmp_path / "scans").get(done["id"])["status"] == "done"
    assert client.delete(f"/v1/scans/{done['id']}").status_code == 204
    assert client.get(done["model_url"]).status_code == client.get(f"/v1/scans/{done['id']}").status_code == 404


@pytest.mark.parametrize("error,shown", [(ReconstructionError("Move closer."), "Move closer."), (ValueError("secret path"), "Something went wrong")])
def test_failures_are_readable(client, tmp_path, monkeypatch, error, shown):
    def run(*a, **k):
        raise error

    _use(monkeypatch, tmp_path, run)
    s = _finish(client, client.post("/v1/scans", files=_files()).json())
    assert s["status"] == "failed" and shown in s["error"] and "secret" not in s["error"]


def test_bad_requests(client):
    assert client.post("/v1/scans", files=_files(3)).status_code == 422
    assert client.post("/v1/scans", files=_files(), data={"kind": "boat"}).status_code == 422
    assert client.get("/v1/scans/..%2fx").status_code == 404
    assert client.get(f"/v1/scans/{'0' * 32}").status_code == 404


def test_a_scan_cut_off_by_a_restart_says_so(tmp_path):
    folder = tmp_path / ("a" * 32)
    folder.mkdir()
    (folder / "status.json").write_text(json.dumps({"id": "a" * 32, "status": "running"}))
    assert "restarted" in Jobs(tmp_path).get("a" * 32)["error"]


def _coloured(mesh):
    mesh.visual = trimesh.visual.ColorVisuals(mesh, vertex_colors=np.full((len(mesh.vertices), 4), (200, 30, 30, 255), np.uint8))
    return mesh


@pytest.mark.parametrize("spot,at", [("rear", (.98, -2)), ("roof", (1.32, -.4)), ("bonnet", (.85, 1.3))])
def test_a_scanned_part_goes_on_a_scanned_car(client, tmp_path, monkeypatch, spot, at):
    made = _use(monkeypatch, tmp_path, None)
    wing = trimesh.creation.box([1.2, .1, .2])
    wing.apply_translation([0, .05, 0])
    car = made.store(glb.write(_coloured(CAR.copy()), "car")[0], kind="car", paint="#C81E1E")
    part = made.store(glb.write(_coloured(wing), "part")[0], kind="part")
    r = client.post(f"/v1/scans/{car['id']}/parts", json={"part_id": part["id"], "spot": spot, "raise_cm": 10})
    assert r.status_code == 200 and r.json()["paint"] == "#C81E1E"
    scene = _load(client.get(r.json()["model_url"]).content)
    node = next(n for n in scene.graph.nodes_geometry if n.startswith("part"))
    matrix, geometry = scene.graph[node]
    placed = trimesh.transform_points(scene.geometry[geometry].vertices, matrix)
    assert placed[:, 1].min() == pytest.approx(at[0] + .1, abs=.08), "it rests on the car, raised by 10 cm"
    assert placed[:, 2].mean() == pytest.approx(at[1], abs=.35)
    assert client.post(f"/v1/scans/{part['id']}/parts", json={"part_id": car["id"], "spot": "roof"}).status_code == 422


def test_a_video_is_scanned_and_then_deleted(client, tmp_path, monkeypatch):
    seen = {}

    def load(path):
        seen["path"], seen["bytes"] = path, path.read_bytes()
        return ["still"]

    def run(photos, kind, length_m, progress):
        seen["photos"] = photos
        raise ReconstructionError("Film again.")

    monkeypatch.setattr("recon.jobs.load_video", load)
    _use(monkeypatch, tmp_path, run)
    r = client.post("/v1/scans", files={"video": ("walk.mp4", b"film")}, data={"kind": "car"})
    assert r.status_code == 202
    assert _finish(client, r.json())["error"] == "Film again."
    assert seen["bytes"] == b"film" and seen["photos"] == ["still"]
    for _ in range(50):  # deleted just after the scan ends
        if not seen["path"].exists():
            break
        time.sleep(0.02)
    assert not seen["path"].exists()


def test_video_uploads_are_checked(client, monkeypatch):
    assert client.post("/v1/scans", files=[*_files(1), ("video", ("a.mp4", b"x"))]).status_code == 422
    monkeypatch.setattr("recon.api.MAX_VIDEO_BYTES", 3)
    r = client.post("/v1/scans", files={"video": ("a.mp4", b"film")})
    assert r.status_code == 413 and "shorter" in r.json()["detail"]


def _walk(ring, turns):
    """The guided photos dressed up as video frames, `turns` laps long."""
    n = len(ring)
    return [replace(p, slot=None, from_video=True, turned=turns * 45.0 * i) for i, p in enumerate(ring)] + (
        [replace(ring[0], slot=None, from_video=True, turned=turns * 45.0 * n)])


def test_a_walk_that_cannot_be_followed_still_gives_a_car(ring, monkeypatch):
    photos, masks = ring
    monkeypatch.setattr("recon.pipeline._walkaround", lambda *a: None)
    film, outlines = _walk(photos, 1), iter([*masks, masks[0]])
    r = reconstruct(film, "car", 4.5, segmenter=lambda _: next(outlines), resolution=64)
    assert r.method == "guided" and any("rough shape" in w for w in r.warnings)


def test_a_second_try_can_save_a_walk(monkeypatch):
    from recon import pipeline

    film = [Photo("f", np.zeros((9, 9, 3), np.uint8), 9.0, False, None, True)] * 12
    tries = {50: (0.3, ["bad"], "folded"), 80: (0.95, [], "good")}
    monkeypatch.setattr(pipeline, "_attempt", lambda p, m, strict: tries[strict])
    warnings = []
    assert pipeline._walkaround(film, film, warnings) == "good" and warnings == []


COUPE = CarSize("Test Coupe", 4.5, 1.82, 1.32)


def _scan_as(ring, car):
    photos, masks = ring
    todo = iter(masks)
    return reconstruct(photos, "car", 9.9, segmenter=lambda _: next(todo), resolution=96, car=car)


def test_make_and_model_correct_the_shape(ring, scanned):
    r = _scan_as(ring, COUPE)
    assert r.size_m == pytest.approx([1.82, 1.32, 4.5], abs=.05)  # not the 9.9 m that was typed
    assert r.corrected["car"] == "Test Coupe" and r.corrected["size_before_m"][0] > 1.9
    gap = lambda x: synth.shape_error(CAR, _load(x.glb).to_geometry(), 4000)[0]
    assert gap(r) < .8 * gap(scanned[0])  # a better shape, not only better numbers


def test_a_wrong_model_is_not_forced_on_the_scan(ring):
    r = _scan_as(ring, CarSize("Tall Van", 4.8, 1.9, 2.1))
    assert r.corrected is None and any("does not look like a Tall Van" in w for w in r.warnings)
    assert r.size_m[2] == pytest.approx(9.9, abs=.05)  # the typed length, not the van's


def test_the_scan_request_looks_the_car_up(client, tmp_path, monkeypatch):
    seen = {}

    def run(photos, kind, length_m, progress, **more):
        seen.update(more)
        raise ReconstructionError("stop")

    _use(monkeypatch, tmp_path, run)
    r = client.post("/v1/scans", files=_files(), data={"kind": "car", "make": "BMW", "model": "X7", "year": "2024"})
    _finish(client, r.json())
    assert seen["car"].box == (2.0, 1.835, 5.181)
