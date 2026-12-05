# SPEC: Pass networks in football upsets

*Draft, updated 2026-12-05.*

## 1. What the system claims to do

**Purpose.** Let a user find league matches where the pre-match underdog won, and see how
each team's passing connections looked over the match: who passed to whom, how often, and
how that changed around goals and substitutions. It also tests whether the two teams'
pre-match passing and pressing styles explain how far results landed from the betting
odds (section 7). It does not forecast future matches, and it does not claim that passing
patterns *caused* any result.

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
- Season metrics (`python -m passnet.season`, shipped as `data/metrics/team_metrics.csv`):
  network metrics for both teams in every upset and in a random sample of 239 matches
  where the underdog lost. Each is computed for the full match and for the level phase
  before the first goal.
- Style data (`python -m passnet.style`, shipped as `data/metrics/team_match_styles.csv`
  and `data/metrics/matchups.csv`): style features for both teams in all 1,517 matches,
  each match's underdog points residual, and both teams' leave-one-out profiles.
- A Streamlit app (`app.py`) with five views:
  - **Upset finder:** filter and sort upsets.
  - **Match network:** an animated, directed pass network for both teams over a sliding
    window. Built from `sliding_networks`.
  - **Players & links:** for a chosen stretch of a match, a player ranking by passes made
    (the count baseline) next to a ranking by betweenness (the graph), plus team summaries
    and the strongest links.
  - **Season patterns:** distributions and permutation tests comparing underdogs that
    won with underdogs that lost.
  - **Style matchups:** the two pre-specified matchup tests, an exploratory heatmap for
    any pairing of features, and a style map of all 80 teams.

  The second to fifth views use the DS&A choices in section 3.

## 2. Data contract

### StatsBomb Open Data — https://github.com/statsbomb/open-data
- **Files:** `data/matches/{competition}/{season}.json`, `data/events/{match_id}.json`.
- **Fields used:** match list: `match_id`, `match_date`, `home_team.home_team_name`,
  `away_team.away_team_name`, `home_score`, `away_score`. Events: `type.name`, `team.name`,
  `player.name`, `minute`, `second`, `period`, `location`, `pass.recipient.name`,
  `pass.outcome`, `pass.end_location`, `shot.outcome.name`, `substitution.replacement.name`.
- **Transformations:**
  - A *completed pass* is a `Pass` event with no `pass.outcome` and with a
    `pass.recipient`. StatsBomb only records an outcome for unsuccessful passes.
  - Time `t = minute * 60 + second`. StatsBomb's minute keeps running across halves.
  - Period 5 (penalty shoot-out) is dropped.
  - A pass whose recipient is the passer is dropped.
  - Goals come from shots with outcome `Goal` and from `Own Goal For` events, which are
    credited to the team that benefits.
  - For drawing only, a player's position is the mean of where they passed from
    (`location`) and where they received (`pass.end_location`). StatsBomb records each
    team attacking left to right.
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

### Derived data
- **Compact cache** (`data/compact/{match_id}.json.gz`, about 14 KB): the parsed passes
  and markers of one match. Converting to it and back is lossless
  (`test_compact_round_trip_keeps_everything`). The 3.5 MB raw file is deleted after
  compaction unless it was already on disk.
- **Control group:** matches where one side's pre-match win probability was ≤ 0.30 and
  that side lost (draws excluded). 239 are sampled with a fixed seed (507), so the sample
  is reproducible.
- **Level phase:** passes before the first goal, or the whole match if it ended 0–0. In
  the comparison, level phases shorter than 5 minutes are left out (see section 6).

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

At the scale of one match, both take milliseconds.

**At season scale** (`scripts/benchmark_season.py`, 478 matches, 956 team-matches, 359,118
completed passes):

| width | step | windows | incremental | naive | naive / incremental |
|---|---|---|---|---|---|
| 10 min | 60 s | 90,284 | 0.73 s | 3.33 s | 4.6× |
| 10 min | 10 s | 538,692 | 3.01 s | 19.60 s | 6.5× |
| 5 min | 5 s | 1,076,912 | 4.40 s | 32.17 s | 7.3× |

Weighted betweenness for all 956 full-match networks took 2.17 s.

**Where the cost goes.** For width w and step s, each pass sits in about w/s windows.
- The naive version adds every pass once per window that contains it: P · w/s updates.
- The incremental version adds and removes each pass once: at most 2P updates. What is
  left is copying each snapshot, W · E.

The ratio therefore grows as the step shrinks. Being honest about scale: the naive
version does not *fail* here. It is 5–7× slower, which matters for interactive use (the
app rebuilds 96 frames whenever settings change) more than for correctness.

**Tested, not only stated.**
- `test_incremental_matches_naive` checks that both versions give identical windows.
- `test_incremental_windows_touch_each_pass_at_most_twice` counts `add_pass` and
  `remove_pass` calls. It checks that the incremental version stays within P adds and P
  removes, and that the naive version makes more than 40·P adds when w/s = 60.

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
- Passes are attributed to named players. Pass locations are used only to place players
  in the drawing, never in the network metrics, and pass types are not used, so a
  back-pass counts the same as a through ball.
- Player positions in the animation are averages of where passes were made and received.
  They are not tracking data, and in a short window they rest on few passes.
