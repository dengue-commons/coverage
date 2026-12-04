"""Assemble data/panel.json from the frozen denominators and this week's sequence counts.

    sources/denominators.json   reported cases, the country grid and the SINAN serotype
                                mask, frozen from the analysis tree (build/freeze_denominators.py)
    data/sequences.json         open sequence counts, refetched weekly (build/fetch_sequences.py)

Writes the same file build_panel_data.py used to write from the author's analysis tree, with the
same data dictionary: per country n = name, g = open sequences per year, c = reported cases per
year, s = open sequences per year for DENV-1 to DENV-4; brazil.circ[region][serotype][year] is
true, false or null.

The floor the map is colored by stays 93: 59 is the simple random sampling value and 93 applies
the median design effect of 1.57 measured by resampling (manuscript, Appendix Table A7).

    python3 build/build_panel.py
    python3 build/build_panel.py --out /tmp/panel.json
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
TARGET = 93


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--denominators", default=str(REPO / "sources" / "denominators.json"))
    ap.add_argument("--sequences", default=str(REPO / "data" / "sequences.json"))
    ap.add_argument("--out", default=str(REPO / "data" / "panel.json"))
    args = ap.parse_args()

    den = json.loads(pathlib.Path(args.denominators).read_text())
    seq = json.loads(pathlib.Path(args.sequences).read_text())

    years = den["years"]
    if seq["years"] != years:
        print(f"year axes differ: denominators {years[0]}-{years[-1]}, "
              f"sequences {seq['years'][0]}-{seq['years'][-1]}", file=sys.stderr)
        return 1
    serotypes = den["serotypes"]
    zero = [0] * len(years)

    unknown = [iso for iso in seq["countries"] if iso not in den["countries"]]
    if unknown:
        print("sequences for countries outside the frozen grid: " + ", ".join(sorted(unknown)),
              file=sys.stderr)
        print("the grid comes from the denominators; rerun build/freeze_denominators.py",
              file=sys.stderr)
        return 1

    countries = {}
    for iso, d in den["countries"].items():
        s = seq["countries"].get(iso)
        countries[iso] = {
            "n": d["n"],
            "g": s["g"] if s else list(zero),
            "c": d["c"],
            "s": s["s"] if s else [list(zero) for _ in serotypes],
        }

    brazil = {
        "years": den["brazil"]["years"],
        "regions": {r: {"g": seq["brazil"]["regions"][r]["g"],
                        "c": den["brazil"]["cases"][r],
                        "s": seq["brazil"]["regions"][r]["s"]}
                    for r in den["brazil"]["cases"]},
        "circ": den["brazil"]["circ"],
        "circ_source": den["brazil"]["circ_source"],
    }

    out = {
        "years": years,
        "serotypes": serotypes,
        "target": TARGET,
        "dataVersion": seq["dataVersion"],
        "cutoff": seq["cutoff"],
        "countries": countries,
        "brazil": brazil,
    }
    pathlib.Path(args.out).write_text(json.dumps(out, separators=(",", ":")))
    total = sum(sum(c["g"]) for c in countries.values())
    print(f"ok {len(countries)} countries, {total} open sequences, cutoff {out['cutoff']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
