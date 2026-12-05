"""Season-scale timing: incremental vs naive sliding windows over every cached match.

Run ``python -m passnet.season`` first (it fills data/compact/). Then:
    python scripts/benchmark_season.py
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from passnet.algorithms import betweenness  # noqa: E402
from passnet.network import PassNetwork  # noqa: E402
from passnet.season import COMPACT_DIR, load_compact_events  # noqa: E402
from passnet.windows import sliding_networks, sliding_networks_naive  # noqa: E402


def main():
    ids = sorted(int(p.name.split(".")[0]) for p in COMPACT_DIR.glob("*.json.gz"))
    if not ids:
        sys.exit("no cached matches; run python -m passnet.season first")
    t0 = time.perf_counter()
    matches = [load_compact_events(i) for i in ids]
    load_s = time.perf_counter() - t0
    team_matches = [(ev, team) for ev in matches for team in ev.teams]
    n_passes = sum(len(ev.passes) for ev in matches)
    print(f"{len(matches)} matches, {len(team_matches)} team-matches, {n_passes} completed passes "
          f"(loaded from compact cache in {load_s:.1f} s)")

    print(f"\n{'width':>6} {'step':>5} {'windows':>9} {'incremental s':>14} {'naive s':>8} {'ratio':>6}")
    for width, step in [(600, 60), (600, 10), (300, 5)]:
        timings = {}
        for name, fn in (("inc", sliding_networks), ("naive", sliding_networks_naive)):
            t = time.perf_counter()
            n_windows = 0
            for ev, team in team_matches:
                n_windows += len(fn(ev.passes, team, width, step, ev.end_time))
            timings[name] = time.perf_counter() - t
        print(f"{width // 60:>5}m {step:>4}s {n_windows:>9} {timings['inc']:>14.2f} {timings['naive']:>8.2f} "
              f"{timings['naive'] / timings['inc']:>6.1f}")

    t = time.perf_counter()
    for ev, team in team_matches:
        betweenness(PassNetwork.from_passes(team, ev.passes))
    print(f"\nweighted betweenness for all {len(team_matches)} full-match networks: {time.perf_counter() - t:.2f} s")


if __name__ == "__main__":
    main()
