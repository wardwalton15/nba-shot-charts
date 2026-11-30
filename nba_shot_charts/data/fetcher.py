import re
import time
import unicodedata

import numpy as np
import pandas as pd
import requests
from nba_api.stats.endpoints import (
    BoxScoreTraditionalV3,
    CommonPlayerInfo,
    LeagueDashLineups,
    LeagueDashPlayerClutch,
    LeagueDashPlayerPtShot,
    LeagueDashPlayerStats,
    LeagueDashPtDefend,
    LeagueDashPtStats,
    LeagueDashTeamClutch,
    LeagueDashTeamStats,
    LeagueGameFinder,
    LeagueHustleStatsPlayer,
    MatchupsRollup,
    PlayByPlayV3,
    ShotChartDetail,
    SynergyPlayTypes,
    TeamPlayerOnOffSummary,
)
from nba_api.stats.static import players, teams

from .cache import IMG_DIR, cache_path, load_from_cache, save_to_cache

_SLEEP = 0.6  # seconds between live API calls


def _sleep_and_fetch(fn, *args, **kwargs):
    time.sleep(_SLEEP)
    return fn(*args, **kwargs)


def get_player_id(name: str) -> int:
    matches = players.find_players_by_full_name(name)
    if not matches:
        # Case-insensitive substring fallback
        lower = name.lower()
        matches = [p for p in players.get_players() if lower in p["full_name"].lower()]
    if not matches:
        raise ValueError(f"No NBA player found matching '{name}'")
    if len(matches) > 1:
        names = [m["full_name"] for m in matches]
        raise ValueError(f"Ambiguous player name '{name}', matches: {names}")
    return matches[0]["id"]


def get_team_id(name: str) -> int:
    matches = teams.find_teams_by_full_name(name)
    if not matches:
        lower = name.lower()
        matches = [
            t for t in teams.get_teams()
            if lower in t["full_name"].lower()
            or lower in t["nickname"].lower()
            or lower in t["abbreviation"].lower()
        ]
    if not matches:
        raise ValueError(f"No NBA team found matching '{name}'")
    if len(matches) > 1:
        names = [m["full_name"] for m in matches]
        raise ValueError(f"Ambiguous team name '{name}', matches: {names}")
    return matches[0]["id"]


def get_team_shot_chart(
    team_id: int,
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """Set refresh=True for an in-progress season so new games aren't missed."""
    key = f"shots_team_{team_id}_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    result = _sleep_and_fetch(
        ShotChartDetail,
        player_id=0,
        team_id=team_id,
        season_nullable=season,
        season_type_all_star=season_type,
        context_measure_simple="FGA",
    )
    df = result.get_data_frames()[0]
    save_to_cache(df, path)
    return df


def get_league_averages(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """League-wide FGA/FGM by shot zone (the LeagueAverages frame of ShotChartDetail)."""
    key = f"league_avg_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    result = _sleep_and_fetch(
        ShotChartDetail,
        player_id=0,
        team_id=0,
        season_nullable=season,
        season_type_all_star=season_type,
        context_measure_simple="FGA",
    )
    df = result.get_data_frames()[1]
    save_to_cache(df, path)
    return df


def get_team_games(
    team_id: int,
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """One row per game for the team (GAME_ID, GAME_DATE, MATCHUP, WL, PTS, FG3M, FG3A, ...)."""
    key = f"games_team_{team_id}_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    result = _sleep_and_fetch(
        LeagueGameFinder,
    LeagueHustleStatsPlayer,
        team_id_nullable=team_id,
        season_nullable=season,
        season_type_nullable=season_type,
        league_id_nullable="00",
    )
    df = result.get_data_frames()[0].sort_values("GAME_DATE").reset_index(drop=True)
    save_to_cache(df, path)
    return df


def get_shot_chart(
    player_id: int,
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """Set refresh=True for an in-progress season so new games aren't missed."""
    key = f"shots_player_{player_id}_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    result = _sleep_and_fetch(
        ShotChartDetail,
        player_id=player_id,
        team_id=0,
        season_nullable=season,
        season_type_all_star=season_type,
        context_measure_simple="FGA",
    )
    df = result.get_data_frames()[0]
    save_to_cache(df, path)
    return df


