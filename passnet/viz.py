"""Plotly figures: the animated two-team pass network and the passes-over-time chart.

Coordinates: StatsBomb x runs 0-120 towards the opponent's goal and y runs 0-80. Each
team's events are recorded attacking left to right, so both teams are drawn attacking
to the right on their own pitch. y is flipped for plotting (``80 - y``).
"""
from __future__ import annotations

import math

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from .analysis import average_positions, passes_between, score_at, short_names
from .events import MatchEvents, Point
from .windows import WindowNetwork, sliding_networks

PITCH_X, PITCH_Y = 120.0, 80.0
TEAM_COLORS = ("#d62728", "#1f77b4")
# Edge width buckets for a 10-minute window; thresholds scale with the window length.
BUCKET_MIN = (1, 2, 3, 5, 8)
BUCKET_WIDTH = (0.8, 1.6, 2.8, 4.2, 6.0)
BUCKET_ALPHA = (0.25, 0.4, 0.55, 0.7, 0.85)
NODE_SHRINK = 3.2  # stop lines short of the node centres
OFFSET = 1.1       # sideways shift so a->b and b->a are drawn as two lines


def plot_xy(p: Point) -> Point:
    return p[0], PITCH_Y - p[1]


def edge_bucket(weight: int, scale: float) -> int:
    """Index of the width bucket for ``weight`` passes (scale = window minutes / 10)."""
    idx = 0
    for i, lo in enumerate(BUCKET_MIN):
        if weight >= max(1.0, lo * scale):
            idx = i
    return idx


def segment(a: Point, b: Point) -> tuple[float, float, float, float] | None:
    """Plot coordinates for a directed line a->b, shifted to the passer's right and shortened.

    Returns None when the two points are too close to draw a line.
    """
    (x0, y0), (x1, y1) = plot_xy(a), plot_xy(b)
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    if length <= 2 * NODE_SHRINK:
        return None
    ux, uy = dx / length, dy / length
    nx, ny = uy, -ux  # right-hand normal
    return (x0 + ux * NODE_SHRINK + nx * OFFSET, y0 + uy * NODE_SHRINK + ny * OFFSET,
            x1 - ux * NODE_SHRINK + nx * OFFSET, y1 - uy * NODE_SHRINK + ny * OFFSET)


def pitch_shapes(xref: str, yref: str) -> list[dict]:
    """Outline, halfway line, centre circle and penalty boxes as Plotly shapes."""
    line = dict(color="#9a9a9a", width=1)
    rects = [(0, 0, 120, 80), (0, 18, 18, 62), (102, 18, 120, 62), (0, 30, 6, 50), (114, 30, 120, 50)]
    shapes = [dict(type="rect", x0=a, y0=b, x1=c, y1=d, line=line, xref=xref, yref=yref, layer="below")
              for a, b, c, d in rects]
    shapes.append(dict(type="line", x0=60, y0=0, x1=60, y1=80, line=line, xref=xref, yref=yref, layer="below"))
    shapes.append(dict(type="circle", x0=50, y0=30, x1=70, y1=50, line=line, xref=xref, yref=yref, layer="below"))
    return shapes


def team_frame_traces(window: WindowNetwork, positions: dict[str, Point], names: dict[str, str],
                      color: str, scale: float, xaxis: str, yaxis: str, all_players: list[str]) -> list[go.Scatter]:
    """The fixed list of traces for one team in one window.

    Always ``len(BUCKET_MIN)`` edge traces, then one arrow trace, then one node trace, so
    every animation frame has the same trace layout.
    """
    xs: list[list] = [[] for _ in BUCKET_MIN]
    ys: list[list] = [[] for _ in BUCKET_MIN]
    ax, ay, ang, atext = [], [], [], []
    made: dict[str, int] = {}
    got: dict[str, int] = {}
    for (a, b), w in window.edges.items():
        made[a] = made.get(a, 0) + w
        got[b] = got.get(b, 0) + w
        if a not in positions or b not in positions:
            continue
        seg = segment(positions[a], positions[b])
        if seg is None:
            continue
        x0, y0, x1, y1 = seg
        k = edge_bucket(w, scale)
        xs[k] += [x0, x1, None]
        ys[k] += [y0, y1, None]
        ax.append(x0 + 0.62 * (x1 - x0))
        ay.append(y0 + 0.62 * (y1 - y0))
        ang.append(math.degrees(math.atan2(x1 - x0, y1 - y0)))  # clockwise from "up"
        atext.append(f"{names.get(a, a)} → {names.get(b, b)}: {w}")
    traces = [
        go.Scatter(x=xs[k], y=ys[k], mode="lines", hoverinfo="skip", showlegend=False,
                   line=dict(color=color, width=BUCKET_WIDTH[k]), opacity=BUCKET_ALPHA[k],
                   xaxis=xaxis, yaxis=yaxis)
        for k in range(len(BUCKET_MIN))
    ]
    traces.append(go.Scatter(x=ax, y=ay, mode="markers", showlegend=False, hovertext=atext, hoverinfo="text",
                             marker=dict(symbol="arrow", size=9, angle=ang, color=color, opacity=0.8),
                             xaxis=xaxis, yaxis=yaxis))
    nx_, ny_, size, alpha, text, hover = [], [], [], [], [], []
    for p in all_players:
        if p not in positions:
            continue
        x, y = plot_xy(positions[p])
        involvement = made.get(p, 0) + got.get(p, 0)
        nx_.append(x)
        ny_.append(y)
        size.append(10 + 3.2 * math.sqrt(involvement))
        alpha.append(0.95 if involvement else 0.2)
        text.append(names.get(p, p))
        hover.append(f"{p}<br>made {made.get(p, 0)}, received {got.get(p, 0)}")
    traces.append(go.Scatter(x=nx_, y=ny_, mode="markers+text", text=text, textposition="top center",
                             textfont=dict(size=10), hovertext=hover, hoverinfo="text", showlegend=False,
                             marker=dict(size=size, color=color, opacity=alpha, line=dict(color="white", width=1)),
                             xaxis=xaxis, yaxis=yaxis))
    return traces


