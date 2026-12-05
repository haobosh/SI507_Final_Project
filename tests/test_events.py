"""Which raw StatsBomb events become passes and markers."""
from passnet.events import parse_events


def lineup(team):
    return {"type": {"name": "Starting XI"}, "team": {"name": team}, "minute": 0, "second": 0, "period": 1}


def test_only_completed_passes_with_a_recipient_are_kept(make_pass):
    raw = [lineup("A"), lineup("B"),
           make_pass(1, 5, "A", "x", "y"),
           make_pass(2, 0, "A", "x", "y", outcome="Incomplete"),
           make_pass(3, 0, "A", "x", recipient=None),             # no recipient recorded
           make_pass(4, 0, "B", "u", "v", outcome="Out"),
           make_pass(120, 0, "A", "x", "y", period=5)]             # shoot-out: ignored
    ev = parse_events(raw)
    assert ev.teams == ["A", "B"]
    assert [(p.t, p.passer, p.recipient) for p in ev.passes] == [(65.0, "x", "y")]


def test_time_uses_running_clock_and_passes_are_sorted(make_pass):
    raw = [make_pass(46, 30, "A", "x", "y", period=2), make_pass(10, 0, "A", "y", "x")]
    ev = parse_events(raw)
    assert [p.t for p in ev.passes] == [600.0, 46 * 60 + 30]
    assert ev.end_time == 46 * 60 + 30


def test_goals_and_own_goals_are_credited_to_the_scoring_side():
    raw = [
        {"type": {"name": "Shot"}, "team": {"name": "A"}, "player": {"name": "s"}, "minute": 10,
         "second": 0, "period": 1, "shot": {"outcome": {"name": "Goal"}}},
        {"type": {"name": "Shot"}, "team": {"name": "A"}, "player": {"name": "s"}, "minute": 11,
         "second": 0, "period": 1, "shot": {"outcome": {"name": "Saved"}}},
        {"type": {"name": "Own Goal Against"}, "team": {"name": "A"}, "player": {"name": "d"},
         "minute": 20, "second": 0, "period": 1},
        {"type": {"name": "Own Goal For"}, "team": {"name": "B"}, "player": {"name": "z"},
         "minute": 20, "second": 0, "period": 1},
        {"type": {"name": "Substitution"}, "team": {"name": "B"}, "player": {"name": "o"},
         "minute": 60, "second": 0, "period": 2, "substitution": {"replacement": {"name": "i"}}},
    ]
    ev = parse_events(raw)
    goals = [(m.t, m.team) for m in ev.markers if m.kind == "goal"]
    assert goals == [(600, "A"), (1200, "B")]
    subs = [m.label for m in ev.markers if m.kind == "sub"]
    assert subs == ["o -> i"]
