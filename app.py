"""Streamlit app: explore pass networks in football upsets.

Run with:  streamlit run app.py

Four ways to explore the data:
  1. Upset finder:     filter the matched matches by league, team and surprise threshold.
  2. Match network:    animated pass networks of both teams over sliding time windows.
  3. Players & links:  who passes most vs. who connects the team (betweenness), and the
                       strongest passing links, for any stretch of a match.
  4. Season patterns:  network metrics of underdogs that won vs. underdogs that lost,
                       across 478 matches (precomputed by ``python -m passnet.season``).
  5. Style matchups:   do the two teams' pre-match passing/pressing styles explain how far
                       the result landed from the odds? (``python -m passnet.style``)
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from passnet.analysis import passes_between, player_table, short_names, team_summary
from passnet.catalog import UpsetCatalog
from passnet.events import MatchEvents
from passnet.network import PassNetwork
from passnet.season import (METRIC_FIELDS, METRICS_CSV, MIN_LEVEL_MINUTES, compare_underdogs,
                            load_compact_events, read_csv)
from passnet.sources import LEAGUES
from passnet.style import (MATCHUP_CSV, PRIMARY, SECONDARY, STYLE_CSV, STYLE_FIELDS, STYLE_HELP,
                           cell_means, interaction_test, quantile_bins)
from passnet.viz import animated_network_figure, passes_timeline_figure

PAGES = ("Upset finder", "Match network", "Players & links", "Season patterns", "Style matchups")
METRIC_HELP = {
    "pass_share": "share of all completed passes in the match (or phase) made by this team",
    "passes": "completed passes",
    "passes_per_min": "completed passes per minute",
    "players": "players who passed or received",
    "links": "distinct passer → recipient pairs",
    "density": "links used / possible links",
    "top3_share": "share of passes made by the three busiest passers",
    "max_betweenness": "betweenness of the most central player",
    "reciprocity": "share of links that also go the other way",
}
DEFAULT_MATCH = 3754141  # Arsenal 0-2 West Ham, 2015-08-09

st.set_page_config(page_title="Upset pass networks", page_icon="⚽", layout="wide")


@st.cache_resource(show_spinner="Loading match lists and odds…")
def get_catalog() -> UpsetCatalog:
    return UpsetCatalog.build()[0]


@st.cache_data(show_spinner="Loading match events (first time downloads ~3 MB)…", max_entries=30)
def get_events(match_id: int) -> MatchEvents:
    return load_compact_events(match_id)


@st.cache_data(show_spinner=False)
def get_metrics() -> pd.DataFrame | None:
    return pd.DataFrame(read_csv()) if METRICS_CSV.exists() else None


@st.cache_data(show_spinner="Running permutation tests…")
def get_comparison(phase: str, min_minutes: float) -> pd.DataFrame:
    return pd.DataFrame(compare_underdogs(get_metrics().to_dict("records"), phase, 2000, min_minutes))


@st.cache_data(show_spinner=False)
def get_style_data() -> tuple[pd.DataFrame, pd.DataFrame] | None:
    if not (MATCHUP_CSV.exists() and STYLE_CSV.exists()):
        return None
    return (pd.read_csv(MATCHUP_CSV), pd.read_csv(STYLE_CSV))


@st.cache_data(show_spinner="Running permutation test…")
def get_interaction(ufeat: str, ffeat: str, n_perm: int = 5000):
    rows = get_style_data()[0].to_dict("records")
    r = interaction_test(rows, ufeat, ffeat, n_perm)
    return r.cells, r.interaction, r.p_value, r.n


@st.cache_data(show_spinner="Building animation frames…", max_entries=20)
def get_animation(match_id: int, width_min: int, moving: bool):
    m = get_catalog().get(match_id)
    return animated_network_figure(get_events(match_id), m.home, m.away, width_min, 1, moving)


def match_label(m) -> str:
    wp = m.winner_probability
    tag = f"  · winner {wp:.0%}" if wp is not None else ""
    return f"{m.date}  {m.home} {m.home_goals}–{m.away_goals} {m.away}{tag}"


def open_match(match_id: int, page: str) -> None:
    st.session_state.match_id = match_id
    st.session_state.page = page


def match_picker(catalog: UpsetCatalog, key: str) -> int:
    """Selectbox of matches (upsets first, or all), synced with the session's match."""
    only_upsets = st.toggle("Only upsets (winner's pre-match chance ≤ 30%)", value=True, key=f"{key}_only")
    pool = catalog.upsets(0.30) if only_upsets else list(catalog)
    ids = [m.match_id for m in pool]
    current = st.session_state.get("match_id", DEFAULT_MATCH)
    if current not in ids:
        ids.insert(0, current)
    choice = st.selectbox("Match", ids, index=ids.index(current), key=f"{key}_select",
                          format_func=lambda i: match_label(catalog.get(i)))
    st.session_state.match_id = choice
    return choice


