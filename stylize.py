"""A styling layer over report.py's output. Reads the tables report.py saved in results/ and
draws styled images of them in results/styled/, plus a ranking graphic.

    python report.py && python stylize.py
"""
import re
import textwrap
from pathlib import Path
from urllib.parse import urlparse

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib import font_manager
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from matplotlib.ticker import PercentFormatter

RESULTS = Path(__file__).parent / "results"
OUT = RESULTS / "styled"

INK, MUTED, FAINT = "#17202e", "#5b6675", "#8a94a3"
RULE, LINE = "#1f2a44", "#e3e7ec"
BLUE, LIGHT_BLUE = "#3b5ba5", "#aec3e8"

# Inter if it's installed (free from fonts.google.com), else the closest system font.
_installed = {f.name for f in font_manager.fontManager.ttflist}
FONT = next((f for f in ("Inter", "Segoe UI", "Helvetica Neue", "Arial") if f in _installed), "DejaVu Sans")
plt.rcParams.update({"font.family": FONT, "text.color": INK, "savefig.facecolor": "white"})

# Each table's title and subtitle in the styled version, and the column that gets a bar.
TABLES = {
    "ideology": ("Ideology and gain over GOP average",
                 "OnTheIssues VoteMatch points after corrections", "Gain over GOP average"),
    "gop_average": ("GOP nominee average",
                    "Republican candidates weighted by nomination odds", "Share of GOP average"),
    "win_probability": ("Conditional win probability",
                        "Presidency price relative to nomination price", "Blended"),
    "corrections": ("Corrections to OnTheIssues scores",
                    "Ratings changed by hand", None),
}
PERCENT_WORDS = ("nomination", "presidency", "if nominated", "weight", "Share", "Blended")
MARGIN, TITLE_LINE, SUBTITLE_LINE = 0.45, 0.42, 0.24


def is_percent(column):
    return any(word in column for word in PERCENT_WORDS)


def cell(column, v):
    if pd.isna(v):
        return "—"
    if is_percent(column):
        return f"{v:.1%}"
    if isinstance(v, float):
        return f"{v:.0f}" if v.is_integer() else f"{v:.1f}"
    return str(v)


def source_note():
    """The snapshot time report.py wrote at the top of tables.md."""
    found = re.search(r"snapshot (\S+Z)", (RESULTS / "tables.md").read_text())
    when = f", {found.group(1)[:16].replace('T', ' ')} UTC" if found else ""
    return f"Prices: OvalOdds (Kalshi and Polymarket){when}.  Ideology: OnTheIssues VoteMatch, with corrections."


# Drawing helpers. Positions are inches from the image's top-left corner.

def text(fig, x, y, s, **kw):
    w, h = fig.get_size_inches()
    kw.setdefault("va", "baseline")
    return fig.text(x / w, 1 - y / h, s, **kw)


def hline(fig, x0, x1, y, color=LINE, width=0.8):
    w, h = fig.get_size_inches()
    fig.add_artist(Line2D([x0 / w, x1 / w], [1 - y / h] * 2, color=color, linewidth=width))


def box(fig, x, y, width, height, color):
    w, h = fig.get_size_inches()
    fig.add_artist(Rectangle((x / w, 1 - (y + height) / h), width / w, height / h,
                             facecolor=color, edgecolor="none"))


def wrap_header(title, subtitle, width):
    """Wrap the title and subtitle to `width` inches; return the lines and the space they take."""
    title_lines = textwrap.wrap(title, int(width / 0.19))
    subtitle_lines = textwrap.wrap(subtitle, int(width / 0.088))
    height = 0.5 + TITLE_LINE * len(title_lines) + SUBTITLE_LINE * len(subtitle_lines) + 0.3
    return title_lines, subtitle_lines, height


def header(fig, title_lines, subtitle_lines):
    y = 0.5 + TITLE_LINE * 0.6
    for line in title_lines:
        text(fig, MARGIN, y, line, fontsize=23, weight="heavy")
        y += TITLE_LINE
    y += 0.02
    for line in subtitle_lines:
        text(fig, MARGIN, y, line, fontsize=12, color=MUTED)
        y += SUBTITLE_LINE


def column_label(fig, x, y, label, ha="left"):
    text(fig, x, y, label.upper(), fontsize=8.5, weight="semibold", color=FAINT, ha=ha)


