# Milestones

| # | Milestone | Status |
|---|---|---|
| 0 | Photo and video capture, upload and service shell, shared by both approaches | Done. Not yet run on a real phone |
| 1A | Scan: photos to a 3D model | Built and tested on `claude/compassionate-bohr-wwn84m`. Not yet run on a phone or with real car photos |
| 1B | Catalogue: make and model to a modified 3D model | In progress on `claude/catalogue-base-mods` |
| 1C | AI shape: four photos to a detailed 3D model, on its own branch | Skipped to keep costs down. [Plan kept](research/ai-trial-plan.md) |
| 2 | Compare both on the same real car video, then choose or combine | Needs one 25-second video of a real car |
| 3 | Go live: host the service on https, check each person's Supabase login, limit use per person | Not started |

## Fixed along the way

- **Release builds on Android had no internet permission.** The app would have worked in development and failed once installed. Added to the main manifest.
- **The asset folders named in `pubspec.yaml` did not exist** in a fresh copy. They now do.
- **Make and model could be left empty** when adding a car, because the form only checked the last page. Each page is now checked before moving on.
- **The mod builder said "saved" without saving.** Scanned cars now really save their paint, and so do cars you add yourself. The six demo cars still only show the message.
- **Paint and rims did not change on a car opened from a GLB file.** Only the glow behind it did. Both now change and are saved. [How it works](photo-scan.md#recolouring-a-car-that-was-not-scanned)

## Next for the scan

1. Try it on a 25-second video of a real car. Everything so far is measured on computer-made pictures.
2. Look at the thin-part problem: wings and mirrors are often cut out badly.
3. Decide after the comparison whether scans should stand alone or feed the catalogue.
