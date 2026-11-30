"""
Dyson Daniels 2026-27 regular season: shot chart and assist chart, each as
scatter and hexbin, plus a 1080x1920 TikTok card of each. Re-fetches, since the season is in progress.

Run from the repo root:
    .venv/bin/python examples/dyson_daniels_charts.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import matplotlib
matplotlib.use("Agg")
import pandas as pd
from nba_api.stats.endpoints import PlayByPlayV3, PlayerGameLog

from nba_shot_charts.data.fetcher import (get_assist_pairs, get_player_id, get_shot_chart,
                                          get_team_shot_chart)
from nba_shot_charts.plotter import hexbin_shot_chart, scatter_shot_chart

NAME, SEASON, TYPE = "Dyson Daniels", "2026-27", "Regular Season"
pid = get_player_id(NAME)

log = PlayerGameLog(player_id=pid, season=SEASON, season_type_all_star=TYPE).get_data_frames()[0]
shots = get_shot_chart(pid, SEASON, TYPE, refresh=True)

# Assisted makes: match each assist to the shot location by game and event number.
# Uses every team he played for, so a midseason trade doesn't drop games.
pairs = get_assist_pairs(SEASON, TYPE, refresh=True)
mine = pairs[pairs["ASSISTER_ID"] == pid]
mine = mine[["GAME_ID", "TEAM_ID", "ACTION_NUMBER"]]

# Where the cached play-by-play disagrees with his official total, pull a fresh copy: the NBA
# corrects assists after the fact. (Last-name match is safe: only his team's shots are kept,
# and the result is used only if it equals the official total.)
for _, g in log.iterrows():
    gid = g["Game_ID"]
    found = (mine["GAME_ID"] == gid).sum()
    if found == g["AST"]:
        continue
    pbp = PlayByPlayV3(game_id=gid).play_by_play.get_data_frame()
    team = pbp.loc[pbp["personId"] == pid, "teamId"].iloc[0]
    hit = pbp[(pbp["teamId"] == team) & (pbp["shotResult"] == "Made")
              & pbp["description"].str.contains(r"\(Daniels \d+ AST\)", na=False)]
    print(f"{gid}: official {g['AST']}, cached {found}, fresh {len(hit)}")
    if len(hit) == g["AST"]:
        fresh = pd.DataFrame({"GAME_ID": gid, "TEAM_ID": hit["teamId"].astype(int),
                              "ACTION_NUMBER": hit["actionNumber"].astype(int)})
        mine = pd.concat([mine[mine["GAME_ID"] != gid], fresh], ignore_index=True)

team_shots = pd.concat([get_team_shot_chart(int(t), SEASON, TYPE, refresh=True)
                        for t in mine["TEAM_ID"].unique()])
assists = team_shots.merge(
    mine[["GAME_ID", "ACTION_NUMBER"]],
    left_on=["GAME_ID", "GAME_EVENT_ID"], right_on=["GAME_ID", "ACTION_NUMBER"])

print("official:", len(log), "games", log[["FGM", "FGA", "FG3M", "FG3A", "AST"]].sum().to_dict(),
      "latest", log["GAME_DATE"].iloc[0])
print("shots:", len(shots), "FGA,", shots["SHOT_MADE_FLAG"].sum(), "FGM,",
      shots["GAME_ID"].nunique(), "games")
print("assists: pairs", len(mine), "located", len(assists),
      "season-wide unresolved", pairs["ASSISTER_ID"].isna().sum())
for label, df in (("SHOTS", shots), ("ASSISTS", assists)):
    print(label, "\n", df.groupby("SHOT_ZONE_BASIC")["SHOT_MADE_FLAG"].agg(["sum", "size"]))
    print("off view (y > 422.5):", (df["LOC_Y"] > 422.5).sum())
print(assists["PLAYER_NAME"].value_counts().head(8))

title = f"{NAME} | {SEASON} {TYPE}"
scatter_shot_chart(shots, title, save_path="daniels_shots_scatter_2026-27.png")
fig, _ = hexbin_shot_chart(shots, title, save_path="daniels_shots_hexbin_2026-27.png")

# Every assisted shot is a make, so replace the FG% / "attempts" wording.
title = f"Assisted by {NAME} | {SEASON} {TYPE}"
for kind, draw in (("scatter", scatter_shot_chart), ("hexbin", hexbin_shot_chart)):
    fig, ax = draw(assists, title)
    threes = (assists["SHOT_TYPE"] == "3PT Field Goal").sum()
    ax.set_title(f"{title}\n{len(assists)} of {log['AST'].sum()} assists located ({threes} on threes)",
                 fontsize=13, fontweight="bold", pad=10)
    if ax.get_legend():
        ax.get_legend().remove()
    for other in fig.axes:
        if other is not ax:
            other.set_ylabel("Assisted makes")
    fig.savefig(f"daniels_assists_{kind}_2026-27.png", dpi=150, bbox_inches="tight")


# --- TikTok cards (1080x1920) ---
import matplotlib.pyplot as plt

from nba_shot_charts.court import draw_court
from nba_shot_charts.data.fetcher import get_player_headshot
from nba_shot_charts.plotter import (_CARD_BG, _CARD_COURT, _CARD_INK, _CARD_INK_2, _CARD_INK_3,
                                     _CARD_MADE, _CARD_MISS, _CARD_ZONES, _card_headshot)

AMBER = "#fbbf24"
head = get_player_headshot(pid)
last = pd.to_datetime(log["GAME_DATE"].iloc[0], format="mixed")
through = f"{SEASON}  ·  {len(log)} GAMES  ·  THRU {last:%b} {last.day}".upper()


def card(big, unit, sub, stats, layers, zones, accent, path, note=""):
    """layers: [(rows, marker, color, size, legend label)], drawn in order."""
    fig = plt.figure(figsize=(9, 16), facecolor=_CARD_BG)

    def put(x, y, text, size, color, **kw):
        return fig.text(x, y, text, fontsize=size, color=color, va="center",
                        fontweight=kw.pop("fontweight", "bold"), **kw)

    hax = fig.add_axes((0.05, 0.79, 0.23, 0.23 * 9 / 16))
    hax.imshow(_card_headshot(head, accent))
    hax.axis("off")
    put(0.32, 0.908, NAME.upper(), 21, _CARD_INK_2)
    t = put(0.32, 0.860, big, 64, _CARD_INK, fontweight="heavy")
    box = t.get_window_extent(fig.canvas.get_renderer()).transformed(fig.transFigure.inverted())
    put(box.x1 + 0.02, 0.852, unit, 26, accent, fontweight="heavy")
    put(0.32, 0.816, sub, 13.5, _CARD_INK_2)
    put(0.32, 0.795, through, 12, _CARD_INK_3)

    def row(items, y, size):
        for i, (label, val, extra) in enumerate(items):
            cx = 0.06 + 0.88 * (i + 0.5) / len(items)
            put(cx, y, val, size, _CARD_INK, ha="center", fontweight="heavy")
            put(cx, y - 0.024, label, 12, _CARD_INK_2, ha="center")
            if extra:
                put(cx, y - 0.045, extra, 14, accent, ha="center")

    row([(k, v, "") for k, v in stats], 0.748, 27)
    fig.add_artist(plt.Line2D([0.06, 0.94], [0.702, 0.702], color=_CARD_COURT, lw=1))

    ax = fig.add_axes((0.03, 0.29, 0.94, 0.405))
    draw_court(ax, color=_CARD_COURT, lw=2)
    ax.set_ylim(-60, 330)
    for i, (df, marker, color, size, label) in enumerate(layers):
        style = {"linewidths": 2} if marker == "x" else {"edgecolors": _CARD_BG, "linewidths": 1.2}
        ax.scatter(df["LOC_X"], df["LOC_Y"], marker=marker, s=size, c=color, alpha=0.9,
                   zorder=3 + i, **style)
        off = int((df["LOC_Y"] > 330).sum())
        if off:
            print(f"{path}: {off} shots beyond the visible court")
        lx = 0.27 + 0.27 * i
        fig.add_artist(plt.Line2D([lx], [0.274], marker=marker, markersize=12, color=color,
                                  markeredgewidth=3 if marker == "x" else 0))
        put(lx + 0.03, 0.274, f"{label}  {len(df)}", 14, _CARD_INK_2)

    row(zones, 0.235, 25)
    if note:
        put(0.5, 0.163, note, 10.5, _CARD_INK_3, ha="center")
    put(0.5, 0.14, "WARD WALTON", 12, _CARD_INK_3, ha="center")
    fig.savefig(path, dpi=120, facecolor=_CARD_BG)
    print("Saved", path)


tot = log[["PTS", "FGM", "FGA", "FG3M", "FG3A", "AST", "TOV"]].sum()
n = len(log)
zoned = [(lab, shots[shots["SHOT_ZONE_BASIC"].isin(z)]) for lab, z in _CARD_ZONES]
made, missed = (shots[shots["SHOT_MADE_FLAG"] == f] for f in (1, 0))
card(f"{tot['FGM'] / tot['FGA'] * 100:.1f}%", "FG", "EVERY SHOT THIS SEASON",
     [("PPG", f"{tot['PTS'] / n:.1f}"), ("FG", f"{tot['FGM']}/{tot['FGA']}"),
      ("3PT", f"{tot['FG3M']}/{tot['FG3A']}"),
      ("SHOTS IN PAINT", f"{(len(zoned[0][1]) + len(zoned[1][1])) / len(shots) * 100:.0f}%")],
     [(missed, "x", _CARD_MISS, 55, "MISSED"), (made, "o", _CARD_MADE, 80, "MADE")],
     [(lab, f"{z['SHOT_MADE_FLAG'].sum()}/{len(z)}",
       f"{z['SHOT_MADE_FLAG'].mean() * 100:.0f}%" if len(z) else "–") for lab, z in zoned],
     _CARD_MADE, "daniels_shots_tiktok_2026-27.png")

is3 = assists["SHOT_TYPE"] == "3PT Field Goal"
top = assists["PLAYER_NAME"].value_counts().head(3)
miss_ast = int(tot["AST"]) - len(assists)
card(str(tot["AST"]), "AST", "WHERE THE ASSISTS GO",
     [("TO " + nm.split(" ", 1)[1].upper(), str(c)) for nm, c in top.items()],
     [(assists[~is3], "o", _CARD_MADE, 80, "TWOS"), (assists[is3], "D", AMBER, 62, "THREES")],
     [(lab, str(len(z)), f"{len(z) / len(assists) * 100:.0f}%") for lab, z in
      ((lab, assists[assists["SHOT_ZONE_BASIC"].isin(z)]) for lab, z in _CARD_ZONES)],
     AMBER, "daniels_assists_tiktok_2026-27.png",
     f"{len(assists)} of {tot['AST']} assists shown and broken down. "
     f"{miss_ast} are missing from NBA play-by-play." if miss_ast else "")
