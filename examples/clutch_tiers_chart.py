"""
NBA clutch tiers — 2026-27 offensive vs. defensive rating in clutch time only
(last 5 minutes, score within 5 points).

Produces one PNG file:
  clutch_tiers_2026-27.png  — every team's clutch ORtg vs. DRtg, banded by net-rating tier

Run from the repo root:
    .venv/bin/python examples/clutch_tiers_chart.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from nba_shot_charts import team_ratings_chart

team_ratings_chart(
    season="2026-27",
    credit="WARD WALTON",
    clutch=True,
    refresh=True,  # season in progress — always pull the latest games
    save_path="clutch_tiers_2026-27.png",
)
print("Saved clutch_tiers_2026-27.png")
