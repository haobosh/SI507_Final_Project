"""Betweenness against an independent oracle, and what the count baseline cannot see."""
import random
from fractions import Fraction

import networkx as nx
import pytest

from passnet.algorithms import betweenness, player_pass_counts
from passnet.events import Pass
from passnet.network import PassNetwork


def to_networkx(net):
    g = nx.DiGraph()
    g.add_nodes_from(net.nodes())
    for a, b, w in net.edges():
        g.add_edge(a, b, length=Fraction(1, w))
    return g


def test_chain_middle_player_carries_all_routes():
    net = PassNetwork("A")
    net.add_pass("gk", "cb")
    net.add_pass("cb", "st")
    bc = betweenness(net, normalized=False)
    assert bc == {"gk": 0.0, "cb": 1.0, "st": 0.0}


def test_weights_decide_the_route():
    """x->y directly once (length 1) vs x->m->y with 4 passes each (length 1/4 + 1/4).
    An implementation that ignores weights picks the direct pass and gives m zero."""
    net = PassNetwork("A")
    net.add_pass("x", "y", 1)
    net.add_pass("x", "m", 4)
    net.add_pass("m", "y", 4)
    assert betweenness(net, normalized=False)["m"] == 1.0


def test_exact_ties_split_credit():
    """Two routes of equal length 1/2 + 1/6 == 1/3 + 1/3 (floats disagree in the last bit
    for some such sums); each middle player gets half of the s->t route."""
    net = PassNetwork("A")
    net.add_pass("s", "a", 2)
    net.add_pass("a", "t", 6)
    net.add_pass("s", "b", 3)
    net.add_pass("b", "t", 3)
    bc = betweenness(net, normalized=False)
    assert bc["a"] == pytest.approx(0.5) and bc["b"] == pytest.approx(0.5)


@pytest.mark.parametrize("seed", range(15))
def test_matches_networkx_on_random_pass_networks(seed):
    rng = random.Random(seed)
    players = [f"p{i}" for i in range(rng.randint(3, 11))]
    net = PassNetwork("A")
    for _ in range(rng.randint(5, 60)):
        a, b = rng.sample(players, 2)
        net.add_pass(a, b, rng.randint(1, 4))
    ours = betweenness(net, normalized=True)
    ref = nx.betweenness_centrality(to_networkx(net), weight="length", normalized=True)
    assert ours.keys() == ref.keys()
    for v in ref:
        assert ours[v] == pytest.approx(float(ref[v]), abs=1e-9)


def test_count_baseline_cannot_tell_two_different_teams_apart():
    """Same passes per player, different structure: the graph separates them, counts do not."""
    hub = [Pass(t, "A", p, "mid") for t, p in enumerate(["d1", "d2", "w"])] + \
          [Pass(10 + t, "A", "mid", r) for t, r in enumerate(["d1", "d2", "w"])]
    ring = [Pass(t, "A", a, b) for t, (a, b) in enumerate(
        [("d1", "d2"), ("d2", "w"), ("w", "mid"), ("mid", "d1"), ("mid", "d2"), ("mid", "w")])]
    assert player_pass_counts(hub, "A") == player_pass_counts(ring, "A")
    hub_bc = betweenness(PassNetwork.from_passes("A", hub))
    ring_bc = betweenness(PassNetwork.from_passes("A", ring))
    assert hub_bc["mid"] == 1.0 and ring_bc["mid"] < 1.0
