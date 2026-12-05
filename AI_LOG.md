# AI_LOG

Build log of every session where I used an LLM. Session 1 was a chat with Claude on
claude.ai. Entries 2–5 come from one Claude Code session on 2026-12-04. That session also
covered setting up GitHub and submitting; those requests did not change the project, so
they are not listed.

---

## 1. Before 2026-10-17 — Claude (chat): topic and pre-proposal
- **Prompt:** "I want to do something about why weak football teams sometimes beat stronger
  ones. Help me turn it into a project idea and write the pre-proposal."
- **Output:**
  1. Proposed pass networks: players as nodes, completed passes as directed edges
     weighted by count, compared over time windows. Suggested StatsBomb Open Data for
     events and Football-Data for pre-match odds. Drafted the three pre-proposal paragraphs.
  2. Files: none. The text went into my pre-proposal submission.
- **Kept / changed / why:**
  1. Kept the pass-network idea and both data sources. Changed the opening to "As a fan, I
     often wonder why weaker teams beat star-studded sides…" and removed a mention of a
     video. Ruled out pre-match prediction and causal claims.
  2. The opening should say why *I* care. A pass network can describe a match but cannot
     prove why a team won.

## 2. 2026-12-04 — Claude Code: check data coverage
- **Prompt:** pasted my handoff summary of the project and asked it to continue from the
  next step: check that the two data sources cover the same matches.
- **Output:**
  1. Downloaded the StatsBomb competition and match lists and the Football-Data CSVs.
     Paired matches by date, score and team name, then counted upsets. Every StatsBomb
     league match had odds. Only the four 2015/16 leagues are full seasons; the other
     seasons cover a single club.
  2. Added `data_check/match_check.py`, `data_check/upsets.csv` and `data_check/FINDINGS.md`.
- **Kept / changed / why:**
  1. Kept everything, including using the four 2015/16 leagues as the main dataset and
     "winner's pre-match probability ≤ 0.30" as the first definition of an upset.
  2. I thought it was good. It answered the open question from my pre-proposal.

## 3. 2026-12-04 — Claude Code: read the capstone documents
- **Prompt:** "I added two more files, take a look." (`final_project_spec.pdf` and
  `capstone_what_to_submit.pdf`)
- **Output:**
  1. Summarised the deadlines and the seven required repo items. Mapped them onto my
     project: graph vs per-player counts as the DS&A decision, a first falsification line,
     and three interaction modes. Asked which grade to target.
  2. Files: none.
- **Kept / changed / why:**
  1. Kept the requirement summary. Chose **A** as the target instead of A-.
  2. Two datasets and a Streamlit animation already point at Strong in several rubric
     categories, so A looked reachable.

## 4. 2026-12-04 — Claude Code: build the first version
- **Prompt:** "Aim for A."
- **Output:**
  1. Built the `passnet` package: data download, odds matching, event parsing, the
     `PassNetwork` class, incremental sliding windows with a naive version for comparison,
     and weighted betweenness. Wrote 60 pytest tests, a window benchmark and draft docs.
     Ran the loader on real data: 1,517 matches, 239 upsets.
  2. Added `passnet/` (`sources`, `matching`, `events`, `network`, `windows`, `algorithms`,
     `catalog`, `load`), `tests/` (6 test files + `conftest.py`),
     `scripts/benchmark_windows.py`, `SPEC.md`, `README.md`, `AI_LOG.md`, `CHECKIN_DRAFT.md`,
     `requirements.txt`, `.gitignore` and `pytest.ini`.
- **Kept / changed / why:**
  1. Changed the team-name matching in `passnet/matching.py`. A test showed that the first
     version stripped "City" and "United", so Manchester City and Manchester United looked
     identical. It now expands "Man" to "Manchester" and keeps those words; all 80 clubs
     still pair one-to-one. Kept the rest of the structure.
  2. Two Manchester teams playing on the same day with the same score could have been
     paired with the wrong odds.

## 5. 2026-12-04 — Claude Code: what is left and the interface plan
- **Prompt:** "Explain the requirements in final_project_spec and what you have finished.
  Also, what is Streamlit for?"
- **Output:**
  1. Walked through the five rubric categories and where the project stands in each. Named
     the two gaps for an A: an interface and season-scale computation. Explained Streamlit
     and sketched three pages: upset list, animated match network, player/team comparison.
  2. Files: none.
