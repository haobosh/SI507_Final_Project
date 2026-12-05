"""Odds -> probabilities, the Match invariants, and pairing the two data sources."""
from datetime import date

import pytest

from passnet.catalog import UpsetCatalog
from passnet.matching import Match, implied_probabilities, match_league, name_similarity


def sb_match(mid, day, home, away, hs, as_):
    return {"match_id": mid, "match_date": day, "home_team": {"home_team_name": home},
            "away_team": {"away_team_name": away}, "home_score": hs, "away_score": as_}


def fd_row(day, home, away, hg, ag, oh="2.0", od="3.5", oa="4.0"):
    return {"Date": day, "HomeTeam": home, "AwayTeam": away, "FTHG": str(hg), "FTAG": str(ag),
            "B365H": oh, "B365D": od, "B365A": oa}


def make_match(**kw):
    base = dict(match_id=1, league="X", date=date(2016, 1, 1), home="H", away="A",
                home_goals=0, away_goals=1, p_home=0.6, p_draw=0.25, p_away=0.15)
    base.update(kw)
    return Match(**base)


def test_implied_probabilities_remove_margin_and_keep_order():
    ph, pd, pa = implied_probabilities(1.5, 4.0, 7.0)
    assert ph + pd + pa == pytest.approx(1.0)
    assert ph > pd > pa
    # Raw 1/odds sums to more than 1 (the bookmaker margin); each normalised value is smaller.
    assert ph < 1 / 1.5


def test_implied_probabilities_reject_impossible_odds():
    with pytest.raises(ValueError):
        implied_probabilities(1.0, 3.0, 5.0)


def test_match_invariants_reject_bad_probabilities():
    with pytest.raises(ValueError):
        make_match(p_home=0.6, p_draw=0.3, p_away=0.3)  # sums to 1.2
    with pytest.raises(ValueError):
        make_match(home_goals=-1)


def test_upset_uses_winner_probability_not_underdog_label():
    away_upset = make_match(home_goals=0, away_goals=1, p_home=0.6, p_draw=0.25, p_away=0.15)
    assert away_upset.winner == "A" and away_upset.is_upset(0.30)
    favourite_won = make_match(home_goals=2, away_goals=0)
    assert not favourite_won.is_upset(0.30)
    draw = make_match(home_goals=1, away_goals=1)
    assert draw.winner is None and not draw.is_upset(0.99)
    # Threshold is inclusive.
    assert away_upset.is_upset(0.15) and not away_upset.is_upset(0.149)


def test_name_similarity_handles_source_spellings():
    assert name_similarity("Manchester United", "Man United") >= 0.6
    assert name_similarity("West Ham United", "West Ham") == 1.0
    assert name_similarity("Deportivo Alavés", "Alaves") == 1.0
    assert name_similarity("Manchester City", "Man United") < name_similarity("Manchester City", "Man City")


def test_match_league_pairs_by_date_score_and_name():
    sb = [sb_match(10, "2015-08-09", "Arsenal", "West Ham United", 0, 2),
          sb_match(11, "2015-08-09", "Manchester City", "Chelsea", 3, 0)]
    fd = [fd_row("09/08/15", "Man City", "Chelsea", 3, 0, "2.2", "3.4", "3.3"),
          fd_row("09/08/2015", "Arsenal", "West Ham", 0, 2, "1.3", "5.5", "11")]
    matched, unmatched = match_league("EPL", sb, fd)
    assert unmatched == []
    by_id = {m.match_id: m for m in matched}
    assert by_id[10].p_home > 0.7 and by_id[10].is_upset()  # odds came from the Arsenal row
    assert not by_id[11].is_upset()


def test_match_league_refuses_rows_with_a_different_score_or_date():
    sb = [sb_match(10, "2015-08-09", "Arsenal", "West Ham United", 0, 2)]
    wrong_score = [fd_row("09/08/2015", "Arsenal", "West Ham", 1, 2)]
    wrong_date = [fd_row("10/08/2015", "Arsenal", "West Ham", 0, 2)]
    assert match_league("EPL", sb, wrong_score)[0] == []
    assert match_league("EPL", sb, wrong_date)[0] == []


def test_match_league_picks_the_right_row_when_two_games_share_date_and_score():
    sb = [sb_match(10, "2015-08-09", "Everton", "Watford", 2, 2)]
    fd = [fd_row("09/08/2015", "Leicester", "Sunderland", 2, 2, "1.9", "3.5", "4.5"),
          fd_row("09/08/2015", "Everton", "Watford", 2, 2, "1.6", "4.0", "6.0")]
    (m,), _ = match_league("EPL", sb, fd)
    assert m.p_home == pytest.approx(implied_probabilities(1.6, 4.0, 6.0)[0])


def test_catalog_sorts_upsets_by_surprise_and_filters():
    ms = [make_match(match_id=1, p_home=0.6, p_draw=0.25, p_away=0.15),
          make_match(match_id=2, p_home=0.8, p_draw=0.15, p_away=0.05, league="Y"),
          make_match(match_id=3, home_goals=3)]
    cat = UpsetCatalog(ms)
    assert [m.match_id for m in cat.upsets()] == [2, 1]
    assert [m.match_id for m in cat.upsets(league="X")] == [1]
    assert cat.get(3).winner == "H"
    with pytest.raises(ValueError):
        UpsetCatalog([make_match(match_id=1), make_match(match_id=1)])
