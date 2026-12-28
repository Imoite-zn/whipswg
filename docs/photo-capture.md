# Photo and video capture

**In one line:** the person films one walk around the car, or takes up to 5 photos, and the app sends them to the 3D service.

Both ways of getting a 3D car (see [the comparison](research/two-approaches.md)) start here, so they share this part.

## What the person sees

- **Video.** Record or choose one. Three short steps say how: start at the front, hold the phone up high, walk once around in about 25 seconds.
- **Photos, never more than 5.** Each tile shows the car from above with a dot for where to stand. Tapping a filled tile replaces or removes that photo.

Why a video? A good scan needs 20 or more pictures, and nobody wants to take and upload that many. One short video holds hundreds, and the service picks the ones it needs.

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
| `lib/features/capture/presentation/video_capture_panel.dart` | The video part of the screen |
| `services/reconstruction/recon/video.py` | Picks the best still pictures from a video |
| `services/reconstruction/recon/photos.py` | Opens photos safely, turns them upright, shrinks them |
| `services/reconstruction/recon/segment.py` | Cuts the car out of the background |

## How stills are picked from a video

1. Look at 8 small pictures per second and measure how far the view moved, and how sharp each picture is.
2. Split the walk into equal stretches of **movement**, not time. Standing still or walking unevenly then does no harm.
3. Keep the sharpest picture of each stretch: 24 for a scan, 8 for reading a car's look.

The video goes to a temporary file and is deleted right after use. The sound is never used.

## Decisions worth knowing

- **Positions are named, not numbered.** The app and service share names such as `rear_left`. A test compares the two lists, so they cannot drift apart unnoticed.
- **Photos are shrunk to 2400 px on the phone.** The service works at 1600 px. Full-size photos would make uploads several times bigger for no gain.
- **The lens matters.** The service needs to know how "zoomed in" a photo is. It reads that from the photo's EXIF data, and assumes a typical 26 mm phone lens if the data is missing.
- **Windows count as car.** The cut-out step fills holes, because see-through windows would otherwise become gaps in the bodywork.

## Safety limits

| Limit | Value | Why |
|---|---|---|
| Photos per request to the service | 60 | Keeps processing time bounded |
| Photos in the app | 5 | More than that puts people off |
| Video | 400 MB, 90 seconds (the app records at most 60) | Keeps uploads and processing bounded |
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

The camera and gallery were tested with fakes only. They still need a run on a real iPhone and a real Android phone. For video, also check HDR clips from newer iPhones (colours may look washed out) and how long an upload takes on mobile data: 25 seconds is roughly 50 MB in 1080p and several times that in 4K.
