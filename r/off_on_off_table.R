# Top players by on/off offensive rating differential: points the team scores per
# 100 possessions with the player on the court minus with them off it. Positive is
# good (the team scores more with the player on the floor).
#
# Run from repo root after exporting the data:
#   .venv/bin/python examples/export_r_table_data.py
#   Rscript r/off_on_off_table.R                  # defaults: 2026-27, min 250 minutes, top 10
#   Rscript r/off_on_off_table.R 2026-27 200 15
#   Rscript r/off_on_off_table.R --rookies        # rookies only, default min 100 minutes
#   Rscript r/off_on_off_table.R --rookies --by-minutes   # the 10 rookies with the most minutes,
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
  mutate(OFF_DIFF = OFF_RATING_ON - OFF_RATING_OFF)

pool <- if (by_minutes) slice_max(on_off, MIN_ON, n = top_n, with_ties = FALSE) else on_off

top <- pool |>
  arrange(desc(OFF_DIFF), desc(MIN_ON)) |>
  slice_head(n = top_n) |>
  mutate(
    rank = row_number(),
    player = player_cell(PLAYER_ID, PLAYER_NAME),
    team = logo_cell(TEAM_ID)
  ) |>
  select(rank, player, team, GP, MIN_ON, OFF_RATING_ON, OFF_RATING_OFF, OFF_DIFF)

signed <- function(x) sprintf("%s%.1f", ifelse(x > 0, "+", ""), x)

off_on_off_tbl <- top |>
  gt() |>
  html_cols(c(player, team)) |>
  cols_label(rank = "", player = "Player", team = "Team", MIN_ON = "Min",
             OFF_RATING_ON = "ORtg On", OFF_RATING_OFF = "ORtg Off", OFF_DIFF = "On/Off") |>
  fmt_number(MIN_ON, decimals = 0) |>
  fmt_number(c(OFF_RATING_ON, OFF_RATING_OFF), decimals = 1) |>
  fmt(OFF_DIFF, fns = signed) |>
  data_color(OFF_DIFF, palette = c("#C53030", "#F1F5F9", "#2F855A"),
             domain = c(-1, 1) * max(abs(top$OFF_DIFF))) |>
  tab_style(cell_text(weight = "bold", size = px(18)), cells_body(OFF_DIFF)) |>
  tab_style(cell_text(color = "#94A3B8"), cells_body(rank)) |>
  tab_footnote("Team offensive rating with player on court minus with player off court. Positive is better.",
               cells_column_labels(OFF_DIFF)) |>
  theme_nba_table(
    if (by_minutes) sprintf("%s Offensive On/Off Impact", if (rookies) "Rookie" else "Player")
    else if (rookies) "Biggest Rookie Offensive On/Off Impact" else "Biggest Offensive On/Off Impact",
    if (by_minutes)
      sprintf("Offensive rating on/off differential · %s regular season · the %d %s with the most minutes",
              season, top_n, if (rookies) "rookies" else "players")
    else
      sprintf("Offensive rating on/off differential · %s regular season · min. %d minutes (%d %s qualify)",
              season, min_min, nrow(on_off), if (rookies) "rookies" else "players"),
    paste0("Data: NBA.com, as of ", data_as_of(path), ". Offensive rating = points scored per 100 possessions. ",
           "Early-season samples are small and noisy.")
  )

stem <- paste0("off_on_off", if (rookies) "_rookies" else "", if (by_minutes) "_by_minutes" else "", "_%s")
save_table(off_on_off_tbl, sprintf(stem, season))
