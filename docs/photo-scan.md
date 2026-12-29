# Video and photo scan

**In one line:** you film one walk around a car or a part, and we build a 3D model from its outlines.

## What the person sees

1. Choose **Whole car** or **One part**.
2. Record **one 25-second video** while walking around it. For a rough car, 4 photos are enough: front, left, rear and right. Parts need a video.
3. Wait one to two minutes with a progress bar that says what is happening.
4. See the model. A car goes to the garage and can be **repainted** in the mod builder. A part can be **put on a scanned car**: choose a spot, then turn and slide it.

## Make and model correct the scan

A scan can only guess the size: outlines leave the width loose, and a picture has no ruler in it. The maker's figures do not guess. So the make, model and year the person types are used as corrections:

1. **Look up** the car's real length, width and height in `car_sizes.csv`.
2. **Check** that the scan looks like that car. Height for its length is the most reliable clue. If it is clearly off, nothing is forced, and the person is asked to check the make and model.
3. **Place the phones** using the real proportions (4-photo scans).
4. **Cut off** what sticks out of the real car, then **stretch** the rest to the exact size.

| Average gap | Without | With make and model |
|---|---|---|
| Test coupe, 4 photos (3 tries) | 10.7 cm | **4.2 cm** |
| BMW X7 shape, 4 photos (3 tries) | 10.2 cm | **8.0 cm** |
| Test coupe, video, one lap at eye level | 5.0 cm | **4.4 cm** |
| Test coupe, video, two laps | 3.3 cm | 3.4 cm (already right) |

A coupe entered as a BMW X7 was caught in 3 of 3 tries. Two cars of similar height for their length, such as two sedans, cannot be told apart this way.

The list has about 3,800 lines for cars sold from 2011 to 2025. They come from Transport Canada's Canadian Vehicle Specifications (contains information licensed under the [Open Government Licence - Canada](https://open.canada.ca/en/open-government-licence-canada)), rounded to the centimetre. Refresh it with:

```bash
python scripts/import_car_sizes.py --years 2011-2025
```

- **Different versions, different sizes.** "Honda Civic 2019" can be a sedan, coupe or hatchback. We do not pick one. The person is told which versions exist and can type "Civic hatch".
- **Car not in the list** (older, or never sold in Canada): the scan still works, and the screen says that the size comes from the pictures alone. Add a line to `car_sizes.csv` with the source of the numbers. Lines added by hand win, and a refresh keeps them.

 Widths are **without mirrors**. Mirrors that a scan did catch are cut off by the correction.

## How it works

```
video -> best 24 stills -> cut out -> where was the phone? -> re-aim -> carve -> colour -> GLB
```

| Step | Plain words | File |
|---|---|---|
| Best stills | Evenly spread along the walk, and sharp. See [capture](photo-capture.md) | `video.py` |
| Cut out | A small network separates the car from the background | `segment.py` |
| Where was the phone? | Video: COLMAP follows marks on the ground and background from each still to the next. We check the result and retry up to twice. Few photos, or a walk that cannot be followed: we fit a stand-in car shape to each outline | `poses_sfm.py`, `poses_guided.py` |
| Re-aim | Photos COLMAP is unsure about are nudged until they fit the shape carved from the others | `reaim.py` |
| Carve | Picture a block of clay. Each outline is a cookie cutter, and what survives every cut is the car | `hull.py` |
| Colour | Each point takes the average of the 3 photos that see it best | `mesh.py` |
| Correct | Size and proportions follow the real car, if we know it | `car_sizes.py`, `mesh.py` |
| GLB | The painted area is kept as its own material, so its colour can be changed | `glb.py` |
| Put on a part | Look straight down at the chosen spot and rest the part there | `fit.py` |

Why outlines instead of ordinary photogrammetry? Car paint is a mirror. See [the comparison](research/two-approaches.md).

## How accurate it is

Measured on 28 December 2026 on **computer-made photos** of shapes we know exactly, with shiny paint and a shaky photographer. The gap is the average distance between the model's surface and the true one, leaving out the underside, which nobody can photograph.

| Subject | Photos | Gap | Size found (true size) |
|---|---|---|---|
| Test coupe | **Video, one lap at eye level** | **5.0 cm** | 1.97 x 1.30 m (1.82 x 1.32) |
| Test coupe | **Video, two laps, second one higher** | **3.3 cm** | 1.85 x 1.31 m |
| Test coupe | Video, nothing to see but bare ground | 11.1 cm, with a warning | 2.46 x 1.17 m |
| Test coupe | **4 photos: front, left, rear, right** | **9 to 10 cm** | 2.2 to 2.4 x 1.27 m |
| Test coupe | 4 photos from the corners | 19.4 cm, so not offered | 2.77 x 1.12 m |
| Test coupe | 8 guided | 9.1 cm | 2.34 x 1.29 m (1.82 x 1.32) |
| Test coupe | 12 guided | 7.3 cm | 2.01 x 1.35 m |
| Test coupe | 24 walk-around | **3.4 cm** | 1.86 x 1.27 m |
| BMW X7 shape, scaled to 4.5 m | 24 walk-around | 5.7 cm | 1.85 x 1.51 m (1.97 x 1.60) |
| Wheel | 12 guided | 5.7% of its size | 34 cm thick (22) |
| Wheel | 24 walk-around | 2.2% | 30 cm thick (22) |
| Rear wing | 8 to 12 guided | **Failed** | |
| Rear wing, perfect cut-outs | 24 walk-around | 1.4% | |

