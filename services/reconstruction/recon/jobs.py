"""Runs scans one at a time in the background and remembers how they went.

A scan takes about a minute, too long for one web request. So the app starts it,
then asks for progress. Each scan has a folder: `status.json` and `model.glb`.
"""
import json
import logging
import os
import secrets
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .errors import ReconstructionError
from .pipeline import reconstruct
from .video import load_video

log = logging.getLogger(__name__)
MAX_WAITING = 8


class Busy(Exception):
    pass


class Jobs:
    def __init__(self, root: Path, run=reconstruct):
        self.root, self._run = Path(root), run
        self._pool = ThreadPoolExecutor(1)  # a scan uses every core already
        self._lock = threading.Lock()
        self._live: dict[str, dict] = {}

    def _save(self, job_id, **changes):
        with self._lock:
            state = self._live.get(job_id)
            if state is None:
                return  # deleted while running
            state.update(changes)
            path = self.root / job_id / "status.json"
            tmp = path.with_suffix(".tmp")
            tmp.write_text(json.dumps(state))
            os.replace(tmp, path)

    def start(self, photos, kind, length_m, video: Path | None = None, **more) -> dict:
        """Give photos, or the path of a video. A video that is accepted gets deleted after use.

        `more` goes to `reconstruct`.
        """
        job_id = secrets.token_hex(16)  # also the key to the model link
        with self._lock:
            if sum(s["status"] in ("waiting", "running") for s in self._live.values()) >= MAX_WAITING:
                raise Busy
            self._live[job_id] = {"id": job_id, "status": "waiting", "stage": "waiting", "progress": 0.0, "kind": kind}
        (self.root / job_id).mkdir(parents=True)
        self._save(job_id)
        self._pool.submit(self._work, job_id, photos, kind, length_m, video, more)
        return self.get(job_id)

    def _work(self, job_id, photos, kind, length_m, video, more):
        try:
            if job_id not in self._live:
                return
            self._save(job_id, status="running")
            if video:
                self._save(job_id, stage="video", progress=0.02)
                photos = load_video(video)
            r = self._run(photos, kind, length_m, progress=lambda stage, p: self._save(job_id, stage=stage, progress=round(p, 2)), **more)
            with self._lock:
                if job_id not in self._live:
                    return
                (self.root / job_id / "model.glb").write_bytes(r.glb)
            self._save(job_id, status="done", stage="done", progress=1.0, model_url=f"/v1/scans/{job_id}/model.glb",
                       method=r.method, photos_used=r.photos_used, agreement=round(r.agreement, 3), size_m=r.size_m, warnings=r.warnings, paint=r.paint, corrected=r.corrected)
        except ReconstructionError as exc:
            self._save(job_id, status="failed", error=str(exc))
        except Exception:
            log.exception("Scan %s failed", job_id)
            self._save(job_id, status="failed", error="Something went wrong while building the model. Try again.")
        finally:
            if video:
                video.unlink(missing_ok=True)

    def get(self, job_id) -> dict | None:
        with self._lock:
            if job_id in self._live:
                return dict(self._live[job_id])
        path = self.root / job_id / "status.json"
        if not path.exists():
            return None
        state = json.loads(path.read_text())
        if state["status"] in ("waiting", "running"):
            state.update(status="failed", error="The service restarted during this scan. Start it again.")
        return state

    def model(self, job_id) -> Path | None:
        path = self.root / job_id / "model.glb"
        return path if path.exists() else None

    def store(self, glb: bytes, **state) -> dict:
        """Keeps a model that was made without a scan."""
        job_id = secrets.token_hex(16)
        folder = self.root / job_id
        folder.mkdir(parents=True)
        (folder / "model.glb").write_bytes(glb)
        state = {**state, "id": job_id, "status": "done", "stage": "done", "progress": 1.0, "model_url": f"/v1/scans/{job_id}/model.glb"}
        (folder / "status.json").write_text(json.dumps(state))
        return state

    def delete(self, job_id):
        with self._lock:
            self._live.pop(job_id, None)
            shutil.rmtree(self.root / job_id, ignore_errors=True)
