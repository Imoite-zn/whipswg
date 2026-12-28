# What we can learn from AssetFurnace

**In one line:** it is an open-source tool that turns pictures into 3D game models with AI, and its four-picture mode could give our scan the detail it lacks.

[AssetFurnace](https://github.com/Bingeljell/image-to-3dlab) (formerly *Image to 3D Lab*), read on 28 December 2026 at commit `1c2603e`. **We read its code and notes. We did not run it:** it needs a graphics card and model files we cannot reach from here. Its results below are its own claims, mostly about characters. We found no car example.

## Best ideas for us

| Idea | How they do it | What it would do for us | Needs a graphics card? |
|---|---|---|---|
| **1. AI builds the shape from four sides** | Pixal3D takes front, right, back and left pictures (`scripts/pixal3d_generate.py`) | Grilles, lights and door gaps, which our outlines can never show. We already ask for these four photos | **Yes** |
| **2. Real photo pixels as the skin** ("Pixel Match") | Copies the photo onto every surface it sees squarely, fading out at edges (`photo_paint.py`) | Sharp badges, lights and stickers. We store one colour per point and average 3 photos, so ours smear | No |
| **3. Nudge each photo before painting** | Fits its outline to the model, moving it 6 pixels at most (`view_align.py`) | Stops badges and lines from landing slightly off | No |
| **4. Outline check** | Lays the model over each photo and reports what sticks out (`outline_check.py`) | A quality score for every scan, and a clear "please film again" | No |
| **5. Same shape, new paint** ("Skins") | Repaints a saved shape and keeps everything else identical | Wraps and liveries as a game feature | Their way, yes. Ready-made wraps, no |
| **6. Licence record with every model** | Writes a small file with the sources and licences | Useful for the catalogue, where licences are the biggest risk | No |

## How idea 1 would fit

```
4 photos -> cut out (ours) -> Pixal3D -> correct to the real size (ours) -> photo pixels (idea 2) -> GLB
```

- **The four sides match.** They tried front and back only, and models came out too short, because neither picture shows length. We found the same: straight-on sides pin a car down, corner photos do not.
- **One shared scale.** They give all four pictures the same height. Fitting each to its own frame would draw a van's side as large as its front and build a short box.
- **Our size list fills their gap.** Their AI has no idea how long a real car is. Our make and model correction does.
- **Licence.** Their notes list Pixal3D as MIT and its image reader under the DINOv3 License, which they say allows commercial use. We since checked Pixal3D's own history: see the [trial plan](ai-trial-plan.md).

**What could go wrong**

- AI invents what it cannot see. It may draw *a* grille, not *this car's* grille.
- Shiny paint and windows are hard for it too, and we found no car results.
- The result is still one solid piece. Rims and glass would not come apart, so the catalogue stays better for mods.
- They leave photo painting off for four-picture models, because it can drift around faces. They recommend painting from the sides for vehicles, but we must test it.
- It needs a rented graphics card. They report about 3 minutes per model on an RTX 4090.

## What we should not take

- **Hunyuan3D.** Its licence excludes the EU, the UK and South Korea.
- **AI-drawn missing sides.** They can draw the back from the front. For someone's own car, that would be made up.
- **The whole app.** It is a desktop studio for one user, not a service for a phone app.

Their code is Apache-2.0. If we copy any, we must keep their `NOTICE` and credit them.

## Suggested order

1. **Photo pixels as the skin, plus the nudge and the outline check** (ideas 2 to 4). No new cost, and it helps every scan.
2. **Trial Pixal3D on a rented graphics card** with the same real car we use for the scan and catalogue comparison. Keep it as a third approach on its own branch, so the comparison stays fair.
3. **Wraps** on the catalogue branch, where the car is already clean.
