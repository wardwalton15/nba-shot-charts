# Top players by on/off defensive rating differential: points the team allows per
# 100 possessions with the player on the court minus with them off it. Negative is
# good (the team allows fewer points with the player on the floor).
#
# Run from repo root after exporting the data:
#   .venv/bin/python examples/export_r_table_data.py
#   Rscript r/def_on_off_table.R                  # defaults: 2026-27, min 250 minutes, top 10
#   Rscript r/def_on_off_table.R 2026-27 200 15
#   Rscript r/def_on_off_table.R --rookies        # rookies only, default min 100 minutes
#   Rscript r/def_on_off_table.R --rookies --by-minutes   # the 10 rookies with the most minutes,
#                                                         # ranked by on/off (no minutes floor)

source("r/gt_helpers.R")

args <- commandArgs(trailingOnly = TRUE)
rookies <- "--rookies" %in% args
by_minutes <- "--by-minutes" %in% args
args <- setdiff(args, c("--rookies", "--by-minutes"))
season <- if (length(args) >= 1) args[1] else "2026-27"
min_min <- if (length(args) >= 2) as.integer(args[2]) else if (by_minutes) 0L else if (rookies) 100L else 250L
top_n <- if (length(args) >= 3) as.integer(args[3]) else 10L

path <- sprintf("r/data/on_off_%s.csv", season)
on_off <- read.csv(path) |>
  group_by(PLAYER_ID) |>
  slice_max(MIN_ON, n = 1, with_ties = FALSE) |>  # traded players: team with the most minutes
  ungroup() |>
  filter(MIN_ON >= min_min, !rookies | IS_ROOKIE == 1) |>
  mutate(DEF_DIFF = DEF_RATING_ON - DEF_RATING_OFF)

pool <- if (by_minutes) slice_max(on_off, MIN_ON, n = top_n, with_ties = FALSE) else on_off

top <- pool |>
  arrange(DEF_DIFF, desc(MIN_ON)) |>
  slice_head(n = top_n) |>
  mutate(
    rank = row_number(),
    player = player_cell(PLAYER_ID, PLAYER_NAME),
    team = logo_cell(TEAM_ID)
  ) |>
  select(rank, player, team, GP, MIN_ON, DEF_RATING_ON, DEF_RATING_OFF, DEF_DIFF)

signed <- function(x) sprintf("%s%.1f", ifelse(x > 0, "+", ""), x)

def_on_off_tbl <- top |>
  gt() |>
  html_cols(c(player, team)) |>
  cols_label(rank = "", player = "Player", team = "Team", MIN_ON = "Min",
             DEF_RATING_ON = "DRtg On", DEF_RATING_OFF = "DRtg Off", DEF_DIFF = "On/Off") |>
  fmt_number(MIN_ON, decimals = 0) |>
  fmt_number(c(DEF_RATING_ON, DEF_RATING_OFF), decimals = 1) |>
  fmt(DEF_DIFF, fns = signed) |>
  data_color(DEF_DIFF, palette = c("#2F855A", "#F1F5F9", "#C53030"),
             domain = c(-1, 1) * max(abs(top$DEF_DIFF))) |>
  tab_style(cell_text(weight = "bold", size = px(18)), cells_body(DEF_DIFF)) |>
  tab_style(cell_text(color = "#94A3B8"), cells_body(rank)) |>
  tab_footnote("Team defensive rating with player on court minus with player off court. Negative is better.",
               cells_column_labels(DEF_DIFF)) |>
  theme_nba_table(
    if (by_minutes) sprintf("%s Defensive On/Off Impact", if (rookies) "Rookie" else "Player")
    else if (rookies) "Biggest Rookie Defensive On/Off Impact" else "Biggest Defensive On/Off Impact",
    if (by_minutes)
      sprintf("Defensive rating on/off differential · %s regular season · the %d %s with the most minutes",
              season, top_n, if (rookies) "rookies" else "players")
    else
      sprintf("Defensive rating on/off differential · %s regular season · min. %d minutes (%d %s qualify)",
              season, min_min, nrow(on_off), if (rookies) "rookies" else "players"),
    paste0("Data: NBA.com, as of ", data_as_of(path), ". Defensive rating = points allowed per 100 possessions. ",
           "Early-season samples are small and noisy.")
  )

stem <- paste0("def_on_off", if (rookies) "_rookies" else "", if (by_minutes) "_by_minutes" else "", "_%s")
save_table(def_on_off_tbl, sprintf(stem, season))
