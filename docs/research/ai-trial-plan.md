# Plan: AI shape trial

**In one line:** find out, for under $10, whether AI can turn four photos of a real car into a better 3D model than our scan.

**Status: skipped on 29 December 2026, to keep costs down.** We do not own a suitable graphics card, and the scan and catalogue do not need one. Nothing was built or spent. The plan is kept in case that changes.

## The question

Our scan gets the size and outline right but looks like clay. [Pixal3D](https://github.com/TencentARC/Pixal3D) can add grilles, lights and door gaps, but it also makes things up. **Does it draw *this* car, or just *a* car?**

This is a **third approach on its own branch** (`claude/ai-shape`). The scan and the catalogue stay as they are. It will not become a fallback for either.

## What the person would send

No change from today: **4 photos** (front, left, rear, right) or **one 25-second video**, from which we pick the four stills. Make, model and year stay required, because they correct the result.

## How it would work

```
4 photos -> cut out -> same scale -> Pixal3D -> correct to the real size -> check against photos -> GLB
            (ours)     (new)         (rented)   (ours: car_sizes.csv)       (new)
```

Make and model are used twice:

- **Before:** the real length and width set the scale of each side. Otherwise a long side photo and a narrow front photo disagree.
- **After:** the finished model is cut and stretched to the real size, or flagged if it is clearly another car.

## What we will test

| Subject | Why |
|---|---|
| A detailed car model with an open licence, photographed by computer | We know the true shape, so we can measure the error |
| Real car 1, ordinary paint | The real question |
| Real car 2, black or very shiny | The hardest case |

Each one runs **3 times**, because AI gives a different answer each time, and with **2 camera settings**:

- **Standard:** pretend the photos were taken from exactly four sides, far away. This is what the AI expects.
- **Measured:** tell it where the phone really was. We already work this out. Phones stand close to the car, which bends the picture, so this may matter.

That is 18 runs. We will not use the BMW X7 file, because its Sketchfab licence may not allow AI use.

## How we decide

Set now, so that the results cannot sway us.

| Check | Pass |
|---|---|
| Shape error on the known car, after correction | No worse than our 4-photo scan of the same car |
| Outline match with each photo | 90% or more on all four sides |
| Made-up or doubled parts (extra mirror, wrong grille, floor under the car) | None that a person notices, in at least 2 of 3 runs |
| "Is this your car?" Five people compare it with the photos and the scan | At least 4 of 5 prefer it to the scan |
| Time per model | Under 7 minutes |
| Cost per model | Under 15 cents |

- **All pass:** build it into the app on its own branch, then compare all three approaches.
- **Looks right but fails on shape:** try it as a detail layer on top of the scan's shape.
- **Fails "is this your car?":** stop, and write down why.

## Steps

| # | Step | Who | Cost | Go on if |
|---|---|---|---|---|
| 1 | Write the photo preparation, the scoring, and one script that runs everything on the rented computer | Claude | Free | It works on made-up test data |
| 2 | Film two real cars: one 25-second lap, plus 4 straight-on photos each | You | Free | The scan can use them |
| 3 | Rent a graphics card, with a **$10 limit** on the account | You | See below | |
| 4 | Run **one** car once. Look at it before spending more | You run the script | Under $2 | It looks like a car |
| 5 | Do the other 17 runs, download the results and **delete the machine** | You run the script | Under $8 | |
| 6 | Score, write up, recommend | Claude | Free | |

Step 1 helps even if the trial fails: the scoring also works on the scan.

### Cost

The makers of the [version we would use](https://github.com/raven38/pixal3d.cpp) report 4.5 to 7 minutes per model on an RTX 4090. So 18 runs take about 2 hours, plus about an hour to set up. Listed prices for that card range from $0.69 to $1.15 an hour ([RunPod](https://www.runpod.io/pricing)), so expect **about $2 to $4**. Check the price on the day.

At the same rates, one model would cost about 5 to 14 cents.

## What if we own the graphics card?

Looked at on 28 December 2026. **If we already have one, use it. If not, rent until the trial passes.** Prices are from tracker sites and move quickly.

| | Rent, paid by use | Own |
|---|---|---|
| Up front | Nothing | About $820 for a new RTX 5060 Ti 16 GB, about $3,300 for a used RTX 4090, plus a computer to hold it |
| Per model | 5 to 14 cents | About 1 cent of electricity |
| Pays for itself | | After roughly 6,000 to 20,000 models (5060 Ti), or 25,000 to 80,000 (4090), not counting the computer |
| Most models a day | Add machines as needed | About 200 to 300 per card |
| If it breaks | Their problem | Ours, and scans stop |
| Photos | On someone else's computer | Stay with us |

- **Avoid renting a card that is always on.** At $0.69 an hour that is about $500 a month, busy or not.
- **What card is enough?** NVIDIA with 16 GB. The makers measured a peak of 6 to 7.4 GB for four photos, and list the RTX 5060 Ti among tested cards for the one-photo mode. An 8 GB card may work but they had not tried a real one. Linux is the simplest.
- **The best reason to own is quality, not price.** Extra tries are nearly free, so we could build each car 3 times and keep the one that best matches the photos.
- **How it would connect:** the card's computer asks our service for work, so nothing on the home or office network is opened to the internet. Our service already queues scans, but does not yet hand them to another computer.
- **For the trial:** steps 3 to 5 become free and the $10 limit goes away. The pass marks stay the same.

### If the goal is the lowest cost

1. **Do not buy a card for this.** The scan and the catalogue need no graphics card at all. A 4-core computer does a video scan in 50 to 90 seconds, so roughly 1,000 a day.
2. **Run the trial on a computer we already have:** a PC with a suitable NVIDIA card, or a recent Apple Silicon Mac, which is slower. AssetFurnace supports both.
3. **Buy only if the trial passes and we make thousands of models.** Until then, pay only for the seconds used.
4. **Watch downloads.** Our one catalogue car is a 19 MB file. A thousand people loading it once is 19 GB. Shrinking the files and keeping them on the phone comes before any graphics card saving.

## Licences

Checked on 28 December 2026.

| Part | Licence | Fine for a paid app? |
|---|---|---|
| Pixal3D code and model | MIT. **At launch it had other terms, reported as academic-only and not for the EU. It changed to MIT on 21 May 2026** | Yes, using a version from after that date. The four-photo model came out in September 2026 |
| DINOv3, the part that reads the photos | Meta's own licence | Reported as yes, with some banned uses. Read it in full before launch |
| pixal3d.cpp, the version that runs it | MIT | Yes |
| AssetFurnace setup scripts | Apache-2.0 | Yes, with credit |

We read the Pixal3D, pixal3d.cpp and AssetFurnace licences in their repositories. We could not open the pages the model files are downloaded from, so check the licence shown there on the day.

## What could go wrong

| Risk | What we do |
|---|---|
| **Thin parts get doubled.** The makers report this: one tail became two. For a car, think mirrors and wings | Count them in the scoring. The size correction already cuts off mirrors |
| **The front looks blurry.** A car is long, so at one shared scale the front fills only about a third of its picture | Try the higher detail setting if the grille is mush |
| **A slab of floor appears under the car** | Cut the ground shadow out of the photos. Check the underside |
| **Nobody has shown cars.** We found no car examples from the makers | Step 4 is one cheap run before the rest |
| **It is still one solid piece**, so rims cannot be swapped | Expected. The catalogue stays better for mods |
| **Private photos on a rented computer** | Use only cars whose owner agreed, cover number plates, delete the machine afterwards |

## Options we did not choose

- **An online AI service.** Easiest, but the [Pixal3D one we found](https://fal.ai/models/fal-ai/pixal3d/api) takes only one photo, so it would invent the other sides. Others take several photos, but we would be testing a different AI, and photos go to another company.
- **Hunyuan3D.** Not licensed in the EU, the UK or South Korea.
- **Running it on the phone or on our current server.** It needs a graphics card.
