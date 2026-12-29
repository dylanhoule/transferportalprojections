import pandas as pd

from portal.clean import games_played, pivot_box


def test_pivot_box_long_to_wide_numeric():
    long = pd.DataFrame([
        {"season": 2024, "playerId": "1", "player": "A B", "position": "QB", "team": "X",
         "conference": "SEC", "category": "passing", "statType": "ATT", "stat": "300"},
        {"season": 2024, "playerId": "1", "player": "A B", "position": "QB", "team": "X",
         "conference": "SEC", "category": "passing", "statType": "YDS", "stat": "2500"},
        {"season": 2024, "playerId": "1", "player": "A B", "position": "QB", "team": "X",
         "conference": "SEC", "category": "rushing", "statType": "CAR", "stat": "40"},
        {"season": 2024, "playerId": "1", "player": "A B", "position": "QB", "team": "X",
         "conference": "SEC", "category": "defensive", "statType": "TOT", "stat": "1"},
        {"season": 2024, "playerId": "2", "player": "C D", "position": "WR", "team": "X",
         "conference": "SEC", "category": "receiving", "statType": "REC", "stat": "50"},
    ])
    wide = pivot_box(long)
    assert len(wide) == 2
    qb = wide.set_index("player_id").loc["1"]
    assert qb.pass_att == 300.0 and qb.pass_yds == 2500.0 and qb.rush_car == 40.0
    assert qb.rec == 0.0  # missing categories filled with 0
    assert wide.pass_att.dtype.kind == "f"
    assert "TOT" not in wide.columns


def test_games_played_counts_distinct_games():
    def game(gid, aid):
        return {"id": gid, "teams": [{"team": "X", "categories": [
            {"name": "rushing", "types": [{"name": "CAR", "athletes": [{"id": aid, "stat": "3"}]},
                                          {"name": "YDS", "athletes": [{"id": aid, "stat": "9"}]}]}]}]}
    gp = games_played([(2024, [game(1, "7"), game(2, "7")]), (2024, [game(2, "7")])])
    assert gp.loc[0, "games"] == 2
