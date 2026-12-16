"""The calculation:

    expected gain = P(win | nominated) x (utility of this Democrat - average utility of the GOP nominee)

GOP avg same for every Dem, so ranking by expected gain is same as ranking by expected utility.
"""
from pathlib import Path
from types import SimpleNamespace

import pandas as pd

ROOT = Path(__file__).parent

# Candidates below this blended nomination price are left out of their party's average
# (the GOP average, in the report). 2% is the same floor OvalOdds uses to rank candidates.
MIN_NOMINATION = 0.02

# Where the person doing the ranking sits, from -100 (right) to +100 (left) in VoteMatch points.
# 100 means "further left than every candidate", which makes every utility gap equal to the
# gap in VoteMatch points. Pass a different voter to rank() to rank for someone else.
DEFAULT_VOTER = 100


def load():
    return (pd.read_csv(ROOT / "data/markets.csv"),
            pd.read_csv(ROOT / "data/scorecards.csv"),
            pd.read_csv(ROOT / "config/corrections.csv"))


def apply_corrections(scorecards, corrections):
    """Swap in corrected points. Warns when OnTheIssues no longer shows the value
    a correction was written against"""
    s = scorecards.merge(corrections[["name", "topic", "published", "corrected"]],
                         on=["name", "topic"], how="left")
    for r in s[s.published.notna() & (s.published != s.left_points)].itertuples():
        print(f"warning: {r.name} topic {r.topic} now reads {r.left_points:+d} on OnTheIssues, "
              f"but corrections.csv expects {r.published:+.0f}")
    s["points"] = s.corrected.fillna(s.left_points)
    return s


def ideology(scorecards):
    """Economic, social and total VoteMatch points per candidate (+ = left, -100 to 100)."""
    t = scorecards.pivot_table(index=["name", "party"], columns="scale", values="points", aggfunc="sum")
    t = t.reset_index()
    t["score"] = t.economic + t.social
    return t


def utility(score, voter=DEFAULT_VOTER):
    """Linear utility: minus the distance between the voter and the candidate."""
    return -abs(voter - score)


def win_if_nominated(markets, party="D"):
    """Each candidate's chance of winning if nominated: presidency price / nomination price,
    when ranked by OvalOdds. Exchanges are weighted per candidate by
    the thinner of that candidate's two markets there (lifetime volume)."""
    m = markets[(markets.party == party) & (markets.ovalodds_status == "ranked")].copy()
    m["p"] = m.win_mid / m.nom_mid
    m["volume"] = m[["nom_volume", "win_volume"]].min(axis=1)
    m["weight"] = m.volume / m.groupby("name").volume.transform("sum")
    blended = m[["p"]].mul(m.weight, axis=0).groupby(m.name).sum()
    return m, blended


def field(markets, scores, party="R"):
    """Each candidate's nomination odds in one party, blended across exchanges by that
    candidate's nomination-market volume, and their share of the party's average."""
    m = markets[(markets.party == party) & markets.nom_mid.notna()].copy()
    m["weight"] = m.nom_volume / m.groupby("name").nom_volume.transform("sum")
    odds = (m.nom_mid * m.weight).groupby(m.name).sum().rename("nomination").reset_index()
    odds = odds[odds.nomination >= MIN_NOMINATION].merge(scores, on="name", how="left")

    unscored = odds[odds.score.isna()]
    if len(unscored):
        print(f"note: no scorecard for {', '.join(unscored.name)} "
              f"({unscored.nomination.sum():.1%} nomination odds), left out of the {'GOP' if party == 'R' else 'Democratic'} average")
    scored = odds.score.notna()
    odds.loc[scored, "share"] = odds.nomination[scored] / odds.nomination[scored].sum()
    return m, odds.sort_values("nomination", ascending=False)


def rank(markets, scorecards, corrections, voter=DEFAULT_VOTER):
    scores = ideology(apply_corrections(scorecards, corrections))
    by_exchange, p = win_if_nominated(markets)
    gop_markets, gop = field(markets, scores, "R")
    scored = gop.dropna(subset=["share"])

    dems = p.join(scores.set_index("name"))
    missing = dems[dems.score.isna()]
    if len(missing):
        print(f"note: no scorecard for {', '.join(missing.index)}; add them to config/candidates.csv")
        dems = dems.dropna(subset=["score"])

    gop_utility = (scored.share * utility(scored.score, voter)).sum()
    dems["gain"] = utility(dems.score, voter) - gop_utility  # what this voter gains if the Democrat wins
    dems["expected_gain"] = dems.p * dems.gain

    return SimpleNamespace(
        dems=dems.sort_values("expected_gain", ascending=False),
        by_exchange=by_exchange, gop=gop, gop_markets=gop_markets, scores=scores,
        gop_score=(scored.share * scored.score).sum(),
        fetched_at=markets.fetched_at.iloc[0], voter=voter)
