# Photo scan

**In one line:** you walk around a car or a part taking photos, and we build a 3D model from its outlines.

## What the person sees

1. Choose **Whole car** or **One part**.
2. Add photos: at least 4 sides for a car, or 20 or more in one slow walk for a better result. Parts always need 20.
3. Wait one to two minutes with a progress bar that says what is happening.
4. See the model. A car goes to the garage and can be **repainted** in the mod builder. A part can be **put on a scanned car**: choose a spot, then turn and slide it.

## How it works

```
photos -> cut out -> where was the phone? -> re-aim -> carve -> colour -> GLB
```

| Step | Plain words | File |
|---|---|---|
| Cut out | A small network separates the car from the background | `segment.py` |
| Where was the phone? | 12 or more photos: COLMAP follows marks on the ground and background. Fewer: we fit a stand-in car shape to each outline | `poses_sfm.py`, `poses_guided.py` |
| Re-aim | Photos COLMAP is unsure about are nudged until they fit the shape carved from the others | `reaim.py` |
| Carve | Picture a block of clay. Each outline is a cookie cutter, and what survives every cut is the car | `hull.py` |
| Colour | Each point takes the average of the 3 photos that see it best | `mesh.py` |
| GLB | The painted area is kept as its own material, so its colour can be changed | `glb.py` |
| Put on a part | Look straight down at the chosen spot and rest the part there | `fit.py` |

Why outlines instead of ordinary photogrammetry? Car paint is a mirror. See [the comparison](research/two-approaches.md).

## How accurate it is

Measured on 28 December 2026 on **computer-made photos** of shapes we know exactly, with shiny paint and a shaky photographer. The gap is the average distance between the model's surface and the true one, leaving out the underside, which nobody can photograph.

| Subject | Photos | Gap | Size found (true size) |
|---|---|---|---|
| Test coupe | 8 guided | 9.1 cm | 2.34 x 1.29 m (1.82 x 1.32) |
| Test coupe | 12 guided | 7.3 cm | 2.01 x 1.35 m |
| Test coupe | 24 walk-around | **3.4 cm** | 1.86 x 1.27 m |
| BMW X7 shape, scaled to 4.5 m | 24 walk-around | 5.7 cm | 1.85 x 1.51 m (1.97 x 1.60) |
| Wheel | 12 guided | 5.7% of its size | 34 cm thick (22) |
| Wheel | 24 walk-around | 2.2% | 30 cm thick (22) |
| Rear wing | 8 to 12 guided | **Failed** | |
| Rear wing, perfect cut-outs | 24 walk-around | 1.4% | |

Time: about 10 to 40 seconds for guided photos and 60 to 90 seconds for 24 photos, on a 4-core computer with other work running.

Run it yourself:

```bash
python scripts/benchmark.py --set walk24
```

## What we learned

- **A single box is a bad stand-in for a car.** From the front, the roof is far behind the bumper. A box puts them level and made the car 60 cm too wide. A body with a cabin on top is better, but 8 photos still give a car about 50 cm too wide.
- **Reflections fool the camera solver.** Hiding the car from COLMAP improved steady photos (outline match 97.8% to 98.4%).
- **That was not the main problem, though we first thought so.** With a shaky photographer, photos taken low to the ground had 50 to 350 linked spots, against about 2,000 for good ones. Two were 4 to 6 degrees out, and carving with them cost 18.8 cm. Re-aiming brought it to 4.6 cm.
- **Forgiving bad photos cell by cell makes the car fat.** Dropping a whole bad photo works better.
- **Re-aiming every camera at once made things worse** when all of them were unsure (guided photos), because they drift together. It now needs 8 trusted photos.

## What a scan cannot do

- **Fine detail.** Outlines cannot show grilles, door gaps, lights or the inside of a wheel. It looks like a car carved from clay with the photo's colours on it.
- **Separate parts.** Rims, glass and doors are one piece with the body. Only the paint can be recoloured, and on a black car the tyres change with it.
- **Thin parts.** The cut-out network lost most of a rear wing. Such scans are refused with a message.
- **Hidden undersides.** The space under the car is filled in.

## Not tested

No real photos, no real phone, no moving people or parked cars close by, and no live Supabase save. Expect real results to be worse than the table.

## Running it

Install `requirements-scan.txt`, then start the service as in the main [README](../README.md). Scans are kept in `data/scans/` until deleted. One scan runs at a time and up to 8 can wait. The link to a model holds a long random id: anyone with the link can open it.
