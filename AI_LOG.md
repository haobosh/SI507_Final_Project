# AI_LOG

## 2026-12-04 — Claude Code: data coverage check
- **Asked:** check whether StatsBomb and Football-Data overlap, and how many upsets that
  gives.
- **Kept:** `data_check/match_check.py`, `upsets.csv` and `FINDINGS.md`. Every StatsBomb
  league match had an odds row. The four 2015/16 full seasons are the usable core; other
  seasons cover only one club.
- **Changed / decided:** I chose the four 2015/16 leagues as the main dataset and a
  winner win-probability ≤ 0.30 as the starting definition of an upset. I left out cup
  competitions, which have no odds in Football-Data.

## 2026-12-04 — Claude Code: first version of the package and tests
- **Asked:** after reading the capstone spec and choosing an A target, build the data
  loader, the PassNetwork class, sliding windows, betweenness, tests, and draft
  SPEC/README.
- **Kept:** the module layout; the two-dict adjacency structure; incremental windows with
  a naive version kept for comparison; Brandes betweenness with exact Fraction lengths,
  tested against networkx; the falsification test (tumbling windows add up to the full
  match).
- **Changed:** a test found that the team-name normaliser dropped "City" and "United",
  which made Manchester City and Manchester United look identical. The model's first
  version had this bug. The fix expands "Man" to "Manchester" and keeps those words. I then
  checked that all 80 club names still pair one-to-one.

  
- **To verify myself:** <!-- TODO (you): note anything you re-checked or rewrote, and why -->
