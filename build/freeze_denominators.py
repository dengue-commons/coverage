"""Freeze the denominators and the Brazilian serotype mask into sources/denominators.json.

Run this on the author's machine after the analysis engine rebuilds the full panel, that is when
OpenDengue publishes a release, when the SINAN series is read again from TabNet, or when a
denominator rule changes. The weekly job in CI never runs it: it has no access to those sources
and must not recompute a denominator.

The input is the panel the engine produces, data/panel.json, built by build/build_panel_data.py
from the analysis tree. What is kept is the country grid, the case series, and the serotype mask;
sequence counts are dropped, because those are refetched every week.

    python3 build/freeze_denominators.py
    python3 build/freeze_denominators.py --panel /path/to/panel.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent

ABOUT = (
    "Denominators and the Brazilian serotype mask for the coverage panel, frozen from the analysis "
    "tree that produces the manuscript's tables. These layers do not change weekly: OpenDengue "
    "V1.3 covers reported cases to 2024 (the WHO layer in data/who_cases.json carries 2025-2026), "
    "and the SINAN series by macroregion was read from DATASUS TabNet. The weekly job rebuilds "
    "only the open-sequence counts; to move a denominator, rerun the analysis engine and "
    "regenerate this file with build/freeze_denominators.py."
)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--panel", default=str(REPO / "data" / "panel.json"))
    ap.add_argument("--out", default=str(REPO / "sources" / "denominators.json"))
    args = ap.parse_args()

    d = json.loads(pathlib.Path(args.panel).read_text())
    missing = {"years", "serotypes", "countries", "brazil"} - set(d)
    if missing:
        print(f"not a panel file: missing {', '.join(sorted(missing))}", file=sys.stderr)
        return 1

    out = {
        "about": ABOUT,
        "built": dt.date.today().isoformat(),
        "from": f"data/panel.json, dataVersion {d.get('dataVersion')}, cutoff {d.get('cutoff')}",
        "years": d["years"],
        "serotypes": d["serotypes"],
        "countries": {k: {"n": v["n"], "c": v["c"]} for k, v in d["countries"].items()},
        "brazil": {
            "years": d["brazil"]["years"],
            "cases": {r: v["c"] for r, v in d["brazil"]["regions"].items()},
            "circ": d["brazil"]["circ"],
            "circ_source": d["brazil"]["circ_source"],
        },
    }
    pathlib.Path(args.out).write_text(json.dumps(out, separators=(",", ":")))
    print(f"ok {len(out['countries'])} countries, {out['years'][0]}-{out['years'][-1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
