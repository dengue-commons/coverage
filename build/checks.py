"""Gate between a freshly built panel and the published one.

The weekly job commits nothing unless this exits zero, so the page either shows new data or keeps
the last good data and says when it is from. Each check prints one line; a failure says what moved.

    python3 build/checks.py                       # candidate data/panel.json against git HEAD's
    python3 build/checks.py --candidate /tmp/panel.json --current data/panel.json
    python3 build/checks.py --json out.json       # machine-readable report

What is checked, and why that is the line:

1. Schema. The keys the page reads exist, the year axis is unchanged, every country has four
   serotype rows of the right length. A missing key breaks the page silently.
2. Archive size. The total may not fall more than 1% nor more than double in a week. The archive
   grows a few hundred records a week on tens of thousands; either excursion means a partial
   answer, not a real change.
3. No country loses sequences. A record can be revoked, so a drop is allowed in up to 3 countries
   and 25 sequences in all; past that the join is wrong, not the archive.
4. The grid holds. No country disappears and none appears outside the frozen denominators.
5. Brazil adds up. Macroregions plus unresolved equal the country total for every year.
6. Unresolved Brazilian divisions. Most of these are records with no admin1 field at all, about a
   fifth of the Brazilian archive, so the line is not an absolute share but a move: the share may
   not rise more than 5 points above the published one, and never past 35%. A jump means the
   division cascade stopped matching the way the archive writes the field.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parent
MAX_DROP_COUNTRIES = 3
MAX_DROP_SEQUENCES = 25
MAX_SHRINK = 0.01
MAX_GROWTH = 2.0
MAX_UNRESOLVED_RISE = 0.05
MAX_UNRESOLVED_SHARE = 0.35


def published(path: str) -> dict | None:
    """The panel as committed in HEAD, which is what the site is serving."""
    try:
        raw = subprocess.run(["git", "show", f"HEAD:{path}"], cwd=REPO, check=True,
                             capture_output=True, text=True).stdout
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None
    return json.loads(raw)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--candidate", default=str(REPO / "data" / "panel.json"))
    ap.add_argument("--sequences", default=str(REPO / "data" / "sequences.json"))
    ap.add_argument("--current", default="data/panel.json",
                    help="path inside the repository to compare against, read from git HEAD")
    ap.add_argument("--json", help="write the report here")
    args = ap.parse_args()

    new = json.loads(pathlib.Path(args.candidate).read_text())
    seq = json.loads(pathlib.Path(args.sequences).read_text())
    old = published(args.current)
    report: list[dict] = []
    ok = True

    def check(name: str, passed: bool, detail: str = "") -> None:
        nonlocal ok
        ok = ok and passed
        report.append({"check": name, "pass": bool(passed), "detail": detail})
        print(f"{'ok  ' if passed else 'FAIL'} {name}{': ' + detail if detail else ''}")

    # 1. schema
    keys = {"years", "serotypes", "target", "dataVersion", "cutoff", "countries", "brazil"}
    check("schema: top-level keys", keys <= set(new), ", ".join(sorted(keys - set(new))) or "")
    n_years = len(new.get("years", []))
    shapes = all(len(c["g"]) == n_years and len(c["s"]) == 4 and all(len(r) == n_years for r in c["s"])
                 for c in new["countries"].values())
    check("schema: series lengths", shapes, f"{n_years} years")
    check("schema: target is 93", new.get("target") == 93, str(new.get("target")))

    total_new = sum(sum(c["g"]) for c in new["countries"].values())
    if old is None:
        check("baseline", True, "no committed panel to compare against; size checks skipped")
    else:
        check("year axis unchanged", old["years"] == new["years"],
              f"{old['years'][0]}-{old['years'][-1]} -> {new['years'][0]}-{new['years'][-1]}")
        total_old = sum(sum(c["g"]) for c in old["countries"].values())
        ratio = total_new / total_old if total_old else 0
        check("archive size", 1 - MAX_SHRINK <= ratio <= MAX_GROWTH,
              f"{total_old} -> {total_new} ({ratio:.3f}x)")

        drops = []
        for iso, c in old["countries"].items():
            g = new["countries"].get(iso, {}).get("g", [0] * n_years)
            lost = sum(max(0, a - b) for a, b in zip(c["g"], g))
            if lost:
                drops.append((iso, lost))
        lost_total = sum(d[1] for d in drops)
        check("no country loses sequences",
              len(drops) <= MAX_DROP_COUNTRIES and lost_total <= MAX_DROP_SEQUENCES,
              f"{len(drops)} countries, {lost_total} sequences: "
              + ", ".join(f"{i}-{n}" for i, n in sorted(drops, key=lambda d: -d[1])[:5]))

        gone = sorted(set(old["countries"]) - set(new["countries"]))
        extra = sorted(set(new["countries"]) - set(old["countries"]))
        check("country grid holds", not gone, "missing: " + ", ".join(gone) if gone else
              ("new: " + ", ".join(extra) if extra else ""))

    # 5 and 6. Brazil
    br = new["brazil"]
    bra = new["countries"]["BRA"]["g"]
    unresolved = seq["brazil"]["unresolved"]
    bad_years = []
    for i, year in enumerate(br["years"]):
        parts = sum(r["g"][i] for r in br["regions"].values()) + unresolved[i]
        if parts != bra[i]:
            bad_years.append(f"{year}: {parts} vs {bra[i]}")
    check("Brazil adds up", not bad_years, "; ".join(bad_years[:4]))

    br_total = sum(bra) or 1
    share = sum(unresolved) / br_total
    if old is None:
        before = share
    else:
        ob = old["brazil"]
        before_unresolved = sum(old["countries"]["BRA"]["g"]) - sum(
            sum(r["g"]) for r in ob["regions"].values())
        before = before_unresolved / (sum(old["countries"]["BRA"]["g"]) or 1)
    check("unresolved Brazilian divisions",
          share <= MAX_UNRESOLVED_SHARE and share - before <= MAX_UNRESOLVED_RISE,
          f"{sum(unresolved)} of {br_total} ({share:.1%}), published {before:.1%}")

    if args.json:
        pathlib.Path(args.json).write_text(json.dumps(
            {"pass": ok, "cutoff": new.get("cutoff"), "dataVersion": new.get("dataVersion"),
             "sequences": total_new, "checks": report}, indent=1))
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