- **Kept / changed / why:**
  1. Kept the plan: build the Streamlit app with those three pages, then compute metrics
     for whole seasons.
  2. I thought it was good. The animated network is the view I wanted from the start.

## 6. 2026-12-04 — Claude Code: build the Streamlit app
- **Prompt:** "Start building the Streamlit app."
- **Output:**
  1. Built the three views (upset finder, animated match network, players & links) with
     Plotly for the animation. Added pass locations to event parsing so players can be
     placed on the pitch. Added 9 tests (69 in total) and checked each page in a browser.
  2. Added `app.py`, `passnet/analysis.py`, `passnet/viz.py` and
     `tests/test_analysis_viz.py`. Changed `passnet/events.py` (pass start/end locations),
     `requirements.txt` (plotly; streamlit >= 1.50), `README.md`, `SPEC.md` and `.gitignore`.
- **Kept / changed / why:**
  1. Changed `score_at` in `passnet/analysis.py` to count only goals strictly before a
     time. A new test showed that a goal at exactly a window's end was counted in that
     window's score, while windows themselves are half-open.
     <!-- TODO (you): after trying the app yourself, add what you kept or changed and why -->
  2. The score shown on a frame has to follow the same boundary rule as the passes in it.

## 7. 2026-12-05 — Claude Code: season-scale metrics and patterns
- **Prompt:** "Yes, next step" (compute metrics across all upsets for the scale and
  insight parts of the rubric).
- **Output:**
  1. Computed network metrics for all 239 upsets and 239 sampled matches where the
     underdog lost, for the full match and for the level phase before the first goal.
     Added permutation tests, a season-scale benchmark (1.08 million windows: 4.4 s
     incremental vs 32 s naive), a fourth app view, and 9 tests (78 in total).
  2. Added `passnet/season.py`, `scripts/benchmark_season.py`,
     `data/metrics/team_metrics.csv` and `tests/test_season.py`. Changed `app.py`,
     `SPEC.md`, `README.md` and `.gitignore`.
- **Kept / changed / why:**
  1. Changed the comparison to leave out level phases shorter than 5 minutes, and added
     a slider so the cut-off can be varied. A goal in minute 1 left phases with almost no
     passes, which gave pass shares of exactly 0 or 1. The finding (pass share before the
     first goal, 0.445 vs 0.373) was checked at cut-offs from 0 to 20 minutes before
     picking 5.
     <!-- TODO (you): add what you kept or changed after reviewing the findings yourself -->
  2. A share computed from three passes is noise, and the cut-off should not be chosen
     just because it gives the best p-value.

## 8. 2026-12-05 — Claude Code: style matchups against the odds
- **Prompt:** I described my own idea: a weak team's passing style (e.g. direct and
  vertical) may counter a strong team's style (e.g. possession and sideways passing), and
  asked whether passing choices can explain the gap between odds and actual results.
  Then: "OK, do it with this plan."
- **Output:**
  1. Proposed measuring each team's style from its *other* matches (leave-one-out), so
     the style is known before kick-off and not shaped by the score. Used the points
     residual (actual − odds-expected) of all 1,517 matches as the target. Fixed one
     primary and one secondary hypothesis in SPEC before running. Both came back null
     (p = 0.72 and 0.39). Checked that the style features are stable (split-half r ≈ 0.9)
     and how large an effect the test could detect (about 0.33 points per match).
  2. Added `passnet/style.py`, `tests/test_style.py`, `tests/test_sources.py`,
     `data/metrics/team_match_styles.csv` and `data/metrics/matchups.csv`. Changed
     `passnet/events.py` (pressure events), `passnet/season.py` (cache version 2, batch
     caching), `passnet/sources.py` (download retries), `app.py` (Style matchups view),
     `SPEC.md` and `README.md`.
- **Kept / changed / why:**
  1. The research question is mine; the leave-one-out design came from the model, and I
     kept it. Two changes during the session: downloads now retry and skip failures,
     after a connection reset stopped the first run at 621 matches; and the heatmap
     colour scale now has a minimum range, because noise of ±0.04 points showed up as
     strong colours.
     <!-- TODO (you): add your own reading of the null result and anything you changed -->
  2. Using in-match style would be circular (leading teams sit back). Stating the
     hypotheses before running keeps the test honest.
