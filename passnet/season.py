"""Season-scale analysis: network metrics for every team in a set of matches.

Question: in upsets, how did the underdog's passing network look compared with underdogs
that *lost*? Both groups start with the same pre-match status (win probability <= 0.30);
only the result differs. The comparison is descriptive: a winning side changes how it
plays once it leads, so every metric is also computed for the **level phase**, the
stretch before the first goal (the whole match if it ended 0-0).

Raw StatsBomb event files are ~3.5 MB each, so each match is stored after parsing as a
compact gzip JSON (~14 KB) in ``data/compact/``. The raw file is deleted unless asked.

Usage:
    python -m passnet.season                 # 239 upsets + 239 sampled control matches
    python -m passnet.season --control 100   # smaller control sample
"""
from __future__ import annotations

import argparse
import csv
import gzip
import json
import random
import sys
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from statistics import median

from .algorithms import betweenness
from .catalog import UpsetCatalog
from .events import Marker, MatchEvents, Pass, Pressure, parse_events
from .matching import Match
from .network import PassNetwork
from .sources import DEFAULT_DATA_DIR, load_events

COMPACT_DIR = DEFAULT_DATA_DIR.parent / "compact"
METRICS_CSV = DEFAULT_DATA_DIR.parent / "metrics" / "team_metrics.csv"
METRIC_FIELDS = ("pass_share", "passes", "passes_per_min", "players", "links", "density",
                 "top3_share", "max_betweenness", "reciprocity")
UPSET_THRESHOLD = 0.30


# ---------------------------------------------------------------- compact event cache
COMPACT_VERSION = 2  # 2: pressures added


def to_compact(ev: MatchEvents) -> dict:
    """MatchEvents -> plain JSON-able dict (lossless for every field the project uses)."""
    return {
        "v": COMPACT_VERSION,
        "teams": ev.teams,
        "end_time": ev.end_time,
        "passes": [[p.t, p.team, p.passer, p.recipient, p.period,
                    list(p.start) if p.start else None, list(p.end) if p.end else None] for p in ev.passes],
        "markers": [[m.t, m.kind, m.team, m.label] for m in ev.markers],
        "pressures": [[p.t, p.team, p.x, p.y] for p in ev.pressures],
    }


def from_compact(d: dict) -> MatchEvents:
    """Inverse of ``to_compact``."""
    passes = [Pass(t, team, a, b, period, tuple(s) if s else None, tuple(e) if e else None)
              for t, team, a, b, period, s, e in d["passes"]]
    markers = [Marker(t, kind, team, label) for t, kind, team, label in d["markers"]]
    pressures = [Pressure(t, team, x, y) for t, team, x, y in d.get("pressures", [])]
    return MatchEvents(teams=d["teams"], passes=passes, markers=markers, end_time=d["end_time"],
                       pressures=pressures)


def load_compact_events(match_id: int, compact_dir: Path = COMPACT_DIR,
                        data_dir: Path = DEFAULT_DATA_DIR, keep_raw: bool = False) -> MatchEvents:
    """Parsed events of one match, from the compact cache or by downloading and compacting.

    A cached file written by an older version of ``to_compact`` (one that lacks fields
    added since) is rebuilt from the source.
    """
    path = Path(compact_dir) / f"{match_id}.json.gz"
    if path.exists():
        with gzip.open(path, "rt", encoding="utf-8") as f:
            d = json.load(f)
        if d.get("v", 1) >= COMPACT_VERSION:
            return from_compact(d)
    raw_path = Path(data_dir) / "statsbomb" / "events" / f"{match_id}.json"
    had_raw = raw_path.exists()
    ev = parse_events(load_events(match_id, data_dir))
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(to_compact(ev), f)
    tmp.replace(path)
    if not keep_raw and not had_raw:
        raw_path.unlink(missing_ok=True)
    return ev


