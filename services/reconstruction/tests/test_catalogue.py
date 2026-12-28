import hashlib
import io
import json
from types import SimpleNamespace

import httpx
import numpy as np
import pytest
import trimesh
from fastapi.testclient import TestClient
from PIL import Image

import carfile
from recon import catalogue, features
from recon.api import create_app
from recon.build import BuildSpec, build, build_id, linear
from recon.catalogue import CarEntry, SupabaseCatalogue, best_match
from recon.errors import ReconstructionError
from recon.features import Seen, VisionReader, measure_paint, to_reading
from recon.gltf import Glb
from recon.parts import PARTS, fits
from recon.photos import load_photo
from recon.prepare import _pieces, prepare

RAW = carfile.make()
MODEL, MANIFEST = prepare(RAW, 4.4)


def materials(data):
    return {p.path.split("/")[-1]: p.mat for p in _pieces(Glb(data))}


# ---- prepare --------------------------------------------------------------
def test_prepare_fixes_size_and_direction():
    assert MANIFEST["size_m"][2] == pytest.approx(4.4, abs=.01)
    assert MANIFEST["warnings"] == []
    where = {p.path.split("/")[-1]: (p.lo + p.hi) / 2 for p in _pieces(Glb(MODEL))}
    assert where["acme_front_bumper"][2] > 1.9, "the nose must face +Z"
    assert min(p.lo[1] for p in _pieces(Glb(MODEL))) == pytest.approx(0, abs=1e-3)


def test_rims_are_separated_from_the_dashboard_that_shared_their_material():
    m = materials(MODEL)
    assert m["wheel_front_l"]["name"] == "rs_rims"
    assert m["acme_dashboard"]["name"] == m["acme_steeringwheel"]["name"] == "acme_black"
    assert m["acme_hood"]["name"] == "rs_hood" and m["acme_bodyshell"]["name"] == "rs_paint"
    assert m["acme_windscreen"]["name"] == "rs_glass" and m["acme_headlight_glass"]["name"] == "acme_glass"


def test_hubs_and_anchors_are_measured():
    hubs = MANIFEST["hubs"]
    assert {(h["side"], h["end"]) for h in hubs} == {("L", "F"), ("L", "B"), ("R", "F"), ("R", "B")}
    for h in hubs:
        assert np.abs(h["at"]) == pytest.approx([.82, .33, 1.35], abs=.03)
        assert h["rim_d"] == pytest.approx(.46, abs=.01)
    assert MANIFEST["anchors"]["rear_deck"][0][1:] == pytest.approx([.8, -2.18], abs=.05)
    assert MANIFEST["anchors"]["front_lip"][0][2] == pytest.approx(2.2, abs=.05)


def test_overrides_win_and_bad_files_are_refused():
    data, manifest = prepare(RAW, 4.4, overrides={"none": ["acme_hood"], "paint": ["acme_dashboard"]})
    assert materials(data)["acme_dashboard"]["name"].startswith("rs_paint") and manifest["roles"]["hood"] == 0
    with pytest.raises(ReconstructionError, match="Unknown role"):
        prepare(RAW, 4.4, overrides={"door": ["x"]})
    with pytest.raises(ReconstructionError, match="prepared before"):
        prepare(MODEL, 4.4)
    for junk in (b"", b"glTF", RAW[:200]):
        with pytest.raises(ReconstructionError, match="valid .glb"):
            Glb(junk)


# ---- build ----------------------------------------------------------------
def test_build_changes_only_what_was_asked():
    before = materials(MODEL)
    after = materials(build(MODEL, MANIFEST, BuildSpec(paint={"hex": "#1565c0", "finish": "matte"}, rims={"hex": "#CFA94E"}, tint=70)))
    assert after["acme_bodyshell"]["pbrMetallicRoughness"]["baseColorFactor"][:3] == linear("#1565C0")
    assert after["acme_hood"]["pbrMetallicRoughness"]["roughnessFactor"] == .8
    assert after["wheel_rear_r"]["pbrMetallicRoughness"]["baseColorFactor"][:3] == linear("#CFA94E")
    assert after["acme_windscreen"]["pbrMetallicRoughness"]["baseColorFactor"][3] == .7
    for name in ("acme_dashboard", "acme_headlight_glass", "tire_front_l"):
        assert after[name] == before[name]


def test_empty_spec_leaves_the_look_alone():
    assert materials(build(MODEL, MANIFEST, BuildSpec())) == materials(MODEL)


