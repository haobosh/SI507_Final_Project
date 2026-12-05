# Pass networks in football upsets (SI 507 capstone)

Find league matches the betting underdog won, and explore how each team's passing
network looked and changed during the match. See `SPEC.md` for what the system
claims, its data contract and its design decisions.

## Install (Python 3.11+)
```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

## Get the data
The data is downloaded on first use and cached in `data/raw/`. About 1 MB for match lists
and odds, plus about 3–4 MB for each match whose events you open.
```
python -m passnet.load                   # match lists + odds, prints record counts
python -m passnet.load --match 3754141   # also downloads and parses one match's events
```
On Windows consoles that do not use UTF-8, run `python -X utf8 -m passnet.load` so
accented player names print correctly.

## Run the tests
```
pytest
```
`tests/test_real_data.py` runs only after `python -m passnet.load --match 3754141` has
downloaded that match. Every other test works offline.

## Season metrics
`data/metrics/team_metrics.csv` is included, so the Season patterns view works right
away. To rebuild it from the source data (downloads about 480 event files, 1–2 minutes;
keeps only a compact ~14 KB copy of each in `data/compact/`):
```
python -m passnet.season
```

## Style matchups
`data/metrics/matchups.csv` and `data/metrics/team_match_styles.csv` are included, so the
Style matchups view works right away. To rebuild them (first run downloads all 1,517
matches, about 10 minutes; keeps about 21 MB in `data/compact/`):
```
python -m passnet.style
```

## Benchmarks
```
python scripts/benchmark_windows.py    # one match
python scripts/benchmark_season.py     # every cached match (run passnet.season first)
```

## Start the interface
```
streamlit run app.py
```
This opens http://localhost:8501 in the browser. The first start downloads the match lists
and odds; each match's events download the first time you open that match. The sidebar
switches between five views:
1. **Upset finder:** filter upsets by league, team and the winner's pre-match chance;
   select a row to open it in the other views.
2. **Match network:** both teams' pass networks animated over a sliding window (▶ Play
   or drag the slider), plus passes over time with goals and substitutions marked.
3. **Players & links:** for any stretch of a match, compare the two teams, rank players by
   passes made vs. betweenness, and list the strongest (and one-way) passing links.
4. **Season patterns:** compare underdogs that won with underdogs that lost across 478
   matches, for the whole match or before the first goal.
5. **Style matchups:** test whether the two teams' pre-match passing and pressing styles
   explain how far results landed from the odds, explore any pairing, and see a style
   map of all 80 teams.

## Layout
- `app.py`: the Streamlit interface.
- `passnet/`: the package. `sources` (download), `matching` (odds and joining),
  `events` (parsing), `network` (PassNetwork), `windows`, `algorithms`, `catalog`,
  `analysis` (tables for the views), `viz` (Plotly figures), `season` (season-scale
  metrics and permutation tests), `style` (style features, leave-one-out profiles,
  matchup test), `load` (CLI).
- `data/metrics/`: the precomputed season metrics.
- `tests/`: the pytest suite.
- `scripts/`: the benchmark.
- `data_check/`: the first data-coverage check, kept for the record.