# ----------------------------------------------------------------------------------------
def page_upsets(catalog: UpsetCatalog) -> None:
    st.header("Upset finder")
    st.caption("Win probabilities are the betting market's pre-match view: average decimal odds "
               "converted to probabilities with the bookmaker margin removed (Football-Data).")
    c1, c2, c3 = st.columns([2, 2, 1.4])
    names = {lg.name: key for key, lg in LEAGUES.items()}
    chosen = c1.multiselect("Leagues", list(names), default=list(names))
    threshold = c2.slider("Winner's pre-match win probability at most", 0.05, 0.50, 0.30, 0.01)
    team = c3.text_input("Team contains", "")

    rows = [m for key in (names[n] for n in chosen)
            for m in catalog.upsets(threshold, league=key, team=team.strip() or None)]
    rows.sort(key=lambda m: (m.winner_probability, m.date))
    total = sum(1 for m in catalog if m.league in {names[n] for n in chosen})
    k1, k2, k3 = st.columns(3)
    k1.metric("Matches in selected leagues", total)
    k2.metric("Upsets", len(rows))
    k3.metric("Share of matches", f"{len(rows) / total:.1%}" if total else "–")

    if not rows:
        st.info("No match fits these filters.")
        return
    df = pd.DataFrame([{
        "date": m.date, "league": LEAGUES[m.league].name, "home": m.home,
        "score": f"{m.home_goals}–{m.away_goals}", "away": m.away, "winner": m.winner,
        "winner's chance": round(m.winner_probability * 100, 1), "match_id": m.match_id,
    } for m in rows])
    st.write("Select a row, then open it in one of the other views.")
    event = st.dataframe(df, hide_index=True, width="stretch", on_select="rerun",
                         selection_mode="single-row",
                         column_config={"winner's chance": st.column_config.NumberColumn(format="%.1f%%")})
    selected = event.selection.rows
    if selected:
        mid = int(df.iloc[selected[0]]["match_id"])
        b1, b2, _ = st.columns([1, 1, 3])
        b1.button("Open in Match network", on_click=open_match, args=(mid, PAGES[1]), type="primary")
        b2.button("Open in Players & links", on_click=open_match, args=(mid, PAGES[2]))

    by_league = df.groupby("league").size().rename("upsets")
    st.bar_chart(by_league, horizontal=True, height=200)


