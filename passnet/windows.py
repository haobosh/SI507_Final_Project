"""Pass networks over sliding time windows.

A window ``[start, start + width)`` contains the passes with ``start <= t < start + width``
(a pass exactly on the right edge belongs to the next window). Windows start at
0, step, 2*step, ... while ``start < end_time``.

Two implementations return identical results:

* ``sliding_networks`` (chosen): passes are sorted once; two pointers add the passes
  that enter each window and remove the ones that leave, updating one PassNetwork.
  Total work O(P log P + W * E) for P passes, W windows and E edges per snapshot.
* ``sliding_networks_naive`` (alternative): rebuild each window by scanning every pass.
  Total work O(W * P).
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .events import Pass
from .network import PassNetwork


@dataclass(frozen=True)
class WindowNetwork:
    """Snapshot of one team's pass network in ``[start, end)``.

    Invariant: ``total == sum(edges.values())``.
    """

    start: float
    end: float
    edges: dict[tuple[str, str], int]
    total: int

    def network(self, team: str) -> PassNetwork:
        """Rebuild a PassNetwork from this snapshot."""
        net = PassNetwork(team)
        for (a, b), w in self.edges.items():
            net.add_pass(a, b, w)
        return net


def window_starts(end_time: float, width: float, step: float) -> list[float]:
    """Start times 0, step, 2*step, ... below ``end_time`` (at least one window)."""
    if width <= 0 or step <= 0:
        raise ValueError("width and step must be positive")
    starts, s = [], 0.0
    while s < end_time or not starts:
        starts.append(s)
        s += step
    return starts


def sliding_networks(passes: Iterable[Pass], team: str, width: float, step: float,
                     end_time: float) -> list[WindowNetwork]:
    """Incremental sliding-window networks for ``team`` (see module docstring)."""
    ps = sorted(p for p in passes if p.team == team)
    net = PassNetwork(team)
    lo = hi = 0
    out: list[WindowNetwork] = []
    for s in window_starts(end_time, width, step):
        e = s + width
        while hi < len(ps) and ps[hi].t < e:
            net.add_pass(ps[hi].passer, ps[hi].recipient)
            hi += 1
        while lo < hi and ps[lo].t < s:
            net.remove_pass(ps[lo].passer, ps[lo].recipient)
            lo += 1
        out.append(WindowNetwork(s, e, net.edge_map(), net.total_weight))
    return out


def sliding_networks_naive(passes: Iterable[Pass], team: str, width: float, step: float,
                           end_time: float) -> list[WindowNetwork]:
    """Baseline: rebuild every window from a full scan of the passes."""
    ps = list(passes)
    out: list[WindowNetwork] = []
    for s in window_starts(end_time, width, step):
        e = s + width
        net = PassNetwork.from_passes(team, (p for p in ps if s <= p.t < e))
        out.append(WindowNetwork(s, e, net.edge_map(), net.total_weight))
    return out