# ---------------------------------------------------------------- choosing matches
def cache_matches(match_ids: Iterable[int], workers: int = 8, compact_dir: Path = COMPACT_DIR,
                  progress=print) -> list[int]:
    """Make sure every match is in the compact cache (downloading as needed).

    A match that still fails after the download retries is reported and skipped, so one
    bad connection does not stop the batch. Returns the ids that failed.
    """
    ids = list(match_ids)
    failed: list[int] = []

    def one(mid: int) -> None:
        try:
            load_compact_events(mid, compact_dir)
        except Exception as e:  # noqa: BLE001 - report and keep going
            failed.append(mid)
            progress(f"  failed {mid}: {e}")

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, _ in enumerate(pool.map(one, ids), 1):
            if i % 100 == 0 or i == len(ids):
                progress(f"  cached {i}/{len(ids)} matches")
    return failed


def control_matches(catalog: Iterable[Match], n: int, seed: int = 507,
                    threshold: float = UPSET_THRESHOLD) -> list[Match]:
    """Random sample (fixed seed) of matches where a side with win probability <= threshold
    *lost*. These are the "underdog lost" control group. Draws are excluded."""
    pool = [m for m in catalog
            if m.winner is not None and m.winner != m.underdog
            and min(m.p_home, m.p_away) <= threshold]
    pool.sort(key=lambda m: m.match_id)
    rng = random.Random(seed)
    return sorted(rng.sample(pool, min(n, len(pool))), key=lambda m: m.match_id)


# ---------------------------------------------------------------- metrics
def level_phase_end(ev: MatchEvents) -> float:
    """Time of the first goal, or the end of the match if there was none."""
    goals = [m.t for m in ev.markers if m.kind == "goal"]
    return min(goals) if goals else ev.end_time


def reciprocity(net: PassNetwork) -> float:
    """Share of links whose reverse link also exists (0 when there are no links)."""
    edges = net.edge_map()
    if not edges:
        return 0.0
    return sum(1 for (a, b) in edges if (b, a) in edges) / len(edges)


def network_metrics(net: PassNetwork, minutes: float) -> dict:
    """The METRIC_FIELDS for one network covering ``minutes`` of play."""
    total = net.total_weight
    made = sorted((net.out_strength(p) for p in net.nodes()), reverse=True)
    bc = betweenness(net) if total else {}
    return {
        "passes": total,
        "passes_per_min": round(total / minutes, 3) if minutes > 0 else 0.0,
        "players": len(net.nodes()),
        "links": sum(1 for _ in net.edges()),
        "density": round(net.density(), 4),
        "top3_share": round(sum(made[:3]) / total, 4) if total else 0.0,
        "max_betweenness": round(max(bc.values()), 4) if bc else 0.0,
        "reciprocity": round(reciprocity(net), 4),
    }


def match_rows(m: Match, ev: MatchEvents, group: str) -> list[dict]:
    """Rows for both teams of one match, for the full match and the level phase."""
    level_end = level_phase_end(ev)
    rows = []
    for phase, t1 in (("full", ev.end_time), ("level", level_end)):
        passes = [p for p in ev.passes if p.t < t1] if phase == "level" else ev.passes
        nets = {team: PassNetwork.from_passes(team, passes) for team in (m.home, m.away)}
        both = sum(n.total_weight for n in nets.values())
        for team, net in nets.items():
            win_p = m.p_home if team == m.home else m.p_away
            rows.append({
                "match_id": m.match_id, "league": m.league, "date": str(m.date), "group": group,
                "team": team, "home": int(team == m.home),
                "role": "underdog" if team == m.underdog else "favourite",
                "win_prob": round(win_p, 4), "won": int(m.winner == team), "phase": phase,
                "minutes": round(t1 / 60, 2),
                "pass_share": round(net.total_weight / both, 4) if both else 0.0,
                **network_metrics(net, t1 / 60),
            })
    return rows


