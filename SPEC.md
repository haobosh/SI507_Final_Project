# SPEC: Pass networks in football upsets

*Draft, 2026-12-04. Sections marked **(planned)** describe parts not built yet.*

## 1. What the system claims to do

**Purpose.** Let a user find league matches where the pre-match underdog won, and see how
each team's passing connections looked over the match: who passed to whom, how often, and
how that changed around goals and substitutions. The system describes; it does not predict
results and does not claim that passing patterns *caused* an upset.

**Inputs.** StatsBomb Open Data match lists and event files for four full 2015/16 league
seasons (Premier League, La Liga, Serie A, Ligue 1), and Football-Data result/odds CSVs for
the same seasons. Both are downloaded and cached by the program.

**Outputs.**
- A catalog of 1,517 matches, each with vig-removed pre-match win/draw/loss probabilities.
- A list of upsets: matches won by a team whose pre-match win probability was at most a
  threshold (default 0.30), sorted from biggest surprise.
- For one match and team: the full-match pass network and a sequence of time-window
  networks, plus goal and substitution markers.
- Per-player network metrics: passes made/received, heaviest passing links, weighted
  betweenness centrality.
- **(planned)** A Streamlit app with an animated network view.

## 2. Data contract

### StatsBomb Open Data — https://github.com/statsbomb/open-data
- **Files:** `data/matches/{competition}/{season}.json`, `data/events/{match_id}.json`.
- **Fields used:** match list: `match_id`, `match_date`, `home_team.home_team_name`,
  `away_team.away_team_name`, `home_score`, `away_score`. Events: `type.name`, `team.name`,
  `player.name`, `minute`, `second`, `period`, `pass.recipient.name`, `pass.outcome`,
  `shot.outcome.name`, `substitution.replacement.name`.
- **Transformations:**
  - A *completed pass* is a `Pass` event with no `pass.outcome` and with a
    `pass.recipient`. StatsBomb only records an outcome for unsuccessful passes.
  - Time `t = minute * 60 + second`. StatsBomb's minute keeps running across halves.
  - Period 5 (penalty shoot-out) is dropped.
  - A pass whose recipient is the passer is dropped.
  - Goals come from shots with outcome `Goal` and from `Own Goal For` events, which are
    credited to the team that benefits.
- **Assumptions:**
  - Player names are unique within a team in one match.
  - Throw-ins, corners and free kicks count as passes; they are not filtered out.
  - Ligue 1 2015/16 has 377 of its 380 matches in StatsBomb. The other three leagues
    have all 380.

### Football-Data — https://www.football-data.co.uk/data.php
- **Files:** `mmz4281/1516/{E0,SP1,I1,F1}.csv`, read as Latin-1.
- **Fields used:** `Date`, `HomeTeam`, `AwayTeam`, `FTHG`, `FTAG`, and the first available
  odds triple among `Avg*`, `BbAv*`, `B365*`, `PS*`, `WH*`.
- **Transformation:** decimal odds `o` → `1/o`, normalised so home + draw + away = 1. This
  removes the bookmaker margin.
- **Assumptions:** dates are `dd/mm/yy` or `dd/mm/yyyy`. Odds are the market's pre-match
  view.

### Joining the two sources
- A StatsBomb match is paired with the Football-Data row that has the same date and the
  same final score, and the highest home + away name similarity (which must be ≥ 1.0 of a
  possible 2.0).
- Rows are indexed by date first: building the index is O(m), and each lookup is O(1)
  plus the few games played that day.
- **Checked on 2026-12-04:** all 1,517 StatsBomb matches paired. The 80 clubs map
  one-to-one to Football-Data names; the lowest similarity is "Athletic Club" vs
  "Ath Bilbao", 0.47.

## 3. DS&A decision

### Main decision: a directed weighted graph instead of per-player pass counts

**Chosen.** `PassNetwork` stores one team's passes as a directed weighted graph, using two
adjacency dicts, `_out[passer][recipient] = n` and the mirror `_in[recipient][passer] = n`.

**Alternative.** A dict `player -> passes completed`: the obvious "who passed most" table.

**Why it matters for correctness.** The count table throws away *to whom* each pass went.
Questions this project asks are about relationships:
- Which pair links up most?
- Does a team route play through one player?
- How did links change after a goal?

On some inputs the count table cannot tell two different teams apart.
`test_count_baseline_cannot_tell_two_different_teams_apart` builds two such teams:
- A "hub" team, where every pass goes through one midfielder, and a "ring" team, where
  passes go around the circle.
- Both have identical per-player counts (d1 = 1, d2 = 1, w = 1, mid = 3).
- The midfielder's betweenness is 1.0 in the hub team and below 1.0 in the ring team.

Direction matters too. A→B and B→A are different edges, so an undirected store would
merge them.

| Operation | Graph (chosen) | Count table (alternative) |
|---|---|---|
| add / remove one pass | O(1) | O(1) |
| passes made by a player | O(out-degree) | O(1) |
| passes from A to B | O(1) | not answerable |
| heaviest k links | O(E log k) | not answerable |
| weighted betweenness (Brandes + Dijkstra) | O(n · E log n) | not answerable |

A team network has n ≈ 11–16 players and E ≤ about 120 edges, so every graph operation
above is cheap. The choice is about which questions can be answered, not about speed.

**Edge length for betweenness.** An edge with w passes has length 1/w, so frequent pairs
count as "close". Lengths are exact `Fraction`s: equal-length routes such as
1/2 + 1/6 and 1/3 + 1/3 must tie exactly, and floating point does not guarantee that.

### Second decision: incremental sliding windows instead of rebuilding each window

**Chosen.** `sliding_networks` sorts a team's passes once. Two pointers then add the passes
that enter each window and remove the ones that leave, updating a single `PassNetwork`.
This costs O(P log P + W · E) for P passes, W windows and E edges copied per snapshot.

**Alternative.** `sliding_networks_naive` rebuilds each window by scanning all passes:
O(W · P).

**Evidence.** `scripts/benchmark_windows.py` on Arsenal v West Ham (506 Arsenal passes),
best of 5 runs:

| width | step | windows | incremental | naive | naive / incremental |
|---|---|---|---|---|---|
| 15 min | 5 min | 20 | 0.8 ms | 1.6 ms | 2.0× |
| 5 min | 1 min | 96 | 1.1 ms | 4.5 ms | 4.0× |
| 5 min | 10 s | 571 | 3.0 ms | 17.2 ms | 5.7× |
| 5 min | 1 s | 5,702 | 20.4 ms | 170.9 ms | 8.4× |

At the scale of one match, both take milliseconds. The gap grows with the number of
windows: precomputing one-second animation frames for every team in the catalog
(about 3,000 team-matches) would take minutes with the naive version.
`test_incremental_matches_naive` checks that both give identical windows.

## 4. Falsification line

If, for any match and team, the networks of non-overlapping time windows do not add up
edge by edge to the full-match network, the network contract is broken. Their total must
also equal the number of completed passes with a recipient that the raw event file lists
for that team. This is checked by `test_tumbling_windows_add_up_to_the_full_match_network`
(random inputs) and `test_real_match_windows_add_up_to_raw_completed_passes` (a real
StatsBomb file).

## 5. What the system does not guarantee
- It does not claim causation. A different-looking network in an upset match is a
  description, not an explanation.
- "Underdog" is the betting market's view, using average odds where available. It is not
  team quality.
- Passes are attributed to named players. Positions, pass locations and pass types are not
  used, so a back-pass counts the same as a through ball.
- A pass at exactly the right edge of a window belongs to the next window. Windows do not
  pause at half-time, because StatsBomb's clock runs on.