- A pass at exactly the right edge of a window belongs to the next window. The same rule
  applies to the score shown for a window: a goal at exactly its end is not yet counted.
  Windows do not pause at half-time, because StatsBomb's clock runs on.
- The control group is one random sample of 239 out of all matches an underdog lost.
  Another seed would give slightly different medians.
- Nine metrics are tested in each phase, and no correction is made for testing several
  at once. One small p-value among them can be chance.

## 6. Season findings (descriptive)

Groups: underdogs (win probability ≤ 0.30) that **won**, n = 239, against underdogs that
**lost**, n = 239. Medians; p from a two-sided permutation test on the difference in
medians (`permutation_p_value`).

| metric | phase | won | lost | p |
|---|---|---|---|---|
| passes per minute | full match | 2.95 | 3.43 | < 0.001 |
| share of the match's passes | full match | 0.396 | 0.431 | 0.01 |
| share of passes | level phase (≥ 5 min) | 0.445 | 0.373 | < 0.001 |
| passes per minute | level phase (≥ 5 min) | 3.55 | 3.18 | 0.008 |
| density, top-3 share, max betweenness, reciprocity | level phase | no clear difference | | 0.25–0.83 |

**What this says.**
- Over the full match, underdogs that won passed *less*. This is what a team protecting a
  lead looks like.
- Before anyone scored, the same teams had a *larger* share of the passes than underdogs
  that went on to lose.
- The pass-share gap holds whether level phases shorter than 0, 5, 10, 15 or 20 minutes
  are left out (p ≤ 0.022 at every cut-off). The underdog's home/away split is the same in
  both groups (61 of 239 at home), and the gap appears both at home and away.
- The *shape* of the network (how spread out passing is, how central the hub is) did not
  differ. The difference is in how much of the ball the underdog had, not in how it
  shared the ball.

**What it does not say.** It does not show that passing more causes upsets. A favourite
that rests players or starts badly gives up the ball, and the network cannot tell which
came first.

## 7. Style matchups against the odds (method fixed before the results)

**Question.** Do the two teams' styles, known before kick-off, explain how far a result
landed from what the betting market expected? Example: does a direct, forward-passing
underdog do better than expected against a favourite that passes sideways a lot?

**Target.** The underdog's points residual = actual points − (3·p(win) + p(draw)), with
probabilities from the odds as in section 2. All matched matches are used, not only
upsets, so a draw or a narrow loss also counts as information.

**Style features** (`passnet/style.py`, computed per team per match):
- From pass locations:
  - forward, lateral and backward share. Forward means within 45° of straight at goal.
  - average progression in yards per pass.
  - share of passes of 30 yards or more.
  - share of passes made from the own half.
- From the pass network: pass share, top-3 share, max betweenness, reciprocity.
- From `Pressure` events: presses in the opponent's half per minute.

**No leakage.** Each team's style for a match is its leave-one-out season average: the
mean over its *other* matches in that league season (`ProfileIndex`). In-match style is
shaped by the score (section 6 showed that leading underdogs pass less), so using it
would make the test circular. `test_profile_never_includes_the_match_itself` guards this.

**Hypotheses, fixed before running the analysis:**
- **Primary:** underdog `forward_share` × favourite `lateral_share`.
- **Secondary:** underdog `forward_share` × favourite `press_high_per_min`.

**Test.**
- Split each feature at its median, giving a 2×2 table.
- Interaction = (HH − HL) − (LH − LL), where H/L means underdog feature high/low, then
  favourite feature high/low. The main effects of either feature alone cancel.
- Two-sided permutation p-value: shuffle residuals across matches 5,000 times, keeping
  each match's style pair.
- `test_interaction_test_detects_a_planted_clash_and_not_noise` checks that the test finds
  a planted effect and stays quiet on pure noise.

Other pairings in the app are exploratory and labelled as such.

**What a result would and would not mean.**
- A clear interaction would say that the market under-priced that style clash in
  2015/16. It would not show *why*.
- No interaction is also informative: it would mean the market already priced in what
  these style measures capture.

### Results (run 2026-12-05, all 1,517 matches)

| | interaction (points) | permutation p |
|---|---|---|
| Primary: underdog forward share × favourite lateral share | +0.042 | 0.72 |
| Secondary: underdog forward share × favourite high pressing | +0.103 | 0.39 |

Neither hypothesis is supported. The mean underdog residual is +0.002 points, so the
odds were well calibrated on average.

**Checks that the null result is not caused by broken measures:**
- **Stable features.** Team styles are stable across matches. The split-half correlation
  (odd vs. even matches) is 0.91 for forward share, 0.89 for lateral share, 0.90 for pass
  share and 0.66 for high pressing.
- **Football sense.** The features behave as expected: across teams, pass share and
  forward share correlate at −0.61 (possession sides pass forward less). Favourites have
  more of the ball than underdogs (0.52 vs. 0.47).
- **Power.** The residual's standard deviation is 1.14 points and each cell holds about
  380 matches. The standard error of the interaction is about 0.12 points, so the test
  had about 80% power to detect a clash worth 0.33 points per match. Smaller effects are
  not ruled out.

**Reading.** In these four 2015/16 leagues, a style clash of the kind tested did not
move results away from the odds by a third of a point per match or more. The most likely
explanation is that the market already prices in teams' styles. This is a negative
result about one season; it does not say style is irrelevant to how matches unfold.
