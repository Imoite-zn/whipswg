# Photo capture

**In one line:** the person takes or picks photos of their car, and the app sends them to the 3D service.

Both ways of getting a 3D car (see [the comparison](research/two-approaches.md)) start here, so they share this part.

## What the person sees

- **Twelve guided positions.** Eight at chest height all round the car, and four held up high. Each tile shows the car from above with a dot for where to stand. Gold dots mean "hold the phone up high".
- **Extra photos.** Any number up to 60 in total, from the camera or several at once from the gallery.
- Tapping a filled tile replaces or removes that photo.

"Left" always means the driver's own left when seated.

## How it works

```
PhotoCapturePanel ──> CapturePhoto(bytes, slot) ──> ServiceClient.upload ──> read_photos() ──> Photo
   (Flutter)              (Flutter)                    (Flutter)               (Python)
```

| File | Job |
|---|---|
| `lib/features/capture/presentation/photo_capture_panel.dart` | The screen part |
| `lib/features/capture/data/photo_source.dart` | Camera and gallery, behind an interface so tests can fake it |
| `lib/core/service/service_client.dart` | Sends requests and turns failures into plain messages |
| `services/reconstruction/recon/api.py` | Checks the sender and the uploads |
| `services/reconstruction/recon/photos.py` | Opens photos safely, turns them upright, shrinks them |
| `services/reconstruction/recon/segment.py` | Cuts the car out of the background |

## Decisions worth knowing

- **Positions are named, not numbered.** The app and service share names such as `rear_left`. A test compares the two lists, so they cannot drift apart unnoticed.
- **Photos are shrunk to 2400 px on the phone.** The service works at 1600 px. Full-size photos would make uploads several times bigger for no gain.
- **The lens matters.** The service needs to know how "zoomed in" a photo is. It reads that from the photo's EXIF data, and assumes a typical 26 mm phone lens if the data is missing.
- **Windows count as car.** The cut-out step fills holes, because see-through windows would otherwise become gaps in the bodywork.

## Safety limits

| Limit | Value | Why |
|---|---|---|
| Photos per request | 60 | Keeps processing time bounded |
| Size per photo | 25 MB, 60 megapixels | Stops tiny files that unpack into gigabytes |
| Formats | JPEG, PNG, WebP | iPhone HEIC photos are converted to JPEG on the phone |
| Access | `RECON_API_TOKEN` | Set it on any server others can reach |

A token built into an app can be extracted from it. Before launch, replace it with the person's own Supabase login (see [milestones](milestones.md)).

## Settings

| Name | Where | Meaning |
|---|---|---|
| `RECON_API_URL` | app, `--dart-define` | Address of the 3D service |
| `RECON_API_TOKEN` | both | Shared password. Empty means open, for local work only |
| `RECON_CORS_ORIGINS` | service | Web addresses allowed to call it, comma-separated |
| `RECON_MODEL_DIR` | service | Where the cut-out network is stored |

## Not tested yet

The camera and gallery were tested with fakes only. They still need a run on a real iPhone and a real Android phone.
