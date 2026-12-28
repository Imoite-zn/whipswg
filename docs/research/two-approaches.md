# Two ways to get a 3D car

This answers the question in `docs/to_do.md`: *how are we going to use images to generate GLB files?*

We are building two answers on separate branches, to compare them on real results.

| | A. Scan | B. Catalogue |
|---|---|---|
| Branch | `claude/compassionate-bohr-wwn84m` | `claude/catalogue-base-mods` |
| Idea | Build the shape from the person's photos | Start from a clean model of that make and model, then copy over what the photos show |
| Works for | Any car, any part | Only cars we have a model for |
| Shape comes from | The photos | A 3D artist |
| Can be modified | Limited: it is one solid piece | Fully: paint, rims, glass and panels are separate |
| Stored per person | A whole model | A few hundred bytes of settings |
| Main cost | Processing time per scan | Buying and preparing models |

## Why scanning a car is hard

Ordinary photogrammetry finds the same spot in several photos and works out where it is in space. Car paint is a mirror and windows are see-through, so the "spots" it finds are reflections, which move as you walk. Published work on cars names the same problem: [Car-GS](https://arxiv.org/html/2501.11020v1) was written specifically for reflective paint and transparent glass.

Branch A avoids it by splitting the job:

- **Where was the phone?** Worked out from the ground and surroundings, which do not reflect.
- **What shape is the car?** Worked out from its outline only. A reflection never changes an outline.

The price is that an outline cannot show a dent or an inset, such as the depth of a grille.

## Other options we looked at

Gathered from web searches on 28 December 2026. Check the official pages before spending money.

| Option | For | Against |
|---|---|---|
| [TRELLIS.2](https://huggingface.co/microsoft/trellis.2-4b) (AI, run it yourself) | MIT licence, makes materials too | Needs a 24 GB graphics card. Works from one photo, so it invents the sides it cannot see |
| [Hunyuan3D 2.1](https://huggingface.co/tencent/Hunyuan3D-2.1) (AI, run it yourself) | High detail | The licence excludes the EU, UK and South Korea |
| [Meshy](https://docs.meshy.ai/en/api/pricing) (AI, paid per model) | No servers to run, takes several photos | About 30 credits a model, needs a paid plan, photos go to a third party |
| Gaussian splatting | The most photo-like | Not a mesh: no separate parts, and our viewer cannot show it |

An AI generator could become a third branch. It would need a graphics card or a paid account, so it was not tried here.
