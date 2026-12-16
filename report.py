"""Build the chart and tables in results/ from the latest data.

    python report.py
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import PercentFormatter

import model

OUT = model.ROOT / "results"
BLUE, INK, MUTED, GRID = "#257de0", "#191919", "#666666", "#e6e6e6"
EXCHANGES = ("Kalshi", "Polymarket")


def by_exchange(df, columns):
    """Spread per-exchange rows into "Kalshi x" / "Polymarket x" columns."""
    wide = df.pivot_table(index="name", columns="exchange", values=list(columns))
    wide.columns = [f"{ex.title()} {columns[col]}" for col, ex in wide.columns]
    want = [f"{ex} {label}" for label in columns.values() for ex in EXCHANGES]
    return wide.reindex(columns=want)


def ranking_table(r):
    d = r.dems
    return pd.DataFrame({
        "Rank": range(1, len(d) + 1), "Candidate": d.index, "Expected gain": d.expected_gain,
        "VoteMatch score": d.score, "Gain over GOP average": d.gain, "Win if nominated": d.p,
    }), ["Win if nominated"]


def ideology_table(r):
    d = r.dems.sort_values("gain", ascending=False)
    return pd.DataFrame({
        "Candidate": d.index, "Economic": d.economic, "Social": d.social, "VoteMatch score": d.score,
        "GOP average": r.gop_score, "Gain over GOP average": d.gain,
    }), []


def gop_table(r):
    g = r.gop.set_index("name").join(
        by_exchange(r.gop_markets, {"nom_mid": "nomination", "weight": "weight"}))
    pct = ["Kalshi nomination", "Polymarket nomination", "Kalshi weight", "Polymarket weight",
           "Blended nomination", "Share of GOP average"]
    return pd.DataFrame({
        "Republican": g.index, "Economic": g.economic, "Social": g.social, "VoteMatch score": g.score,
        **{c: g[c] for c in pct[:4]}, "Blended nomination": g.nomination, "Share of GOP average": g.share,
    }), pct


def win_table(r):
    d = r.dems
    w = by_exchange(r.by_exchange, {"nom_mid": "nomination", "win_mid": "presidency",
                                    "p": "win if nominated", "volume": "volume", "weight": "weight"})
    w = w.reindex(d.index)
    t = pd.DataFrame({"Candidate": d.index})
    for ex in EXCHANGES:
        for col in ("nomination", "presidency", "win if nominated"):
            t[f"{ex} {col}"] = w[f"{ex} {col}"].values
    for ex in EXCHANGES:
        t[f"{ex} volume (M)"] = (w[f"{ex} volume"] / 1e6).values  # smaller of the two markets
    for ex in EXCHANGES:
        t[f"{ex} weight"] = w[f"{ex} weight"].fillna(0).values
    t["Blended"] = d.p.values
    pct = [c for c in t.columns if "volume" not in c and c != "Candidate"]
    return t, pct


def corrections_table(scorecards, corrections):
    question = scorecards.drop_duplicates("topic").set_index("topic").question
    return pd.DataFrame({
        "Candidate": corrections.name, "Topic": corrections.topic,
        "Question": corrections.topic.map(question), "Published": corrections.published,
        "Corrected": corrections.corrected, "Source": corrections.source, "Note": corrections.note,
    }), []


def to_markdown(df, pct=()):
    def cell(col, v):
        if pd.isna(v):
            return "—"
        if col in pct:
            return f"{v:.1%}"
        if isinstance(v, float):
            return f"{v:.0f}" if v.is_integer() else f"{v:.1f}"
        return str(v)
    lines = ["| " + " | ".join(df.columns) + " |", "|" + "---|" * len(df.columns)]
    lines += ["| " + " | ".join(cell(c, v) for c, v in zip(df.columns, row)) + " |"
              for row in df.itertuples(index=False)]
    return "\n".join(lines)


def place_labels(fig, ax, d):
    """Label each point to its right, or to its left if that would cover another candidate's point."""
    labels = [ax.annotate(name.split()[-1], (row.gain, row.p), xytext=(6, 2), textcoords="offset points",
                          fontsize=9, color=INK, va="center") for name, row in d.iterrows()]
    fig.canvas.draw()
    points = ax.transData.transform(list(zip(d.gain, d.p)))
    for i, label in enumerate(labels):
        box = label.get_window_extent().padded(5)
        covers = any(box.contains(x, y) for j, (x, y) in enumerate(points) if j != i)
        if covers:
            label.set_position((-6, 2))
            label.set_ha("right")


def chart(r, path):
    d = r.dems
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.scatter(d.gain, d.p, s=40, color=BLUE, zorder=3)
    ax.set_title("Democratic candidate comparison", loc="left", fontsize=14, color=INK)
    ax.set_xlabel("VoteMatch points over GOP nominee average", color=MUTED)
    ax.set_ylabel("Conditional win probability", color=MUTED)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color("#bbbbbb")
    ax.tick_params(colors=MUTED)
    ax.margins(x=0.08)
    fig.text(0.01, 0.01, f"Prices: OvalOdds snapshot, {r.fetched_at[:16].replace('T', ' ')} UTC.", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    place_labels(fig, ax, d)  # after the layout is final, so label positions are accurate
    fig.savefig(path, dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    markets, scorecards, corrections = model.load()
    r = model.rank(markets, scorecards, corrections)
    tables = {  # file name: (title, (table, percent columns))
        "ranking": ("Ranking by expected gain", ranking_table(r)),
        "ideology": ("Ideology and gain over GOP average", ideology_table(r)),
        "gop_average": ("GOP nominee average", gop_table(r)),
        "win_probability": ("Conditional win probability", win_table(r)),
        "corrections": ("Corrections to OnTheIssues scores", corrections_table(scorecards, corrections)),
    }

    OUT.mkdir(exist_ok=True)
    md = [f"# Results\n\nOvalOdds snapshot {r.fetched_at}. "
          f"GOP nominee average: {r.gop_score:.2f} VoteMatch points.\n"]
    for name, (title, (df, pct)) in tables.items():
        df.round(4).to_csv(OUT / f"{name}.csv", index=False)
        md.append(f"## {title}\n\n{to_markdown(df, pct)}\n")
    (OUT / "tables.md").write_text("\n".join(md))
    chart(r, OUT / "chart.png")

    print(f"GOP nominee average: {r.gop_score:.2f}\n")
    print(to_markdown(*tables["ranking"][1]))
