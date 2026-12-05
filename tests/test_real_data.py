"""Falsification check on real StatsBomb files. Skipped unless the data is cached
(run ``python -m passnet.load --match 3754141`` once to download it)."""
import json

import pytest

from passnet.events import parse_events
from passnet.network import PassNetwork
from passnet.sources import DEFAULT_DATA_DIR
from passnet.windows import sliding_networks

EVENTS = DEFAULT_DATA_DIR / "statsbomb" / "events" / "3754141.json"


@pytest.mark.skipif(not EVENTS.exists(), reason="real event file not downloaded")
def test_real_match_windows_add_up_to_raw_completed_passes():
    raw = json.loads(EVENTS.read_text(encoding="utf-8"))
    ev = parse_events(raw)
    for team in ev.teams:
        # Count straight from the raw JSON, independently of parse_events.
        raw_count = sum(1 for e in raw if e["type"]["name"] == "Pass" and e["team"]["name"] == team
                        and "outcome" not in e["pass"] and "recipient" in e["pass"] and e["period"] != 5
                        and e["player"]["name"] != e["pass"]["recipient"]["name"])
        full = PassNetwork.from_passes(team, ev.passes)
        windows = sliding_networks(ev.passes, team, 300, 300, ev.end_time)
        assert full.total_weight == raw_count
        assert sum(w.total for w in windows) == raw_count
