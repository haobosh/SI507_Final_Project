"""Shared helpers: build small StatsBomb-shaped events so tests run offline."""
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from passnet.events import Pass  # noqa: E402


def sb_pass(minute, second, team, passer, recipient=None, outcome=None, period=1):
    """One StatsBomb-shaped Pass event."""
    p = {}
    if recipient is not None:
        p["recipient"] = {"name": recipient}
    if outcome is not None:
        p["outcome"] = {"name": outcome}
    return {"type": {"name": "Pass"}, "team": {"name": team}, "player": {"name": passer},
            "minute": minute, "second": second, "period": period, "pass": p}


@pytest.fixture
def make_pass():
    return sb_pass


def random_passes(seed, n=300, players=6, horizon=5400, teams=("A", "B")):
    """Random completed passes for property tests (deterministic per seed)."""
    rng = random.Random(seed)
    names = [f"p{i}" for i in range(players)]
    out = []
    for _ in range(n):
        a, b = rng.sample(names, 2)
        out.append(Pass(float(rng.randrange(horizon)), rng.choice(teams), a, b))
    return out
