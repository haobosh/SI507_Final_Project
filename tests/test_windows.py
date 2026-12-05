"""Sliding windows: the falsification line lives here (tumbling windows add up to the match)."""
import pytest

from passnet.events import Pass
from passnet.network import PassNetwork
from passnet.windows import sliding_networks, sliding_networks_naive, window_starts

from conftest import random_passes


@pytest.mark.parametrize("seed", range(10))
def test_tumbling_windows_add_up_to_the_full_match_network(seed):
    """FALSIFICATION LINE: non-overlapping windows must partition the match's passes exactly."""
    passes = random_passes(seed)
    full = PassNetwork.from_passes("A", passes).edge_map()
    windows = sliding_networks(passes, "A", width=300, step=300, end_time=5400)
    summed: dict = {}
    for w in windows:
        assert w.total == sum(w.edges.values())
        for e, x in w.edges.items():
            summed[e] = summed.get(e, 0) + x
    assert summed == full


@pytest.mark.parametrize("seed,width,step", [(1, 300, 60), (2, 600, 120), (3, 900, 900), (4, 120, 300), (5, 1, 1)])
def test_incremental_matches_naive(seed, width, step):
    """The fast two-pointer version must equal a from-scratch rebuild for every window,
    including step > width (gaps between windows) and tiny windows."""
    passes = random_passes(seed, n=200)
    fast = sliding_networks(passes, "B", width, step, end_time=5400)
    slow = sliding_networks_naive(passes, "B", width, step, end_time=5400)
    assert fast == slow


def test_pass_on_the_right_edge_belongs_to_the_next_window():
    passes = [Pass(299.0, "A", "x", "y"), Pass(300.0, "A", "y", "x")]
    w0, w1 = sliding_networks(passes, "A", 300, 300, end_time=600)
    assert w0.edges == {("x", "y"): 1}
    assert w1.edges == {("y", "x"): 1}


def test_unsorted_input_and_empty_windows():
    passes = [Pass(700.0, "A", "x", "y"), Pass(10.0, "A", "x", "y")]
    ws = sliding_networks(passes, "A", 300, 300, end_time=900)
    assert [w.total for w in ws] == [1, 0, 1]


def test_window_starts_validation():
    assert window_starts(0, 60, 60) == [0.0]
    assert window_starts(181, 60, 60) == [0.0, 60.0, 120.0, 180.0]
    with pytest.raises(ValueError):
        window_starts(100, 0, 60)
