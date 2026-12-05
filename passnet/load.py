"""Load the data and print how many records were read.

Usage:
    python -m passnet.load                  # match lists + odds for all leagues
    python -m passnet.load --match 3754141  # also parse one match's events
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .catalog import UpsetCatalog
from .events import parse_events
from .network import PassNetwork
from .sources import DEFAULT_DATA_DIR, LEAGUES, load_events


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    ap.add_argument("--match", type=int, help="StatsBomb match id to parse")
    ap.add_argument("--threshold", type=float, default=0.30)
    args = ap.parse_args(argv)
    # Consoles with a non-UTF-8 code page cannot print some accented names; never crash on them.
    sys.stdout.reconfigure(errors="replace")

    catalog, report = UpsetCatalog.build(args.data_dir)
    print(f"{'league':24} {'StatsBomb':>9} {'odds rows':>9} {'matched':>8} {'upsets':>7}")
    for key, r in report.items():
        n_up = len(catalog.upsets(args.threshold, league=key))
        print(f"{LEAGUES[key].name:24} {r['statsbomb']:>9} {r['odds_rows']:>9} {r['matched']:>8} {n_up:>7}")
    print(f"total matches in catalog: {len(catalog)}; "
          f"upsets (winner p <= {args.threshold:.2f}): {len(catalog.upsets(args.threshold))}")

    if args.match:
        m = catalog.get(args.match)
        ev = parse_events(load_events(args.match, args.data_dir))
        print(f"\n{m.label()}  (p_home={m.p_home:.2f}, p_draw={m.p_draw:.2f}, p_away={m.p_away:.2f})")
        for team in ev.teams:
            net = PassNetwork.from_passes(team, ev.passes)
            print(f"  {team}: {net.total_weight} completed passes, "
                  f"{len(net.nodes())} players, {sum(1 for _ in net.edges())} passing links")
        for mk in ev.markers:
            print(f"  {int(mk.t // 60):>3}' {mk.kind:4} {mk.team}: {mk.label}")


if __name__ == "__main__":
    main()
