"""Graph algorithms on PassNetwork, plus the per-player count baseline.

Weighted betweenness centrality measures how often a player lies on the shortest
passing routes between teammates. Edge length is ``1 / weight``: a pair that passes to
each other often is "close". Lengths are exact Fractions, so two routes of equal length
(for example 1/2 + 1/6 and 1/3 + 1/3) are recognised as tied, which floating point
does not guarantee.
"""
from __future__ import annotations

import heapq
from collections.abc import Iterable
from fractions import Fraction

from .events import Pass
from .network import PassNetwork


def edge_length(weight: int) -> Fraction:
    """Length of an edge with ``weight`` passes."""
    return Fraction(1, weight)


def betweenness(net: PassNetwork, normalized: bool = True) -> dict[str, float]:
    """Brandes' algorithm with Dijkstra on lengths 1/weight.

    For each player v: the sum over ordered pairs (s, t), s != v != t, of the share of
    shortest s->t routes that pass through v. If ``normalized``, divide by (n-1)(n-2).
    O(n * E log n) for n players and E edges.
    """
    nodes = sorted(net.nodes())
    bc = {v: 0.0 for v in nodes}
    for s in nodes:
        dist: dict[str, Fraction] = {s: Fraction(0)}
        sigma = {v: 0 for v in nodes}
        sigma[s] = 1
        preds: dict[str, list[str]] = {v: [] for v in nodes}
        order: list[str] = []
        done: set[str] = set()
        heap: list[tuple[Fraction, str]] = [(Fraction(0), s)]
        while heap:
            d, v = heapq.heappop(heap)
            if v in done:
                continue
            done.add(v)
            order.append(v)
            for w, wt in net.successors(v).items():
                nd = d + edge_length(wt)
                if w not in dist or nd < dist[w]:
                    dist[w] = nd
                    sigma[w] = sigma[v]
                    preds[w] = [v]
                    heapq.heappush(heap, (nd, w))
                elif nd == dist[w]:
                    sigma[w] += sigma[v]
                    preds[w].append(v)
        delta = {v: 0.0 for v in nodes}
        for w in reversed(order):
            for v in preds[w]:
                delta[v] += sigma[v] / sigma[w] * (1.0 + delta[w])
            if w != s:
                bc[w] += delta[w]
    n = len(nodes)
    if normalized and n > 2:
        scale = 1.0 / ((n - 1) * (n - 2))
        bc = {v: x * scale for v, x in bc.items()}
    return bc


def player_pass_counts(passes: Iterable[Pass], team: str) -> dict[str, int]:
    """Baseline (the alternative to a graph): completed passes per player, no recipients."""
    counts: dict[str, int] = {}
    for p in passes:
        if p.team == team:
            counts[p.passer] = counts.get(p.passer, 0) + 1
    return counts
