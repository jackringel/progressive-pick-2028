"""The interactive page in docs/ - pick a spot on the left-right line or take the VoteMatch
quiz and get a personalized ranking.

    python web.py export   # save docs/data.json from data/ (what GitHub Pages serves)
    python web.py serve    # open http://localhost:8000, pricing with live market data
"""
import json
import sys
import webbrowser
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pandas as pd

import fetch_markets
import model

DOCS = model.ROOT / "docs"

# Quiz answers in VoteMatch points. OnTheIssues rates a candidate's strong stance at 5 points
# and a plain one at 2 or 3, so a plain "support" or "oppose" gets the midpoint.
ANSWERS = {"Strongly oppose": -5, "Oppose": -2.5, "No opinion": 0, "Support": 2.5, "Strongly support": 5}


def number(x):
    return None if pd.isna(x) else round(float(x), 4)


def questions(scorecards):
    """The 20 VoteMatch questions, and whether supporting each one moves you left
    (worked out from how OnTheIssues scores candidates who support it)."""
    s = scorecards[scorecards.points != 0].copy()
    s["support_is_left"] = (s.left_points > 0) == s.stance.str.contains("Favors")
    assert s.groupby("topic").support_is_left.nunique().max() == 1, "a question points both ways"
    first = s.drop_duplicates("topic").sort_values("topic")
    return [{"topic": int(r.topic), "question": r.question, "scale": r.scale,
             "support_is_left": bool(r.support_is_left)} for r in first.itertuples()]


def payload(markets, scorecards, corrections):
    """Every candidate's score, chance of winning if nominated and share of their party's
    average nominee, plus the quiz."""
    scores = model.ideology(model.apply_corrections(scorecards, corrections))
    candidates = []
    for party in ("D", "R"):
        _, p = model.win_if_nominated(markets, party)
        _, field = model.field(markets, scores, party)
        c = (scores[scores.party == party].set_index("name")
             .join(p.p.rename("win_if_nominated"))
             .join(field.set_index("name")[["nomination", "share"]]))
        c = c[c.win_if_nominated.notna() | c.share.notna()]
        candidates += [{"name": name, "party": party, "score": number(r.score),
                        "economic": number(r.economic), "social": number(r.social),
                        "win_if_nominated": number(r.win_if_nominated),
                        "nomination": number(r.nomination), "share": number(r.share)}
                       for name, r in c.iterrows()]
    return {"fetched_at": markets.fetched_at.iloc[0], "answers": ANSWERS,
            "questions": questions(scorecards), "candidates": candidates}


class Handler(SimpleHTTPRequestHandler):
    """Serves docs/, except data.json, which it builds from live market prices."""

    def do_GET(self):
        if self.path.split("?")[0] != "/data.json":
            return super().do_GET()
        saved, scorecards, corrections = model.load()
        try:
            markets = fetch_markets.fetch()
        except Exception as e:
            print(f"live prices failed ({e}); using data/markets.csv")
            markets = saved
        body = json.dumps(payload(markets, scorecards, corrections)).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    command = sys.argv[1] if len(sys.argv) > 1 else "export"
    if command == "export":
        (DOCS / "data.json").write_text(json.dumps(payload(*model.load()), indent=1))
        print("saved docs/data.json")
    elif command == "serve":
        server = ThreadingHTTPServer(("localhost", 8000), partial(Handler, directory=str(DOCS)))
        print("serving http://localhost:8000 (Ctrl+C to stop)")
        webbrowser.open("http://localhost:8000")
        server.serve_forever()
    else:
        sys.exit(__doc__)
