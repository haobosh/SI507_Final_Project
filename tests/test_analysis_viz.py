"""Helpers behind the Streamlit views: positions, score, rankings, drawing geometry."""
import math

import pytest

from passnet.analysis import (average_positions, passes_between, player_table, score_at,
                              short_names, team_summary)
from passnet.events import Marker, Pass
from passnet.network import PassNetwork
from passnet.viz import PITCH_Y, animated_network_figure, edge_bucket, segment
from passnet.events import MatchEvents


def test_average_position_uses_pass_start_for_passer_and_end_for_recipient():
    passes = [Pass(1, "A", "x", "y", start=(10, 20), end=(50, 40)),
              Pass(2, "A", "y", "x", start=(60, 40), end=(20, 20)),
              Pass(3, "A", "x", "z")]                       # no locations: ignored
    pos = average_positions(passes, "A")
    assert pos["x"] == (15, 20)    # passed from (10,20), received at (20,20)
    assert pos["y"] == (55, 40)    # received at (50,40), passed from (60,40)
    assert "z" not in pos


def test_passes_between_is_half_open():
    passes = [Pass(t, "A", "x", "y") for t in (0, 59, 60, 119, 120)]
    assert [p.t for p in passes_between(passes, 60, 120)] == [60, 119]


def test_score_counts_goals_strictly_before_t():
    ms = [Marker(600, "goal", "H", "a"), Marker(1200, "sub", "A", "b"), Marker(1800, "goal", "A", "c")]
    assert score_at(ms, "H", "A", 600) == (0, 0)   # same rule as windows: end is exclusive
    assert score_at(ms, "H", "A", 601) == (1, 0)
    assert score_at(ms, "H", "A", 5400) == (1, 1)


def test_short_names_disambiguate_shared_surnames():
    names = short_names(["Mesut Özil", "Aaron Ramsey", "Danny Ramsey", "Pelé"])
    assert names["Mesut Özil"] == "Özil"
    assert {names["Aaron Ramsey"], names["Danny Ramsey"]} == {"A. Ramsey", "D. Ramsey"}
    assert names["Pelé"] == "Pelé"


def test_player_table_separates_volume_from_connection():
    """'mid' makes the fewest passes but every route between the others runs through them."""
    passes = []
    for t, (a, b) in enumerate([("d1", "mid"), ("mid", "st"), ("d1", "d2"), ("d2", "d1"),
                                ("d1", "d2"), ("d2", "d1"), ("st", "mid"), ("mid", "d1")]):
        passes.append(Pass(t, "A", a, b))
    net = PassNetwork.from_passes("A", passes)
    rows = {r["player"]: r for r in player_table(net, passes)}
    assert rows["mid"]["betweenness_rank"] == 1
    assert rows["mid"]["count_rank"] > 1
    assert rows["d1"]["made"] == 3 and rows["d1"]["count_rank"] == 1


def test_team_summary_numbers():
    net = PassNetwork("A")
    net.add_pass("a", "b", 6)
    net.add_pass("b", "c", 3)
    net.add_pass("c", "a", 1)
    s = team_summary(net)
    assert (s["passes"], s["players"], s["links"]) == (10, 3, 3)
    assert s["density"] == 0.5 and s["top3_share"] == 1.0
    assert s["top_link"] == "a -> b (6)"
    assert team_summary(PassNetwork("B"))["passes"] == 0


def test_segment_runs_from_passer_to_recipient_and_opposite_directions_do_not_overlap():
    ab = segment((10, 40), (50, 40))
    ba = segment((50, 40), (10, 40))
    assert ab[0] < ab[2]                 # drawn left to right
    assert ba[0] > ba[2]
    assert ab[1] != ba[1]                # shifted to opposite sides
    assert abs(ab[1] - (PITCH_Y - 40)) == pytest.approx(abs(ba[1] - (PITCH_Y - 40)))
    assert segment((10, 40), (11, 40)) is None   # too short to draw


def test_edge_bucket_scales_with_window_length():
    assert edge_bucket(1, 1.0) == 0
    assert edge_bucket(8, 1.0) == 4
    assert edge_bucket(8, 3.0) < edge_bucket(24, 3.0) == 4


def test_animation_has_one_frame_per_window_and_fixed_trace_count():
    passes = [Pass(float(t), team, a, b, start=(30 + t % 50, 20), end=(40 + t % 60, 50))
              for t in range(0, 1200, 7) for team, a, b in (("H", "h1", "h2"), ("A", "a1", "a2"))]
    ev = MatchEvents(teams=["H", "A"], passes=sorted(passes),
                     markers=[Marker(300, "goal", "A", "x")], end_time=1200)
    fig = animated_network_figure(ev, "H", "A", width_min=5, step_min=1)
    assert len(fig.frames) == 20
    assert all(len(f.data) == len(fig.data) for f in fig.frames)
    assert fig.frames[0].layout.title.text.endswith("H 0–0 A")
    assert fig.frames[1].layout.title.text.endswith("H 0–1 A")   # window 1'–6' includes the 5' goal
    angles = fig.frames[0].data[5].marker.angle
    assert all(-180 <= a <= 180 and not math.isnan(a) for a in angles)
