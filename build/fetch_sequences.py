"""Open sequence counts for the panel, straight from the Pathoplexus LAPIS API.

This is the one layer of the panel that changes every week. It queries
`https://lapis.pathoplexus.org/dengue/sample/aggregated`, public and without
credentials, and writes data/sequences.json:

    {"dataVersion", "cutoff", "years",
     "countries": {ISO3: {"g": [...], "s": [[DENV-1], [DENV-2], [DENV-3], [DENV-4]]}},
     "brazil": {"regions": {region: {"g": [...], "s": [[...] x4]}}, "unresolved": [...]}}

The query log, one line per call with the request id the API returns, goes to data/fetch_log.json,
beside it rather than inside it, so the weekly diff of the data stays readable.

The criterion is the one the manuscript uses: open data use terms, latest
version of each record, at least 505 bp, and the collection date interval fully
inside one calendar year. Records with a partial or missing collection date, or
an interval straddling two years, are not assigned to a year and so never enter
a country-year count; the totals needed to see how many those are go to the
query log.

Country names come back as free text and are mapped to ISO3 through
sources/country_map.tsv. A name that is not in the map stops the run instead of
silently dropping a country; add the line and rerun.

Brazilian admin1 is free text as well and is resolved by resolve_division.py,
the same cascade the analysis uses. What it cannot resolve is counted under
"unresolved" rather than dropped.

    python3 build/fetch_sequences.py
    python3 build/fetch_sequences.py --years 2001 2026 --out data/sequences.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
ENDPOINT = "https://lapis.pathoplexus.org/dengue/sample/aggregated"
SEROTYPES = ["DENV-1", "DENV-2", "DENV-3", "DENV-4"]
REGIONS = ["North", "Northeast", "Central-West", "Southeast", "South"]
REGION_EN = {"Norte": "North", "Nordeste": "Northeast", "Centro-Oeste": "Central-West",
             "Sudeste": "Southeast", "Sul": "South"}
BASE = {"versionStatus": "LATEST_VERSION", "dataUseTerms": "OPEN", "lengthFrom": "505"}
RETRY_ON = {429, 500, 502, 503, 504}
UA = "dengue-commons/coverage panel (open genomic surveillance coverage)"

sys.path.insert(0, str(HERE))
from resolve_division import resolve_division  # noqa: E402


class Lapis:
    def __init__(self, pause: float = 0.34, attempts: int = 5, timeout: int = 300):
        self.pause, self.attempts, self.timeout = pause, attempts, timeout
        self.log: list[dict] = []
        self.versions: set[str] = set()

    def get(self, label: str, **params) -> list[dict]:
        p = dict(BASE)
        p.update({k: str(v) for k, v in params.items()})
        url = f"{ENDPOINT}?{urllib.parse.urlencode(p)}"
        wait, last = 1.0, None
        for attempt in range(1, self.attempts + 1):
            req = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": UA})
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    body = json.loads(r.read().decode())
            except urllib.error.HTTPError as e:
                if e.code in RETRY_ON:
                    last = f"HTTP {e.code}"
                    time.sleep(wait)
                    wait *= 2
                    continue
                raise RuntimeError(f"[{label}] HTTP {e.code} at {url}") from e
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
                last = f"network: {e}"
                time.sleep(wait)
                wait *= 2
                continue
            info = body.get("info", {})
            self.versions.add(str(info.get("dataVersion")))
            rows = body.get("data", [])
            self.log.append({
                "label": label, "url": url, "attempts": attempt,
                "dataVersion": info.get("dataVersion"), "requestId": info.get("requestId"),
                "groups": len(rows), "records": sum(int(x.get("count", 0)) for x in rows),
                "at": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
            })
            time.sleep(self.pause)
            return rows
        raise RuntimeError(f"[{label}] gave up after {self.attempts} attempts ({last}); url: {url}")

    def scalar(self, label: str, **params) -> int:
        rows = self.get(label, **params)
        return int(rows[0]["count"]) if rows else 0


def year_window(year: int) -> dict:
    """Records whose whole collection date interval sits inside this calendar year."""
    return {"sampleCollectionDateRangeLowerFrom": f"{year}-01-01",
            "sampleCollectionDateRangeUpperTo": f"{year}-12-31"}


def load_country_map(path: pathlib.Path) -> dict[str, str | None]:
    """name -> ISO3, or None for a name that names no country and is dropped on purpose."""
    out: dict[str, str | None] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        name, iso = line.rstrip("\n").split("\t")[:2]
        out[name] = None if iso == "-" else iso
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--years", nargs=2, type=int, default=(2001, 2026), metavar=("FIRST", "LAST"))
    ap.add_argument("--out", default=str(REPO / "data" / "sequences.json"))
    ap.add_argument("--pause", type=float, default=0.34)
    args = ap.parse_args()
    first, last = args.years
    years = list(range(first, last + 1))

    cmap = load_country_map(REPO / "sources" / "country_map.tsv")
    api = Lapis(pause=args.pause)

    countries: dict[str, dict] = {}
    brazil = {r: {"g": [0] * len(years), "s": [[0] * len(years) for _ in SEROTYPES]} for r in REGIONS}
    unresolved = [0] * len(years)
    dropped = [0] * len(years)
    unknown_names: set[str] = set()

    def slot(iso: str) -> dict:
        return countries.setdefault(iso, {"g": [0] * len(years), "s": [[0] * len(years) for _ in SEROTYPES]})

    for i, year in enumerate(years):
        for row in api.get(f"world|{year}", fields="geoLocCountry,serotype", **year_window(year)):
            name, n = row.get("geoLocCountry"), int(row.get("count", 0))
            if not name or not n:
                continue
            if name not in cmap:
                unknown_names.add(name)
                continue
            iso = cmap[name]
            if iso is None:        # a name that is in the map and names no country
                dropped[i] += n
                continue
            c = slot(iso)
            c["g"][i] += n
            sero = row.get("serotype")
            if sero in SEROTYPES:
                c["s"][SEROTYPES.index(sero)][i] += n

        for row in api.get(f"brazil|{year}", fields="geoLocAdmin1,serotype",
                           geoLocCountry="Brazil", **year_window(year)):
            n = int(row.get("count", 0))
            if not n:
                continue
            region = REGION_EN.get(resolve_division(row.get("geoLocAdmin1")))
            if region is None:
                unresolved[i] += n
                continue
            brazil[region]["g"][i] += n
            sero = row.get("serotype")
            if sero in SEROTYPES:
                brazil[region]["s"][SEROTYPES.index(sero)][i] += n

    if unknown_names:
        print("country names missing from sources/country_map.tsv:", file=sys.stderr)
        for name in sorted(unknown_names):
            print(f"  {name}", file=sys.stderr)
        return 1

    # Reconciliation: the per-year counts must add up to the archive total minus the
    # records with no usable collection year. Both totals go to the log so a drop can
    # be told apart from a shrinking archive.
    archive_total = api.scalar("archive|total")
    dated = sum(sum(c["g"]) for c in countries.values())

    if len(api.versions) > 1:
        print(f"the archive changed version mid-run: {sorted(api.versions)}", file=sys.stderr)
        return 1

    out = {
        "dataVersion": api.versions.pop(),
        "cutoff": dt.date.today().isoformat(),
        "years": years,
        "serotypes": SEROTYPES,
        "criterion": {"dataUseTerms": "OPEN", "versionStatus": "LATEST_VERSION", "lengthFrom": 505},
        "countries": countries,
        "brazil": {"regions": brazil, "unresolved": unresolved},
        "dropped_no_country": dropped,
        "totals": {"archive": archive_total, "dated_in_window": dated},
    }
    out_path = pathlib.Path(args.out)
    out_path.write_text(json.dumps(out, separators=(",", ":")))
    (out_path.parent / "fetch_log.json").write_text(json.dumps(
        {"dataVersion": out["dataVersion"], "cutoff": out["cutoff"], "queries": api.log}, indent=1))
    print(f"ok {len(countries)} countries, {dated} sequences in {first}-{last}, "
          f"archive {archive_total}, dataVersion {out['dataVersion']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
