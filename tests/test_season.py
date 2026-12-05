"""Season-scale analysis: caching, group selection, phase cut, metrics and the test statistic."""
from datetime import date

import pytest

from passnet import windows as windows_mod
from passnet.events import Marker, MatchEvents, Pass
from passnet.matching import Match
from passnet.network import PassNetwork
from passnet.season import (control_matches, from_compact, level_phase_end, load_compact_events,
                            match_rows, permutation_p_value, reciprocity, to_compact)

from conftest import random_passes


def make_match(mid, hg, ag, ph, pa):
    return Match(mid, "X", date(2016, 1, 1), "H", "A", hg, ag, ph, 1 - ph - pa, pa)


def small_events():
    passes = [Pass(10, "H", "h1", "h2", start=(30, 40), end=(50, 40)),
              Pass(20, "H", "h2", "h1"), Pass(30, "A", "a1", "a2"),
              Pass(700, "A", "a1", "a2"), Pass(800, "H", "h1", "h2")]
    return MatchEvents(teams=["H", "A"], passes=passes,
                       markers=[Marker(600, "goal", "A", "a2"), Marker(650, "sub", "H", "x -> y")],
                       end_time=5400)


def test_compact_round_trip_keeps_everything(tmp_path):
    ev = small_events()
    back = from_compact(to_compact(ev))
    assert back.passes == ev.passes
    assert [(p.start, p.end) for p in back.passes] == [(p.start, p.end) for p in ev.passes]
    assert back.markers == ev.markers and back.teams == ev.teams and back.end_time == ev.end_time


def test_compact_cache_is_read_without_downloading(tmp_path, monkeypatch):
    import gzip
    import json
    with gzip.open(tmp_path / "1.json.gz", "wt", encoding="utf-8") as f:
        json.dump(to_compact(small_events()), f)
    monkeypatch.setattr("passnet.season.load_events", lambda *a, **k: pytest.fail("should not download"))
    assert load_compact_events(1, compact_dir=tmp_path).passes == small_events().passes


def test_control_group_is_underdogs_that_lost_and_is_reproducible():
    ms = [make_match(1, 0, 1, 0.7, 0.1),   # upset: excluded
          make_match(2, 2, 0, 0.7, 0.1),   # underdog (away) lost: control
          make_match(3, 1, 1, 0.7, 0.1),   # draw: excluded
          make_match(4, 0, 2, 0.15, 0.6),  # underdog (home) lost: control
          make_match(5, 2, 0, 0.5, 0.35)]  # no side <= 0.30: excluded
    assert [m.match_id for m in control_matches(ms, 10)] == [2, 4]
    assert control_matches(ms, 1, seed=1) == control_matches(ms, 1, seed=1)
    assert len(control_matches(ms, 1)) == 1


def test_level_phase_ends_at_first_goal_or_full_time():
    ev = small_events()
    assert level_phase_end(ev) == 600
    ev.markers = [m for m in ev.markers if m.kind != "goal"]
    assert level_phase_end(ev) == 5400


def test_match_rows_cut_the_level_phase_and_shares_add_up():
    rows = match_rows(make_match(9, 0, 1, 0.7, 0.1), small_events(), "upset")
    by = {(r["team"], r["phase"]): r for r in rows}
    assert by[("H", "full")]["passes"] == 3 and by[("A", "full")]["passes"] == 2
    assert by[("H", "level")]["passes"] == 2 and by[("A", "level")]["passes"] == 1   # before 600 s
    assert by[("H", "level")]["pass_share"] + by[("A", "level")]["pass_share"] == pytest.approx(1.0)
    assert by[("A", "full")]["role"] == "underdog" and by[("A", "full")]["won"] == 1
    assert by[("H", "level")]["minutes"] == 10.0
    assert by[("H", "level")]["reciprocity"] == 1.0   # h1->h2 and h2->h1


def test_reciprocity():
    net = PassNetwork("A")
    assert reciprocity(net) == 0.0
    net.add_pass("a", "b")
    net.add_pass("b", "a")
    net.add_pass("a", "c")
    assert reciprocity(net) == pytest.approx(2 / 3)


def test_permutation_test_separates_real_gaps_from_noise():
    same = [1.0, 2.0, 3.0, 4.0, 5.0] * 8
    assert permutation_p_value(same, list(same), n_perm=500) > 0.9
    low, high = [float(x) for x in range(40)], [float(x) + 30 for x in range(40)]
    assert permutation_p_value(low, high, n_perm=500) < 0.01
    assert permutation_p_value(low, high, n_perm=200, seed=3) == permutation_p_value(low, high, n_perm=200, seed=3)


def test_incremental_windows_touch_each_pass_at_most_twice(monkeypatch):
    """Complexity contract, checked by counting operations instead of timing:
    the incremental version adds and removes each pass at most once (<= 2P updates),
    while rebuilding every window adds each pass once per window that contains it."""
    counts = {"add": 0, "remove": 0}
    orig_add, orig_remove = PassNetwork.add_pass, PassNetwork.remove_pass

    def add(self, *a, **k):
        counts["add"] += 1
        return orig_add(self, *a, **k)

    def remove(self, *a, **k):
        counts["remove"] += 1
        return orig_remove(self, *a, **k)

    monkeypatch.setattr(PassNetwork, "add_pass", add)
    monkeypatch.setattr(PassNetwork, "remove_pass", remove)
    passes = random_passes(11, n=400)
    p = sum(1 for x in passes if x.team == "A")

    windows_mod.sliding_networks(passes, "A", 600, 10, 5400)
    assert counts["add"] <= p and counts["remove"] <= p

    counts.update(add=0, remove=0)
    windows_mod.sliding_networks_naive(passes, "A", 600, 10, 5400)
    assert counts["add"] > 40 * p   # each pass sits in about 600/10 = 60 windows


def test_compare_underdogs_drops_short_phases_and_uses_only_underdogs():
    from passnet.season import compare_underdogs
    def row(group, role, minutes, share):
        return {"phase": "level", "group": group, "role": role, "minutes": minutes, "pass_share": share,
                **{f: 0.0 for f in ("passes", "passes_per_min", "players", "links", "density",
                                    "top3_share", "max_betweenness", "reciprocity")}}
    rows = [row("upset", "underdog", 30, 0.6), row("upset", "underdog", 2, 1.0),
            row("control", "underdog", 30, 0.3), row("control", "favourite", 30, 0.9)]
    c = {x["metric"]: x for x in compare_underdogs(rows, "level", n_perm=0, min_minutes=5)}["pass_share"]
    assert (c["n_won"], c["n_lost"], c["won_median"], c["lost_median"]) == (1, 1, 0.6, 0.3)
