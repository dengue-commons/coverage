# Dengue genomic surveillance coverage

Open dengue virus sequences per country and year, against a minimum of 93 open sequences a year for each
circulating serotype. Fifty-nine is the smallest random sample that detects a lineage at 5%
prevalence with 95% confidence; measured clustering in real sampling costs a factor of 1.57 at the
median, which puts the floor at 93. Brazil is shown by macroregion and serotype.

**Draft, version 0.4.** Map states revised on 9 October 2026; floor raised from 59 to 93 on 15 October 2026; sequence counts refreshed weekly from 4 December 2026. Methods, the derivation of the target and the
full data are in: Bermann T, et al. *Open genomic surveillance of dengue virus against reported and
modeled burden, worldwide, 2001–2026.* In preparation.

Live page: https://dengue-commons.github.io/coverage/

## Data

| layer | source | years |
|---|---|---|
| open sequences (≥505 bp) | [Pathoplexus](https://pathoplexus.org) open data, LAPIS API, refetched every Monday | 2001–2026 |
| reported cases | [OpenDengue](https://opendengue.org) National extract V1.3 (Clarke et al. 2024, Sci Data 11:296) | 2001–2024 |
| reported cases | WHO Global Dengue Surveillance, xMart public API | 2025–2026 |
| cases and serotyping, Brazil | SINAN, Ministry of Health of Brazil, via DATASUS TabNet | 2001–2026 |
| Brazil macroregions | IBGE malhas API | static |
| world map | Natural Earth, public domain | static |

The map has three states, and serotype circulation never comes from the sequences themselves. Where
no serotype reached 93, the place falls short whatever circulated and is colored by its
most-sequenced serotype. Where one did and no case typing is available, the cell is light green: the other
serotypes cannot be judged. Where case typing exists (Brazil from 2014 on, a serotype circulates in a
region when SINAN reports at least 10 typed cases of it and at least 1% of the typed cases there),
each circulating serotype must reach 93.

## Licence

- Code: MIT (`LICENSE`).
- Our derived data and text: CC BY 4.0 (`LICENSE-data`).
- `data/who_cases.json` is an adaptation of WHO data and keeps the WHO licence, CC BY-NC-SA 3.0 IGO
  (`data/who_cases.LICENSE.txt`).
- OpenDengue counts: CC BY 4.0, from OpenDengue; changes were made (aggregated by country and year).

## Links and data files

The page opens on a given year and country with `?year=2025&country=BRA` (ISO 3166-1 alpha-3).

`data/panel.json` holds, per country and per Brazilian region: `n` name, `g` open sequences per year,
`c` reported cases per year, `s` open sequences per year for DENV-1 to DENV-4. `data/who_cases.json`
holds WHO cases per country for 2025 and 2026 (`c`, and `until`, the start of the last reported
period). The CSV behind the "Download CSV" button is built from these files in the browser.

## How it updates

One layer moves by itself, the open archive, and it is the only one the scheduled job touches.
`.github/workflows/weekly.yml` runs every Monday at 06:00 UTC, and by hand from the Actions tab:

1. `build/fetch_sequences.py` queries the Pathoplexus LAPIS API, public and without credentials,
   for open records of at least 505 bp whose collection date interval sits inside one calendar
   year, by country and serotype, and for Brazil by admin1 resolved to macroregion
   (`build/resolve_division.py`, the same cascade the analysis uses). It writes `data/sequences.json`
   and the query log, with the request id of every call, to `data/fetch_log.json`.
2. `build/build_who_cases.py` refetches reported cases for 2025 and 2026 from the WHO xMart API.
   If WHO does not answer, the run goes on with last week's file.
3. `build/build_panel.py` joins those counts to the frozen denominators in
   `sources/denominators.json` and writes `data/panel.json`.
4. `build/checks.py` decides whether the week goes live: schema, archive size within −1% and ×2,
   no country losing sequences, the country grid intact, Brazil's macroregions adding up to the
   country total, and unresolved Brazilian divisions not rising. Nothing is committed unless it
   exits zero; on failure the page keeps the last good data, `data/status.json` records the
   failure, the header says so, and an issue is opened.

The denominators do not move weekly and CI cannot rebuild them: reported cases to 2024 come from
an OpenDengue release, and the Brazilian series and serotype mask are read from DATASUS TabNet by
hand. They live frozen in `sources/denominators.json`, regenerated on the author's machine with
`build/freeze_denominators.py` after the analysis engine runs. `sources/country_map.tsv` maps the
archive's free-text country names to ISO3; a name that is not in it stops the run rather than
dropping a country quietly, and the fix is to add the line.

Because the sequence layer is refreshed and the manuscript's figures are frozen at the 7 October
2026 cut, the page and the paper will drift apart. The header always names the date and archive
version the page is showing.

## Running locally

```bash
python3 -m http.server 8000
```

and open http://localhost:8000/. The page reads the JSON files in `data/`. The scripts in `build/`
are the ones that produced them, and every one of them runs from the repository root with no
arguments. `build/build_panel_data.py` is the exception: it is the author's path from the full
analysis tree, used when a denominator changes.
