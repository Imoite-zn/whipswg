# Catalogue builds

**In one line:** you say which car you have, we load a clean 3D model of it, and then change that model to match your photos.

## What the person sees

1. **What car is it?** Make, model and year come first. Nothing else opens until they are filled in.
2. **Show us your car.** Two to four photos (never more than 5), or one short video. Or skip this step.
3. **Check your car.** The 3D car appears with the paint, rims and add-ons we found. Every one can be corrected.
4. **Garage and mod builder.** Colours and tint change at once. New parts take a moment to load.

If we have no model of that car, the older form opens with what was already typed. If we only have a different year or trim, we offer it by name and never assume.

## The main question: how are the models stored?

**One clean model per car, shared by everyone. Each person's car is only a short list of changes.**

```
car_models (table)              one row per car: name, years, measurements, licence
car-models (private storage)    one GLB file per car, about 19 MB for the BMW X7
cars (existing table)           base_model_id + build_spec, a few hundred bytes
```

A build spec looks like this:

```json
{"paint": {"hex": "#1565C0", "finish": "metallic"},
 "rims": {"hex": "#CFA94E", "finish": "gloss"},
 "tint": 70, "carbon_hood": true, "addons": ["spoiler_ducktail"]}
```

Why not save a finished GLB per person? A thousand X7 owners would need 19 GB of near-identical files, and improving the model would not reach any of them. The finished GLB is made from the spec when needed and kept as a temporary copy. It can be deleted at any time.

## How it works

```
GLB from an artist ──prepare (once)──> clean base model + measurements
photos or video ──read──> build spec ──build──> finished GLB ──> 3D viewer
```

### Prepare: the step that makes a model changeable

Downloaded models are drawn to be looked at, not changed. In the BMW X7 file, **the rims use the same "black" as the dashboard**, so painting the rims gold would paint the dashboard gold too. `prepare.py` fixes this once per model:

- It finds the paint, bonnet, rims, tyres and windows by name and position, and gives each its own material: `rs_paint`, `rs_hood`, `rs_rims`, `rs_tyres`, `rs_glass`.
- It turns the nose to face forward and scales the car to its true length in metres.
- It measures where the wheels are, and traces the lines that add-ons follow: boot edge, front bumper and sills.

The artist's shapes are not altered. Names are guesses, so look at the result before publishing.

### Build: applying the changes

`build.py` edits the materials and adds parts. It takes about 0.1 seconds for the X7.

Parts are drawn by code (`parts.py`): a spoiler is a cross-section dragged along the boot edge we traced. So one part fits every car, and there is no licence to buy. They are plain. An artist-made part can replace one later under the same id.

### Reading the photos

| Reader | Finds | Needs |
|---|---|---|
| Claude (AI) | Paint, finish, rims, wheel style, tint, spoiler, splitter, skirts, carbon bonnet, other mods | An API key. Photos are sent to Anthropic |
| Colour only | Paint colour | Nothing. Runs on our server |

The AI reader is off until you name a model, because it sends people's photos to another company. Tell your users before you turn it on.

```bash
export RECON_VISION_MODEL=...   # a Claude model id
export ANTHROPIC_API_KEY=...
```

Either way the result is a suggestion that the person confirms. The app also lists anything seen that we cannot show in 3D yet.

## Adding a car

Check first, without saving:

```bash
python scripts/add_car.py x7.glb --make BMW --model X7 --trim M60i --years 2023-2026 --dry-run
```

Make, model and year also look up the real size in `recon/car_sizes.csv`. It sets the scale and warns if the 3D file has the wrong proportions. The list has about 3,800 lines for 2011 to 2025, from Transport Canada (contains information licensed under the [Open Government Licence - Canada](https://open.canada.ca/en/open-government-licence-canada)). For a car that is not listed, add it there or pass `--length`.

Read the report: are there 4 hubs, and does each role have triangles? If a role is wrong, force it with `--set rims=some_material_name`. Then run it again without `--dry-run`.

It saves to a local folder, or to Supabase when `SUPABASE_URL` and `SUPABASE_SERVICE_KEY` are set. For Supabase, first run `supabase/migrations/20261228000000_car_catalogue.sql`. **The service key opens the whole database: keep it on the server, never in the app.**

## Licences: read this before going live

The example X7 is marked **Sketchfab Standard**. That file is not in this repository. Before using any bought model, check that its [licence](https://sketchfab.com/licenses) allows use inside an app, and note that such licences normally forbid handing out the file itself. Our viewer has to download the model to show it, so a determined person could save it. Ask the seller, or a lawyer, whether that is acceptable. The script refuses a model with no licence recorded.

## How well it works

Measured on 28 December 2026.

| Check | Result |
|---|---|
| BMW X7 (437,850 triangles) | Prepared in 0.6 s with no manual help: 4 wheels and all 3 add-on lines found |
| One build | About 0.1 s, plus reading the file |
| Web app with the real service, in Chromium | Model loads. Paint changes with no new download. A carbon bonnet loads a new file and keeps the paint |
| Colour reader, 8 paints on **rendered** X7 pictures | Colour difference (CIEDE2000) 0.2 to 8.0, average 4.7. Under about 2 is hard to see; 5 or more is a visible shade off |
| Phone viewer and service use the same finishes | Checked by a test |

## Known limits and what was not tested

- **AI photo reading has only been tested with made-up answers**, because there was no API key. Its accuracy on real cars is unknown.
- **No real photo of a real car has been used.** Street light and reflections will make the colour reader worse than the table.
- **One real model** (the X7) and one made-up car were tried. Files packed with Draco or meshopt compression are refused with a clear message.
- **Not run on a phone, or against the live Supabase project.** The migration was run twice on an empty test database.
- Body kits, rear diffusers and exhausts in the mod builder have a price but no 3D part.
- The TE37 and Rotiform wheels show the closest shape we have, not those exact wheels.
- 19 MB is heavy on mobile data. Shrinking the models is worth doing before launch.
- Old finished files are never deleted automatically yet. It is safe to clear `data/builds/*.glb`.

## Where the code is

| File | Job |
|---|---|
| `recon/prepare.py`, `recon/gltf.py` | Clean and measure a model |
| `recon/parts.py`, `recon/build.py` | Draw parts, apply a spec |
| `recon/features.py` | Photos to spec |
| `recon/catalogue.py`, `recon/routes_catalogue.py` | Storage, web API |
| `lib/features/catalogue/` | App screens, live colours |
| `lib/features/mod_builder/data/mod_to_spec.dart` | Links shop items to 3D parts |
