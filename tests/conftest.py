import numpy as np
import pandas as pd
import pytest

from portal.features import COUNTS


@pytest.fixture
def toy():
    """Tiny 3-season world: WR '1' moves A -> B for 2024; teammates give team context."""
    rng = np.random.default_rng(0)
    ps = []
    for season in (2022, 2023, 2024):
        for pid, team, pos in [("1", "A" if season < 2024 else "B", "WR"), ("2", "A", "QB"),
                               ("3", "B", "QB"), ("4", "B", "WR")]:
            row = {"season": season, "player_id": pid, "team": team, "player": f"P{pid}",
                   "position": pos, "conference": "SEC", "games": 12.0,
                   "ppa_all": 0.2, "ppa_pass": 0.2, "ppa_rush": 0.1, "usage": 0.2,
                   "usage_pass": 0.2, "usage_rush": 0.0}
            row.update({c: float(rng.integers(1, 60)) for c in COUNTS})
            ps.append(row)
    ts = pd.DataFrame([{"season": s, "team": t, "conference": "SEC", "level": "P4", "plays_pg": 70.0,
                        "pass_rate": 0.5, "talent": 800.0, "off_ppa": 0.2, "pass_ppa": 0.3,
                        "stuff_rate": 0.2, "line_yards": 3.0, "ret_pass_usage": 0.5,
                        "ret_rush_usage": 0.5, "ret_rec_usage": 0.5}
                       for s in (2022, 2023, 2024) for t in ("A", "B")])
    portal = pd.DataFrame([{"season": 2024, "name": "P1", "position": "WR", "origin": "A",
                            "destination": "B", "transfer_id": "t1", "player_id": "1",
                            "transfer_stars": 3, "eligibility": "Immediate"}])
    recruits = pd.DataFrame([{"player_id": "1", "recruit_year": 2021, "recruit_rating": 0.88,
                              "recruit_stars": 3}])
    return portal, pd.DataFrame(ps), ts, recruits
