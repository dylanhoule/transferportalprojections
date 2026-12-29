import json

import pytest

from portal.predict import origin_line, player_payload, quantiles, stayed_share, validate_player
from test_sim import EFF_MU, UNC
from portal.models import simulate


def payload(pos="QB", with_starter=True):
    line = quantiles(simulate(pos, {"pass_att": 30.0, "rush_car": 5.0, "rec": 4.0}, EFF_MU, UNC))
    dests = {"Oregon": {"line": line, "starter": line if with_starter else None, "move_type": "G5->P4",
                        "low_confidence": False, "p_start": 0.5, "pass_rate": 0.5, "ret_share": 0.5, "incoming": 0}}
    comps = {"P4": [{"name": "X", "cycle": 2024, "origin": "A", "destination": "B", "move_type": "G5->P4",
                     "team_games": 13, "before": {"pass_att": 300.0}, "after": {"pass_att": 350.0}}]}
    meta = {"id": "2027-a-b", "name": "A B", "position": pos, "origin": "Toledo", "origin_level": "G5",
            "cycle": 2027, "committed_to": None}
    row = {"season": 2027, "origin": "Toledo", "o1_games": 12, "o1_team_games": 13, "o1n_pass_att": 310.0, "o1n_rec": float("nan")}
    return player_payload(meta, origin_line(row), dests, comps)


def test_valid_payload_roundtrips_as_strict_json():
    p = payload()
    assert validate_player(p)
    s = json.dumps(p, allow_nan=False)  # NaN would break JSON.parse in the browser
    assert validate_player(json.loads(s))
    assert p["origin_line"] == {"season": 2026, "team": "Toledo", "games": 12, "team_games": 13,
                              "stats": {"pass_att": 310.0}}


def test_schema_rejects_bad_shapes():
    p = payload(with_starter=False)  # QB must carry a starter line
    with pytest.raises(AssertionError):
        validate_player(p)
    p = payload()
    p["destinations"]["Oregon"]["line"]["pass_yds"] = [10, 5, 20]  # quantiles out of order
    with pytest.raises(AssertionError):
        validate_player(p)


def test_no_origin_stats_gives_null_line():
    assert origin_line({"season": 2027, "origin": "X", "o1_games": 0}) is None
    assert origin_line({"season": 2027, "origin": "X", "o1_games": float("nan")}) is None


def test_stayed_share_is_a_fraction():
    assert stayed_share(1.6, 0.4) == 0.75  # usage sums can exceed 1; the share cannot
    assert stayed_share(0.0, 0.0) is None
