"""Passing and pressing style, team profiles, and style matchups against the odds.

Question: do the *styles* of the two teams, known before kick-off, explain how far the
result landed from what the betting market expected?

* **Style of a team in a match** (``team_style``): how it passed (direction, length, where
  on the pitch, how much of the ball), how its pass network was shaped, how high it pressed.
* **Pre-match profile** (``ProfileIndex``): a team's average style over its *other* matches
  in the same season (leave-one-out). Using the match itself would be circular: a team
  that takes the lead sits back, so its in-match style partly reflects the result.
* **Residual** (``points_residual``): the underdog's actual points minus the points the
  odds expected (3 * p_win + 1 * p_draw).
* **Matchup test** (``interaction_test``): split underdogs by one style feature and
  favourites by another at the median, and ask whether the residual depends on the
  *combination* beyond each feature alone (difference-in-differences), with a
  permutation p-value.

Primary hypothesis (fixed before looking at results): underdogs that pass forward more
(``forward_share``) do better than the odds expect against favourites that pass sideways
more (``lateral_share``). Secondary: the same underdogs against favourites that press high
(``press_high_per_min``).

Usage:
    python -m passnet.style      # first run downloads all 1,517 matches (~10 min)
"""
from __future__ import annotations

import argparse
import csv
import math
import random
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from .algorithms import betweenness
from .catalog import UpsetCatalog
from .events import MatchEvents
from .matching import Match
from .network import PassNetwork

METRICS_DIR = Path(__file__).resolve().parent.parent / "data" / "metrics"
STYLE_CSV = METRICS_DIR / "team_match_styles.csv"
MATCHUP_CSV = METRICS_DIR / "matchups.csv"
LONG_PASS_YARDS = 30.0

STYLE_FIELDS = ("pass_share", "forward_share", "lateral_share", "backward_share", "progression",
                "long_share", "own_half_share", "press_high_per_min", "top3_share",
                "max_betweenness", "reciprocity")
STYLE_HELP = {
    "pass_share": "share of the match's completed passes (how much of the ball)",
    "forward_share": "passes going forward (within 45° of straight at goal)",
    "lateral_share": "passes going sideways (more across than forward or back)",
    "backward_share": "passes going backward",
    "progression": "average yards gained towards goal per pass",
    "long_share": f"passes of {LONG_PASS_YARDS:.0f}+ yards",
    "own_half_share": "passes made from the team's own half",
    "press_high_per_min": "pressing actions in the opponent's half per minute",
    "top3_share": "passes made by the three busiest passers",
    "max_betweenness": "betweenness of the most central passer",
    "reciprocity": "share of passing links that also go the other way",
}
PRIMARY = ("forward_share", "lateral_share")
SECONDARY = ("forward_share", "press_high_per_min")


# ---------------------------------------------------------------- style of one team in one match
def direction(dx: float, dy: float) -> str:
    """'forward', 'backward' or 'lateral' for a pass moving (dx, dy).

    Forward/backward: within 45° of straight towards/away from the opponent's goal
    (|dx| >= |dy|); the exact 45° line counts as forward/backward. Everything else, and a
    zero-length pass, is lateral.
    """
    if dx > 0 and dx >= abs(dy):
        return "forward"
    if dx < 0 and -dx >= abs(dy):
        return "backward"
    return "lateral"


def team_style(ev: MatchEvents, team: str) -> dict[str, float]:
    """The STYLE_FIELDS of ``team`` over the whole match.

    Direction, length and half shares use only passes with both locations; the network
    measures use every completed pass.
    """
    own = ev.passes_for(team)
    located = [p for p in own if p.start is not None and p.end is not None]
    dirs = {"forward": 0, "lateral": 0, "backward": 0}
    prog = long_n = own_half = 0.0
    for p in located:
        dx, dy = p.end[0] - p.start[0], p.end[1] - p.start[1]
        dirs[direction(dx, dy)] += 1
        prog += dx
        long_n += math.hypot(dx, dy) >= LONG_PASS_YARDS
        own_half += p.start[0] < 60
    n = len(located)
    both = len(ev.passes)
    net = PassNetwork.from_passes(team, own)
    made = sorted((net.out_strength(x) for x in net.nodes()), reverse=True)
    bc = betweenness(net) if net.total_weight else {}
    edges = net.edge_map()
    minutes = ev.end_time / 60 if ev.end_time else 0.0
    high = sum(1 for pr in ev.pressures if pr.team == team and pr.x >= 60)
    return {
        "pass_share": len(own) / both if both else 0.0,
        "forward_share": dirs["forward"] / n if n else 0.0,
        "lateral_share": dirs["lateral"] / n if n else 0.0,
        "backward_share": dirs["backward"] / n if n else 0.0,
        "progression": prog / n if n else 0.0,
        "long_share": long_n / n if n else 0.0,
        "own_half_share": own_half / n if n else 0.0,
        "press_high_per_min": high / minutes if minutes else 0.0,
        "top3_share": sum(made[:3]) / net.total_weight if net.total_weight else 0.0,
        "max_betweenness": max(bc.values()) if bc else 0.0,
        "reciprocity": (sum(1 for (a, b) in edges if (b, a) in edges) / len(edges)) if edges else 0.0,
    }


