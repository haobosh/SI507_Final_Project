"""UpsetCatalog: every matched league match, with filters for finding upsets."""
from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from .matching import Match, match_league
from .sources import DEFAULT_DATA_DIR, LEAGUES, load_fd_rows, load_sb_matches


class UpsetCatalog:
    """The matches available for analysis.

    Invariants: match ids are unique; matches are kept sorted by (date, match_id).
    """

    def __init__(self, matches: Iterable[Match]) -> None:
        self._matches = sorted(matches, key=lambda m: (m.date, m.match_id))
        self._by_id = {m.match_id: m for m in self._matches}
        if len(self._by_id) != len(self._matches):
            raise ValueError("duplicate match ids")

    @classmethod
    def build(cls, data_dir: Path = DEFAULT_DATA_DIR,
              league_keys: Iterable[str] | None = None) -> tuple["UpsetCatalog", dict[str, dict[str, int]]]:
        """Download (if needed) and match every league; return the catalog and per-league counts."""
        matches: list[Match] = []
        report: dict[str, dict[str, int]] = {}
        for key in league_keys or LEAGUES:
            league = LEAGUES[key]
            sb = load_sb_matches(league, data_dir)
            fd = load_fd_rows(league, data_dir)
            matched, unmatched = match_league(key, sb, fd)
            matches.extend(matched)
            report[key] = {"statsbomb": len(sb), "odds_rows": len(fd),
                           "matched": len(matched), "unmatched": len(unmatched)}
        return cls(matches), report

    def __len__(self) -> int:
        return len(self._matches)

    def __iter__(self):
        return iter(self._matches)

    def get(self, match_id: int) -> Match:
        """The match with this StatsBomb id (KeyError if absent). O(1)."""
        return self._by_id[match_id]

    def upsets(self, threshold: float = 0.30, league: str | None = None,
               team: str | None = None) -> list[Match]:
        """Upsets (winner's pre-match probability <= threshold), biggest surprise first.

        ``team`` keeps matches where that team played (case-insensitive substring).
        """
        out = [
            m for m in self._matches
            if m.is_upset(threshold)
            and (league is None or m.league == league)
            and (team is None or team.lower() in m.home.lower() or team.lower() in m.away.lower())
        ]
        return sorted(out, key=lambda m: (m.winner_probability, m.date, m.match_id))
