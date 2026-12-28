"""The true size of a car, from its make, model and year.

A scan can only guess: outlines leave the width loose, and a photo has no ruler
in it. The maker's figures do not guess, so they correct the scan.

`car_sizes.csv` holds body sizes in millimetres, without mirrors. Most lines come
from Transport Canada's Canadian Vehicle Specifications (Open Government Licence -
Canada), rounded to the centimetre. Refresh them with scripts/import_car_sizes.py.
"""
import csv
import re
import statistics
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


IMPORTED = "Transport Canada CVS"  # the source of lines made by scripts/import_car_sizes.py


@dataclass(frozen=True)
class CarSize:
    name: str
    length: float  # metres
    width: float  # without mirrors
    height: float

    @property
    def box(self):
        """x, y, z in the scan's world."""
        return self.width, self.height, self.length


SAME_MAKE = {"mercedes": "mercedesbenz", "mercedesamg": "mercedesbenz", "ram": "ramtrucks", "vw": "volkswagen", "chevy": "chevrolet",
             "rangerover": "landrover", "srt": "dodge"}
# Versions of a car may differ this much and still count as one size.
CLOSE = {"length_mm": 0.03, "width_mm": 0.03, "height_mm": 0.05}


def _make(text: str) -> str:
    name = re.sub(r"[^a-z0-9]", "", text.lower())
    return SAME_MAKE.get(name, name)


def _words(text: str) -> list[str]:
    """"3-Series 328i" and "3 SERIES 328I" both become ["3series", "328i"]."""
    text = re.sub(r"[-\s]+(series|class)\b", r"\1", text.lower())
    text = text.replace("hatchback", "hatch").replace("convertible", "cabriolet")
    return re.findall(r"[a-z0-9]+", re.sub(r"[-.]", "", text))


@lru_cache
def _table():
    """Lines by make, each with the words of its model name. Lines added by hand come first."""
    by_make = {}
    with open(Path(__file__).with_name("car_sizes.csv"), newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            by_make.setdefault(_make(row["make"]), []).append((_words(row["model"]), row))
    return by_make


def _agree(rows) -> bool:
    return all(max(v) - min(v) <= gap * max(v) for k, gap in CLOSE.items() for v in [[int(r[k]) for r in rows]])


def _fitting(make: str, model: str, year: int | None) -> list[dict]:
    if year is None:
        return []
    rows = [(w, r) for w, r in _table().get(_make(make), []) if int(r["year_from"]) <= year <= int(r["year_to"])]
    known = {w for words, _ in rows for w in words}
    asked = _words(model)
    if asked and asked[0] not in known:
        # The list may say "RX 350" for RX350, "G-Class 63" for G63 and "Mazda3" for 3.
        parts = [w if w in known else w + "class" for w in re.findall(r"[a-z]+|[0-9]+", asked[0])]
        whole = _make(make) + asked[0]
        asked = [whole, *asked[1:]] if whole in known else parts + asked[1:] if set(parts) <= known else []
    if not asked:
        return []
    by_hand = [r for w, r in rows if r["source"] != IMPORTED and asked[:len(w)] == w]
    for word in asked:
        # A word that fits none of the cars left ("MK4") says nothing about the size.
        rows = [x for x in rows if word in x[0]] or rows
    return by_hand or [r for _, r in rows]


def find(make: str, model: str, year: int | None) -> CarSize | None:
    """None when unsure: a wrong size would do more harm than no size.

    Each word typed narrows the choice, so "Corvette Z06" beats plain "Corvette".
    Words that fit nothing, such as "MK4", are ignored, except the first one:
    "X70" never finds "X7". If the versions that fit differ too much in size, such as a
    pickup with a short or a long bed, nothing is returned.
    """
    fits = _fitting(make, model, year)
    if not fits or not _agree(fits):
        return None
    size = (statistics.median(int(r[k]) for r in fits) / 1000 for k in CLOSE)
    return CarSize(f"{make.strip()} {model.strip()}", *size)


def advice(make: str, model: str, year: int | None) -> str:
    """What to tell the person when `find` found nothing."""
    names = sorted({r["model"].title() for r in _fitting(make, model, year)})
    if len(names) > 1:
        some = ", ".join(names[:4]) + (" and more" if len(names) > 4 else "")
        return f"The {make.strip()} {model.strip()} comes in different sizes ({some}). Name yours for a more exact shape."
    return f"We do not know the real size of the {make.strip()} {model.strip()} yet, so the shape could not be checked against it."


def problems(size_m, true: CarSize) -> list[str]:
    """What is wrong with a finished 3D model's width, height and length, in plain words."""
    width, height, length = size_m
    found = []
    for name, got, want, low, high in (("long", length, true.length, .98, 1.02), ("high", height, true.height, .95, 1.05),
                                       ("wide", width, true.width, .97, 1.2)):  # a model's width includes its mirrors
        if not low <= got / want <= high:
            found.append(f"The model is {got:.2f} m {name}, but a real {true.name} is {want:.2f} m.")
    return found