# ---------------------------------------------------------------- leave-one-out profiles
class ProfileIndex:
    """Leave-one-out season profiles.

    Stores, per (league, team), the running sum of each style field and the match count.
    ``profile(league, team, match_id)`` is the mean over that team's *other* matches:
    (sum - this match) / (count - 1), O(F) per lookup for F fields, instead of re-averaging
    the team's ~37 other matches each time (O(n F)).

    Invariants: every (league, team, match_id) is added at most once; ``count`` equals the
    number of matches added for that team.
    """

    def __init__(self, fields: Sequence[str] = STYLE_FIELDS) -> None:
        self.fields = tuple(fields)
        self._sum: dict[tuple[str, str], list[float]] = {}
        self._count: dict[tuple[str, str], int] = {}
        self._rows: dict[tuple[str, str, int], list[float]] = {}

    def add(self, league: str, team: str, match_id: int, style: dict[str, float]) -> None:
        key = (league, team, match_id)
        if key in self._rows:
            raise ValueError(f"match {match_id} already added for {team}")
        vec = [float(style[f]) for f in self.fields]
        self._rows[key] = vec
        tot = self._sum.setdefault((league, team), [0.0] * len(self.fields))
        for i, v in enumerate(vec):
            tot[i] += v
        self._count[(league, team)] = self._count.get((league, team), 0) + 1

    def count(self, league: str, team: str) -> int:
        return self._count.get((league, team), 0)

    def profile(self, league: str, team: str, match_id: int) -> dict[str, float] | None:
        """Mean style over the team's other matches; None if it has no other match."""
        n = self.count(league, team)
        own = self._rows.get((league, team, match_id))
        if own is None or n < 2:
            return None
        tot = self._sum[(league, team)]
        return {f: (tot[i] - own[i]) / (n - 1) for i, f in enumerate(self.fields)}

    def season_profile(self, league: str, team: str) -> dict[str, float] | None:
        """Mean style over all of the team's matches (for display)."""
        n = self.count(league, team)
        if not n:
            return None
        return {f: v / n for f, v in zip(self.fields, self._sum[(league, team)])}


# ---------------------------------------------------------------- results vs. odds
def expected_points(p_win: float, p_draw: float) -> float:
    return 3 * p_win + p_draw


def points(goals_for: int, goals_against: int) -> int:
    return 3 if goals_for > goals_against else 1 if goals_for == goals_against else 0


def points_residual(m: Match) -> float:
    """Underdog's actual points minus the points its pre-match probabilities implied."""
    if m.underdog == m.home:
        return points(m.home_goals, m.away_goals) - expected_points(m.p_home, m.p_draw)
    return points(m.away_goals, m.home_goals) - expected_points(m.p_away, m.p_draw)


def matchup_rows(matches: Iterable[Match], index: ProfileIndex) -> list[dict]:
    """One row per match: residual plus both teams' leave-one-out profiles (u_*, f_*)."""
    rows = []
    for m in matches:
        fav = m.away if m.underdog == m.home else m.home
        up = index.profile(m.league, m.underdog, m.match_id)
        fp = index.profile(m.league, fav, m.match_id)
        if up is None or fp is None:
            continue
        p_u = m.p_home if m.underdog == m.home else m.p_away
        row = {"match_id": m.match_id, "league": m.league, "date": str(m.date),
               "underdog": m.underdog, "favourite": fav, "underdog_home": int(m.underdog == m.home),
               "score": f"{m.home_goals}-{m.away_goals}", "p_underdog": round(p_u, 4),
               "p_draw": round(m.p_draw, 4), "expected_pts": round(expected_points(p_u, m.p_draw), 4),
               "residual": round(points_residual(m), 4)}
        row.update({f"u_{k}": round(v, 5) for k, v in up.items()})
        row.update({f"f_{k}": round(v, 5) for k, v in fp.items()})
        rows.append(row)
    return rows


