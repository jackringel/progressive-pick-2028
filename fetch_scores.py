"""Fetch the OnTheIssues VoteMatch scorecard for every candidate in config/candidates.csv.

Writes data/scorecards.csv: 20 rows per candidate (one per VoteMatch question) with
OnTheIssues' stance, its points, and the evidence it cites. Rarely changes, so usually
only needs running when adding a candidate
"""
import re
import time
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd
import requests

ROOT = Path(__file__).parent
HEADERS = {"User-Agent": "Mozilla/5.0 (progressive-pick-2028)"}

# One row of the VoteMatch table looks like:
#   <a name='q9'></a> Strongly Favors </b> topic 9:</br><a href='...'>Stricter punishment reduces crime</a>
#   <br><small>(-5 points on Social scale)</small></td><td> evidence </td>
ROW = re.compile(
    r"name=['\"]?q(\d+)['\"]?\s*>\s*</a>\s*(.*?)\s*</b>\s*topic\s+\d+:"  # topic number, stance
    r".*?>([^<]+)</a>"                                                   # question
    r".*?\(([+-]?\d+)\s+points\s+on\s+(\w+)\s+scale\)"                   # points, scale
    r".*?<td[^>]*>(.*?)</td>",                                           # evidence cell
    re.S | re.I)
# Each piece of evidence: "Headline: <a href='...'><small>Strongly Favors topic 9</small></a>"
EVIDENCE = re.compile(r"([^<>]+):\s*<a href=['\"]([^'\"]+)['\"]>\s*<small>", re.I)


def get_page(url, tries=5):
    """OnTheIssues often answers 503 under load, so retry with a growing pause."""
    for attempt in range(tries):
        r = requests.get(url, headers=HEADERS, timeout=30)
        html = r.content.decode("cp1252", errors="replace")
        if r.ok and "Service Unavailable" not in html:
            return html
        time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"OnTheIssues kept failing for {url} (last status {r.status_code})")


def parse(html, page_url):
    rows = []
    for topic, stance, question, points, scale, cell in ROW.findall(html):
        points, scale = int(points), scale.lower()
        evidence = [f"{unescape(h).strip()} ({urljoin(page_url, href)})" for h, href in EVIDENCE.findall(cell)]
        rows.append({
            "topic": int(topic),
            "question": unescape(question).strip(),
            "scale": scale,
            "stance": " ".join(stance.split()),
            "points": points,
            # OnTheIssues counts + as liberal on the social scale but + as conservative on the
            # economic one. Flipping economic puts every question on one scale where + = left.
            "left_points": points if scale == "social" else -points,
            "evidence": " | ".join(evidence),
        })
    if len(rows) != 20:
        raise ValueError(f"expected 20 VoteMatch questions on {page_url}, found {len(rows)}")
    return rows


if __name__ == "__main__":
    candidates = pd.read_csv(ROOT / "config/candidates.csv").dropna(subset=["ontheissues_url"])
    rows = []
    for c in candidates.itertuples():
        print("fetching", c.name)
        for q in parse(get_page(c.ontheissues_url), c.ontheissues_url):
            rows.append({"name": c.name, "party": c.party, **q, "url": c.ontheissues_url})
        time.sleep(1)  # go easy on their server
    (ROOT / "data").mkdir(exist_ok=True)
    pd.DataFrame(rows).to_csv(ROOT / "data/scorecards.csv", index=False)
    print(f"{len(candidates)} scorecards saved")
