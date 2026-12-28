"""The true size of a car, from its make, model and year.

A scan can only guess: outlines leave the width loose, and a photo has no ruler
in it. The maker's figures do not guess, so they correct the scan.

`car_sizes.csv` holds body sizes in millimetres, without mirrors.
"""
import csv
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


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


def _squash(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", text.lower().replace("-", ""))


@lru_cache
def _table():
    with open(Path(__file__).with_name("car_sizes.csv"), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def find(make: str, model: str, year: int | None) -> CarSize | None:
    """None when unsure: a wrong size would do more harm than no size.

    A trim may follow the model ("M3 Competition" finds "M3"), but a different
    model never matches ("X70" does not find "X7"). Without a year, a car made
    in several generations is not guessed.
    """
    asked, best, found = _words(model), 0, []
    for row in _table():
        known = _words(row["model"])
        if _squash(row["make"]) != _squash(make) or asked[:len(known)] != known or len(known) < best:
            continue
        if year is not None and not int(row["year_from"]) <= year <= int(row["year_to"]):
            continue
        if len(known) > best:
            best, found = len(known), []
        found.append(row)
    if len(found) != 1:
        return None
    r = found[0]
    return CarSize(f"{r['make']} {r['model']}", *(int(r[k]) / 1000 for k in ("length_mm", "width_mm", "height_mm")))


def problems(size_m, true: CarSize) -> list[str]:
    """What is wrong with a finished 3D model's width, height and length, in plain words."""
    width, height, length = size_m
    found = []
    for name, got, want, low, high in (("long", length, true.length, .98, 1.02), ("high", height, true.height, .95, 1.05),
                                       ("wide", width, true.width, .97, 1.2)):  # a model's width includes its mirrors
        if not low <= got / want <= high:
            found.append(f"The model is {got:.2f} m {name}, but a real {true.name} is {want:.2f} m.")
    return found