def footer(fig, s):
    text(fig, MARGIN, fig.get_size_inches()[1] - 0.22, s, fontsize=8.5, color=FAINT)


# The images.

def table_image(df, path, title, subtitle, bar=None, wrap=None):
    """A table as an image. `bar` names a numeric column that also gets a bar; columns in
    `wrap` ({column: characters}) wrap onto several lines."""
    wrap = wrap or {}
    cells = [[cell(c, v) for c, v in zip(df.columns, row)] for row in df.itertuples(index=False)]
    cells = [["\n".join(textwrap.wrap(v, wrap[c])) if c in wrap else v for c, v in zip(df.columns, row)]
             for row in cells]
    labels = ["\n".join(textwrap.wrap(c.upper(), 14)) for c in df.columns]
    numeric = [i > 0 and pd.api.types.is_numeric_dtype(df[c]) for i, c in enumerate(df.columns)]

    char, bar_room = 0.083, 1.3  # inches per character; extra width for the bar column
    widths = [max(max(len(s) for s in labels[i].split("\n")) * 0.95,
                  *(len(s) for row in cells for s in row[i].split("\n"))) * char + 0.3
              + (bar_room if c == bar else 0) for i, c in enumerate(df.columns)]
    width = max(sum(widths) + 2 * MARGIN, 7.5)
    title_lines, subtitle_lines, top = wrap_header(title, subtitle, width - 2 * MARGIN)
    label_height = 0.17 * max(s.count("\n") + 1 for s in labels) + 0.2
    heights = [0.42 + 0.215 * max(s.count("\n") for s in row) for row in cells]
    fig = plt.figure(figsize=(width, top + label_height + sum(heights) + 0.55))
    header(fig, title_lines, subtitle_lines)

    xs = [MARGIN + sum(widths[:i]) for i in range(len(widths))]
    ends = [xs[i] + widths[i] - (bar_room if c == bar else 0) - 0.15 for i, c in enumerate(df.columns)]
    y = top + label_height
    for i, label in enumerate(labels):
        lines = label.split("\n")
        for j, line in enumerate(lines):
            column_label(fig, ends[i] if numeric[i] else xs[i], y - 0.12 - 0.17 * (len(lines) - 1 - j),
                         line, "right" if numeric[i] else "left")
    hline(fig, MARGIN, width - MARGIN, y, RULE, 1.6)

    biggest = df[bar].abs().max() if bar else None
    for (_, values), row, h in zip(df.iterrows(), cells, heights):
        for i, value in enumerate(row):
            text(fig, ends[i] if numeric[i] else xs[i], y + 0.12, value, fontsize=10.5, va="top",
                 weight="bold" if i == 0 else "normal", ha="right" if numeric[i] else "left", linespacing=1.35)
        if bar and pd.notna(values[bar]):
            i = list(df.columns).index(bar)
            box(fig, ends[i] + 0.12, y + 0.15, abs(values[bar]) / biggest * (bar_room - 0.25), 0.13, BLUE)
        y += h
        hline(fig, MARGIN, width - MARGIN, y)
    footer(fig, source_note())
    fig.savefig(path, dpi=200)
    plt.close(fig)


