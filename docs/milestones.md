# Milestones

| # | Milestone | Status |
|---|---|---|
| 0 | Photo and video capture, upload and service shell, shared by both approaches | Done. Not yet run on a real phone |
| 1A | Scan: photos to a 3D model | In progress on `claude/compassionate-bohr-wwn84m` |
| 1B | Catalogue: make and model to a modified 3D model | Built and tested on `claude/catalogue-base-mods`. Not yet run on a phone, with real car photos or on the live database |
| 1C | AI shape: four photos to a detailed 3D model, on its own branch | Skipped to keep costs down. [Plan kept](research/ai-trial-plan.md) |
| 2 | Compare both on the same real car video, then choose or combine | Needs one 25-second video of a real car |
| 3 | Go live: host the service on https, check each person's Supabase login, limit use per person | Not started |

## Fixed along the way

- **Release builds on Android had no internet permission.** The app would have worked in development and failed once installed. Added to the main manifest.
- **The asset folders named in `pubspec.yaml` did not exist** in a fresh copy. They now do.
- **Make and model could be left empty** when adding a car, because the form only checked the last page. Each page is now checked before moving on.
- **The mod builder said "saved" without saving.** Catalogue cars now really save. Other cars still only show the message.

## Next for the catalogue

1. Buy or license models whose terms allow this use, for the first 10 to 20 cars.
2. Run the migration, then add the models with `scripts/add_car.py`.
3. Turn on photo reading and score it on 20 or more real photos: how often are the paint, rims and add-ons right?
4. Replace our plain starter parts with artist-made ones.