# ----------------------------------------------------------------------------------------
def page_network(catalog: UpsetCatalog) -> None:
    st.header("Match network")
    mid = match_picker(catalog, "net")
    m = catalog.get(mid)
    ev = get_events(mid)
    c1, c2 = st.columns(2)
    width = c1.select_slider("Window length (minutes)", [5, 10, 15, 20, 30], value=10)
    moving = c2.radio("Player positions", ["Whole-match average", "Average within each window"],
                      horizontal=True) == "Average within each window"
    st.caption("Each dot is a player at their average passing position; both teams attack to the right. "
               "A line with an arrow is a passing link (direction of the passes), thicker for more passes "
               "in the window. Press ▶ Play or drag the slider; the window moves one minute at a time.")
    st.plotly_chart(get_animation(mid, width, moving), width="stretch")

    st.subheader("Passes over time")
    st.plotly_chart(passes_timeline_figure(ev, m.home, m.away, 5), width="stretch")
    marks = [{"minute": int(k.t // 60), "team": k.team, "event": "Goal" if k.kind == "goal" else "Substitution",
              "detail": k.label} for k in ev.markers]
    if marks:
        st.dataframe(pd.DataFrame(marks), hide_index=True, width="stretch")


# ----------------------------------------------------------------------------------------
def page_players(catalog: UpsetCatalog) -> None:
    st.header("Players & links")
    mid = match_picker(catalog, "pl")
    m = catalog.get(mid)
    ev = get_events(mid)
    end = int(ev.end_time // 60) + 1
    t0, t1 = st.slider("Minutes", 0, end, (0, end))
    span = passes_between(ev.passes, t0 * 60, t1 * 60)
    nets = {team: PassNetwork.from_passes(team, span) for team in (m.home, m.away)}

    st.subheader("Team comparison")
    underdog = m.underdog
    summary = []
    for team, net in nets.items():
        s = team_summary(net)
        s["role"] = "underdog" if team == underdog else "favourite"
        s["pre-match chance"] = f"{(m.p_home if team == m.home else m.p_away):.0%}"
        summary.append(s)
    cols = ["team", "role", "pre-match chance", "passes", "players", "links", "density", "top3_share",
            "most_central", "max_betweenness", "top_link"]
    st.dataframe(pd.DataFrame(summary)[cols], hide_index=True, width="stretch")
    st.caption("density = share of possible player-to-player links used · top3_share = share of passes "
               "made by the three busiest passers · betweenness = share of shortest passing routes between "
               "teammates that go through a player (more passes = shorter link)")

    team = st.radio("Team", list(nets), horizontal=True)
    net = nets[team]
    if net.total_weight == 0:
        st.info("No completed passes in this stretch.")
        return
    names = short_names(net.nodes())
    left, right = st.columns([3, 2])
    with left:
        st.markdown("**Volume vs. connection.** `count rank` ranks players by passes made (the simple "
                    "per-player count). `betweenness rank` comes from the pass network. Rows where they "
                    "differ are players whose role a count alone would misjudge.")
        table = pd.DataFrame(player_table(net, span))
        table["differs"] = table["count_rank"] != table["betweenness_rank"]
        st.dataframe(table, hide_index=True, width="stretch",
                     column_config={"differs": st.column_config.CheckboxColumn("ranks differ")})
    with right:
        st.markdown("**Strongest passing links**")
        links = pd.DataFrame([{"from": names[a], "to": names[b], "passes": w} for a, b, w in net.top_edges(10)])
        st.dataframe(links, hide_index=True, width="stretch")
        reverse = [{"pair": f"{names[a]} ⇄ {names[b]}", "a→b": w, "b→a": net.weight(b, a)}
                   for a, b, w in net.top_edges(5)]
        st.markdown("**Is the link two-way?**")
        st.dataframe(pd.DataFrame(reverse), hide_index=True, width="stretch")


# ----------------------------------------------------------------------------------------
def page_patterns(catalog: UpsetCatalog) -> None:
    st.header("Season patterns")
    df = get_metrics()
    if df is None:
        st.warning("No metrics file yet. Run `python -m passnet.season` once (downloads ~480 matches).")
        return
    st.markdown(
        "Two groups with the **same pre-match status**: underdogs (win chance ≤ 30%) that "
        "**won** (all 239 upsets) and underdogs that **lost** (239 matches sampled at random). "
        "Once a team leads, both teams change how they play, so the **level phase** (before the "
        "first goal) is the fairer comparison.")
    c1, c2, c3 = st.columns([1.3, 1.6, 1.1])
    phase_label = c1.radio("Phase", ["Level phase (before the first goal)", "Full match"], horizontal=True)
    phase = "level" if phase_label.startswith("Level") else "full"
    metric = c2.selectbox("Metric", METRIC_FIELDS, format_func=lambda f: f"{f} — {METRIC_HELP[f]}")
    min_minutes = c3.slider("Leave out phases shorter than (minutes)", 0, 20, int(MIN_LEVEL_MINUTES),
                            help="A first goal in minute 2 leaves a level phase of a few passes; "
                                 "shares and rates from so few passes are noise.")

    sub = df[(df["phase"] == phase) & (df["minutes"] >= min_minutes)]
    groups = [("Underdog won", (sub["role"] == "underdog") & (sub["group"] == "upset"), "#2ca02c"),
              ("Underdog lost", (sub["role"] == "underdog") & (sub["group"] == "control"), "#7f7f7f"),
              ("Favourite lost (upsets)", (sub["role"] == "favourite") & (sub["group"] == "upset"), "#d62728"),
              ("Favourite won", (sub["role"] == "favourite") & (sub["group"] == "control"), "#1f77b4")]
    fig = go.Figure()
    for name, mask, color in groups:
        part = sub[mask]
        fig.add_trace(go.Box(y=part[metric], name=f"{name} (n={len(part)})", marker_color=color,
                             boxpoints="all", jitter=0.4, pointpos=0, marker=dict(size=3, opacity=0.35),
                             customdata=part[["team", "date"]], boxmean=False,
                             hovertemplate="%{customdata[0]}<br>%{customdata[1]}<br>%{y}<extra></extra>"))
    fig.update_layout(height=430, showlegend=False, yaxis_title=metric, plot_bgcolor="white",
                      margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, width="stretch")

    st.subheader("Underdogs that won vs. underdogs that lost")
    comp = get_comparison(phase, float(min_minutes))
    comp["difference"] = comp["won_median"] - comp["lost_median"]
    st.dataframe(comp[["metric", "won_median", "lost_median", "difference", "p_value", "n_won", "n_lost"]],
                 hide_index=True, width="stretch",
                 column_config={"p_value": st.column_config.NumberColumn(format="%.3f"),
                                "won_median": st.column_config.NumberColumn(format="%.3f"),
                                "lost_median": st.column_config.NumberColumn(format="%.3f"),
                                "difference": st.column_config.NumberColumn(format="%+.3f")})
    st.caption("p_value: two-sided permutation test on the difference in medians (2,000 shuffles). "
               "With nine metrics tested, expect about one p below 0.1 by chance alone.")
    st.info("**How to read this.** These are descriptions, not causes. A favourite that rests players or "
            "has an off day passes less, and the underdog then gets more of the ball; the network cannot "
            "tell which came first. Pre-match odds also miss team news that the market had not priced in.")


# ----------------------------------------------------------------------------------------
def interaction_card(title: str, ufeat: str, ffeat: str) -> None:
    cells, inter, p, n = get_interaction(ufeat, ffeat)
    lab = {1: "high", 0: "low"}
    table = pd.DataFrame(
        [[f"{cells[(i, j)][0]:+.2f}  (n={cells[(i, j)][1]})" for j in (1, 0)] for i in (1, 0)],
        index=[f"underdog {ufeat}: {lab[i]}" for i in (1, 0)],
        columns=[f"favourite {ffeat}: {lab[j]}" for j in (1, 0)])
    st.markdown(f"**{title}**")
    st.table(table)
    st.markdown(f"Interaction (HH − HL) − (LH − LL) = **{inter:+.3f} points**, permutation p = **{p:.3f}** "
                f"({n} matches).")


def page_style(catalog: UpsetCatalog) -> None:
    st.header("Style matchups")
    data = get_style_data()
    if data is None:
        st.warning("No style data yet. Run `python -m passnet.style` once (downloads all 1,517 matches).")
        return
    mu, styles = data
    st.markdown(
        "Does the **combination** of styles explain results the betting market did not expect? "
        "For every match: the underdog's **residual** = points won − points the odds expected "
        "(3·p(win) + p(draw)). Each team's style is its average over its **other** matches that "
        "season, so it is known before kick-off and is not shaped by this match's score.")
    k1, k2, k3 = st.columns(3)
    k1.metric("Matches", len(mu))
    k2.metric("Mean underdog residual", f"{mu['residual'].mean():+.3f} pts")
    k3.metric("Underdog win rate vs. odds", f"{(mu['residual'] > 1.5).mean():.1%} vs {mu['p_underdog'].mean():.1%}")

    st.subheader("Hypotheses fixed before looking at the results")
    c1, c2 = st.columns(2)
    with c1:
        interaction_card("Primary: forward-passing underdog vs. sideways-passing favourite", *PRIMARY)
    with c2:
        interaction_card("Secondary: forward-passing underdog vs. high-pressing favourite", *SECONDARY)
    st.caption("Rows/columns split each feature at its median. A positive interaction means the underdog "
               "feature pays off more against favourites high in the other feature. p comes from shuffling "
               "results across matches 5,000 times while keeping each match's style pairing.")

    st.subheader("Explore any pairing")
    st.warning("Exploratory: with 11 × 11 pairings, some will look striking by chance. "
               "Treat anything found here as a question for new data, not an answer.")
    e1, e2, e3 = st.columns([2, 2, 1])
    ufeat = e1.selectbox("Underdog feature", STYLE_FIELDS, index=STYLE_FIELDS.index(PRIMARY[0]),
                         format_func=lambda f: f"{f} — {STYLE_HELP[f]}")
    ffeat = e2.selectbox("Favourite feature", STYLE_FIELDS, index=STYLE_FIELDS.index(PRIMARY[1]),
                         format_func=lambda f: f"{f} — {STYLE_HELP[f]}")
    k = e3.radio("Groups per feature", [2, 3, 4], horizontal=True)
    a = quantile_bins(mu[f"u_{ufeat}"].tolist(), k)
    b = quantile_bins(mu[f"f_{ffeat}"].tolist(), k)
    cells = cell_means(mu["residual"].tolist(), a, b, k)
    names = ["low", "high"] if k == 2 else ["low", "mid", "high"] if k == 3 else ["Q1", "Q2", "Q3", "Q4"]
    z = [[cells[(i, j)][0] for j in range(k)] for i in range(k)]
    text = [[f"{cells[(i, j)][0]:+.2f}<br>n={cells[(i, j)][1]}" for j in range(k)] for i in range(k)]
    # Fixed minimum scale: stretching colours to the largest cell would make noise of a few
    # hundredths of a point look as strong as a real effect.
    lim = max(0.5, max(abs(v) for row in z for v in row))
    fig = go.Figure(go.Heatmap(z=z, x=[f"fav {n}" for n in names], y=[f"underdog {n}" for n in names],
                               text=text, texttemplate="%{text}", colorscale="RdBu", zmid=0, zmin=-lim, zmax=lim,
                               colorbar=dict(title="mean<br>residual")))
    fig.update_layout(height=360, margin=dict(l=10, r=10, t=10, b=10),
                      xaxis_title=f"favourite {ffeat}", yaxis_title=f"underdog {ufeat}")
    st.plotly_chart(fig, width="stretch")
    if k == 2:
        _, inter, p, _ = get_interaction(ufeat, ffeat, 2000)
        st.markdown(f"Interaction = **{inter:+.3f}** points, permutation p = **{p:.3f}** (2,000 shuffles).")

    st.subheader("Team style map")
    season = styles.groupby(["league", "team"])[list(STYLE_FIELDS)].mean().reset_index()
    m1, m2 = st.columns(2)
    xf = m1.selectbox("x axis", STYLE_FIELDS, index=STYLE_FIELDS.index("forward_share"), key="map_x")
    yf = m2.selectbox("y axis", STYLE_FIELDS, index=STYLE_FIELDS.index("pass_share"), key="map_y")
    sc = go.Figure()
    for j, (lg, part) in enumerate(season.groupby("league")):
        sc.add_trace(go.Scatter(x=part[xf], y=part[yf], mode="markers+text", text=part["team"],
                                textposition="top center", textfont=dict(size=9), name=LEAGUES[lg].name,
                                marker=dict(size=9)))
    sc.update_layout(height=520, xaxis_title=xf, yaxis_title=yf, plot_bgcolor="white",
                     margin=dict(l=10, r=10, t=10, b=10), legend=dict(orientation="h", y=1.08))
    st.plotly_chart(sc, width="stretch")
    st.caption("Each point is a team's 2015/16 season average. Styles are what the team did, including "
               "how often it was ahead or behind; they are not a pure measure of intent.")


# ----------------------------------------------------------------------------------------
def main() -> None:
    catalog = get_catalog()
    st.session_state.setdefault("match_id", DEFAULT_MATCH)
    st.session_state.setdefault("page", PAGES[0])
    with st.sidebar:
        st.title("⚽ Upset pass networks")
        page = st.radio("View", PAGES, key="page")
        st.markdown("---")
        st.caption(f"{len(catalog)} matches from the 2015/16 Premier League, La Liga, Serie A and "
                   "Ligue 1. Events: StatsBomb Open Data. Odds: Football-Data.")
        st.caption("This tool describes passing; it does not explain why a match was won.")
    {PAGES[0]: page_upsets, PAGES[1]: page_network, PAGES[2]: page_players,
     PAGES[3]: page_patterns, PAGES[4]: page_style}[page](catalog)


main()