def build_metrics(catalog: UpsetCatalog, n_control: int, seed: int = 507, workers: int = 8,
                  compact_dir: Path = COMPACT_DIR, progress=print) -> list[dict]:
    """Metrics rows for all upsets plus ``n_control`` sampled control matches."""
    chosen = [(m, "upset") for m in catalog.upsets(UPSET_THRESHOLD)]
    chosen += [(m, "control") for m in control_matches(catalog, n_control, seed)]

    def work(item):
        m, group = item
        return match_rows(m, load_compact_events(m.match_id, compact_dir), group)

    rows: list[dict] = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for i, r in enumerate(pool.map(work, chosen), 1):
            rows.extend(r)
            if i % 50 == 0 or i == len(chosen):
                progress(f"  {i}/{len(chosen)} matches")
    return rows


def write_csv(rows: list[dict], path: Path = METRICS_CSV) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return path


def read_csv(path: Path = METRICS_CSV) -> list[dict]:
    """Rows of the metrics CSV with numbers converted."""
    numeric = set(METRIC_FIELDS) | {"win_prob", "minutes", "match_id", "won", "home"}
    with open(path, encoding="utf-8") as f:
        return [{k: (float(v) if k in numeric else v) for k, v in r.items()} for r in csv.DictReader(f)]


def permutation_p_value(a: list[float], b: list[float], n_perm: int = 5000, seed: int = 507) -> float:
    """Two-sided permutation test for a difference in medians.

    Shuffles the group labels ``n_perm`` times and returns the share of shuffles whose
    |median(A) - median(B)| is at least the observed one (with the +1 correction, so the
    result is never 0). A small value means a gap this large rarely appears by chance
    between two groups drawn from the same pool.
    """
    if not a or not b:
        return float("nan")
    observed = abs(median(a) - median(b))
    pooled = list(a) + list(b)
    rng = random.Random(seed)
    hits = 0
    for _ in range(n_perm):
        rng.shuffle(pooled)
        if abs(median(pooled[:len(a)]) - median(pooled[len(a):])) >= observed - 1e-12:
            hits += 1
    return (hits + 1) / (n_perm + 1)


MIN_LEVEL_MINUTES = 5.0


def compare_underdogs(rows: list[dict], phase: str, n_perm: int = 2000,
                      min_minutes: float = MIN_LEVEL_MINUTES) -> list[dict]:
    """Per metric: medians for underdogs that won (upset) vs. lost (control), and a p-value.

    Matches whose phase lasted less than ``min_minutes`` are left out: a share or rate
    computed from a handful of passes says little. This only affects the level phase.
    """
    def keep(r, group):
        return (r["phase"] == phase and r["role"] == "underdog" and r["group"] == group
                and float(r["minutes"]) >= min_minutes)
    won = [r for r in rows if keep(r, "upset")]
    lost = [r for r in rows if keep(r, "control")]
    out = []
    for f in METRIC_FIELDS:
        a = [float(r[f]) for r in won]
        b = [float(r[f]) for r in lost]
        out.append({"metric": f, "won_median": median(a) if a else float("nan"),
                    "lost_median": median(b) if b else float("nan"), "n_won": len(a), "n_lost": len(b),
                    "p_value": permutation_p_value(a, b, n_perm) if n_perm else float("nan")})
    return out


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--control", type=int, default=239, help="number of control matches to sample")
    ap.add_argument("--seed", type=int, default=507)
    ap.add_argument("--out", type=Path, default=METRICS_CSV)
    args = ap.parse_args(argv)
    sys.stdout.reconfigure(errors="replace")

    catalog, _ = UpsetCatalog.build()
    print(f"catalog: {len(catalog)} matches; building metrics (downloads events on first run)…")
    rows = build_metrics(catalog, args.control, args.seed)
    path = write_csv(rows, args.out)
    print(f"wrote {len(rows)} rows to {path}")
    for phase in ("full", "level"):
        print(f"\nunderdog medians, phase={phase}: won (upset) vs lost (control), permutation p")
        for c in compare_underdogs(rows, phase):  # level phases shorter than MIN_LEVEL_MINUTES left out
            print(f"  {c['metric']:16} {c['won_median']:9.3f} {c['lost_median']:9.3f}   "
                  f"p={c['p_value']:.3f}  (n={c['n_won']}, {c['n_lost']})")


if __name__ == "__main__":
    main()
