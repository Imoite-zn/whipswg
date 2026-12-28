"""Where the base models live: a folder while developing, Supabase when live."""
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from pydantic import BaseModel

from .errors import ReconstructionError


class CarEntry(BaseModel):
    id: str
    make: str
    model: str
    trim: str = ""
    year_from: int
    year_to: int
    glb_sha256: str
    manifest: dict
    licence: str = ""
    credit: str = ""

    @property
    def name(self) -> str:
        return " ".join(x for x in (self.make, self.model, self.trim) if x)


def words(text: str) -> str:
    """'Mercedes-Benz' and 'mercedes benz' should be the same."""
    return re.sub(r"[^a-z0-9]+", "", text.lower())


def make_id(make, model, trim, year_from) -> str:
    return re.sub(r"[^a-z0-9]+", "-", f"{make} {model} {trim} {year_from}".lower()).strip("-")


def best_match(entries, make, model, trim="", year=None):
    """The closest entry and how close it is: exact, other_trim or other_year."""
    same = [e for e in entries if words(e.make) == words(make)]
    asked = words(model + trim)
    # People type the trim into the model box, and the other way round.
    same = [e for e in same if words(e.model) == words(model) or asked == words(e.model + e.trim)]
    if not same:
        return None, "none"

    def score(e):
        off = 0 if year is None else max(e.year_from - year, year - e.year_to, 0)
        return off, asked != words(e.model + e.trim)

    e = min(same, key=score)
    off, trim_differs = score(e)
    return e, "other_year" if off else "other_trim" if trim_differs else "exact"


def write_atomically(path: Path, data: bytes):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


class FolderCatalogue:
    def __init__(self, root: Path):
        self.root = Path(root)

    def entries(self) -> list[CarEntry]:
        return [CarEntry(**json.loads(p.read_text())) for p in sorted(self.root.glob("*.json"))]

    def get(self, car_id: str) -> CarEntry | None:
        return next((e for e in self.entries() if e.id == car_id), None)

    def glb(self, entry: CarEntry) -> bytes:
        return (self.root / f"{entry.id}.glb").read_bytes()

    def publish(self, entry: CarEntry, data: bytes):
        write_atomically(self.root / f"{entry.id}.glb", data)
        write_atomically(self.root / f"{entry.id}.json", entry.model_dump_json(indent=2).encode())


class SupabaseCatalogue:
    """Table `car_models` plus the private storage bucket `car-models`."""

    def __init__(self, url: str, service_key: str, cache: Path, client=None):
        import httpx

        self.cache = Path(cache)
        self.http = client or httpx.Client(timeout=60)
        self.url = url.rstrip("/")
        self.headers = {"apikey": service_key, "Authorization": f"Bearer {service_key}"}

    def _call(self, method, path, **kw):
        import httpx

        headers = {**self.headers, **kw.pop("headers", {})}
        try:
            r = self.http.request(method, self.url + path, headers=headers, **kw)
            r.raise_for_status()
            return r
        except httpx.HTTPError as exc:
            raise ReconstructionError("The car catalogue could not be reached. Try again.") from exc

    def entries(self) -> list[CarEntry]:
        fields = ",".join(CarEntry.model_fields)
        return [CarEntry(**row) for row in self._call("GET", "/rest/v1/car_models", params={"select": fields, "order": "id"}).json()]

    def get(self, car_id: str) -> CarEntry | None:
        rows = self._call("GET", "/rest/v1/car_models",
                          params={"select": ",".join(CarEntry.model_fields), "id": f"eq.{car_id}"}).json()
        return CarEntry(**rows[0]) if rows else None

    def glb(self, entry: CarEntry) -> bytes:
        kept = self.cache / f"{entry.glb_sha256}.glb"
        if not kept.exists():
            data = self._call("GET", f"/storage/v1/object/car-models/{entry.id}.glb").content
            if hashlib.sha256(data).hexdigest() != entry.glb_sha256:
                raise ReconstructionError("The stored car model is damaged. Publish it again.")
            write_atomically(kept, data)
        return kept.read_bytes()

    def publish(self, entry: CarEntry, data: bytes):
        self._call("POST", f"/storage/v1/object/car-models/{entry.id}.glb", content=data,
                   headers={"Content-Type": "model/gltf-binary", "x-upsert": "true"})
        self._call("POST", "/rest/v1/car_models", json=entry.model_dump(),
                   headers={"Prefer": "resolution=merge-duplicates"})


def data_dir() -> Path:
    return Path(os.environ.get("RECON_DATA_DIR", Path(__file__).parent.parent / "data"))


def open_catalogue():
    url, key = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if url and key:
        return SupabaseCatalogue(url, key, data_dir() / "cache")
    return FolderCatalogue(data_dir() / "catalogue")