@pytest.mark.parametrize("part", PARTS)
def test_every_part_fits_and_loads(part):
    out = build(MODEL, MANIFEST, BuildSpec(addons=[part]))
    scene = trimesh.load(trimesh.util.wrap_as_stream(out), file_type="glb")
    names = [n for n in scene.graph.nodes_geometry if "rs_addon" in n]
    assert len(names) == (4 if PARTS[part][0] == "wheels" else 1)
    pieces = [p for p in _pieces(Glb(out)) if "rs_addon" in p.path]
    lo, hi = np.min([p.lo for p in pieces], 0), np.max([p.hi for p in pieces], 0)
    assert (np.abs([lo, hi])[:, 0] < 1.05).all() and hi[1] < 1.6 and lo[1] > 0, "the part must sit on the car"
    assert np.allclose(lo[0], -hi[0], atol=.02), "the part must be centred"
    if PARTS[part][0] == "wheels":
        assert not any(p.path.split("/")[-1].startswith("wheel_") for p in _pieces(Glb(out))), "old rims must go"


def test_carbon_hood_covers_the_hood_only():
    m = materials(build(MODEL, MANIFEST, BuildSpec(carbon_hood=True)))
    assert m["acme_hood"]["name"] == "rs_carbon" and m["acme_bodyshell"]["name"] == "rs_paint"


@pytest.mark.parametrize("bad", [{"paint": {"hex": "red"}}, {"addons": ["rocket"]}, {"addons": ["spoiler_lip", "spoiler_gt_wing"]},
                                 {"tint": 200}, {"colour": "red"}])
def test_bad_specs_are_refused(bad):
    with pytest.raises(ValueError):
        BuildSpec(**bad)


def test_build_id_ignores_order_and_follows_the_base_model():
    a = BuildSpec(addons=["spoiler_lip", "skirts_side"])
    b = BuildSpec(addons=["skirts_side", "spoiler_lip"])
    assert build_id("x", "1", a) == build_id("x", "1", b) != build_id("x", "2", a)


# ---- reading photos -------------------------------------------------------
def seen(**kw):
    coat = {"visible": True, "hex": "#112233", "finish": "metallic", "certainty": "high"}
    return Seen(**{**dict(is_car=True, matches_model=True, looks_like="Acme One", paint=coat, rims=coat, wheel_style="wheels_mesh",
                          window_tint="dark", spoiler="spoiler_gt_wing", front_splitter=True, side_skirts=False, carbon_hood=True,
                          other_mods=["roof rack"]), **kw})


def test_reading_becomes_a_spec():
    r = to_reading(seen(), MANIFEST, "Acme One")
    assert set(r.spec.addons) == {"spoiler_gt_wing", "splitter_front", "wheels_mesh"}
    assert r.spec.tint == 85 and r.spec.carbon_hood and r.spec.paint.hex == "#112233"
    assert "roof rack" in r.notes[0]


def test_reading_says_what_the_model_cannot_show():
    bare = {**MANIFEST, "anchors": {}, "roles": {**MANIFEST["roles"], "hood": 0}}
    r = to_reading(seen(matches_model=False, looks_like="Other Two"), bare, "Acme One")
    assert r.spec.addons == ["wheels_mesh"] and not r.spec.carbon_hood
    assert "Other Two" in r.notes[0] and len(r.notes) == 5
    hidden = {"visible": False, "hex": "?", "finish": "gloss", "certainty": "low"}
    assert to_reading(seen(paint=hidden), MANIFEST, "x").spec.paint is None
    with pytest.raises(ReconstructionError, match="No car"):
        to_reading(seen(is_car=False), MANIFEST, "x")


def photo(rgb=(200, 30, 30), slot="front"):
    img, buf = Image.new("RGB", (640, 480), (128, 128, 128)), io.BytesIO()
    img.paste(rgb, (100, 150, 540, 300))
    img.paste((15, 15, 15), (100, 300, 540, 380))  # tyres and shade
    img.save(buf, "JPEG", quality=95)
    return load_photo(buf.getvalue(), "Photo 1", slot)


def test_vision_request_and_failures():
    sent = {}

    def answering(reply):
        def parse(**kw):
            sent.update(kw)
            return reply
        return VisionReader(SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(parse=parse))), "some-model")

    ok = SimpleNamespace(stop_reason="end_turn", parsed_output=seen())
    assert answering(ok)([photo()] * 12, "Acme One").wheel_style == "wheels_mesh"
    content = sent["messages"][0]["content"]
    assert sum(c["type"] == "image" for c in content) == features.MAX_VISION_PHOTOS
    assert "Acme One" in content[-1]["text"]
    for reason in ("refusal", "schema_enforcement_failed", "max_tokens"):
        with pytest.raises(ReconstructionError, match="could not be read"):
            answering(SimpleNamespace(stop_reason=reason, parsed_output=None))([photo()], "x")


@pytest.mark.parametrize("rgb", [(200, 30, 30), (240, 240, 240), (20, 60, 160), (12, 12, 13), (120, 125, 130)])
def test_colour_reader_finds_the_paint(rgb):
    mask = np.zeros((480, 640), bool)
    mask[150:380, 100:540] = True
    got, _ = measure_paint([photo(rgb)] * 2, [mask] * 2)
    assert np.abs(np.subtract([int(got[i : i + 2], 16) for i in (1, 3, 5)], rgb)).max() <= 8


