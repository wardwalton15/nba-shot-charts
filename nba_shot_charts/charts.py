import datetime

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .data.fetcher import (get_assist_pairs, get_assist_shots, get_game_box, get_game_shots, get_league_averages, get_league_shots, get_player_headshot, get_player_id,
                           get_player_scoring, get_shot_chart,
                           get_team_games, get_team_id, get_team_logo, get_team_ratings, get_team_scoring_runs,
                           get_team_shooting, get_team_shot_chart)
from .plotter import (efficiency_diff_chart, freq_diff_chart, game_shot_card, hexbin_shot_chart,
                      mystery_shot_card,
                      scatter_shot_chart, smooth_efficiency_diff_chart, smooth_freq_diff_chart,
                      pace_three_rate_chart, scoring_breakdown_chart, scoring_runs_chart, CLUTCH_TIERS, team_tiers_chart, three_point_zone_chart, three_rate_chart,
                      volume_efficiency_chart)
from .plotter import leader_zone_index
from .plotter import zone_leaders_chart as plotter_zone_leaders_chart


def player_shot_chart(
    player_name: str,
    season: str,
    season_type: str = "Regular Season",
    chart_type: str = "scatter",
    color_by: str = "made",
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Generate a shot chart for a player.

    Args:
        player_name:  Full name, e.g. "Jalen Brunson"
        season:       NBA season string, e.g. "2025-26"
        season_type:  "Regular Season" or "Playoffs"
        chart_type:   "scatter" or "hexbin"
        color_by:     "made", "zone", or "distance" (scatter only)
        save_path:    File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax) — caller can further customize before displaying
    """
    player_id = get_player_id(player_name)
    df = get_shot_chart(player_id, season, season_type)

    if df.empty:
        raise ValueError(f"No shot data found for {player_name} in {season} {season_type}")

    title = f"{player_name} | {season} {season_type}"

    if chart_type == "hexbin":
        fig, ax = hexbin_shot_chart(df, title, save_path=save_path)
    else:
        fig, ax = scatter_shot_chart(df, title, color_by=color_by, save_path=save_path)

    if save_path is None:
        plt.show()

    return fig, ax


def player_game_shot_chart(
    player_name: str,
    game_date: str,
    season: str,
    season_type: str = "Regular Season",
    credit: str = "",
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Vertical (9:16) shot chart for one player's single game, made for social video.

    Args:
        player_name: Full name, e.g. "Victor Wembanyama"
        game_date:   "YYYY-MM-DD"
        season:      NBA season string, e.g. "2026-27"
        season_type: "Regular Season" or "Playoffs"
        credit:      Byline at the bottom
        save_path:   File path to save PNG; if None, calls plt.show()
    """
    player_id = get_player_id(player_name)
    # Always re-pull the season list: the game is usually from last night
    season_shots = get_shot_chart(player_id, season, season_type, refresh=True)
    day = season_shots[season_shots["GAME_DATE"] == game_date.replace("-", "")]
    if day.empty:
        raise ValueError(f"No shots found for {player_name} on {game_date}")
    game_id = day["GAME_ID"].iloc[0]

    shots = get_game_shots(game_id)
    shots = shots[shots["PLAYER_ID"] == player_id]
    box_players, box_teams = get_game_box(game_id)
    b = box_players[box_players["personId"] == player_id].iloc[0]
    team = b["teamTricode"]
    opp_row = box_teams[box_teams["teamTricode"] != team].iloc[0]
    own_pts = int(box_teams.loc[box_teams["teamTricode"] == team, "points"].iloc[0])
    opp_pts = int(opp_row["points"])
    home = day["HTM"].iloc[0] == team

    stat_line = {
        "PTS": int(b["points"]),
        "REB": int(b["reboundsTotal"]),
        "AST": int(b["assists"]),
        "BLK": int(b["blocks"]),
        "FG": f"{int(b['fieldGoalsMade'])}/{int(b['fieldGoalsAttempted'])}",
        "3PT": f"{int(b['threePointersMade'])}/{int(b['threePointersAttempted'])}",
        "FT": f"{int(b['freeThrowsMade'])}/{int(b['freeThrowsAttempted'])}",
    }
    date = datetime.date.fromisoformat(game_date)
    matchup = f"{'VS' if home else '@'} {opp_row['teamTricode']}  ·  {date:%b} {date.day}, {date.year}".upper()
    result = f"{'W' if own_pts > opp_pts else 'L'} {own_pts}\u2013{opp_pts}"

    fig, ax = game_shot_card(shots, player_name, stat_line, matchup, result,
                             headshot=get_player_headshot(player_id),
                             credit=credit, save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax


def mystery_player_shot_chart(
    player_name: str,
    season: str,
    season_type: str = "Regular Season",
    credit: str = "",
    refresh: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Vertical (9:16) season shot chart with no name, headshot, team or dates on it,
    for "guess the player" videos.

    Args:
        player_name: Full name, e.g. "Rudy Gobert" (used only to fetch data)
        season:      NBA season string, e.g. "2026-27"
        season_type: "Regular Season" or "Playoffs"
        credit:      Byline at the bottom
        refresh:     Re-fetch instead of using the cache (use for an in-progress season)
        save_path:   File path to save PNG; if None, calls plt.show()
    """
    player_id = get_player_id(player_name)
    df = get_shot_chart(player_id, season, season_type, refresh=refresh)
    if df.empty:
        raise ValueError(f"No shot data found for {player_name} in {season} {season_type}")

    fig, ax = mystery_shot_card(df, credit=credit, save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax


def assist_shot_chart(
    assisting_player_name: str,
    season: str,
    season_type: str = "Regular Season",
    chart_type: str = "scatter",
    color_by: str = "made",
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Generate a shot chart for all shots assisted by a given player.

    Args:
        assisting_player_name:  Full name, e.g. "Nikola Jokic"
        season:                 NBA season string, e.g. "2025-26"
        season_type:            "Regular Season" or "Playoffs"
        chart_type:             "scatter" or "hexbin"
        color_by:               "made", "zone", or "distance" (scatter only)
        save_path:              File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)

    Note:
        First run for a full regular season fetches ~82 games of play-by-play
        and shot chart data (~3 minutes). Subsequent runs load from cache
        and complete in seconds.
    """
    player_id = get_player_id(assisting_player_name)
    df = get_assist_shots(player_id, season, season_type)

    if df.empty:
        raise ValueError(
            f"No assisted shot data found for {assisting_player_name} in {season} {season_type}"
        )

    title = f"Assisted by {assisting_player_name} | {season} {season_type}"

    if chart_type == "hexbin":
        fig, ax = hexbin_shot_chart(df, title, save_path=save_path)
    else:
        fig, ax = scatter_shot_chart(df, title, color_by=color_by, save_path=save_path)

    if save_path is None:
        plt.show()

    return fig, ax


def team_comparison_charts(
    team_name: str,
    season: str,
    freq_save_path: str | None = None,
    efficiency_save_path: str | None = None,
    chart_style: str = "hexbin",
    gridsize: int = 20,
    min_count: int = 5,
) -> tuple[tuple[plt.Figure, plt.Axes], tuple[plt.Figure, plt.Axes]]:
    """
    Generate both differential shot charts comparing Playoffs vs Regular Season for a team.

    Produces:
      1. Shot frequency differential — where did the team shoot more/less in the playoffs?
      2. Shot efficiency differential — where did pts/attempt increase/decrease in the playoffs?

    Args:
        team_name:            Full name, nickname, or partial match, e.g. "Knicks"
        season:               NBA season string e.g. "2025-26"
        freq_save_path:       Path to save frequency chart PNG; None calls plt.show()
        efficiency_save_path: Path to save efficiency chart PNG; None calls plt.show()
        gridsize:             Hexbin grid density (default 20)
        min_count:            Min combined shots for a bin to be visible (default 5)

    Returns:
        ((fig_freq, ax_freq), (fig_eff, ax_eff))
    """
    team_id = get_team_id(team_name)
    df_rs = get_team_shot_chart(team_id, season, "Regular Season")
    df_po = get_team_shot_chart(team_id, season, "Playoffs")

    if df_rs.empty:
        raise ValueError(f"No regular season shot data found for '{team_name}' in {season}")
    if df_po.empty:
        raise ValueError(f"No playoff shot data found for '{team_name}' in {season}")

    display_name = df_rs["TEAM_NAME"].iloc[0] if "TEAM_NAME" in df_rs.columns else team_name

    freq_title = f"{display_name} — Shot Frequency Differential\n{season} Playoffs vs. Regular Season"
    eff_title = f"{display_name} — Shot Efficiency Differential\n{season} Playoffs vs. Regular Season"

    if chart_style == "smooth":
        result_freq = smooth_freq_diff_chart(
            df_rs, df_po, freq_title,
            min_count=min_count, save_path=freq_save_path,
        )
        if freq_save_path is None:
            plt.show()
        result_eff = smooth_efficiency_diff_chart(
            df_rs, df_po, eff_title,
            min_count=min_count, save_path=efficiency_save_path,
        )
    else:
        result_freq = freq_diff_chart(
            df_rs, df_po, freq_title,
            gridsize=gridsize, min_count=min_count, save_path=freq_save_path,
        )
        if freq_save_path is None:
            plt.show()
        result_eff = efficiency_diff_chart(
            df_rs, df_po, eff_title,
            gridsize=gridsize, min_count=min_count, save_path=efficiency_save_path,
        )

    if efficiency_save_path is None:
        plt.show()

    return result_freq, result_eff


def team_three_point_chart(
    team_name: str,
    season: str,
    season_type: str = "Regular Season",
    compare_season: str | None = None,
    refresh: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Three-point shooting chart for a team: every 3PA as a make/miss, with each
    3PT zone shaded by FG% relative to league average for the same span.

    Args:
        team_name:       Full name, nickname, or partial match, e.g. "Knicks"
        season:          NBA season string, e.g. "2026-27"
        season_type:     "Regular Season" or "Playoffs"
        compare_season:  Optional prior season whose team 3P% is shown in the subtitle
        refresh:         Re-fetch instead of using the cache (use for an in-progress season)
        save_path:       File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)
    """
    team_id = get_team_id(team_name)
    df = get_team_shot_chart(team_id, season, season_type, refresh=refresh)
    if df.empty:
        raise ValueError(f"No shot data found for '{team_name}' in {season} {season_type}")
    league_avg = get_league_averages(season, season_type, refresh=refresh)
    games = get_team_games(team_id, season, season_type, refresh=refresh)

    display_name = df["TEAM_NAME"].iloc[0]
    threes = df[df["SHOT_TYPE"] == "3PT Field Goal"]
    fgm, fga = int(threes["SHOT_MADE_FLAG"].sum()), len(threes)
    lg3 = league_avg[league_avg["SHOT_ZONE_BASIC"].str.contains("3")]
    lg_pct = lg3["FGM"].sum() / lg3["FGA"].sum() * 100

    wins = int((games["WL"] == "W").sum())
    losses = int((games["WL"] == "L").sum())
    n_games = df["GAME_ID"].nunique()
    span = f"first {n_games} games" if season_type == "Regular Season" else season_type.lower()
    title = f"{display_name} 3-Point Shooting  |  {season} {span} ({wins}-{losses})"

    subtitle = f"{fgm}/{fga} from three ({fgm / fga * 100:.1f}%)   •   League avg {lg_pct:.1f}%"
    if compare_season:
        prev = get_team_shot_chart(team_id, compare_season, season_type)
        prev3 = prev[prev["SHOT_TYPE"] == "3PT Field Goal"]
        if not prev3.empty:
            subtitle += f"   •   {compare_season}: {prev3['SHOT_MADE_FLAG'].mean() * 100:.1f}%"

    game_lines = [
        f"{g.MATCHUP.split(' ', 1)[1]} {g.WL} {g.FG3M}/{g.FG3A}"
        for g in games.itertuples()
    ]
    by_player = (threes.groupby("PLAYER_NAME")["SHOT_MADE_FLAG"].agg(["sum", "count"])
                 .sort_values("count", ascending=False).head(7))
    player_lines = [f"{name.split(' ', 1)[-1]} {int(r['sum'])}/{int(r['count'])}"
                    for name, r in by_player.iterrows()]
    footer = "By game:  " + "   ".join(game_lines) + "\nBy player:  " + "   ".join(player_lines)

    fig, ax = three_point_zone_chart(df, league_avg, title, subtitle=subtitle,
                                     footer=footer, save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax


def team_ratings_chart(
    season: str,
    season_type: str = "Regular Season",
    as_of: datetime.date | None = None,
    credit: str = "",
    refresh: bool = False,
    clutch: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    League-wide tiers chart: every team's offensive vs. defensive rating, with
    diagonal bands grouping teams by net rating. With clutch=True, ratings cover
    clutch time only (last 5 minutes, score within 5 points).

    Args:
        season:      NBA season string, e.g. "2026-27"
        season_type: "Regular Season" or "Playoffs"
        as_of:       Date for the "ENTERING ..." banner; defaults to today
        credit:      Byline in the bottom-right corner
        refresh:     Re-fetch instead of using the cache (use for an in-progress season)
        clutch:      Only clutch-time possessions (last 5 min, within 5 points)
        save_path:   File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)
    """
    df = get_team_ratings(season, season_type, refresh=refresh, clutch=clutch)
    logos = {abbr: get_team_logo(abbr) for abbr in df["abbreviation"]}

    # Possession-weighted, so it's the true league points per 100
    league_avg = (df["OFF_RATING"] * df["POSS"]).sum() / df["POSS"].sum()

    as_of = as_of or datetime.date.today()
    tag = f"ENTERING {as_of.strftime('%b').upper()} {as_of.day}"
    gp_lo, gp_hi = int(df["GP"].min()), int(df["GP"].max())
    games = f"{gp_lo}" if gp_lo == gp_hi else f"{gp_lo}–{gp_hi}"
    if clutch:
        poss_lo, poss_hi = int(df["POSS"].min()), int(df["POSS"].max())
        note = (f"Points scored / allowed per 100 clutch possessions (last 5 min, score within 5),"
                f"\n{season} {season_type.lower()} ({games} clutch games, {poss_lo}–{poss_hi}"
                f" possessions per team). Net rating = ORtg − DRtg.")
        title = "NBA CLUTCH TIERS"
    else:
        note = (f"Points scored / allowed per 100 possessions, {season} {season_type.lower()}"
                f" ({games} games per team).\nNet rating = offensive rating − defensive rating.")
        title = "NBA TEAM TIERS"

    fig, ax = team_tiers_chart(df, logos, league_avg, tag, note=note, credit=credit,
                               title=title, tiers=CLUTCH_TIERS if clutch else None,
                               save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax


def scorer_volume_efficiency_chart(
    season: str,
    season_type: str = "Regular Season",
    min_fga: int = 150,
    outlier_dist: float = 1.75,
    usg_floor: float = 0.30,
    ts_floor: float = 0.64,
    as_of: datetime.date | None = None,
    credit: str = "",
    refresh: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Usage rate vs. true shooting % for every player above a shot-attempt floor, with
    headshots on the outliers and the high-usage / high-TS% players, and plain dots
    for the pack.

    Args:
        season:       NBA season string, e.g. "2026-27"
        season_type:  "Regular Season" or "Playoffs"
        min_fga:      Players need more than this many field-goal attempts
        outlier_dist: Mahalanobis distance from the group center (in USG%/TS% space)
                      beyond which an above-average-usage player gets a headshot;
                      lower shows more faces
        usg_floor:    Players with usage above this also get a headshot
        ts_floor:     Players with TS% above this also get a headshot
        as_of:        Date for the "ENTERING ..." banner; defaults to today
        credit:       Byline in the bottom-right corner
        refresh:      Re-fetch instead of using the cache (use for an in-progress season)
        save_path:    File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)
    """
    all_players = get_player_scoring(season, season_type, refresh=refresh)
    df = all_players[all_players["FGA"] > min_fga].reset_index(drop=True)

    # Distance from the group center, scaled by the group's own spread and correlation
    pts = df[["USG_PCT", "TS_PCT"]].to_numpy()
    dev = pts - pts.mean(axis=0)
    dist = np.sqrt(np.einsum("ij,jk,ik->i", dev, np.linalg.inv(np.cov(pts.T)), dev))
    # Only heavy-load outliers get a face; light-load ones stay in the pack
    heavy = df["USG_PCT"] > df["USG_PCT"].mean()
    called = ((dist > outlier_dist) & heavy) | (df["USG_PCT"] > usg_floor) | (df["TS_PCT"] > ts_floor)
    headshots = {pid: get_player_headshot(pid) for pid in df.loc[called, "PLAYER_ID"]}

    league_ts = all_players["PTS"].sum() / (
        2 * (all_players["FGA"].sum() + 0.44 * all_players["FTA"].sum()))

    as_of = as_of or datetime.date.today()
    tag = f"ENTERING {as_of.strftime('%b').upper()} {as_of.day}"
    note = (f"{season} {season_type.lower()}, players with more than {min_fga} FGA"
            f" ({len(df)} players).\nUsage = share of team plays used while on court."
            " TS% = PTS / (2 × (FGA + 0.44 × FTA)).\nRing: green = above league-average"
            f" TS% ({league_ts:.1%}), red = below.")

    fig, ax = volume_efficiency_chart(df, headshots, league_ts, tag, note=note,
                                      credit=credit, save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax


def team_three_rate_chart(
    season: str,
    season_type: str = "Regular Season",
    as_of: datetime.date | None = None,
    credit: str = "",
    refresh: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Every team's 3-point attempt rate (3PA / FGA) vs. 3P%, team logos as markers,
    dashed lines at the league averages.

    Args:
        season:      NBA season string, e.g. "2026-27"
        season_type: "Regular Season" or "Playoffs"
        as_of:       Date for the "ENTERING ..." banner; defaults to today
        credit:      Byline in the bottom-right corner
        refresh:     Re-fetch instead of using the cache (use for an in-progress season)
        save_path:   File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)
    """
    df = get_team_shooting(season, season_type, refresh=refresh).copy()
    df["FG3A_RATE"] = df["FG3A"] / df["FGA"]
    df["FG3_PCT"] = df["FG3M"] / df["FG3A"]
    logos = {abbr: get_team_logo(abbr) for abbr in df["abbreviation"]}

    league_rate = df["FG3A"].sum() / df["FGA"].sum()
    league_pct = df["FG3M"].sum() / df["FG3A"].sum()

    as_of = as_of or datetime.date.today()
    tag = f"ENTERING {as_of.strftime('%b').upper()} {as_of.day}"
    gp_lo, gp_hi = int(df["GP"].min()), int(df["GP"].max())
    games = f"{gp_lo}" if gp_lo == gp_hi else f"{gp_lo}–{gp_hi}"
    note = (f"{season} {season_type.lower()} ({games} games per team).\n"
            "Attempt rate = share of field-goal attempts that are threes.\n"
            "Dashed lines = league average.")

    fig, ax = three_rate_chart(df, logos, league_rate, league_pct, tag, note=note,
                               credit=credit, save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax


def team_pace_three_rate_chart(
    season: str,
    season_type: str = "Regular Season",
    as_of: datetime.date | None = None,
    credit: str = "",
    refresh: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Every team's pace vs. 3-point attempt rate (3PA / FGA), team logos as markers,
    dashed lines at the league averages.

    Args:
        season:      NBA season string, e.g. "2026-27"
        season_type: "Regular Season" or "Playoffs"
        as_of:       Date for the "ENTERING ..." banner; defaults to today
        credit:      Byline in the bottom-right corner
        refresh:     Re-fetch instead of using the cache (use for an in-progress season)
        save_path:   File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)
    """
    ratings = get_team_ratings(season, season_type, refresh=refresh)
    shooting = get_team_shooting(season, season_type, refresh=refresh)
    df = ratings[["TEAM_ID", "abbreviation", "PACE", "GP"]].merge(
        shooting[["TEAM_ID", "FGA", "FG3A"]], on="TEAM_ID")
    df["FG3A_RATE"] = df["FG3A"] / df["FGA"]
    logos = {abbr: get_team_logo(abbr) for abbr in df["abbreviation"]}

    league_pace = (df["PACE"] * df["GP"]).sum() / df["GP"].sum()
    league_rate = df["FG3A"].sum() / df["FGA"].sum()

    as_of = as_of or datetime.date.today()
    tag = f"ENTERING {as_of.strftime('%b').upper()} {as_of.day}"
    gp_lo, gp_hi = int(df["GP"].min()), int(df["GP"].max())
    games = f"{gp_lo}" if gp_lo == gp_hi else f"{gp_lo}–{gp_hi}"
    note = (f"{season} {season_type.lower()} ({games} games per team).\n"
            "Pace = possessions per 48 minutes. Attempt rate = share of\n"
            "field-goal attempts that are threes. Dashed lines = league average.")

    fig, ax = pace_three_rate_chart(df, logos, league_pace, league_rate, tag, note=note,
                                    credit=credit, save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax


def team_scoring_runs_chart(
    season: str,
    season_type: str = "Regular Season",
    min_run: int = 10,
    as_of: datetime.date | None = None,
    credit: str = "",
    refresh: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Every team's min_run-0 (or bigger) scoring runs made vs. allowed per game, counted
    from play-by-play, team logos as markers.

    Args:
        season:      NBA season string, e.g. "2026-27"
        season_type: "Regular Season" or "Playoffs"
        min_run:     Unanswered points needed to count as a run
        as_of:       Date for the "ENTERING ..." banner; defaults to today
        credit:      Byline in the bottom-right corner
        refresh:     Re-fetch the game list (new games' PBP is fetched, old games stay cached)
        save_path:   File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)
    """
    df = get_team_scoring_runs(season, season_type, min_run=min_run, refresh=refresh).copy()
    df["RUNS_FOR_PG"] = df["RUNS_FOR"] / df["GP"]
    df["RUNS_AGAINST_PG"] = df["RUNS_AGAINST"] / df["GP"]
    logos = {abbr: get_team_logo(abbr) for abbr in df["abbreviation"]}
    league_avg = df["RUNS_FOR"].sum() / df["GP"].sum()

    as_of = as_of or datetime.date.today()
    tag = f"ENTERING {as_of.strftime('%b').upper()} {as_of.day}"
    gp_lo, gp_hi = int(df["GP"].min()), int(df["GP"].max())
    games = f"{gp_lo}" if gp_lo == gp_hi else f"{gp_lo}–{gp_hi}"
    note = (f"{season} {season_type.lower()} ({games} games per team).\n"
            f"A run = {min_run}+ straight points before the opponent scores,\n"
            "carried across quarter breaks. Dashed lines = league average.")

    fig, ax = scoring_runs_chart(df, logos, league_avg, tag, min_run=min_run, note=note,
                                 credit=credit, save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax


def zone_leaders_chart(
    season: str,
    season_type: str = "Regular Season",
    as_of: datetime.date | None = None,
    credit: str = "",
    refresh: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Half-court split into 11 zones, each showing the player with the most made
    field goals from there. Ties go to the player with fewer attempts.

    Args:
        season:      NBA season string, e.g. "2026-27"
        season_type: "Regular Season" or "Playoffs"
        as_of:       Date for the "ENTERING ..." banner; defaults to today
        credit:      Byline in the bottom-right corner
        refresh:     Re-fetch instead of using the cache (use for an in-progress season)
        save_path:   File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)
    """
    import pandas as pd

    shots = get_league_shots(season, season_type, refresh=refresh).copy()
    shots["ZONE"] = leader_zone_index(shots)
    totals = (shots[shots["ZONE"] >= 0]
              .groupby(["ZONE", "PLAYER_ID", "PLAYER_NAME"])
              .agg(FGM=("SHOT_MADE_FLAG", "sum"), FGA=("SHOT_MADE_FLAG", "size"))
              .reset_index()
              .sort_values(["ZONE", "FGM", "FGA"], ascending=[True, False, True]))

    rows = []
    for zone, grp in totals.groupby("ZONE"):
        first, second = grp.iloc[0], grp.iloc[1]
        rows.append({"ZONE": zone, "PLAYER_ID": first["PLAYER_ID"],
                     "PLAYER_NAME": first["PLAYER_NAME"],
                     "FGM": int(first["FGM"]), "FGA": int(first["FGA"]),
                     "RUNNER_UP": second["PLAYER_NAME"],
                     "RUNNER_UP_FGM": int(second["FGM"])})
    leaders = pd.DataFrame(rows).sort_values("ZONE").reset_index(drop=True)
    headshots = {pid: get_player_headshot(pid) for pid in leaders["PLAYER_ID"].unique()}

    as_of = as_of or datetime.date.today()
    tag = f"ENTERING {as_of.strftime('%b').upper()} {as_of.day}"
    note = (f"{season} {season_type.lower()}, {shots['GAME_ID'].nunique()} games."
            " Ties go to the player with fewer attempts.\n"
            "Midrange = twos outside the paint, split left/right and baseline/elbow.")

    fig, ax = plotter_zone_leaders_chart(leaders, headshots, tag, season, note=note,
                                         credit=credit, save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax



def zone_assist_leaders_chart(
    season: str,
    season_type: str = "Regular Season",
    as_of: datetime.date | None = None,
    credit: str = "",
    refresh: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Half-court split into 11 zones, each showing the player who assisted on the most
    made field goals from there (zone = where the shot was taken), with the teammate
    he set up most often in that zone. Ties go to the passer with more distinct targets.

    Args:
        season:      NBA season string, e.g. "2026-27"
        season_type: "Regular Season" or "Playoffs"
        as_of:       Date for the "ENTERING ..." banner; defaults to today
        credit:      Byline in the bottom-right corner
        refresh:     Re-fetch instead of using the cache (use for an in-progress season)
        save_path:   File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)
    """
    from nba_api.stats.static import players as static_players

    shots = get_league_shots(season, season_type, refresh=refresh)
    pairs = get_assist_pairs(season, season_type, refresh=refresh)
    unresolved = int(pairs["ASSISTER_ID"].isna().sum())
    pairs = pairs.dropna(subset=["ASSISTER_ID"]).astype({"ASSISTER_ID": int})

    made = shots[shots["SHOT_MADE_FLAG"] == 1].copy()
    made["ZONE"] = leader_zone_index(made)
    made["GAME_ID"] = made["GAME_ID"].astype(str)
    pairs["GAME_ID"] = pairs["GAME_ID"].astype(str)
    df = pairs.merge(made[["GAME_ID", "GAME_EVENT_ID", "ZONE"]],
                     left_on=["GAME_ID", "ACTION_NUMBER"], right_on=["GAME_ID", "GAME_EVENT_ID"])
    df = df[df["ZONE"] >= 0]

    names = dict(zip(shots["PLAYER_ID"], shots["PLAYER_NAME"]))

    def name(pid: int) -> str:
        if pid in names:
            return names[pid]
        info = static_players.find_player_by_id(int(pid))
        return info["full_name"] if info else str(pid)

    totals = (df.groupby(["ZONE", "ASSISTER_ID"])
              .agg(AST=("SCORER_ID", "size"), TARGETS=("SCORER_ID", "nunique"))
              .reset_index()
              .sort_values(["ZONE", "AST", "TARGETS"], ascending=[True, False, False]))
    by_target = df.groupby(["ZONE", "ASSISTER_ID", "SCORER_ID"]).size()

    rows = []
    for zone, grp in totals.groupby("ZONE"):
        first, second = grp.iloc[0], grp.iloc[1]
        targets = by_target.loc[(zone, first["ASSISTER_ID"])].sort_values(ascending=False)
        rows.append({"ZONE": zone, "PLAYER_ID": int(first["ASSISTER_ID"]),
                     "PLAYER_NAME": name(first["ASSISTER_ID"]), "AST": int(first["AST"]),
                     "TOP_TARGET": name(targets.index[0]), "TOP_TARGET_AST": int(targets.iloc[0]),
                     "RUNNER_UP": name(second["ASSISTER_ID"]),
                     "RUNNER_UP_AST": int(second["AST"])})
    leaders = pd.DataFrame(rows).sort_values("ZONE").reset_index(drop=True)
    headshots = {pid: get_player_headshot(pid) for pid in leaders["PLAYER_ID"].unique()}

    as_of = as_of or datetime.date.today()
    tag = f"ENTERING {as_of.strftime('%b').upper()} {as_of.day}"
    note = (f"{season} {season_type.lower()}, {shots['GAME_ID'].nunique()} games. Zone = where"
            " the shot was taken. Top target = his most-assisted teammate there.\n"
            f"Ties go to the passer with more distinct targets. {unresolved} assists"
            " couldn't be matched to a passer and are left out.")

    fig, ax = plotter_zone_leaders_chart(leaders, headshots, tag, season, note=note,
                                         credit=credit, title="WHO FEEDS EACH ZONE",
                                         subtitle="MOST ASSISTS BY SHOT ZONE",
                                         save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax

def team_leading_scorer_breakdown_chart(
    season: str,
    season_type: str = "Regular Season",
    min_games_frac: float = 0.7,
    as_of: datetime.date | None = None,
    credit: str = "",
    refresh: bool = False,
    save_path: str | None = None,
) -> tuple[plt.Figure, plt.Axes]:
    """
    Each team's qualified leading scorer, with points per game split into paint 2s,
    mid-range 2s, 3s and free throws. Team logo at one end of the bar, headshot at
    the other.

    Args:
        season:         NBA season string, e.g. "2026-27"
        season_type:    "Regular Season" or "Playoffs"
        min_games_frac: Share of his team's games a player must appear in to qualify
                        (the NBA's stat-leader rule is 70%)
        as_of:          Date for the "ENTERING ..." banner; defaults to today
        credit:         Byline in the bottom-right corner
        refresh:        Re-fetch instead of using the cache (use for an in-progress season)
        save_path:      File path to save PNG; if None, calls plt.show()

    Returns:
        (fig, ax)
    """
    players = get_player_scoring(season, season_type, refresh=refresh)
    team_gp = get_team_shooting(season, season_type, refresh=refresh)[["TEAM_ID", "GP", "abbreviation"]]
    df = players.merge(team_gp.rename(columns={"GP": "TEAM_GP"}), on="TEAM_ID")
    df = df[df["GP"] >= np.ceil(min_games_frac * df["TEAM_GP"])].copy()
    df["PPG"] = df["PTS"] / df["GP"]
    df = (df.sort_values("PPG", ascending=False).groupby("TEAM_ID").head(1)
          .reset_index(drop=True))

    # Split made 2s by zone from the league shot log
    shots = get_league_shots(season, season_type, refresh=refresh)
    made2 = shots[(shots["SHOT_MADE_FLAG"] == 1) & (shots["SHOT_TYPE"] == "2PT Field Goal")]
    paint = made2["SHOT_ZONE_BASIC"].isin(["Restricted Area", "In The Paint (Non-RA)"])
    zones = pd.DataFrame({
        "PAINT_FGM": paint.groupby(made2["PLAYER_ID"]).sum(),
        "TWO_FGM": made2.groupby("PLAYER_ID").size(),
    })
    df = df.join(zones, on="PLAYER_ID")
    df[["PAINT_FGM", "TWO_FGM"]] = df[["PAINT_FGM", "TWO_FGM"]].fillna(0)
    # Box-score 2s are the source of truth; anything the shot log misses counts as mid-range
    box2 = df["FGM"] - df["FG3M"]
    df["PAINT_PPG"] = 2 * df["PAINT_FGM"].clip(upper=box2) / df["GP"]
    df["MID_PPG"] = 2 * box2 / df["GP"] - df["PAINT_PPG"]
    df["THREE_PPG"] = 3 * df["FG3M"] / df["GP"]
    df["FT_PPG"] = df["FTM"] / df["GP"]

    logos = {abbr: get_team_logo(abbr) for abbr in df["abbreviation"]}
    headshots = {pid: get_player_headshot(pid) for pid in df["PLAYER_ID"]}

    as_of = as_of or datetime.date.today()
    tag = f"ENTERING {as_of.strftime('%b').upper()} {as_of.day}"
    note = (f"{season} {season_type.lower()}. Qualified = played in at least"
            f" {min_games_frac:.0%} of his team's games.\n"
            "Paint = restricted area + rest of the paint. Mid-range = 2s outside the paint.")

    fig, ax = scoring_breakdown_chart(df, logos, headshots, tag, note=note, credit=credit,
                                      save_path=save_path)
    if save_path is None:
        plt.show()
    return fig, ax
