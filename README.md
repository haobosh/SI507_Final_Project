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

## Benchmark
```
python scripts/benchmark_windows.py
```

## Interface
*(planned)* `streamlit run app.py`

## Layout
- `passnet/`: the package. `sources` (download), `matching` (odds and joining),
  `events` (parsing), `network` (PassNetwork), `windows`, `algorithms`, `catalog`, `load` (CLI).
- `tests/`: the pytest suite.
- `scripts/`: the benchmark.
- `data_check/`: the first data-coverage check, kept for the record.
