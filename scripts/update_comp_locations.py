"""Refresh compact address coordinates for the imported fuel inventories."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from comp_locations import CENSUS_INFO, address_stamp, census_points, load_points


def refresh(state, workers, batch_size):
    path = ROOT / "data" / "comps" / f"{state}.json.gz"
    with gzip.open(ROOT / "data" / "fuel" / f"{state}.json.gz", "rt", encoding="utf8") as file:
        sites = json.load(file)["records"]
    previous = load_points(path)
    points = {site["facility_id"]: previous[site["facility_id"]] for site in sites
              if previous.get(site["facility_id"], [None])[0] == address_stamp(site)}
    pending = [site for site in sites if site["facility_id"] not in points]
    batches = [pending[index:index + batch_size] for index in range(0, len(pending), batch_size)]
    print(f"{state}: {len(sites):,} sites, {len(pending):,} to geocode", flush=True)
    failures = 0
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(census_points, batch) for batch in batches]
        for index, job in enumerate(jobs, 1):
            try:
                result = job.result()
            except Exception as error:
                print(f"{state} batch {index}: {error}", flush=True)
                failures += 1
                continue
            points.update(result)
            print(f"{state} batch {index}: {len(result):,} matches", flush=True)
    if points:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(".tmp")
        with gzip.open(temporary, "wt", encoding="utf8", compresslevel=7) as file:
            json.dump({"source": CENSUS_INFO, "updated": datetime.now(timezone.utc).date().isoformat(),
                       "points": points}, file, separators=(",", ":"))
        temporary.replace(path)
    print(f"{state}: {len(points):,}/{len(sites):,} coordinates, {failures} failed batches", flush=True)
    return failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    states = sorted(path.name[:2] for path in (ROOT / "data" / "fuel").glob("*.json.gz"))
    parser.add_argument("states", nargs="*", choices=[*states, []])
    parser.add_argument("--workers", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=850)
    args = parser.parse_args()
    failures = sum(refresh(state, args.workers, args.batch_size) for state in (args.states or states))
    sys.exit(bool(failures))
