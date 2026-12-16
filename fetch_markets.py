"""Fetch market prices via OvalOdds and lifetime trading volumes from Kalshi and Polymarket.

Writes data/markets.csv and keeps a timestamped copy in data/snapshots/.

    python fetch_markets.py                  # live
    python fetch_markets.py saved_index.json # use a saved copy of https://ovalodds.com/api/index
"""
import json
import sys
from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).parent
OVALODDS = "https://ovalodds.com/api/index"  # the JSON the OvalOdds site itself loads
KALSHI = "https://api.elections.kalshi.com/trade-api/v2/markets"
POLYMARKET = "https://gamma-api.polymarket.com/events"
HEADERS = {"User-Agent": "Mozilla/5.0 (progressive-pick-2028)"}


def get_json(url, **params):
    r = requests.get(url, params=params, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.json()


def ovalodds_snapshot(path=None):
    """OvalOdds' current bid/ask for every candidate's nomination and presidency
    odds on each exchange plus whether OvalOdds ranks the candidate there"""
    data = json.loads(Path(path).read_text()) if path else get_json(OVALODDS)
    return data["snapshot"]


def kalshi_volumes(event_ticker):
    """Lifetime contracts traded in each market of a Kalshi event"""
    volumes, cursor = {}, None
    while True:
        page = get_json(KALSHI, event_ticker=event_ticker, limit=1000, cursor=cursor)
        for m in page["markets"]:
            volumes[m["ticker"]] = float(m.get("volume_fp") or m.get("volume") or 0)
        cursor = page.get("cursor")
        if not cursor:
            return volumes


def polymarket_volumes(event_slug):
    """Lifetime shares traded in each market of a Polymarket event, keyed by market id."""
    event = get_json(POLYMARKET, slug=event_slug)[0]
    return {m["id"]: float(m.get("volumeNum") or m.get("volume") or 0) for m in event["markets"]}


VOLUMES = {"kalshi": kalshi_volumes, "polymarket": polymarket_volumes}


def name_fixes():
    """The exchanges spell some names differently ("Donald Trump" vs "Donald J. Trump").
    config/candidates.csv lists the alternate spellings; map them to one name."""
    c = pd.read_csv(ROOT / "config/candidates.csv").fillna("")
    return {alias.strip(): row.name
            for row in c.itertuples() for alias in row.also_listed_as.split(";") if alias.strip()}


def fetch(ovalodds_file=None):
    snapshot = ovalodds_snapshot(ovalodds_file)
    candidates = snapshot["candidates"]

    # One volume lookup per exchange event (Democratic nominee, Republican nominee, winner).
    events = {(c["source"], leg["eventSlug"]) for c in candidates
              for leg in (c.get("nomination"), c.get("general")) if leg}
    volume = {}
    for exchange, event in events:
        for market, v in VOLUMES[exchange](event).items():
            volume[exchange, market] = v

    fixes = name_fixes()
    rows = []
    for c in candidates:
        row = {"name": fixes.get(c["name"], c["name"]), "party": c["party"],
               "exchange": c["source"], "ovalodds_status": c["quality"]}
        for leg, key in (("nom", "nomination"), ("win", "general")):
            quote = c.get(key) or {}
            row[f"{leg}_bid"] = quote.get("bid")
            row[f"{leg}_ask"] = quote.get("ask")
            row[f"{leg}_mid"] = quote.get("midpoint")
            row[f"{leg}_market"] = quote.get("marketId")
            row[f"{leg}_volume"] = volume.get((c["source"], quote.get("marketId")))
        rows.append(row)

    df = pd.DataFrame(rows)
    df["fetched_at"] = snapshot["collectedAt"]
    return df


if __name__ == "__main__":
    df = fetch(sys.argv[1] if len(sys.argv) > 1 else None)
    (ROOT / "data/snapshots").mkdir(parents=True, exist_ok=True)
    df.to_csv(ROOT / "data/markets.csv", index=False)
    stamp = df.fetched_at.iloc[0][:16].replace(":", "")  # e.g. 2026-12-16T0316
    df.to_csv(ROOT / f"data/snapshots/markets_{stamp}.csv", index=False)
    print(f"{len(df)} rows from the OvalOdds snapshot taken {df.fetched_at.iloc[0]}")
