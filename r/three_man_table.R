# Best three-man trios by team net rating with all three players on the court together.
#
# Run from repo root after exporting the data:
#   .venv/bin/python examples/export_r_table_data.py
#   Rscript r/three_man_table.R                 # defaults: 2026-27, min 150 minutes, top 10, max 2 per team
#   Rscript r/three_man_table.R 2026-27 200 15 3

source("r/gt_helpers.R")

args <- commandArgs(trailingOnly = TRUE)
season <- if (length(args) >= 1) args[1] else "2026-27"
min_min <- if (length(args) >= 2) as.integer(args[2]) else 150L
top_n <- if (length(args) >= 3) as.integer(args[3]) else 10L
per_team <- if (length(args) >= 4) as.integer(args[4]) else 2L  # keep one team from filling the table

path <- sprintf("r/data/three_man_%s.csv", season)
qual <- read.csv(path) |>
  filter(MIN >= min_min)

top <- qual |>
  arrange(desc(NET_RATING), desc(MIN)) |>
  slice_head(n = per_team, by = TEAM_ID) |>
  arrange(desc(NET_RATING), desc(MIN)) |>  # by = regroups rows by team, so re-sort
  slice_head(n = top_n) |>
  mutate(
    rank = row_number(),
    player1 = player_cell(PLAYER1_ID, PLAYER1_NAME),
    plus1 = "+",
    player2 = player_cell(PLAYER2_ID, PLAYER2_NAME),
    plus2 = "+",
    player3 = player_cell(PLAYER3_ID, PLAYER3_NAME),
    team = logo_cell(TEAM_ID)
  ) |>
  select(rank, player1, plus1, player2, plus2, player3, team, GP, MIN, OFF_RATING, DEF_RATING, NET_RATING)

signed <- function(x) sprintf("%s%.1f", ifelse(x > 0, "+", ""), x)

tbl <- top |>
  gt() |>
  html_cols(c(player1, plus1, player2, plus2, player3, team)) |>
  cols_label(rank = "", player1 = "Trio", plus1 = "", player2 = "", plus2 = "", player3 = "",
             team = "Team", MIN = "Min",
             OFF_RATING = "Off Rtg", DEF_RATING = "Def Rtg", NET_RATING = "Net Rtg") |>
  cols_align("left", columns = c(player1, player2, player3)) |>
  fmt_number(MIN, decimals = 0) |>
  fmt_number(c(OFF_RATING, DEF_RATING), decimals = 1) |>
  fmt(NET_RATING, fns = signed) |>
  data_color(NET_RATING, palette = c("#F1F5F9", "#2F855A"),
             domain = c(0, max(top$NET_RATING))) |>
  tab_style(cell_text(weight = "bold", size = px(18)), cells_body(NET_RATING)) |>
  tab_style(cell_text(color = "#94A3B8", size = px(18)), cells_body(c(plus1, plus2))) |>
  tab_style(cell_text(color = SLATE), cells_body(c(GP, MIN))) |>
  tab_style(cell_text(color = "#94A3B8"), cells_body(rank)) |>
  tab_footnote("Points scored and allowed per 100 possessions with all three players on the court.",
               cells_column_labels(c(OFF_RATING, DEF_RATING))) |>
  theme_nba_table(
    "Best Three-Man Trios",
    sprintf("Net rating with all three players on the court · %s regular season · min. %d minutes together (%d trios qualify) · max. %d per team",
            season, min_min, nrow(qual), per_team),
    paste0("Data: NBA.com lineups, as of ", data_as_of(path), ". ",
           "Net rating = points per 100 possessions, scored minus allowed. Early-season samples are small and noisy.")
  ) |>
  cols_align("left", columns = c(player1, player2, player3))

save_table(tbl, sprintf("three_man_%s", season))
