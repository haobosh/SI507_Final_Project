"""PassNetwork: direction, weights, removal and invariants."""
import pytest

from passnet.events import Pass
from passnet.network import PassNetwork

from conftest import random_passes


def test_edges_are_directed_and_weighted():
    net = PassNetwork("A")
    net.add_pass("x", "y")
    net.add_pass("x", "y")
    net.add_pass("y", "x")
    assert net.weight("x", "y") == 2
    assert net.weight("y", "x") == 1  # a symmetric (undirected) store would report 3 both ways
    assert net.out_strength("x") == 2 and net.in_strength("x") == 1
    assert net.total_weight == 3
    net.check_invariants()


def test_from_passes_ignores_other_team():
    passes = [Pass(1, "A", "x", "y"), Pass(2, "B", "x", "y"), Pass(3, "A", "y", "z")]
    net = PassNetwork.from_passes("A", passes)
    assert net.total_weight == 2
    assert net.nodes() == {"x", "y", "z"}


def test_removing_to_zero_deletes_edge_and_isolated_players():
    net = PassNetwork("A")
    net.add_pass("x", "y", 2)
    net.remove_pass("x", "y")
    assert net.weight("x", "y") == 1
    net.remove_pass("x", "y")
    assert list(net.edges()) == [] and net.nodes() == set() and net.total_weight == 0
    with pytest.raises(KeyError):
        net.remove_pass("x", "y")
    net.check_invariants()


def test_self_pass_and_bad_counts_rejected():
    net = PassNetwork("A")
    with pytest.raises(ValueError):
        net.add_pass("x", "x")
    with pytest.raises(ValueError):
        net.add_pass("x", "y", 0)


def test_top_edges_heaviest_first_with_name_tiebreak():
    net = PassNetwork("A")
    for a, b, w in [("b", "c", 5), ("a", "c", 5), ("c", "a", 9), ("a", "b", 1)]:
        net.add_pass(a, b, w)
    assert net.top_edges(3) == [("c", "a", 9), ("a", "c", 5), ("b", "c", 5)]


@pytest.mark.parametrize("seed", range(5))
def test_invariants_hold_after_random_adds_and_removes(seed):
    passes = random_passes(seed)
    net = PassNetwork.from_passes("A", passes)
    expected = sum(1 for p in passes if p.team == "A")
    assert net.total_weight == expected == sum(w for _, _, w in net.edges())
    for p in passes[::2]:
        if p.team == "A":
            net.remove_pass(p.passer, p.recipient)
    net.check_invariants()
    assert net == PassNetwork.from_passes("A", [p for p in passes[1::2]])
