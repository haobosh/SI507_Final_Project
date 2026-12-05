"""Parse a StatsBomb event list into completed passes and match markers.

A *completed pass* is an event of type "Pass" whose ``pass`` object has no ``outcome``
(StatsBomb only records an outcome for incomplete, out, offside or unknown passes) and
names a recipient. Penalty shoot-outs (period 5) are ignored.

Times are seconds from kick-off on StatsBomb's running clock: ``minute`` keeps counting
across halves (the second half starts at minute 45), so ``t = minute * 60 + second``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SHOOTOUT_PERIOD = 5


@dataclass(frozen=True, order=True)
class Pass:
    """One completed pass. Ordered by time ``t`` first.

    Invariants: ``t >= 0``; passer and recipient are different players of ``team``.
    """

    t: float
    team: str
    passer: str
    recipient: str
    period: int = 1

    def __post_init__(self) -> None:
        if self.t < 0:
            raise ValueError("pass time must be non-negative")
        if self.passer == self.recipient:
            raise ValueError("passer and recipient must be different players")


@dataclass(frozen=True)
class Marker:
    """A goal or substitution, used to mark moments on the timeline."""

    t: float
    kind: str  # "goal" or "sub"
    team: str
    label: str


@dataclass
class MatchEvents:
    """Completed passes and markers of one match, both sorted by time."""

    teams: list[str]
    passes: list[Pass] = field(default_factory=list)
    markers: list[Marker] = field(default_factory=list)
    end_time: float = 0.0

    def passes_for(self, team: str) -> list[Pass]:
        """Completed passes by ``team``, in time order."""
        return [p for p in self.passes if p.team == team]


def _time(ev: dict) -> float:
    return ev.get("minute", 0) * 60 + ev.get("second", 0)


def parse_events(raw: list[dict]) -> MatchEvents:
    """Build a MatchEvents from a raw StatsBomb event list."""
    teams: list[str] = []
    passes: list[Pass] = []
    markers: list[Marker] = []
    end_time = 0.0
    for ev in raw:
        etype = ev.get("type", {}).get("name")
        team = ev.get("team", {}).get("name")
        if etype == "Starting XI" and team not in teams:
            teams.append(team)
        if ev.get("period") == SHOOTOUT_PERIOD:
            continue
        t = _time(ev)
        end_time = max(end_time, t)
        if etype == "Pass":
            p = ev.get("pass", {})
            if "outcome" in p or "recipient" not in p:
                continue
            passer, recipient = ev["player"]["name"], p["recipient"]["name"]
            if passer == recipient:  # rare data glitch; not a link between players
                continue
            passes.append(Pass(t, team, passer, recipient, ev.get("period", 1)))
        elif etype == "Shot" and ev.get("shot", {}).get("outcome", {}).get("name") == "Goal":
            markers.append(Marker(t, "goal", team, ev["player"]["name"]))
        elif etype == "Own Goal For":
            # Recorded on the team that benefits; the paired "Own Goal Against" is skipped.
            markers.append(Marker(t, "goal", team, "own goal"))
        elif etype == "Substitution":
            out_name = ev["player"]["name"]
            in_name = ev.get("substitution", {}).get("replacement", {}).get("name", "?")
            markers.append(Marker(t, "sub", team, f"{out_name} -> {in_name}"))
    passes.sort()
    markers.sort(key=lambda m: m.t)
    return MatchEvents(teams=teams, passes=passes, markers=markers, end_time=end_time)
