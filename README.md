# Who to Support in 2028, with AOC Out

Which 2028 candidate gives the most expected value for a progressive further left than every mainstream candidate to support, based on how likely a given nominee is to win the presidency and the benefit of each possible nominee's win?

Try it with your own position: [interactive page](https://jackringel.github.io/progressive-pick-2028/)

![Democratic candidate comparison](results/styled/chart.png)

## Methodology

1. Ideology - assume each candidate can be placed on a linear left/right scale. Each candidate's [OnTheIssues](https://www.ontheissues.org) VoteMatch scorecard rates them on 20 questions from −5 to +5 points each. Summing them with + meaning "left" gives a score from −100 to 100. (OnTheIssues counts + as liberal on its social questions but as conservative on its economic ones, so the economic points are flipped.) Some of the data is bad, so corrections are in `config/corrections.csv` with a source/note.
2. Conditional win probability - this is a candidate's prediction market odds to win the 2028 election divided by their nomination odds on the same exchange. Prices are bid/ask midpoints from [OvalOdds](https://ovalodds.com). The Kalshi and Polymarket estimates are weighted by volume per candidate - each exchange is weighted by the smaller of that candidate's two lifetime trading volumes there (nomination market and presidency market).
3. GOP nominee average - this covers every Republican with at least a 2% blended chance of nomination. Each one's nomination odds are volume-weighted across exchanges. Candidates are reweighted to add up to 100%.
4. Expected gain = chance of winning if nominated × (candidate's score − GOP average).

## Running it

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python fetch_markets.py   # prices and volumes  -> data/markets.csv, plus a dated copy in data/snapshots/
python fetch_scores.py    # OnTheIssues scorecards -> data/scorecards.csv
python report.py          # chart and tables  -> results/
python stylize.py         # styled images     -> results/styled/
```

Re-run `fetch_markets.py` whenever you want fresh prices - OnTheIssues scorecards rarely change so `fetch_scores.py` only needs re-running when adding a candidate/checking for updates

## Files

| File | Purpose |
|---|---|
| `fetch_markets.py` | Pulls OvalOdds' snapshot and each market's lifetime volume from Kalshi and Polymarket |
| `fetch_scores.py` | Pulls and parses the OnTheIssues scorecards, including the evidence each rating cites |
| `model.py` | The calculation |
| `report.py` | Builds `results/` - the chart, five CSV tables and `tables.md` |
| `stylize.py` | Takes what's in `results/` and draws styled images of the chart and tables, plus a ranking graphic, in `results/styled/` (uses Inter if installed, otherwise Segoe UI or Arial) |
| `web.py` | Builds the data for the interactive page, or serves it locally with live prices |
| `docs/` | The interactive page (`index.html`) and its data (`data.json`) |
| `config/candidates.csv` | Names as OvalOdds spells them, alternate spellings, scorecard URLs |
| `config/corrections.csv` | Hand corrections to OnTheIssues ratings |
| `data/` | Data saved by fetch scripts |
| `results/` | Result of `report.py` |

## Interactive page

`docs/index.html` lets a reader place themselves on the left/right line, or take the 20-question VoteMatch quiz, and re-ranks every candidate (Democrats and Republicans) for that position.

```
python web.py serve    # local, with live market prices: http://localhost:8000
python web.py export   # writes docs/data.json from data/, for the hosted page
```

The hosted page is published by `.github/workflows/refresh.yml`, which fetches fresh prices and rebuilds `docs/data.json` on every push to `main` and every 4 hours. To set it up, go to the repo's Settings > Pages and set Source to "GitHub Actions".

## Changing things

- Add candidate - add a row to `config/candidates.csv` with the name exactly as OvalOdds spells it and their OnTheIssues page, then re-run `fetch_scores.py`. Leave the URL blank if there's no scorecard.
- Correct a rating - add a row to `config/corrections.csv`, in left points (+ = left). `published` is what OnTheIssues shows; `corrected` is your value. If OnTheIssues later changes that rating, `report.py` prints a warning.
- Rank for a different voter - `model.rank(*model.load(), voter=60)` re-ranks for someone at 60 on the scale. The default of 100 means "left of every candidate."

## Sources

Prices: OvalOdds (the JSON the site loads, at `ovalodds.com/api/index`), [Kalshi's public API](https://docs.kalshi.com) and [Polymarket's Gamma API](https://docs.polymarket.com). Ideology: OnTheIssues.org VoteMatch.
