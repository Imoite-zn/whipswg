# Milestones

| # | Milestone | Status |
|---|---|---|
| 0 | Photo capture, upload and service shell, shared by both approaches | Done. Not yet run on a real phone |
| 1A | Scan: photos to a 3D model | In progress on `claude/compassionate-bohr-wwn84m` |
| 1B | Catalogue: make and model to a modified 3D model | In progress on `claude/catalogue-base-mods` |
| 2 | Compare both on the same real car photos, then choose or combine | Needs 20 to 40 photos of a real car |
| 3 | Go live: host the service on https, check each person's Supabase login, limit use per person | Not started |

## Fixed along the way

- **Release builds on Android had no internet permission.** The app would have worked in development and failed once installed. Added to the main manifest.
- **The asset folders named in `pubspec.yaml` did not exist** in a fresh copy. They now do.