def ranking_graphic(r, path):
    """Each Democrat as a row: a light bar for the gain if they win, a dark bar for that gain
    times their chance of winning if nominated (the expected gain)."""
    width, row_height, bar_x, bar_width = 10.5, 0.62, 3.3, 5.2
    title_lines, subtitle_lines, top = wrap_header(
        "2028 Candidate Ranking",
        "For a voter further left than all mainstream candidates", width - 2 * MARGIN)
    fig = plt.figure(figsize=(width, top + 1.0 + row_height * len(r) + 0.55))
    header(fig, title_lines, subtitle_lines)

    x = MARGIN
    for color, label in [(BLUE, "Expected gain"), (LIGHT_BLUE, "Gain if they win")]:
        box(fig, x, top - 0.07, 0.16, 0.16, color)
        text(fig, x + 0.24, top + 0.05, label, fontsize=10.5, weight="semibold")
        x += 0.24 + 0.085 * len(label) + 0.35
    y = top + 0.55
    column_label(fig, MARGIN, y, "Candidate")
    column_label(fig, bar_x, y, "Gain over GOP average")
    column_label(fig, width - MARGIN, y, "Expected gain", ha="right")
    y += 0.1
    hline(fig, MARGIN, width - MARGIN, y, RULE, 1.6)

    r = r.rename(columns={"Gain over GOP average": "gain", "Win if nominated": "p",
                          "Expected gain": "expected", "VoteMatch score": "score"})
    scale = bar_width / r.gain.max()
    for name, gain, p, expected, score in zip(r.Candidate, r.gain, r.p, r.expected, r.score):
        text(fig, MARGIN, y + 0.3, name, fontsize=13, weight="bold")
        text(fig, MARGIN, y + 0.5, f"VoteMatch {score:+.0f}  ·  wins {p:.0%} if nominated",
             fontsize=9, color=FAINT)
        box(fig, bar_x, y + 0.17, gain * scale, 0.3, LIGHT_BLUE)
        box(fig, bar_x, y + 0.17, expected * scale, 0.3, BLUE)
        text(fig, bar_x + expected * scale - 0.08, y + 0.375, f"{p:.0%}", fontsize=9.5,
             weight="semibold", color="white", ha="right")
        text(fig, bar_x + gain * scale - 0.08, y + 0.375, f"{gain:.0f}", fontsize=9.5,
             weight="semibold", ha="right")
        text(fig, width - MARGIN, y + 0.41, f"+{expected:.0f}", fontsize=17, weight="heavy",
             color=BLUE, ha="right")
        y += row_height
        hline(fig, MARGIN, width - MARGIN, y)
    footer(fig, source_note())
    fig.savefig(path, dpi=200)
    plt.close(fig)


def scatter(r, path):
    """report.py's chart, styled: gain over the GOP average against chance of winning."""
    gain, p = r["Gain over GOP average"], r["Win if nominated"]
    width, height = 10.5, 7.6
    title_lines, subtitle_lines, top = wrap_header(
        "Democratic candidate comparison",
        "Utility over average GOP nominee vs. conditional win probability", width - 2 * MARGIN)
    fig = plt.figure(figsize=(width, height))
    header(fig, title_lines, subtitle_lines)
    left, bottom, right = 1.0, 1.15, 0.5
    ax = fig.add_axes((left / width, bottom / height, 1 - (left + right) / width,
                       1 - (bottom + top + 0.15) / height))
    ax.scatter(gain, p, s=80, color=BLUE, edgecolor="white", linewidth=1.5, zorder=3)
    ax.set_xlabel("VOTEMATCH POINTS OVER GOP NOMINEE AVERAGE", fontsize=8.5, weight="semibold",
                  color=FAINT, labelpad=10)
    ax.set_ylabel("CONDITIONAL WIN PROBABILITY", fontsize=8.5, weight="semibold", color=FAINT, labelpad=10)
    ax.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    ax.grid(color=LINE, linewidth=0.9)
    ax.set_axisbelow(True)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.spines["bottom"].set_color(RULE)
    ax.spines["bottom"].set_linewidth(1.6)
    ax.tick_params(colors=FAINT, labelsize=9.5, length=0, pad=6)
    ax.margins(x=0.08, y=0.08)
    footer(fig, source_note())

    # Label each point to its right, or to its left if that would cover another point or the edge.
    labels = [ax.annotate(name.split()[-1], (x, y), xytext=(7, 0), textcoords="offset points",
                          fontsize=10, va="center") for name, x, y in zip(r.Candidate, gain, p)]
    fig.canvas.draw()
    points = ax.transData.transform(list(zip(gain, p)))
    for i, label in enumerate(labels):
        area = label.get_window_extent().padded(5)
        if (area.x1 > ax.get_window_extent().x1
                or any(area.contains(x, y) for j, (x, y) in enumerate(points) if j != i)):
            label.set_position((-7, 0))
            label.set_ha("right")
    fig.savefig(path, dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    ranking = pd.read_csv(RESULTS / "ranking.csv")
    ranking_graphic(ranking, OUT / "ranking.png")
    scatter(ranking, OUT / "chart.png")
    for name, (title, subtitle, bar) in TABLES.items():
        df = pd.read_csv(RESULTS / f"{name}.csv")
        if name == "corrections":
            df["Source"] = df.Source.map(lambda u: urlparse(u).netloc.removeprefix("www.") if isinstance(u, str) else u)
        table_image(df, OUT / f"{name}.png", title, subtitle, bar, wrap={"Note": 58, "Question": 26})
    print("styled images saved in results/styled/")