# ---- catalogue ------------------------------------------------------------
def entry(**kw):
    return CarEntry(**{**dict(id="acme-one-2020", make="Mercedes-Benz", model="One", trim="GT", year_from=2020, year_to=2023,
                              glb_sha256=hashlib.sha256(MODEL).hexdigest(), manifest=MANIFEST), **kw})


@pytest.mark.parametrize("args,how", [
    (("mercedes benz", "one", "gt", 2021), "exact"), (("Mercedes-Benz", "One GT", "", 2021), "exact"),
    (("mercedes", "one", "gt", 2021), "none"), (("mercedes-benz", "one", "", 2021), "other_trim"),
    (("mercedes-benz", "one", "gt", 2010), "other_year"), (("mercedes-benz", "two", "", 2021), "none"),
])
def test_matching(args, how):
    assert best_match([entry()], *args)[1] == how


def test_nearest_year_wins():
    old, new = entry(id="old", year_from=2010, year_to=2015), entry(id="new")
    assert best_match([old, new], "mercedes-benz", "one", "gt", 2016)[0].id == "old"


def test_supabase_catalogue_caches_and_checks_files(tmp_path):
    calls = []

    def answer(request):
        calls.append(request.url.path)
        assert request.headers["authorization"] == "Bearer key"
        if "storage" in request.url.path:
            return httpx.Response(200, content=MODEL)
        return httpx.Response(200, json=[json.loads(entry().model_dump_json())])

    c = SupabaseCatalogue("https://x.supabase.co/", "key", tmp_path, httpx.Client(transport=httpx.MockTransport(answer)))
    e = c.get("acme-one-2020")
    assert c.glb(e) == c.glb(e) == MODEL and sum("storage" in p for p in calls) == 1
    with pytest.raises(ReconstructionError, match="damaged"):
        c.glb(entry(glb_sha256="0" * 64))
    down = SupabaseCatalogue("https://x", "key", tmp_path, httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500))))
    with pytest.raises(ReconstructionError, match="could not be reached"):
        down.entries()


# ---- API, start to finish -------------------------------------------------
@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("RECON_DATA_DIR", str(tmp_path))
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "RECON_VISION_MODEL", "RECON_API_TOKEN"):
        monkeypatch.delenv(k, raising=False)
    catalogue.open_catalogue().publish(entry(), MODEL)
    return TestClient(create_app())


def test_find_read_and_build(client, tmp_path, monkeypatch):
    assert "catalogue" in client.get("/health").json()["features"]
    assert client.get("/v1/cars").json()[0]["name"] == "Mercedes-Benz One GT"
    found = client.get("/v1/cars/match", params={"make": "mercedes benz", "model": "one", "trim": "gt", "year": 2022}).json()
    car = found["car"]
    assert found["match"] == "exact" and len(car["addons"]) == len(PARTS)
    assert client.get("/v1/cars/match", params={"make": "Lada", "model": "Niva"}).json() == {"match": "none", "car": None}

    monkeypatch.setattr(features, "read", lambda photos, manifest, name, **k: to_reading(seen(), manifest, name))
    buf = io.BytesIO()
    Image.fromarray(photo().rgb).save(buf, "JPEG")
    reading = client.post(f"/v1/cars/{car['id']}/read-photos", files=[("photos", ("a.jpg", buf.getvalue()))], data={"slots": '["front"]'})
    assert reading.status_code == 200

    films = []

    def stills(path, count):
        films.append(path)
        assert path.read_bytes() == b"film"
        return [photo()]

    monkeypatch.setattr("recon.routes_catalogue.load_video", stills)
    filmed = client.post(f"/v1/cars/{car['id']}/read-photos", files={"video": ("a.mp4", b"film")})
    assert filmed.status_code == 200 and filmed.json()["spec"] == reading.json()["spec"]
    assert not films[0].exists()  # never kept

    made = client.post("/v1/builds", json={"car_id": car["id"], "spec": reading.json()["spec"]}).json()
    glb = client.get(made["model_url"])
    assert glb.status_code == 200 and glb.content[:4] == b"glTF"
    for f in (tmp_path / "builds").glob("*.glb"):
        f.unlink()  # cleared to save space
    assert client.get(made["model_url"]).content == glb.content


def test_api_errors_are_readable(client):
    assert client.post("/v1/builds", json={"car_id": "nope", "spec": {}}).status_code == 404
    assert client.post("/v1/builds", json={"car_id": "acme-one-2020", "spec": {"tint": 500}}).status_code == 422
    assert client.get("/v1/builds/..%2f..%2fetc.glb").status_code == 404
    assert client.get(f"/v1/builds/{'0' * 32}.glb").status_code == 404