The rows with 8 or more photos are older tests, kept for comparison. The app no longer asks for them.

Time on a 4-core computer: about 10 seconds for 4 photos and 50 for a video, or up to 90 when it has to retry.

Run it yourself:

```bash
python scripts/benchmark.py --set walk24
```

## What we learned

- **Stretching a scan to the right size makes it worse.** The numbers become right, but the good parts get squeezed along with the bad ones (10.5 to 11.9 cm). An outline can leave too much clay, never too little, so cutting first is the correct fix (10.5 to 4.8 cm).
- **A single box is a bad stand-in for a car.** From the front, the roof is far behind the bumper. A box puts them level and made the car 60 cm too wide. A body with a cabin on top is better, but 8 photos still give a car about 50 cm too wide.
- **Reflections fool the camera solver.** Hiding the car from COLMAP improved steady photos (outline match 97.8% to 98.4%).
- **That was not the main problem, though we first thought so.** With a shaky photographer, photos taken low to the ground had 50 to 350 linked spots, against about 2,000 for good ones. Two were 4 to 6 degrees out, and carving with them cost 18.8 cm. Re-aiming brought it to 4.6 cm.
- **Forgiving bad photos cell by cell makes the car fat.** Dropping a whole bad photo works better.
- **Re-aiming every camera at once made things worse** when all of them were unsure (guided photos), because they drift together. It now needs 8 trusted photos.

- **Corner photos are the wrong four.** They look good but leave the width almost open: the car came out 95 cm too wide. Straight-on photos of the front and side pin down width and length, and 4 of them do as well as 8 mixed ones.
- **Our own test scene fooled us.** Video scans failed at first because the made-up walls and ground repeated themselves exactly, so the solver matched two different places. Real twin garage doors could do the same. That is why video stills are only compared with their neighbours, and why each result is checked.
- **More surroundings help.** With walls 11 to 13 m away, an eye-level walk works on the first try. With only bare ground, it falls back to a rough shape.

## What a scan cannot do

- **Fine detail.** Outlines cannot show grilles, door gaps, lights or the inside of a wheel. It looks like a car carved from clay with the photo's colours on it.
- **Separate parts.** Rims, glass and doors are one piece with the body. Only the paint can be recoloured, and on a black car the tyres change with it.
- **Rim colour.** For the same reason, the app says that a scan's rims cannot be recoloured, instead of offering a button that does nothing.
- **Turning back or stopping halfway.** One full lap from the front is needed. Two laps work only if the walk can be followed.
- **Thin parts.** The cut-out network lost most of a rear wing. Such scans are refused with a message.
- **Hidden undersides.** The space under the car is filled in.

## Recolouring a car that was not scanned

**ADD CAR > Add a car without scanning** can also open a finished GLB file from a web link. The mod builder recolours its paint and rims.

| Part | How the app finds it | Why |
|---|---|---|
| Paint | By material name: "car paint", then "paint", then "body" or "exterior" | Artists name things their own way |
| Rims | By shape name ("wheel", "rim", "alloy"), and only if the shape is low and at the side of the car | The BMW X7's rims share one "black" material with its grille and dashboard. Colouring that material would colour all of them, so each rim gets its own copy |

If a part cannot be found, the viewer says so. The code is in `scan_viewer.dart`.

- **Good to know:** the car opens in the base colour picked when it was added. That starts as red.
- **Saved:** both colours. The rim colour is kept at the end of the model link (`#rims=CFA94E`), so the live database needs no change.
- **Weak spot:** the 3D viewer has no official way to split a shared material, so finding rims reads its internal scene. Check rims again after updating the viewer. Tested with 4.0.0 in the browser, and with the copy inside `model_viewer_plus` 1.10.0 that phones use.
- **Not changed in 3D:** window tint, wheel styles, body kits and exhausts. Here they only change the price and spec sheet. The catalogue branch does show tint, wheels and add-ons.

**What went wrong before:** only scans could be recoloured. For any other file, the chosen colour reached the glow behind the car and nothing else.

## Not tested

No real video or photos, no real phone, no part filmed on video, no moving people or parked cars close by, and no live Supabase save. Expect real results to be worse than the table.

## Running it

Install `requirements-scan.txt`, then start the service as in the main [README](../README.md). Scans are kept in `data/scans/` until deleted. One scan runs at a time and up to 8 can wait. The link to a model holds a long random id: anyone with the link can open it.
