"""Time incremental vs naive sliding-window networks on one real match.

Usage: python scripts/benchmark_windows.py [match_id]
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from passnet.events import parse_events  # noqa: E402
from passnet.sources import load_events  # noqa: E402
from passnet.windows import sliding_networks, sliding_networks_naive  # noqa: E402


def best_of(fn, repeats=5):
    times = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        result = fn()
        times.append(time.perf_counter() - t0)
    return min(times), result


def main():
    match_id = int(sys.argv[1]) if len(sys.argv) > 1 else 3754141
    ev = parse_events(load_events(match_id))
    team = ev.teams[0]
    n = len(ev.passes_for(team))
    print(f"match {match_id}, team {team}: {n} completed passes, end {ev.end_time / 60:.0f} min")
    print(f"{'width':>6} {'step':>5} {'windows':>8} {'incremental ms':>15} {'naive ms':>9} {'ratio':>6}")
    for width, step in [(900, 300), (300, 60), (300, 10), (300, 1)]:
        t_fast, fast = best_of(lambda: sliding_networks(ev.passes, team, width, step, ev.end_time))
        t_slow, slow = best_of(lambda: sliding_networks_naive(ev.passes, team, width, step, ev.end_time))
        assert fast == slow
        print(f"{width:>6} {step:>5} {len(fast):>8} {t_fast * 1e3:>15.1f} {t_slow * 1e3:>9.1f} {t_slow / t_fast:>6.1f}")


if __name__ == "__main__":
    main()
