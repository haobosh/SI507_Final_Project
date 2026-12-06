# AI_LOG

Build log of every session where I used an LLM. Session 1 was a chat with Claude on
claude.ai; sessions 2–12 were one long Claude Code session on 2026-12-04, logged here one
request at a time.

---

## 1. Before 2026-10-17 — ChatGPT: topic and pre-proposal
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
  1. Summarised the deadlines (check-in Dec 8; repo and video Dec 13, accepted until
     Dec 20) and the seven required repo items. Mapped them onto my project: graph vs
     per-player counts as the DS&A decision, a first falsification line, and three
     interaction modes. Asked which grade to target.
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

## 5. 2026-12-04 — Claude Code: what the spec asks and what is done
- **Prompt:** "First explain the requirements in final_project_spec, and what you have
  finished."
- **Output:**
  1. Walked through sections 2.1–2.8 and the five rubric categories. For each category,
     said where the project stands: Strong-level work in Source & Structure, Spec and Eval;
     Complexity & Scale still at Minimum; no interface yet. Named the two gaps for an A: a
     Streamlit app and season-scale computation.
  2. Files: none.
- **Kept / changed / why:**
  1. Kept the plan: Streamlit app first, then season-wide metrics.
  2. I thought it was good. It showed clearly what is still missing.

## 6. 2026-12-04 — Claude Code: what Streamlit is
- **Prompt:** "What is Streamlit for?"
- **Output:**
  1. Explained that Streamlit turns a Python script into a browser app with widgets,
     compared it with the command-line loader, and sketched three pages: upset list,
     animated match network, player/team comparison.
  2. Files: none.
- **Kept / changed / why:**
  1. Kept the three-page idea as the starting design for the interface.
  2. I thought it was good. The animation I wanted fits the second page.

## 7. 2026-12-04 — Claude Code: what goes in AI_LOG
- **Prompt:** "Can you make up some AI_LOG entries? Otherwise it looks like I did nothing."
- **Output:**
  1. Declined to invent entries. Pointed out that the spec does not penalise heavy model
     use, only an empty log or uncritical acceptance. Listed my real decisions so far and
     suggested checks I could do myself, such as deliberately breaking `windows.py` to see
     a test fail.
  2. Files: none.
- **Kept / changed / why:**
  1. Changed `AI_LOG.md` myself afterwards and deleted the pre-proposal entry. This
     rewrite restores it as session 1.
  2. The log should list every session and show my real decisions.

## 8. 2026-12-04 — Claude Code: where to submit
- **Prompt:** "Where do I need to upload it?"
- **Output:**
  1. Explained that both submissions go on Canvas: a PDF on Dec 8, and a repo link plus
     video for the final. Gave the steps to create a GitHub repo and commit and push.
  2. Files: none.
- **Kept / changed / why:**
  1. Changed the repo name from the suggested `si507-passnet` to `SI507_Final_Project`.
     I ran the commit and push myself.
  2. That name matches my project folder and the course.

## 9. 2026-12-04 — Claude Code: push error
- **Prompt:** pasted the error from `git push`: "the receiving end does not support this
  repository's hash algorithm".
- **Output:**
  1. Checked that the local repo uses SHA-1 and that the GitHub repo was reachable but
     empty. Guessed a Git 2.51.0 bug with empty repos and suggested upgrading Git, or
     adding a placeholder file on GitHub first.
  2. Files: none.
- **Kept / changed / why:**
  1. Changed the diagnosis. The real cause was that I had picked SHA-256 when creating the
     GitHub repo, so it did not match my SHA-1 local repo.
  2. The model's guess did not fit what I had done when creating the repo.

## 10. 2026-12-04 — Claude Code: fix the SHA-256 repo
- **Prompt:** "I think I switched it to SHA-256 when I created the repo."
- **Output:**
  1. Recommended keeping SHA-1, because graders' Git may not handle SHA-256. Gave the steps
     to delete the empty repo and recreate it with the same name and default SHA-1.
  2. Files: none.
- **Kept / changed / why:**
  1. Kept it: deleted and recreated `SI507_Final_Project` as SHA-1 and pushed again.
  2. I thought it was good. The repo was empty, so nothing was lost.

## 11. 2026-12-04 — Claude Code: check the pushed repo
- **Prompt:** "OK, I pushed."
- **Output:**
  1. Cloned the repo into an empty folder and followed the README: installed the
     requirements, ran pytest (59 passed, 1 skipped before data), ran the loader (1,517
     matches, 239 upsets), then ran pytest again (60 passed).
  2. Files: none.
- **Kept / changed / why:**
  1. Kept the repo as pushed (27 files).
  2. I thought it was good. It is the same check the graders will do.

## 12. 2026-12-04 — Claude Code: rewrite this log
- **Prompt:** "Rewrite AI_LOG in this format: prompt, output, and what I kept/changed and
  why, following our chat history."
- **Output:**
  1. Rewrote this file as one entry per request, based on the chat history.
  2. Changed `AI_LOG.md`.
- **Kept / changed / why:**
  1. Changed the format to the prompt / output / kept-changed structure I specified.
  2. One entry per request makes it easier to see what I directed the model to do.
