"""Pre-match probabilities and pairing StatsBomb matches with Football-Data odds rows.

A StatsBomb match and a Football-Data row describe the same game when they share the
league, the date and the final score, and their team names are similar. The two sources
spell teams differently ("Manchester United" vs "Man United"), so names are compared
after normalisation; date and score do most of the work.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from datetime import date, datetime
from difflib import SequenceMatcher

# Odds columns tried in order: market average first, then single bookmakers.
ODDS_COLUMNS = (
    ("AvgH", "AvgD", "AvgA"),
    ("BbAvH", "BbAvD", "BbAvA"),
    ("B365H", "B365D", "B365A"),
    ("PSH", "PSD", "PSA"),
    ("WHH", "WHD", "WHA"),
)

# Generic club words only. "City" and "United" are kept: they are what tells
# Manchester City from Manchester United.
_STOPWORDS = re.compile(
    r"\b(fc|afc|cf|sc|ac|as|ss|ssc|vfl|vfb|tsg|sv|ogc|rc|ud|cd|sd|rcd|club|de|calcio)\b"
)
_ABBREVIATIONS = ((r"\bman\b", "manchester"), (r"\butd\b", "united"), (r"\bnottm\b", "nottingham"))


def implied_probabilities(home: float, draw: float, away: float) -> tuple[float, float, float]:
    """Convert decimal odds to probabilities that sum to 1 (bookmaker margin removed).

    Raises ValueError if any odd is not greater than 1.
    """
    odds = (home, draw, away)
    if any(o <= 1.0 for o in odds):
        raise ValueError(f"decimal odds must be > 1, got {odds}")
    inv = [1.0 / o for o in odds]
    total = sum(inv)
    return tuple(x / total for x in inv)  # type: ignore[return-value]


def probabilities_from_row(row: dict) -> tuple[float, float, float] | None:
    """Return (home, draw, away) probabilities from the first usable odds columns, or None."""
    for h, d, a in ODDS_COLUMNS:
        try:
            return implied_probabilities(float(row[h]), float(row[d]), float(row[a]))
        except (KeyError, ValueError, TypeError):
            continue
    return None


def normalize_name(name: str) -> str:
    """Lower-case, strip accents and common club words, keep letters only."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = s.replace("munchen", "munich").replace("monchengladbach", "mgladbach")
    for pattern, full in _ABBREVIATIONS:
        s = re.sub(pattern, full, s)
    s = _STOPWORDS.sub(" ", s)
    return re.sub(r"[^a-z]", "", s)


def name_similarity(a: str, b: str) -> float:
    """Similarity in [0, 1]; 1 when one normalised name contains the other."""
    a, b = normalize_name(a), normalize_name(b)
    if not a or not b:
        return 0.0
    if a in b or b in a:
        return 1.0
    return SequenceMatcher(None, a, b).ratio()


def parse_fd_date(text: str) -> date | None:
    """Parse Football-Data dates, which use dd/mm/yy or dd/mm/yyyy."""
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(text.strip(), fmt).date()
        except ValueError:
            pass
    return None


@dataclass(frozen=True)
class Match:
    """One league match with its result and pre-match probabilities.

    Invariants (checked on construction):
      * goals are non-negative integers;
      * each probability is in (0, 1) and the three sum to 1 (within 1e-9).
    """

    match_id: int
    league: str
    date: date
    home: str
    away: str
    home_goals: int
    away_goals: int
    p_home: float
    p_draw: float
    p_away: float

    def __post_init__(self) -> None:
        if self.home_goals < 0 or self.away_goals < 0:
            raise ValueError("goals must be non-negative")
        probs = (self.p_home, self.p_draw, self.p_away)
        if any(not 0.0 < p < 1.0 for p in probs):
            raise ValueError(f"probabilities must be in (0, 1): {probs}")
        if abs(sum(probs) - 1.0) > 1e-9:
            raise ValueError(f"probabilities must sum to 1: {probs}")

    @property
    def winner(self) -> str | None:
        """Name of the winning team, or None for a draw."""
        if self.home_goals == self.away_goals:
            return None
        return self.home if self.home_goals > self.away_goals else self.away

    @property
    def underdog(self) -> str:
        """The team the market rated less likely to win (away on an exact tie)."""
        return self.home if self.p_home < self.p_away else self.away

    @property
    def winner_probability(self) -> float | None:
        """Pre-match win probability of the team that won, or None for a draw."""
        if self.winner is None:
            return None
        return self.p_home if self.winner == self.home else self.p_away

    def is_upset(self, threshold: float = 0.30) -> bool:
        """True when a team whose pre-match win probability was <= threshold won."""
        wp = self.winner_probability
        return wp is not None and wp <= threshold

    def label(self) -> str:
        return f"{self.date} {self.home} {self.home_goals}-{self.away_goals} {self.away}"


def index_by_date(fd_rows: list[dict]) -> dict[date, list[dict]]:
    """Group Football-Data rows by match date: O(m) once, then O(1) lookup per date."""
    index: dict[date, list[dict]] = {}
    for row in fd_rows:
        d = parse_fd_date(row.get("Date", ""))
        if d is not None:
            index.setdefault(d, []).append(row)
    return index


def find_odds_row(sb_match: dict, by_date: dict[date, list[dict]], min_score: float = 1.0) -> dict | None:
    """Return the Football-Data row for a StatsBomb match, or None.

    A candidate must have the same date and final score; among those, the row with the
    highest combined home+away name similarity wins if that sum is >= ``min_score``.
    """
    d = datetime.strptime(sb_match["match_date"], "%Y-%m-%d").date()
    home = sb_match["home_team"]["home_team_name"]
    away = sb_match["away_team"]["away_team_name"]
    best, best_score = None, -1.0
    for row in by_date.get(d, []):
        try:
            same_score = (int(row["FTHG"]), int(row["FTAG"])) == (sb_match["home_score"], sb_match["away_score"])
        except (KeyError, ValueError):
            continue
        if not same_score:
            continue
        score = name_similarity(home, row["HomeTeam"]) + name_similarity(away, row["AwayTeam"])
        if score > best_score:
            best, best_score = row, score
    return best if best_score >= min_score else None


def match_league(league_key: str, sb_matches: list[dict], fd_rows: list[dict]) -> tuple[list[Match], list[dict]]:
    """Pair every StatsBomb match with its odds row.

    Returns (matched Match objects, StatsBomb matches that found no usable odds row).
    """
    by_date = index_by_date(fd_rows)
    matched: list[Match] = []
    unmatched: list[dict] = []
    for m in sb_matches:
        row = find_odds_row(m, by_date)
        probs = probabilities_from_row(row) if row else None
        if probs is None:
            unmatched.append(m)
            continue
        matched.append(
            Match(
                match_id=m["match_id"],
                league=league_key,
                date=datetime.strptime(m["match_date"], "%Y-%m-%d").date(),
                home=m["home_team"]["home_team_name"],
                away=m["away_team"]["away_team_name"],
                home_goals=m["home_score"],
                away_goals=m["away_score"],
                p_home=probs[0],
                p_draw=probs[1],
                p_away=probs[2],
            )
        )
    return matched, unmatched
