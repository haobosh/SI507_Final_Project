"""Download and cache the two raw data sources.

StatsBomb Open Data (https://github.com/statsbomb/open-data) gives match lists and
per-match event files as JSON. Football-Data (https://www.football-data.co.uk/data.php)
gives one CSV per league season with results and pre-match betting odds.

Every file is downloaded once into a cache folder (default ``data/raw``) and read from
disk afterwards, so the project works offline after the first run.
"""
from __future__ import annotations

import csv
import io
import json
import os
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

SB_BASE = "https://raw.githubusercontent.com/statsbomb/open-data/master/data"
FD_BASE = "https://www.football-data.co.uk/mmz4281"
DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"


@dataclass(frozen=True)
class League:
    """One league season that both sources cover in full.

    Invariant: ``sb_competition_id``/``sb_season_id`` name a StatsBomb match list and
    ``fd_code``/``fd_season`` name the Football-Data CSV for the same league season.
    """

    key: str
    name: str
    sb_competition_id: int
    sb_season_id: int
    fd_code: str
    fd_season: str


LEAGUES: dict[str, League] = {
    lg.key: lg
    for lg in (
        League("EPL1516", "Premier League 2015/16", 2, 27, "E0", "1516"),
        League("LIGA1516", "La Liga 2015/16", 11, 27, "SP1", "1516"),
        League("SERIEA1516", "Serie A 2015/16", 12, 27, "I1", "1516"),
        League("LIGUE11516", "Ligue 1 2015/16", 7, 27, "F1", "1516"),
    )
}


def fetch(url: str, dest: Path, force: bool = False, retries: int = 4) -> Path:
    """Download ``url`` to ``dest`` unless it is already cached; return ``dest``.

    Network errors (connection resets, timeouts) are retried up to ``retries`` times with
    growing pauses; an HTTP 404 is not retried. The file is written to a temporary name
    first and renamed, so an interrupted download never leaves a truncated file that later
    reads would trust.
    """
    dest = Path(dest)
    if dest.exists() and not force:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    req = urllib.request.Request(url, headers={"User-Agent": "passnet-si507/1.0"})
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            break
        except urllib.error.HTTPError as e:
            if e.code == 404 or attempt == retries:
                raise
        except (urllib.error.URLError, ConnectionError, TimeoutError, OSError):
            if attempt == retries:
                raise
        time.sleep(1.5 * 2 ** attempt)
    tmp = dest.with_suffix(dest.suffix + ".part")
    tmp.write_bytes(data)
    os.replace(tmp, dest)
    return dest


def load_sb_matches(league: League, data_dir: Path = DEFAULT_DATA_DIR) -> list[dict]:
    """Return the StatsBomb match list (list of match dicts) for ``league``."""
    rel = f"matches/{league.sb_competition_id}/{league.sb_season_id}.json"
    path = fetch(f"{SB_BASE}/{rel}", Path(data_dir) / "statsbomb" / rel)
    return json.loads(path.read_text(encoding="utf-8"))


def load_fd_rows(league: League, data_dir: Path = DEFAULT_DATA_DIR) -> list[dict]:
    """Return the Football-Data CSV rows (dicts keyed by column name) for ``league``.

    The CSVs are Latin-1 encoded; blank trailing rows are dropped.
    """
    rel = f"{league.fd_season}/{league.fd_code}.csv"
    path = fetch(f"{FD_BASE}/{rel}", Path(data_dir) / "football_data" / rel)
    text = path.read_bytes().decode("latin-1")
    return [r for r in csv.DictReader(io.StringIO(text)) if r.get("Date")]


def load_events(match_id: int, data_dir: Path = DEFAULT_DATA_DIR) -> list[dict]:
    """Return the raw StatsBomb event list for one match (downloaded on first use)."""
    rel = f"events/{match_id}.json"
    path = fetch(f"{SB_BASE}/{rel}", Path(data_dir) / "statsbomb" / rel)
    return json.loads(path.read_text(encoding="utf-8"))
