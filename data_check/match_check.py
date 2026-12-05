"""Match StatsBomb open-data league matches to Football-Data odds rows and count upsets."""
import csv, json, sys, glob, os, re
from difflib import SequenceMatcher
from datetime import datetime

base = sys.argv[1]
LEAGUE = {2: "E0", 11: "SP1", 9: "D1", 12: "I1", 7: "F1"}

def norm(s):
    s = s.lower()
    s = re.sub(r"\b(fc|afc|cf|sc|ac|as|ss|ssc|vfl|vfb|tsg|sv|ogc|rc|ud|cd|sd|rcd|1\.|club|de|calcio|hotspur|wanderers|albion|city|united|utd)\b", " ", s)
    s = s.replace("münchen", "munich").replace("mönchengladbach", "m'gladbach").replace("ö", "o").replace("ü", "u").replace("é", "e").replace("á", "a").replace("í", "i")
    return re.sub(r"[^a-z]", "", s)

def sim(a, b):
    a, b = norm(a), norm(b)
    if not a or not b: return 0
    if a in b or b in a: return 1
    return SequenceMatcher(None, a, b).ratio()

def parse_date(s):
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        try: return datetime.strptime(s, fmt).date()
        except ValueError: pass

fd = {}  # (league, date) -> rows
for path in glob.glob(os.path.join(base, "fd", "*.csv")):
    league = os.path.basename(path).split("_")[0]
    with open(path, encoding="latin-1") as f:
        for r in csv.DictReader(f):
            if not r.get("Date"): continue
            d = parse_date(r["Date"])
            if d: fd.setdefault((league, d), []).append(r)

def odds(r):
    for h, d, a in (("AvgH", "AvgD", "AvgA"), ("BbAvH", "BbAvD", "BbAvA"), ("B365H", "B365D", "B365A"), ("PSH", "PSD", "PSA"), ("WHH", "WHD", "WHA")):
        try:
            o = [float(r[h]), float(r[d]), float(r[a])]
            inv = [1 / x for x in o]; t = sum(inv)
            return [x / t for x in inv]  # vig-removed implied probabilities H, D, A
        except (KeyError, ValueError, TypeError): pass

rows, unmatched = [], []
for path in sorted(glob.glob(os.path.join(base, "matches", "*.json"))):
    for m in json.load(open(path, encoding="utf-8")):
        cid = m["competition"]["competition_id"]
        league = LEAGUE[cid]
        d = datetime.strptime(m["match_date"], "%Y-%m-%d").date()
        h, a = m["home_team"]["home_team_name"], m["away_team"]["away_team_name"]
        best, bs = None, 0
        for r in fd.get((league, d), []):
            if int(r["FTHG"] or -1) != m["home_score"] or int(r["FTAG"] or -1) != m["away_score"]: continue
            s = sim(h, r["HomeTeam"]) + sim(a, r["AwayTeam"])
            if s > bs: best, bs = r, s
        key = f'{m["competition"]["competition_name"]} {m["season"]["season_name"]}'
        if best is None or bs < 1.0:
            unmatched.append((key, m["match_date"], h, a)); rows.append((key, None, m)); continue
        rows.append((key, odds(best), m))

summary = {}
upsets = []
for key, p, m in rows:
    s = summary.setdefault(key, {"sb": 0, "matched": 0, "odds": 0, "upset_fav_lost": 0, "upset_dog_won_p<=.30": 0})
    s["sb"] += 1
    if p is None: continue
    s["matched"] += 1
    if not p: continue
    s["odds"] += 1
    hs, as_ = m["home_score"], m["away_score"]
    if hs == as_: continue
    winner_p = p[0] if hs > as_ else p[2]
    loser_p = p[2] if hs > as_ else p[0]
    if winner_p < loser_p: s["upset_fav_lost"] += 1
    if winner_p <= 0.30:
        s["upset_dog_won_p<=.30"] += 1
        upsets.append((round(winner_p, 3), key, m["match_date"], m["home_team"]["home_team_name"], hs, as_, m["away_team"]["away_team_name"], m["match_id"]))

print(f'{"competition/season":32} {"SB":>4} {"match":>5} {"odds":>5} {"favLost":>7} {"dog<=30%":>8}')
for k in sorted(summary):
    s = summary[k]
    print(f'{k:32} {s["sb"]:>4} {s["matched"]:>5} {s["odds"]:>5} {s["upset_fav_lost"]:>7} {s["upset_dog_won_p<=.30"]:>8}')
tot = {c: sum(s[c] for s in summary.values()) for c in next(iter(summary.values()))}
print("TOTAL", tot)
print("\nunmatched sample:", unmatched[:15], "count", len(unmatched))
upsets.sort()
print("\nbiggest upsets (winner implied prob):")
for u in upsets[:25]: print(u)
with open(os.path.join(base, "upsets.csv"), "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["winner_prob", "competition", "date", "home", "hg", "ag", "away", "match_id"]); w.writerows(upsets)
