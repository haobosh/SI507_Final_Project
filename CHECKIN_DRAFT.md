# SI 507 Capstone — Combined Proposal and Check-in
**1. Direction.** I am building a tool for exploring how teams organise their passing in
football upsets: league matches won by the side the betting market rated less likely to
win. Match events come from StatsBomb Open Data (https://github.com/statsbomb/open-data).
Pre-match odds come from Football-Data (https://www.football-data.co.uk/data.php). I joined
the two sources on four full 2015/16 leagues: all 1,517 StatsBomb matches have odds, and
239 of them are upsets (winner's pre-match win probability ≤ 30%). The core data structure
is a directed weighted graph per team: players are nodes and completed passes are
weighted edges. It is compared with a per-player pass-count table, which cannot show who
passed to whom. Networks are built over sliding time windows, so a Streamlit animation can
show changes around goals and substitutions. **Target grade: A.**

**2. Progress.** Repository: https://github.com/haobosh/SI507_Final_Project. The data
loader, the `PassNetwork` class, incremental sliding windows, weighted betweenness
centrality, a Streamlit app with five views (`streamlit run app.py`) and 89 passing pytest
tests are working. Output of `python -m passnet.load --match 3754141`:

```
league                   StatsBomb odds rows  matched  upsets
Premier League 2015/16         380       380      380      64
La Liga 2015/16                380       380      380      59
Serie A 2015/16                380       380      380      55
Ligue 1 2015/16                377       380      377      61
total matches in catalog: 1517; upsets (winner p <= 0.30): 239

2015-08-09 Arsenal 0-2 West Ham United  (p_home=0.74, p_draw=0.17, p_away=0.09)
  Arsenal: 506 completed passes, 13 players, 110 passing links
  West Ham United: 271 completed passes, 14 players, 96 passing links
```

**3. Confirmation.** "I have read the Final Deliverables document, and I understand what
the final submission must contain."
