# Try both branches yourself

**In one line:** run the scan and the catalogue side by side in your browser, without touching the live database.

You need [Git](https://git-scm.com), [Flutter](https://docs.flutter.dev/get-started/install) (we used 3.44.8), Chrome, and [Python](https://www.python.org/downloads/) 3.12 or newer.

**Check your Python first.** It must say 3.12 or newer:

```bash
python3 --version
```

If it is older, use [these steps](#your-python-is-too-old) in place of the `venv` and `pip install` lines below.

## 1. Get both branches, in two folders

```bash
git clone -b claude/compassionate-bohr-wwn84m https://github.com/imoite-zn/whipswg.git rideswg-scan
```

```bash
git clone -b claude/catalogue-base-mods https://github.com/imoite-zn/whipswg.git rideswg-catalogue
```

## 2. Start the scan

Terminal 1, the 3D service. The first time, it downloads a cut-out model of about 180 MB.

```bash
cd rideswg-scan/services/reconstruction
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-scan.txt
python scripts/fetch_models.py
uvicorn recon.api:create_app --factory --port 8000
```

Terminal 2, the app:

```bash
cd rideswg-scan
flutter run -d chrome --dart-define=RECON_API_URL=http://localhost:8000 --dart-define=SUPABASE_ANON_KEY=
```

## 3. Start the catalogue

Terminal 3, the 3D service. **It starts with no cars**, so add the BMW X7 file first. Put your own path to it in the `add_car.py` line.

```bash
cd rideswg-catalogue/services/reconstruction
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements-catalogue.txt
python scripts/fetch_models.py
python scripts/add_car.py /path/to/bmw_x7_m60i.glb --make BMW --model X7 --trim M60i --years 2023-2026
uvicorn recon.api:create_app --factory --port 8001
```

Terminal 4, the app:

```bash
cd rideswg-catalogue
flutter run -d chrome --dart-define=RECON_API_URL=http://localhost:8001 --dart-define=SUPABASE_ANON_KEY=
```

**On Windows**, use `python` instead of `python3`, and `.venv\Scripts\activate` instead of `. .venv/bin/activate`. Run each line on its own.

**Why `SUPABASE_ANON_KEY=` is empty:** it keeps test cars out of the live database. They disappear when you reload the page. Leave it out only when you mean to save for real.

## 4. What to try

Sign in with any **Instant Log In** card, then tap **ADD CAR**.

| # | Scan | You should see |
|---|---|---|
| 1 | Toyota, Supra, 1998. Choose the test video. Build | About a minute later, a red car and "Size and proportions corrected to a real Toyota Supra" |
| 2 | Add it to the garage, open it, change the paint | The car changes colour |
| 3 | The same video, entered as BMW X7, 2024 | A warning that it does not look like a BMW X7 |
| 4 | The same video, entered as Honda Civic, 2019 | A list of Civic versions to choose from |
| 5 | Add a car without scanning, paste a web link to a GLB file, and open it. Change the paint, then the rim colour under **Wheels & Stance** | Both change on the car. Rims cannot change on a scan, and the app says so |
| 6 | **A video of your own car** | This is the real test. Nobody has done it yet |

| # | Catalogue | You should see |
|---|---|---|
| 1 | BMW, X7, 2024. Find my car, then Use this one | The car is found |
| 2 | Skip the photos and choose the look yourself | A clean X7. Paint, rims, tint, spoiler, wheels and carbon bonnet all change it |
| 3 | Add it to the garage and open it | The same look, in the mod builder |
| 4 | Start again with photos or a video of a car | It suggests a paint colour. **Only the colour**, because AI reading is off |
| 5 | A car we do not have, such as Audi A4 | A clear message that it is not in the catalogue |

## 5. Run the automatic tests

In each folder:

```bash
flutter test
```

```bash
cd services/reconstruction && . .venv/bin/activate && python -m pytest
```

## On an Android phone

Plug the phone in with USB debugging on, then let it reach the service on your computer:

```bash
adb reverse tcp:8000 tcp:8000
```

Then run the app command from above without `-d chrome`. Use 8001 for the catalogue. **We have not tried this on a real phone.**

## If something goes wrong

| Problem | Fix |
|---|---|
| The app says it cannot reach the 3D service | Check that its terminal is still running, and that the port matches (8000 scan, 8001 catalogue) |
| `No matching distribution found for fastapi==0.169.1` | [Your Python is too old](#your-python-is-too-old) |
| The catalogue finds no cars | Run the `add_car.py` line, in the catalogue folder |
| "No cut-out model" | Run `python scripts/fetch_models.py` |
| A scan takes minutes | Normal on a slower computer. Ours took about a minute with 4 cores |

### Your Python is too old

These steps get Python 3.12 just for this project and leave the one on your computer alone. Run them in `services/reconstruction`.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install uv
uv venv --python 3.12 .venv312
uv pip install --python .venv312 -r requirements-scan.txt
. .venv312/bin/activate
python --version
```

For the catalogue, use `requirements-catalogue.txt`. The last line must say 3.12. Then carry on from `python scripts/fetch_models.py`. **In every new terminal, activate `.venv312`, not `.venv`.** On Windows that is `.venv312\Scripts\activate`.

## What we checked

On 29 December 2026, from fresh copies on Linux: both services installed, all their tests passed, and scan steps 1 and 2 (up to opening the car) and catalogue steps 1 to 3 worked in a Chromium browser. Test cars made no calls to Supabase. The needed Python packages exist for Mac and Windows, but we did not run it there.
