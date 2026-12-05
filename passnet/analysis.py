"""Tables and summaries built from passes and PassNetworks (no plotting here)."""
from __future__ import annotations

from bisect import bisect_left
from collections.abc import Iterable, Sequence

from .algorithms import betweenness, player_pass_counts
from .events import Marker, Pass, Point
from .network import PassNetwork


def short_names(players: Iterable[str]) -> dict[str, str]:
    """Map full names to short labels: the surname, or "J. Surname" when two share it."""
    players = sorted(set(players))
    last = {p: p.split()[-1] for p in players}
    counts: dict[str, int] = {}
    for s in last.values():
        counts[s] = counts.get(s, 0) + 1
    return {p: (last[p] if counts[last[p]] == 1 or len(p.split()) == 1 else f"{p.split()[0][0]}. {last[p]}")
            for p in players}


def passes_between(passes: Sequence[Pass], t0: float, t1: float) -> list[Pass]:
    """Passes with t0 <= t < t1. ``passes`` must be sorted by time (as parse_events returns)."""
    times = [p.t for p in passes]
    return list(passes[bisect_left(times, t0):bisect_left(times, t1)])


def average_positions(passes: Iterable[Pass], team: str) -> dict[str, Point]:
    """Average pitch position of each player of ``team``.

    A player's position is the mean of where they made passes (``start``) and where they
    received them (``end``). Passes without locations are skipped, and a player with no
    located pass is left out.
    """
    sx: dict[str, float] = {}
    sy: dict[str, float] = {}
    n: dict[str, int] = {}
    for p in passes:
        if p.team != team:
            continue
        for player, loc in ((p.passer, p.start), (p.recipient, p.end)):
            if loc is None:
                continue
            sx[player] = sx.get(player, 0.0) + loc[0]
            sy[player] = sy.get(player, 0.0) + loc[1]
            n[player] = n.get(player, 0) + 1
    return {pl: (sx[pl] / n[pl], sy[pl] / n[pl]) for pl in n}


def score_at(markers: Iterable[Marker], home: str, away: str, t: float) -> tuple[int, int]:
    """Score (home, away) counting goals scored strictly before t.

    Strict, so the score at the end of a window [start, end) matches the window's own
    rule: a goal exactly at ``end`` belongs to the next window.
    """
    h = a = 0
    for m in markers:
        if m.kind == "goal" and m.t < t:
            if m.team == home:
                h += 1
            elif m.team == away:
                a += 1
    return h, a


def _ranks(values: dict[str, float]) -> dict[str, int]:
    """Competition ranking, highest value = 1; ties share the best rank."""
    ordered = sorted(values.values(), reverse=True)
    return {k: ordered.index(v) + 1 for k, v in values.items()}


def player_table(net: PassNetwork, passes: Iterable[Pass]) -> list[dict]:
    """One row per player: passes made/received, betweenness, and both rankings.

    ``count_rank`` comes from the per-player count baseline; ``betweenness_rank`` comes
    from the graph. Where the two differ, the graph shows something the count does not.
    """
    counts = player_pass_counts(passes, net.team)
    bc = betweenness(net)
    players = sorted(net.nodes())
    made = {p: counts.get(p, 0) for p in players}
    count_rank = _ranks(made)
    bc_rank = _ranks({p: bc.get(p, 0.0) for p in players})
    rows = [{"player": p, "made": made[p], "received": net.in_strength(p),
             "betweenness": round(bc.get(p, 0.0), 3),
             "count_rank": count_rank[p], "betweenness_rank": bc_rank[p]} for p in players]
    return sorted(rows, key=lambda r: (r["betweenness_rank"], r["player"]))


def team_summary(net: PassNetwork) -> dict:
    """Headline numbers for one team's network."""
    made = sorted((net.out_strength(p) for p in net.nodes()), reverse=True)
    total = net.total_weight
    bc = betweenness(net) if total else {}
    hub = max(bc, key=lambda p: (bc[p], p)) if bc else None
    top = net.top_edges(1)
    return {
        "team": net.team,
        "passes": total,
        "players": len(net.nodes()),
        "links": sum(1 for _ in net.edges()),
        "density": round(net.density(), 3),
        "top3_share": round(sum(made[:3]) / total, 3) if total else 0.0,
        "most_central": hub,
        "max_betweenness": round(bc[hub], 3) if hub else 0.0,
        "top_link": f"{top[0][0]} -> {top[0][1]} ({top[0][2]})" if top else "",
    }