def animated_network_figure(ev: MatchEvents, home: str, away: str, width_min: float = 10,
                            step_min: float = 1, moving_positions: bool = False) -> go.Figure:
    """Both teams' pass networks as an animation over sliding windows.

    Uses ``sliding_networks`` (incremental) for the edges. Node positions are each player's
    whole-match average, or (``moving_positions``) the average within each window, falling
    back to the whole-match average for players with no located pass in that window.
    """
    width, step = width_min * 60, step_min * 60
    scale = width_min / 10
    teams = [home, away]
    per_team = []
    for team in teams:
        passes = ev.passes_for(team)
        players = sorted({p.passer for p in passes} | {p.recipient for p in passes})
        per_team.append({
            "passes": passes,
            "players": players,
            "names": short_names(players),
            "full_pos": average_positions(passes, team),
            "windows": sliding_networks(passes, team, width, step, ev.end_time),
        })
    n_frames = len(per_team[0]["windows"])

    def frame_data(i: int) -> list[go.Scatter]:
        data = []
        for j, (team, info) in enumerate(zip(teams, per_team)):
            w = info["windows"][i]
            pos = dict(info["full_pos"])
            if moving_positions:
                pos.update(average_positions(passes_between(info["passes"], w.start, w.end), team))
            axis = "" if j == 0 else "2"
            data += team_frame_traces(w, pos, info["names"], TEAM_COLORS[j], scale,
                                      f"x{axis}", f"y{axis}", info["players"])
        return data

    def frame_title(i: int) -> str:
        w = per_team[0]["windows"][i]
        h, a = score_at(ev.markers, home, away, w.end)
        return f"{int(w.start // 60)}'–{int(w.end // 60)}'   {home} {h}–{a} {away}"

    fig = make_subplots(rows=1, cols=2, subplot_titles=(home, away), horizontal_spacing=0.04)
    for tr in frame_data(0):
        fig.add_trace(tr)
    fig.frames = [go.Frame(data=frame_data(i), name=str(i), layout=dict(title=dict(text=frame_title(i))))
                  for i in range(n_frames)]
    for shape in pitch_shapes("x", "y") + pitch_shapes("x2", "y2"):
        fig.add_shape(**shape)
    steps = [dict(method="animate", label=f"{int(per_team[0]['windows'][i].start // 60)}'",
                  args=[[str(i)], dict(mode="immediate", frame=dict(duration=0, redraw=True),
                                       transition=dict(duration=0))])
             for i in range(n_frames)]
    fig.update_layout(
        title=dict(text=frame_title(0)), height=520, margin=dict(l=10, r=10, t=80, b=10),
        plot_bgcolor="white",
        updatemenus=[dict(type="buttons", showactive=False, x=0.0, y=-0.02, xanchor="left", yanchor="top",
                          buttons=[dict(label="▶ Play", method="animate",
                                        args=[None, dict(frame=dict(duration=300, redraw=True),
                                                         transition=dict(duration=0), fromcurrent=True)]),
                                   dict(label="❚❚ Pause", method="animate",
                                        args=[[None], dict(mode="immediate", frame=dict(duration=0, redraw=False))])])],
        sliders=[dict(active=0, steps=steps, x=0.12, len=0.88, y=-0.02, yanchor="top",
                      currentvalue=dict(prefix="window starts at "))],
    )
    for axis in ("xaxis", "xaxis2"):
        fig.update_layout({axis: dict(range=[-2, 122], visible=False)})
    fig.update_layout(yaxis=dict(range=[-2, 82], visible=False, scaleanchor="x"),
                      yaxis2=dict(range=[-2, 82], visible=False, scaleanchor="x2"))
    return fig


def passes_timeline_figure(ev: MatchEvents, home: str, away: str, width_min: float = 5) -> go.Figure:
    """Completed passes per window for both teams, with goals and substitutions marked."""
    fig = go.Figure()
    for j, team in enumerate((home, away)):
        ws = sliding_networks(ev.passes, team, width_min * 60, width_min * 60, ev.end_time)
        fig.add_trace(go.Scatter(x=[w.start / 60 + width_min / 2 for w in ws], y=[w.total for w in ws],
                                 mode="lines+markers", name=team, line=dict(color=TEAM_COLORS[j])))
    for m in ev.markers:
        color = TEAM_COLORS[0] if m.team == home else TEAM_COLORS[1]
        fig.add_vline(x=m.t / 60, line=dict(color=color, width=2 if m.kind == "goal" else 1,
                                            dash="solid" if m.kind == "goal" else "dot"))
        if m.kind == "goal":
            fig.add_annotation(x=m.t / 60, y=1.02, yref="paper", text="⚽", showarrow=False)
    fig.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10), xaxis_title="minute",
                      yaxis_title=f"completed passes per {width_min:g} min", plot_bgcolor="white",
                      legend=dict(orientation="h", y=1.15))
    return fig
