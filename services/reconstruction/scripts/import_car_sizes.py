"""Refreshes recon/car_sizes.csv from official figures.

    python scripts/import_car_sizes.py --years 2011-2025

The figures are Transport Canada's "Canadian Vehicle Specifications", served by
the US road safety agency (vpic.nhtsa.dot.gov) under the Open Government
Licence - Canada. They are rounded to the centimetre. Lines that were added by
hand stay, and win over imported ones.
"""
import argparse
import csv
import json
import re
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

FILE = Path(__file__).resolve().parent.parent / "recon" / "car_sizes.csv"
FIELDS = ["make", "model", "year_from", "year_to", "length_mm", "width_mm", "height_mm", "source"]
SOURCE = "Transport Canada CVS"
API = "https://vpic.nhtsa.dot.gov/api/vehicles/GetCanadianVehicleSpecifications/"
# These say nothing about the size.
NOISE = r"\b(\d\s?-?DR|\d\s?-?DOOR|AWD|FWD|RWD|4WD|2WD|4X4|4X2)\b\.?"


def fetch(year):
    query = urllib.parse.urlencode({"Year": year, "Make": "", "Model": "", "units": "Metric", "format": "json"})
    with urllib.request.urlopen(f"{API}?{query}", timeout=90) as r:
        return year, [{s["Name"]: s["Value"] for s in x["Specs"]} for x in json.load(r)["Results"]]


def rows(years):
    """One line per model and size, with the years it was sold in that size."""
    seen = defaultdict(set)
    with ThreadPoolExecutor(4) as pool:
        for year, found in pool.map(fetch, years):
            print(f"{year}: {len(found)} cars", file=sys.stderr)
            for r in found:
                try:
                    size = tuple(10 * int(float(r[k])) for k in ("OL", "OW", "OH"))
                except (KeyError, TypeError, ValueError):
                    continue
                if not (2500 < size[0] < 7000 and 1300 < size[1] < 2300 and 900 < size[2] < 2500):
                    continue  # a typing mistake in the source
                model = " ".join(re.sub(NOISE, " ", r["Model"].upper()).split())
                if model:
                    seen[(r["Make"].strip().upper(), model, size)].add(year)
    for (make, model, size), sold in sorted(seen.items()):
        yield dict(zip(FIELDS, (make, model, min(sold), max(sold), *size, SOURCE)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--years", default="2011-2025")
    first, last = map(int, ap.parse_args().years.split("-"))
    with open(FILE, newline="", encoding="utf-8") as f:
        by_hand = [r for r in csv.DictReader(f) if r["source"] != SOURCE]
    new = list(rows(range(first, last + 1)))
    if not new:
        sys.exit("Nothing was found, so the list was left as it is.")
    with open(FILE, "w", newline="", encoding="utf-8") as f:
        out = csv.DictWriter(f, FIELDS, lineterminator="\n")
        out.writeheader()
        out.writerows(by_hand + new)
    print(f"{len(by_hand)} lines by hand, {len(new)} imported")


if __name__ == "__main__":
    main()
