# RideSwg

A car-modding app. You see your own car in 3D, change it, and take the build to a mechanic.

This is part application, part research project, so every feature is written up in [docs/](docs/README.md): what it does, why it works that way, how well it does, and what is still open.

| Folder | What it is |
|---|---|
| `lib/` | The Flutter app |
| `services/reconstruction/` | The 3D service (Python). Turns photos into something the app can show |
| `docs/` | Feature guides, research notes, milestones |

## Run it

To compare the scan and the catalogue side by side, follow [Try both branches yourself](docs/testing.md).

The app:

```bash
flutter pub get
flutter run --dart-define=RECON_API_URL=http://localhost:8000
```

On the Android emulator, use `http://10.0.2.2:8000`: that is how the emulator reaches your computer. A real phone needs an `https` address.

The 3D service (Python 3.12 or newer):

```bash
cd services/reconstruction
python -m venv .venv && . .venv/bin/activate
pip install -r requirements-catalogue.txt
python scripts/fetch_models.py
uvicorn recon.api:create_app --factory --port 8000
```

## Test it

```bash
flutter test
```

```bash
cd services/reconstruction && python -m pytest
```