def _get_game_pbp(game_id: str) -> pd.DataFrame:
    key = f"pbp_{game_id}"
    path = cache_path(key)
    cached = load_from_cache(path)
    if cached is not None:
        return cached

    print(f"  Fetching PBP for game {game_id}...")
    result = _sleep_and_fetch(PlayByPlayV3, game_id=game_id)
    df = result.play_by_play.get_data_frame()
    save_to_cache(df, path)
    return df


def _get_game_shots(game_id: str) -> pd.DataFrame:
    key = f"shots_game_{game_id}"
    path = cache_path(key)
    cached = load_from_cache(path)
    if cached is not None:
        return cached

    print(f"  Fetching shots for game {game_id}...")
    result = _sleep_and_fetch(
        ShotChartDetail,
        player_id=0,
        team_id=0,
        game_id_nullable=game_id,
        context_measure_simple="FGA",
    )
    df = result.get_data_frames()[0]
    save_to_cache(df, path)
    return df


def get_game_box(game_id: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Traditional box score for one game: (player rows, team rows)."""
    pkey, tkey = cache_path(f"box_players_{game_id}"), cache_path(f"box_teams_{game_id}")
    p_cached, t_cached = load_from_cache(pkey), load_from_cache(tkey)
    if p_cached is not None and t_cached is not None:
        return p_cached, t_cached

    frames = _sleep_and_fetch(BoxScoreTraditionalV3, game_id=game_id).get_data_frames()
    player_df, team_df = frames[0], frames[2]
    save_to_cache(player_df, pkey)
    save_to_cache(team_df, tkey)
    return player_df, team_df


def get_game_shots(game_id: str) -> pd.DataFrame:
    """Every field-goal attempt in one game, both teams."""
    return _get_game_shots(game_id)


def _get_game_ids(season: str, season_type: str, refresh: bool = False) -> list[str]:
    """Set refresh=True for an in-progress season so new games aren't missed."""
    key = f"game_ids_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached["GAME_ID"].tolist()

    print(f"Fetching game list for {season} {season_type}...")
    result = _sleep_and_fetch(
        LeagueGameFinder,
        season_nullable=season,
        season_type_nullable=season_type,
        league_id_nullable="00",
    )
    df = result.get_data_frames()[0]
    # Each game appears twice (once per team), deduplicate
    game_ids = df["GAME_ID"].drop_duplicates().tolist()
    save_to_cache(pd.DataFrame({"GAME_ID": game_ids}), path)
    return game_ids


def _get_player_team_id(player_id: int) -> int:
    """Look up the player's current team ID via CommonPlayerInfo."""
    result = _sleep_and_fetch(CommonPlayerInfo, player_id=player_id)
    info = result.get_data_frames()[0]
    return int(info["TEAM_ID"].iloc[0])


def get_assist_shots(
    assisting_player_id: int,
    season: str,
    season_type: str,
) -> pd.DataFrame:
    """
    Return all shot chart rows for shots assisted by assisting_player_id.

    Strategy:
      1. Resolve player last name and current team.
      2. Get the team's full season shot chart (works; per-game endpoint is broken).
      3. Scan PBP for all games, extract (game_id, actionNumber) pairs where
         description contains "(LastName N AST)".
      4. Join team shot chart on (GAME_ID, GAME_EVENT_ID).
    """
    key = f"assists_{assisting_player_id}_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = load_from_cache(path)
    if cached is not None:
        return cached

    player_info = players.find_player_by_id(assisting_player_id)
    if not player_info:
        raise ValueError(f"No player found for ID {assisting_player_id}")
    last_name = player_info["last_name"]

    assist_pattern = re.compile(
        rf"\({re.escape(last_name)}\s+\d+\s+AST\)", re.IGNORECASE
    )

    # Full-season team shot chart — per-game endpoint unreliable for recent games
    team_id = _get_player_team_id(assisting_player_id)
    all_shots = get_team_shot_chart(team_id, season, season_type)
    if all_shots.empty:
        return pd.DataFrame()

    game_ids = _get_game_ids(season, season_type)
    # Restrict to games the team actually played
    team_game_ids = set(all_shots["GAME_ID"].unique())
    game_ids = [g for g in game_ids if g in team_game_ids]

    print(f"Scanning {len(game_ids)} games for assists by {last_name}...")

    # Collect (game_id, action_number) pairs from PBP
    assist_lookup: dict[str, list[int]] = {}
    for game_id in game_ids:
        pbp = _get_game_pbp(game_id)
        if "description" not in pbp.columns:
            continue
        action_nums = pbp.loc[
            pbp["description"].astype(str).str.contains(
                assist_pattern.pattern, regex=True, case=False, na=False
            ),
            "actionNumber",
        ].tolist()
        if action_nums:
            assist_lookup[game_id] = action_nums

    if not assist_lookup:
        return pd.DataFrame()

    # Join against the team shot chart
    masks = [
        (all_shots["GAME_ID"] == gid) & (all_shots["GAME_EVENT_ID"].isin(events))
        for gid, events in assist_lookup.items()
    ]
    combined_mask = masks[0]
    for m in masks[1:]:
        combined_mask = combined_mask | m

    df = all_shots[combined_mask].copy()
    df["ASSIST_PLAYER_ID"] = assisting_player_id
    save_to_cache(df, path)
    return df


def get_play_type_stats(
    play_type: str,
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Synergy offensive play-type totals, one row per player.

    play_type is a Synergy key, e.g. "PRBallHandler", "PRRollman", "Isolation".
    Synergy credits a possession to the player who *finishes* it (shot, shooting
    foul or turnover) — a P&R where the ballhandler passes out isn't counted here.
    """
    key = f"synergy_{play_type}_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    result = _sleep_and_fetch(
        SynergyPlayTypes,
        league_id="00",
        per_mode_simple="Totals",
        play_type_nullable=play_type,
        player_or_team_abbreviation="P",
        season_type_all_star=season_type,
        season=season,
        type_grouping_nullable="offensive",
    )
    df = result.get_data_frames()[0]
    save_to_cache(df, path)
    return df


def _fold(name: str) -> str:
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().strip()


def _resolve_assister(name: str, roster: pd.DataFrame) -> int | None:
    """
    Match the PBP assist name to a personId on that team's game roster.
    Handles "Suggs", "Doncic" vs "Dončić", "F. Wagner", and "Jal. Williams".
    """
    target = _fold(name)
    for col in ("playerName", "playerNameI"):
        hits = roster.loc[roster[col].map(_fold) == target, "personId"].unique()
        if len(hits) == 1:
            return int(hits[0])

    # "Jal. Williams": last-name candidates whose first name starts with the prefix
    prefix, _, last = target.partition(". ")
    if last:
        candidates = roster.loc[roster["playerName"].map(_fold) == last, "personId"].unique()
        hits = []
        for pid in candidates:
            info = players.find_player_by_id(int(pid))
            if info and _fold(info["first_name"]).startswith(prefix):
                hits.append(int(pid))
        if len(hits) == 1:
            return hits[0]
    return None


def get_assist_pairs(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    One row per assisted field goal: GAME_ID, TEAM_ID, SCORER_ID, ASSISTER_ID, SHOT_VALUE,
    ACTION_NUMBER (joins to ShotChartDetail GAME_EVENT_ID for the shot location).

    PlayByPlayV3 only names the assister by last name inside the description
    ("... (Suggs 2 AST)"), so it's resolved against the players who logged an
    action for the same team in the same game. Unresolvable rows keep ASSISTER_ID = NA.
    Set refresh=True for an in-progress season so new games are picked up
    (per-game PBP stays cached either way).
    """
    key = f"assist_pairs_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None and "ACTION_NUMBER" in cached.columns:
        return cached

    ast_pattern = re.compile(r"\(([^()]+?)\s+\d+\s+AST\)")
    game_ids = _get_game_ids(season, season_type, refresh=refresh)
    print(f"Scanning {len(game_ids)} games for assists...")

    rows = []
    for game_id in game_ids:
        pbp = _get_game_pbp(game_id)
        players_in_game = pbp.loc[pbp["personId"] > 0, ["teamId", "personId", "playerName", "playerNameI"]]
        made = pbp[(pbp["shotResult"] == "Made") & pbp["description"].str.contains("AST", na=False)]
        for _, shot in made.iterrows():
            m = ast_pattern.search(shot["description"])
            if not m:
                continue
            roster = players_in_game[players_in_game["teamId"] == shot["teamId"]]
            rows.append({
                "GAME_ID": game_id,
                "TEAM_ID": int(shot["teamId"]),
                "SCORER_ID": int(shot["personId"]),
                "ASSISTER_ID": _resolve_assister(m.group(1).strip(), roster),
                "SHOT_VALUE": int(shot["shotValue"]),
                "ACTION_NUMBER": int(shot["actionNumber"]),  # == ShotChartDetail GAME_EVENT_ID
            })

    df = pd.DataFrame(rows).astype({"ASSISTER_ID": "Int64"})
    save_to_cache(df, path)
    return df


def _game_scoring_runs(pbp: pd.DataFrame, min_run: int) -> list[tuple[int, int]]:
    """
    Unanswered scoring runs of at least min_run points in one game, as (teamId, points).

    Walks every score change in order; a run ends the moment the other team scores.
    Runs carry across quarter breaks, as broadcast run graphics count them.
    """
    sides = pbp.loc[pbp["teamId"] > 0].groupby("location")["teamId"].first()
    if not {"h", "v"} <= set(sides.index):
        return []
    home, away = int(sides["h"]), int(sides["v"])

    scores = pbp[["scoreHome", "scoreAway"]].replace("", np.nan).astype(float).ffill().fillna(0)
    dh, da = scores["scoreHome"].diff().fillna(scores["scoreHome"]), scores["scoreAway"].diff().fillna(scores["scoreAway"])

    runs, team, pts = [], None, 0
    for h, a in zip(dh, da):
        for side, gained in ((home, h), (away, a)):
            if gained <= 0:
                continue
            if side == team:
                pts += gained
            else:
                if team is not None and pts >= min_run:
                    runs.append((team, int(pts)))
                team, pts = side, gained
    if team is not None and pts >= min_run:
        runs.append((team, int(pts)))
    return runs


def get_team_scoring_runs(
    season: str,
    season_type: str = "Regular Season",
    min_run: int = 10,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Per-team count of min_run-0 (or bigger) scoring runs made and allowed, from play-by-play.

    Returns one row per team: TEAM_ID, abbreviation, GP, RUNS_FOR, RUNS_AGAINST.
    """
    key = f"scoring_runs_{min_run}_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    rows = []
    for game_id in _get_game_ids(season, season_type, refresh=refresh):
        pbp = _get_game_pbp(game_id)
        teams_in_game = [int(t) for t in pbp.loc[pbp["teamId"] > 0, "teamId"].unique()]
        if len(teams_in_game) != 2:
            continue
        runs = _game_scoring_runs(pbp, min_run)
        for t in teams_in_game:
            rows.append({"TEAM_ID": t, "GAME_ID": game_id,
                         "RUNS_FOR": sum(1 for team, _ in runs if team == t),
                         "RUNS_AGAINST": sum(1 for team, _ in runs if team != t)})

    df = (pd.DataFrame(rows).groupby("TEAM_ID")
          .agg(GP=("GAME_ID", "nunique"), RUNS_FOR=("RUNS_FOR", "sum"),
               RUNS_AGAINST=("RUNS_AGAINST", "sum")).reset_index())
    df = df.merge(pd.DataFrame(teams.get_teams())[["id", "abbreviation"]],
                  left_on="TEAM_ID", right_on="id").drop(columns="id")
    save_to_cache(df, path)
    return df


def get_team_ratings(
    season: str,
    season_type: str,
    refresh: bool = False,
    clutch: bool = False,
) -> pd.DataFrame:
    """
    Advanced team stats, one row per team (OFF_RATING, DEF_RATING, NET_RATING, POSS, ...).
    With clutch=True, only clutch time (last 5 minutes, score within 5 points).
    """
    prefix = "team_clutch_ratings" if clutch else "team_ratings"
    key = f"{prefix}_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    if clutch:
        result = _sleep_and_fetch(
            LeagueDashTeamClutch,
            season=season,
            season_type_all_star=season_type,
            measure_type_detailed_defense="Advanced",
            clutch_time="Last 5 Minutes",
            ahead_behind="Ahead or Behind",
            point_diff=5,
            timeout=60,
        )
    else:
        result = _sleep_and_fetch(
            LeagueDashTeamStats,
            season=season,
            season_type_all_star=season_type,
            measure_type_detailed_defense="Advanced",
        )
    df = result.get_data_frames()[0]
    df = df.merge(pd.DataFrame(teams.get_teams())[["id", "abbreviation"]],
                  left_on="TEAM_ID", right_on="id").drop(columns="id")
    save_to_cache(df, path)
    return df


def get_player_on_off(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Team net rating with each player on vs. off the court, one row per player-team
    (traded players get a row per team). Totals; MIN_ON / MIN_OFF are minutes.
    """
    key = f"on_off_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    cols = ["VS_PLAYER_ID", "VS_PLAYER_NAME", "GP", "MIN", "OFF_RATING", "DEF_RATING", "NET_RATING"]
    frames = []
    for team in teams.get_teams():
        result = _sleep_and_fetch(
            TeamPlayerOnOffSummary,
            team_id=team["id"],
            season=season,
            season_type_all_star=season_type,
            timeout=60,
        )
        on = result.players_on_court_team_player_on_off_summary.get_data_frame()[cols]
        off = result.players_off_court_team_player_on_off_summary.get_data_frame()[cols]
        merged = on.merge(off.drop(columns=["VS_PLAYER_NAME", "GP"]), on="VS_PLAYER_ID",
                          suffixes=("_ON", "_OFF"))
        merged["TEAM_ID"] = team["id"]
        merged["TEAM_ABBREVIATION"] = team["abbreviation"]
        frames.append(merged)

    df = pd.concat(frames, ignore_index=True).rename(
        columns={"VS_PLAYER_ID": "PLAYER_ID", "VS_PLAYER_NAME": "PLAYER_NAME"})
    # "Last, First" -> "First Last"
    df["PLAYER_NAME"] = df["PLAYER_NAME"].str.replace(r"^(.*?), (.*)$", r"\2 \1", regex=True)
    df["NET_DIFF"] = df["NET_RATING_ON"] - df["NET_RATING_OFF"]
    save_to_cache(df, path)
    return df


def _get_pt_shot_split(key: str, season: str, season_type: str, refresh: bool, **split) -> pd.DataFrame:
    """
    Player tracking shooting totals for one split of LeagueDashPlayerPtShot (e.g.
    dribble_range_nullable="7+ Dribbles"), one row per player, joined to the player's
    totals across all shots (TOTAL_FGA, TOTAL_FG3M, TOTAL_FG3A). Players with no
    shots in the split appear as zeros.
    """
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    def fetch(**kwargs):
        return _sleep_and_fetch(
            LeagueDashPlayerPtShot,
            season=season,
            season_type_all_star=season_type,
            per_mode_simple="Totals",
            timeout=60,
            **kwargs,
        ).get_data_frames()[0]

    id_cols = ["PLAYER_ID", "PLAYER_NAME", "PLAYER_LAST_TEAM_ID", "PLAYER_LAST_TEAM_ABBREVIATION", "GP"]
    total = fetch()[id_cols + ["FGA", "FG3M", "FG3A"]].rename(
        columns={"FGA": "TOTAL_FGA", "FG3M": "TOTAL_FG3M", "FG3A": "TOTAL_FG3A"})
    ranged = fetch(**split).drop(columns=id_cols[1:] + ["AGE", "G"])
    df = total.merge(ranged, on="PLAYER_ID", how="left").fillna(0).rename(columns={
        "PLAYER_LAST_TEAM_ID": "TEAM_ID", "PLAYER_LAST_TEAM_ABBREVIATION": "TEAM_ABBREVIATION"})
    save_to_cache(df, path)
    return df


def get_dribble_shooting(
    dribble_range: str,
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Player tracking shooting totals on shots taken after `dribble_range` dribbles
    (e.g. "0 Dribbles", "7+ Dribbles"), one row per player, plus TOTAL_FGA across
    all shots. FGA_FREQUENCY = share of the player's FGA in that dribble range.
    """
    key = f"pt_shot_{dribble_range.replace(' ', '_').replace('+', 'plus')}_{season}_{season_type.replace(' ', '_')}"
    return _get_pt_shot_split(key, season, season_type, refresh, dribble_range_nullable=dribble_range)


def get_wide_open_shooting(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Player tracking shooting totals on wide-open shots (closest defender 6+ ft away),
    one row per player: FGM/FGA, FG3M/FG3A, FG3_PCT, plus the player's TOTAL_FG3M /
    TOTAL_FG3A across all shots.
    """
    key = f"pt_shot_wide_open_{season}_{season_type.replace(' ', '_')}"
    return _get_pt_shot_split(key, season, season_type, refresh,
                              close_def_dist_range_nullable="6+ Feet - Wide Open")


def get_clutch_stats(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Box-score totals in clutch time (last 5 minutes, score within 5 points), one
    row per player: GP, MIN, FGM/FGA, FG3M/FG3A, FTM/FTA, PTS, PLUS_MINUS, ...
    """
    key = f"clutch_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    df = _sleep_and_fetch(
        LeagueDashPlayerClutch,
        season=season,
        season_type_all_star=season_type,
        per_mode_detailed="Totals",
        clutch_time="Last 5 Minutes",
        ahead_behind="Ahead or Behind",
        point_diff=5,
        timeout=60,
    ).get_data_frames()[0]
    save_to_cache(df, path)
    return df


def get_hustle_stats(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Hustle stat totals, one row per player: G, MIN, DEFLECTIONS, CONTESTED_SHOTS,
    CHARGES_DRAWN, LOOSE_BALLS_RECOVERED, SCREEN_ASSISTS, BOX_OUTS, ...
    """
    key = f"hustle_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    df = _sleep_and_fetch(
        LeagueHustleStatsPlayer,
        season=season,
        season_type_all_star=season_type,
        per_mode_time="Totals",
        timeout=60,
    ).get_data_frames()[0]
    save_to_cache(df, path)
    return df


def get_possession_tracking(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Player tracking touch totals, one row per player: TOUCHES, TIME_OF_POSS, and
    per-touch averages (AVG_DRIB_PER_TOUCH, AVG_SEC_PER_TOUCH, PTS_PER_TOUCH), plus
    elbow / post / paint touch counts.
    """
    key = f"possessions_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    df = _sleep_and_fetch(
        LeagueDashPtStats,
        season=season,
        season_type_all_star=season_type,
        per_mode_simple="Totals",
        player_or_team="Player",
        pt_measure_type="Possessions",
        timeout=60,
    ).get_data_frames()[0]
    save_to_cache(df, path)
    return df


def get_rim_defense(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Player tracking defense on shots within 6 ft, one row per closest defender:
    defended FGM/FGA (D_FGM, D_FGA), defended FG% (D_FG_PCT), the shooters' normal
    FG% on those shots (NORMAL_FG_PCT) and the difference (PCT_DIFF).
    """
    key = f"rim_defense_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    df = _sleep_and_fetch(
        LeagueDashPtDefend,
        season=season,
        season_type_all_star=season_type,
        per_mode_simple="Totals",
        defense_category="Less Than 6Ft",
        timeout=60,
    ).get_data_frames()[0].rename(columns={
        "CLOSE_DEF_PERSON_ID": "PLAYER_ID",
        "PLAYER_LAST_TEAM_ID": "TEAM_ID",
        "PLAYER_LAST_TEAM_ABBREVIATION": "TEAM_ABBREVIATION",
        "FGM_LT_06": "D_FGM",
        "FGA_LT_06": "D_FGA",
        "LT_06_PCT": "D_FG_PCT",
        "NS_LT_06_PCT": "NORMAL_FG_PCT",
        "PLUSMINUS": "PCT_DIFF",
    })
    save_to_cache(df, path)
    return df


def get_matchup_defense(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Player tracking matchup totals, one row per defender (all positions combined):
    partial possessions, matchup minutes, and the FGM/FGA and FG3M/FG3A of the
    players they were guarding. Has no team column.
    """
    key = f"matchup_defense_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    df = _sleep_and_fetch(
        MatchupsRollup,
        season=season,
        season_type_playoffs=season_type,
        per_mode_simple="Totals",
        timeout=60,
    ).get_data_frames()[0]
    df = df[df["POSITION"] == "TOTAL"].drop(columns=["POSITION", "PERCENT_OF_TIME"])
    df = df.rename(columns={"DEF_PLAYER_ID": "PLAYER_ID", "DEF_PLAYER_NAME": "PLAYER_NAME"})
    save_to_cache(df, path)
    return df


def _get_lineups(season: str, season_type: str, size: int, key: str, refresh: bool) -> pd.DataFrame:
    """Advanced totals for every `size`-man group, with PLAYER1_ID..PLAYERn_ID parsed from GROUP_ID."""
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    df = _sleep_and_fetch(
        LeagueDashLineups,
        season=season,
        season_type_all_star=season_type,
        group_quantity=size,
        measure_type_detailed_defense="Advanced",
        per_mode_detailed="Totals",
        timeout=60,
    ).get_data_frames()[0]
    ids = df["GROUP_ID"].str.strip("-").str.split("-", expand=True).astype(int)
    for i in range(size):
        df[f"PLAYER{i + 1}_ID"] = ids[i]
    save_to_cache(df, path)
    return df


def get_two_man_lineups(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Advanced stats for every two-man combination, one row per pair-team: total MIN,
    POSS, OFF_RATING / DEF_RATING / NET_RATING with both on the court. PLAYER1_ID /
    PLAYER2_ID are parsed from GROUP_ID ("-id1-id2-").
    """
    return _get_lineups(season, season_type, 2,
                        f"two_man_lineups_{season}_{season_type.replace(' ', '_')}", refresh)


def get_three_man_lineups(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    Advanced stats for every three-man combination, one row per trio-team: total MIN,
    POSS, OFF_RATING / DEF_RATING / NET_RATING with all three on the court.
    PLAYER1_ID..PLAYER3_ID are parsed from GROUP_ID ("-id1-id2-id3-").
    """
    return _get_lineups(season, season_type, 3,
                        f"three_man_lineups_{season}_{season_type.replace(' ', '_')}", refresh)


# ESPN's logo slugs where they differ from the NBA abbreviation
_ESPN_ABBR = {"GSW": "gs", "NYK": "ny", "NOP": "no", "SAS": "sa", "UTA": "utah", "WAS": "wsh"}


def get_team_logo(abbreviation: str) -> np.ndarray:
    """
    Team logo as an RGBA array, trimmed to its visible pixels.

    Uses ESPN's 500px PNGs — the NBA CDN only serves SVG, which matplotlib can't draw.
    """
    from PIL import Image

    slug = _ESPN_ABBR.get(abbreviation, abbreviation.lower())
    IMG_DIR.mkdir(parents=True, exist_ok=True)
    path = IMG_DIR / f"espn_logo_{slug}.png"
    if not path.exists():
        resp = requests.get(f"https://a.espncdn.com/i/teamlogos/nba/500/{slug}.png", timeout=20)
        resp.raise_for_status()
        path.write_bytes(resp.content)

    img = Image.open(path).convert("RGBA")
    return np.asarray(img.crop(img.getbbox()))


def get_player_scoring(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """
    League-wide player season totals, one row per player: box-score totals (FGA, FTA,
    PTS, ...) joined with advanced rates (USG_PCT, TS_PCT).
    """
    key = f"player_scoring_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    frames = [
        _sleep_and_fetch(
            LeagueDashPlayerStats,
            season=season,
            season_type_all_star=season_type,
            measure_type_detailed_defense=measure,
            per_mode_detailed="Totals",
        ).get_data_frames()[0]
        for measure in ("Base", "Advanced")
    ]
    base, adv = frames
    df = base.merge(adv[["PLAYER_ID", "USG_PCT", "TS_PCT"]], on="PLAYER_ID")
    save_to_cache(df, path)
    return df


def get_player_headshot(player_id: int) -> np.ndarray:
    """Player headshot (1040x760 RGBA PNG from the NBA CDN), cached under cache/images."""
    from PIL import Image

    IMG_DIR.mkdir(parents=True, exist_ok=True)
    path = IMG_DIR / f"headshot_{player_id}.png"
    if not path.exists():
        resp = requests.get(
            f"https://cdn.nba.com/headshots/nba/latest/1040x760/{player_id}.png", timeout=20
        )
        resp.raise_for_status()
        path.write_bytes(resp.content)

    return np.asarray(Image.open(path).convert("RGBA"))


def get_team_shooting(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """Team box-score totals, one row per team (FGA, FG3A, FG3M, FG3_PCT, GP, ...)."""
    key = f"team_shooting_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    result = _sleep_and_fetch(
        LeagueDashTeamStats,
        season=season,
        season_type_all_star=season_type,
        measure_type_detailed_defense="Base",
        per_mode_detailed="Totals",
    )
    df = result.get_data_frames()[0]
    df = df.merge(pd.DataFrame(teams.get_teams())[["id", "abbreviation"]],
                  left_on="TEAM_ID", right_on="id").drop(columns="id")
    save_to_cache(df, path)
    return df


def get_league_shots(
    season: str,
    season_type: str,
    refresh: bool = False,
) -> pd.DataFrame:
    """Every field-goal attempt in the league for a season (one ShotChartDetail call)."""
    key = f"shots_league_{season}_{season_type.replace(' ', '_')}"
    path = cache_path(key)
    cached = None if refresh else load_from_cache(path)
    if cached is not None:
        return cached

    result = _sleep_and_fetch(
        ShotChartDetail,
        player_id=0,
        team_id=0,
        season_nullable=season,
        season_type_all_star=season_type,
        context_measure_simple="FGA",
    )
    df = result.get_data_frames()[0]
    save_to_cache(df, path)
    return df
