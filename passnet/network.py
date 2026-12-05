"""The PassNetwork class: a directed, weighted graph of completed passes for one team."""
from __future__ import annotations

import heapq
from collections.abc import Iterable, Iterator

from .events import Pass


class PassNetwork:
    """Directed weighted pass graph of one team.

    Nodes are players; edge (a, b) with weight w means a completed w passes to b.
    Stored as two adjacency maps, ``_out[a][b]`` and ``_in[b][a]``, so both a player's
    passing targets and his passing sources are read in time proportional to their number.

    Invariants (checked by ``check_invariants``):
      * every stored weight is a positive int; an edge that drops to 0 is deleted;
      * there are no self-loops;
      * ``_in`` is the exact mirror of ``_out``;
      * ``total_weight`` equals the sum of all edge weights, which equals passes added
        minus passes removed;
      * ``nodes()`` is exactly the set of players that touch at least one edge.
    """

    def __init__(self, team: str) -> None:
        self.team = team
        self._out: dict[str, dict[str, int]] = {}
        self._in: dict[str, dict[str, int]] = {}
        self._total = 0

    # ----- construction -------------------------------------------------------------
    @classmethod
    def from_passes(cls, team: str, passes: Iterable[Pass]) -> "PassNetwork":
        """Build the network of ``team`` from passes (passes by other teams are ignored)."""
        net = cls(team)
        for p in passes:
            if p.team == team:
                net.add_pass(p.passer, p.recipient)
        return net

    def add_pass(self, passer: str, recipient: str, count: int = 1) -> None:
        """Add ``count`` passes from passer to recipient. O(1)."""
        if passer == recipient:
            raise ValueError("self-passes are not allowed")
        if count <= 0:
            raise ValueError("count must be positive")
        self._out.setdefault(passer, {})
        self._out[passer][recipient] = self._out[passer].get(recipient, 0) + count
        self._in.setdefault(recipient, {})
        self._in[recipient][passer] = self._in[recipient].get(passer, 0) + count
        self._total += count

    def remove_pass(self, passer: str, recipient: str, count: int = 1) -> None:
        """Remove ``count`` passes; deletes the edge (and empty nodes) at zero. O(1).

        Raises KeyError if the edge has fewer than ``count`` passes.
        """
        current = self.weight(passer, recipient)
        if count <= 0 or current < count:
            raise KeyError(f"cannot remove {count} from edge {passer}->{recipient} (weight {current})")
        if current == count:
            del self._out[passer][recipient]
            del self._in[recipient][passer]
            if not self._out[passer]:
                del self._out[passer]
            if not self._in[recipient]:
                del self._in[recipient]
        else:
            self._out[passer][recipient] = current - count
            self._in[recipient][passer] = current - count
        self._total -= count

    def copy(self) -> "PassNetwork":
        net = PassNetwork(self.team)
        net._out = {a: dict(nbrs) for a, nbrs in self._out.items()}
        net._in = {b: dict(nbrs) for b, nbrs in self._in.items()}
        net._total = self._total
        return net

    # ----- queries ------------------------------------------------------------------
    @property
    def total_weight(self) -> int:
        """Number of passes in the network. O(1)."""
        return self._total

    def weight(self, passer: str, recipient: str) -> int:
        """Passes from passer to recipient (0 if none). O(1)."""
        return self._out.get(passer, {}).get(recipient, 0)

    def nodes(self) -> set[str]:
        """Players that passed or received at least one pass."""
        return set(self._out) | set(self._in)

    def edges(self) -> Iterator[tuple[str, str, int]]:
        """All (passer, recipient, weight) triples."""
        for a, nbrs in self._out.items():
            for b, w in nbrs.items():
                yield a, b, w

    def edge_map(self) -> dict[tuple[str, str], int]:
        """Edges as a plain {(passer, recipient): weight} dict (a snapshot)."""
        return {(a, b): w for a, b, w in self.edges()}

    def successors(self, player: str) -> dict[str, int]:
        """Recipients of ``player``'s passes with weights (a copy)."""
        return dict(self._out.get(player, {}))

    def out_strength(self, player: str) -> int:
        """Passes completed by ``player``."""
        return sum(self._out.get(player, {}).values())

    def in_strength(self, player: str) -> int:
        """Passes received by ``player``."""
        return sum(self._in.get(player, {}).values())

    def top_edges(self, k: int = 5) -> list[tuple[str, str, int]]:
        """The k heaviest edges, heaviest first; ties broken by (passer, recipient) name.

        O(E log k) with a heap instead of O(E log E) for a full sort.
        """
        return heapq.nsmallest(k, self.edges(), key=lambda e: (-e[2], e[0], e[1]))

    def density(self) -> float:
        """Edges present divided by possible directed edges n(n-1); 0 for n < 2."""
        n = len(self.nodes())
        if n < 2:
            return 0.0
        return sum(len(v) for v in self._out.values()) / (n * (n - 1))

    def check_invariants(self) -> None:
        """Raise AssertionError if any class invariant is violated."""
        total = 0
        for a, nbrs in self._out.items():
            assert nbrs, f"empty adjacency for {a}"
            for b, w in nbrs.items():
                assert a != b, "self-loop"
                assert isinstance(w, int) and w > 0, f"bad weight {a}->{b}: {w}"
                assert self._in.get(b, {}).get(a) == w, f"_in does not mirror _out for {a}->{b}"
                total += w
        mirrored = sum(len(v) for v in self._in.values())
        assert mirrored == sum(len(v) for v in self._out.values()), "_in has extra edges"
        assert total == self._total, f"total_weight {self._total} != sum of weights {total}"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, PassNetwork):
            return NotImplemented
        return self.team == other.team and self.edge_map() == other.edge_map()

    def __repr__(self) -> str:
        return f"PassNetwork({self.team!r}, nodes={len(self.nodes())}, passes={self._total})"
