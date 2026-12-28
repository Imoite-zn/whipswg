"""Adds a car model to the catalogue.

    python scripts/add_car.py x7.glb --make BMW --model X7 --trim M60i --years 2023-2026 --length 5.181

It goes to the local folder, or to Supabase if SUPABASE_URL and
SUPABASE_SERVICE_KEY are set. Use --dry-run to only look at the report.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from recon.catalogue import CarEntry, make_id, open_catalogue  # noqa: E402
from recon.errors import ReconstructionError  # noqa: E402
from recon.prepare import ROLES, prepare  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("glb", type=Path)
    ap.add_argument("--make", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--trim", default="")
    ap.add_argument("--years", required=True, help="2023-2026, or one year")
    ap.add_argument("--length", type=float, required=True, help="true length in metres, from the maker's data sheet")
    ap.add_argument("--yaw", type=float, help="turn the model by this many degrees so the nose faces +Z")
    ap.add_argument("--set", action="append", default=[], metavar="ROLE=NAME",
                    help=f"force a material or part name to a role ({', '.join(ROLES)}, none)")
    ap.add_argument("--licence", help="taken from the file if it names one")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    overrides = {}
    for item in a.set:
        role, _, name = item.partition("=")
        overrides.setdefault(role, []).append(name)
    first, _, last = a.years.partition("-")
    try:
        data, manifest = prepare(a.glb.read_bytes(), a.length, a.yaw, overrides)
        credit = manifest["credit"]
        entry = CarEntry(id=make_id(a.make, a.model, a.trim, first), make=a.make, model=a.model, trim=a.trim,
                         year_from=int(first), year_to=int(last or first), glb_sha256=hashlib.sha256(data).hexdigest(),
                         manifest=manifest, licence=a.licence or credit.get("license", ""),
                         credit=", ".join(credit[k] for k in ("title", "author", "source") if k in credit))
        print(json.dumps({**manifest, "id": entry.id, "licence": entry.licence, "megabytes": round(len(data) / 1e6, 1)}, indent=2))
        if not entry.licence:
            sys.exit("No licence found in the file. Pass --licence so we know we may use it.")
        if not a.dry_run:
            open_catalogue().publish(entry, data)
            print(f"Published {entry.name} as {entry.id}")
    except ReconstructionError as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()