# ---------------------------------------------------------------- matchup analysis
def median_split(values: Sequence[float]) -> list[int]:
    """1 for values above the median, else 0 (ties at the median go low)."""
    s = sorted(values)
    n = len(s)
    med = (s[(n - 1) // 2] + s[n // 2]) / 2
    return [int(v > med) for v in values]


def quantile_bins(values: Sequence[float], k: int) -> list[int]:
    """Bin index 0..k-1 by rank, so bins hold (nearly) equal numbers of values."""
    order = sorted(range(len(values)), key=lambda i: (values[i], i))
    bins = [0] * len(values)
    for rank, i in enumerate(order):
        bins[i] = rank * k // len(values)
    return bins


def cell_means(residuals: Sequence[float], a: Sequence[int], b: Sequence[int],
               k: int) -> dict[tuple[int, int], tuple[float, int]]:
    """(underdog bin, favourite bin) -> (mean residual, n)."""
    groups: dict[tuple[int, int], list[float]] = {(i, j): [] for i in range(k) for j in range(k)}
    for r, i, j in zip(residuals, a, b):
        groups[(i, j)].append(r)
    return {c: (mean(v) if v else float("nan"), len(v)) for c, v in groups.items()}


def did(residuals: Sequence[float], a: Sequence[int], b: Sequence[int]) -> float:
    """Interaction in a 2x2 split: (HH - HL) - (LH - LL).

    H/L = underdog feature high/low, then favourite feature high/low. Positive means the
    underdog feature helps more (or hurts less) when the favourite feature is high. Main
    effects of either feature alone cancel out.
    """
    c = cell_means(residuals, a, b, 2)
    return (c[(1, 1)][0] - c[(1, 0)][0]) - (c[(0, 1)][0] - c[(0, 0)][0])


@dataclass(frozen=True)
class InteractionResult:
    underdog_feature: str
    favourite_feature: str
    n: int
    cells: dict[tuple[int, int], tuple[float, int]]
    interaction: float
    p_value: float


def interaction_test(rows: Sequence[dict], ufeat: str, ffeat: str, n_perm: int = 5000,
                     seed: int = 507) -> InteractionResult:
    """2x2 median-split interaction with a two-sided permutation p-value.

    The permutation shuffles residuals across matches while keeping each match's pair of
    style labels, so it asks: would an interaction this large appear if results had
    nothing to do with the style pairing?
    """
    res = [float(r["residual"]) for r in rows]
    a = median_split([float(r[f"u_{ufeat}"]) for r in rows])
    b = median_split([float(r[f"f_{ffeat}"]) for r in rows])
    observed = did(res, a, b)
    rng = random.Random(seed)
    shuffled = list(res)
    hits = 0
    for _ in range(n_perm):
        rng.shuffle(shuffled)
        if abs(did(shuffled, a, b)) >= abs(observed) - 1e-12:
            hits += 1
    p = (hits + 1) / (n_perm + 1) if n_perm else float("nan")
    return InteractionResult(ufeat, ffeat, len(rows), cell_means(res, a, b, 2), observed, p)


# ---------------------------------------------------------------- building everything
def build_styles(catalog: UpsetCatalog, load=None) -> tuple[list[dict], ProfileIndex]:
    """Style rows for both teams of every match, and the ProfileIndex built from them."""
    if load is None:
        from .season import load_compact_events as load
    index = ProfileIndex()
    rows = []
    for m in catalog:
        ev = load(m.match_id)
        for team in (m.home, m.away):
            s = team_style(ev, team)
            index.add(m.league, team, m.match_id, s)
            rows.append({"match_id": m.match_id, "league": m.league, "team": team,
                         **{k: round(v, 5) for k, v in s.items()}})
    return rows, index


def write_csv(rows: list[dict], path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def read_rows(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def describe(r: InteractionResult) -> str:
    lab = {0: "low", 1: "high"}
    lines = [f"underdog {r.underdog_feature} x favourite {r.favourite_feature}  (n={r.n})"]
    for i in (1, 0):
        for j in (1, 0):
            m, n = r.cells[(i, j)]
            lines.append(f"  underdog {lab[i]:4} / favourite {lab[j]:4}: mean residual {m:+.3f} pts (n={n})")
    lines.append(f"  interaction (HH-HL)-(LH-LL) = {r.interaction:+.3f} pts, permutation p = {r.p_value:.3f}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--perm", type=int, default=5000)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")
    catalog, _ = UpsetCatalog.build()
    from .season import cache_matches
    print(f"making sure all {len(catalog)} matches are cached…")
    cache_matches([m.match_id for m in catalog])
    styles, index = build_styles(catalog)
    write_csv(styles, STYLE_CSV)
    rows = matchup_rows(catalog, index)
    write_csv(rows, MATCHUP_CSV)
    print(f"{len(styles)} team-match styles -> {STYLE_CSV}\n{len(rows)} matchups -> {MATCHUP_CSV}")
    print(f"mean underdog residual: {mean(float(r['residual']) for r in rows):+.3f} pts\n")
    for label, (u, f) in (("PRIMARY", PRIMARY), ("SECONDARY", SECONDARY)):
        print(label)
        print(describe(interaction_test(rows, u, f, args.perm)) + "\n")


if __name__ == "__main__":
    main()
