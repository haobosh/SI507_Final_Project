"""Style features, leave-one-out profiles, odds residuals and the matchup interaction test."""
import random
from datetime import date

import pytest

from passnet.events import MatchEvents, Pass, Pressure
from passnet.matching import Match
from passnet.style import (ProfileIndex, cell_means, did, direction, expected_points, interaction_test,
                           matchup_rows, median_split, points_residual, quantile_bins, team_style)


def test_direction_boundaries():
    assert direction(10, 0) == "forward"
    assert direction(10, 10) == "forward"      # exactly 45° counts as forward
    assert direction(10, -10.01) == "lateral"
    assert direction(-5, 2) == "backward"
    assert direction(0, 8) == "lateral"
    assert direction(0, 0) == "lateral"


def test_team_style_counts_only_own_located_passes_and_high_presses():
    passes = [Pass(1, "A", "a", "b", start=(20, 40), end=(60, 40)),    # forward 40 yd, own half, long
              Pass(2, "A", "b", "a", start=(60, 40), end=(60, 60)),    # lateral
              Pass(3, "A", "a", "b", start=(70, 40), end=(65, 40)),    # backward
              Pass(4, "A", "b", "a"),                                  # no location
              Pass(5, "B", "x", "y", start=(10, 10), end=(90, 10))]    # other team
    ev = MatchEvents(teams=["A", "B"], passes=passes, end_time=600,
                     pressures=[Pressure(1, "A", 80, 40), Pressure(2, "A", 30, 40), Pressure(3, "B", 90, 9)])
    s = team_style(ev, "A")
    assert s["pass_share"] == pytest.approx(4 / 5)
    assert (s["forward_share"], s["lateral_share"], s["backward_share"]) == pytest.approx((1 / 3, 1 / 3, 1 / 3))
    assert s["progression"] == pytest.approx((40 + 0 - 5) / 3)
    assert s["long_share"] == pytest.approx(1 / 3)
    assert s["own_half_share"] == pytest.approx(1 / 3)
    assert s["press_high_per_min"] == pytest.approx(1 / 10)   # one press at x >= 60 in 10 minutes
    assert s["reciprocity"] == 1.0


def test_leave_one_out_profile_equals_mean_of_other_matches():
    idx = ProfileIndex(fields=("f",))
    values = {1: 0.2, 2: 0.4, 3: 0.9}
    for mid, v in values.items():
        idx.add("L", "T", mid, {"f": v})
    assert idx.profile("L", "T", 1)["f"] == pytest.approx((0.4 + 0.9) / 2)
    assert idx.profile("L", "T", 3)["f"] == pytest.approx((0.2 + 0.4) / 2)
    assert idx.season_profile("L", "T")["f"] == pytest.approx(0.5)
    assert idx.profile("L", "T", 99) is None
    assert idx.profile("OTHER", "T", 1) is None          # profiles are per league season
    with pytest.raises(ValueError):
        idx.add("L", "T", 1, {"f": 0.0})


def test_profile_never_includes_the_match_itself():
    """If it did, a team's own result-driven style would leak into its 'pre-match' profile."""
    idx = ProfileIndex(fields=("f",))
    idx.add("L", "T", 1, {"f": 100.0})
    idx.add("L", "T", 2, {"f": 0.0})
    assert idx.profile("L", "T", 1)["f"] == 0.0
    single = ProfileIndex(fields=("f",))
    single.add("L", "U", 1, {"f": 5.0})
    assert single.profile("L", "U", 1) is None


def make_match(mid, hg, ag, ph, pd):
    return Match(mid, "L", date(2016, 1, mid), "H", "A", hg, ag, ph, pd, 1 - ph - pd)


def test_points_residual_is_from_the_underdog_side():
    m = make_match(1, 0, 1, 0.7, 0.2)           # away underdog (p=0.1) wins
    assert expected_points(0.1, 0.2) == pytest.approx(0.5)
    assert points_residual(m) == pytest.approx(3 - 0.5)
    m2 = make_match(2, 1, 1, 0.2, 0.3)          # home underdog draws
    assert points_residual(m2) == pytest.approx(1 - (0.6 + 0.3))
    m3 = make_match(3, 2, 0, 0.7, 0.2)          # underdog loses
    assert points_residual(m3) == pytest.approx(-0.5)


def test_matchup_rows_skip_teams_without_other_matches():
    idx = ProfileIndex(fields=("forward_share",))
    m1, m2 = make_match(1, 0, 1, 0.7, 0.2), make_match(2, 2, 0, 0.7, 0.2)
    for m in (m1, m2):
        idx.add("L", "H", m.match_id, {"forward_share": 0.3})
        idx.add("L", "A", m.match_id, {"forward_share": 0.5})
    rows = matchup_rows([m1, m2], idx)
    assert [r["underdog"] for r in rows] == ["A", "A"]
    assert rows[0]["u_forward_share"] == 0.5 and rows[0]["f_forward_share"] == 0.3
    lone = ProfileIndex(fields=("forward_share",))
    lone.add("L", "H", 1, {"forward_share": 0.3})
    lone.add("L", "A", 1, {"forward_share": 0.5})
    assert matchup_rows([m1], lone) == []


def test_splits_and_bins():
    assert median_split([1, 2, 3, 4]) == [0, 0, 1, 1]
    assert median_split([5, 1, 5, 1, 3]) == [1, 0, 1, 0, 0]
    assert quantile_bins([10, 30, 20, 40, 50, 60], 3) == [0, 1, 0, 1, 2, 2]


def test_did_cancels_main_effects_and_finds_interactions():
    a = [0, 0, 1, 1] * 25
    b = [0, 1, 0, 1] * 25
    main_only = [0.3 * x + 0.5 * y for x, y in zip(a, b)]     # additive: no interaction
    assert did(main_only, a, b) == pytest.approx(0.0)
    clash = [1.0 if (x and y) else 0.0 for x, y in zip(a, b)]  # only the HH cell is special
    assert did(clash, a, b) == pytest.approx(1.0)
    cells = cell_means(clash, a, b, 2)
    assert cells[(1, 1)] == (1.0, 25) and cells[(0, 0)] == (0.0, 25)


def _rows(n, effect, seed):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        u, f = rng.random(), rng.random()
        clash = effect if (u > 0.5 and f > 0.5) else 0.0
        rows.append({"residual": clash + rng.gauss(0, 1), "u_x": u, "f_y": f})
    return rows


def test_interaction_test_detects_a_planted_clash_and_not_noise():
    planted = interaction_test(_rows(800, 1.0, 1), "x", "y", n_perm=500)
    assert planted.interaction > 0.5 and planted.p_value < 0.01
    null = interaction_test(_rows(800, 0.0, 2), "x", "y", n_perm=500)
    assert null.p_value > 0.05
    assert sum(n for _, n in planted.cells.values()) == 800
