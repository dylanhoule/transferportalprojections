import pandas as pd

from portal.match import match_transfers, normalize_name


def test_normalize_name():
    assert normalize_name("Marvin Harrison Jr.") == "marvin harrison"
    assert normalize_name("Ja'Marr Chase") == "jamarr chase"
    assert normalize_name("Robert Griffin III") == "robert griffin"
    assert normalize_name("Smith-Njigba, Jaxon") == "smith njigba jaxon"
    assert normalize_name("José  Núñez Sr") == "jose nunez"


PS = pd.DataFrame([
    {"season": 2023, "team": "Oregon", "player_id": "1", "player": "Bo Nix", "position": "QB"},
    {"season": 2023, "team": "Oregon", "player_id": "2", "player": "Troy Franklin", "position": "WR"},
    {"season": 2023, "team": "Oregon", "player_id": "3", "player": "Cameron Ward", "position": "QB"},
    {"season": 2023, "team": "Oregon", "player_id": "4", "player": "Tez Johnson", "position": "WR"},
    {"season": 2024, "team": "Miami", "player_id": "9", "player": "Jonathan Bell", "position": "RB"},
    {"season": 2023, "team": "Cal", "player_id": "20", "player": "Jadyn Ott", "position": "RB"},
    {"season": 2023, "team": "Cal", "player_id": "21", "player": "Michael Washington", "position": "RB"},
    {"season": 2023, "team": "Cal", "player_id": "22", "player": "Jacarre Fleming", "position": "RB"},
    {"season": 2023, "team": "Cal", "player_id": "23", "player": "Damien Moun", "position": "RB"},
])


def portal_rows(*rows):
    return pd.DataFrame([{"season": s, "name": n, "position": p, "origin": o, "destination": d,
                          "transfer_id": f"t{i}"} for i, (s, n, p, o, d) in enumerate(rows)])


def test_exact_fuzzy_nickname_destination_unmatched():
    p = portal_rows(
        (2024, "Bo Nix Jr.", "QB", "Oregon", None),          # exact after normalization
        (2024, "Troy Franklyn", "WR", "Oregon", None),       # fuzzy
        (2024, "Cam Ward", "QB", "Oregon", None),            # nickname rule
        (2024, "Jon Bell", "RB", "Nowhere", "Miami"),        # destination fallback
        (2024, "Tez Johnston", "QB", "Oregon", None),        # wrong position group: no fuzzy
        (2024, "Linebacker Guy", "LB", "Oregon", None),      # non-skill dropped
    )
    m = match_transfers(p, PS).set_index("transfer_id")
    assert m.loc["t0", "player_id"] == "1" and m.loc["t0", "match_method"] == "exact_origin"
    assert m.loc["t1", "player_id"] == "2" and m.loc["t1", "match_method"] == "fuzzy_origin"
    assert m.loc["t2", "player_id"] == "3" and m.loc["t2", "match_method"] == "nickname_origin"
    assert m.loc["t3", "player_id"] == "9" and m.loc["t3", "match_method"] == "nickname_dest"
    assert m.loc["t4", "match_method"] == "unmatched"
    assert "t5" not in m.index


def test_band_rules_from_review():
    p = portal_rows(
        (2024, "Jaydn Ott", "RB", "Cal", None),           # typo, same last name, ratio 89
        (2024, "Mike Washington Jr.", "RB", "Cal", None),  # nickname table
        (2024, "Jacarre Fleming-Page", "RB", "Cal", None), # hyphen part
        (2024, "Damien Morgan", "RB", "Cal", None),        # different last name: reject
    )
    m = match_transfers(p, PS).set_index("transfer_id")
    assert list(m.player_id[:3]) == ["20", "21", "22"]
    assert m.loc["t3", "match_method"] == "unmatched"


def test_override_wins():
    p = portal_rows((2024, "Bo Nix", "QB", "Oregon", None))
    ov = pd.DataFrame({"transfer_id": ["t0"], "player_id": ["42"]})
    m = match_transfers(p, PS, ov)
    assert m.loc[0, "player_id"] == "42" and m.loc[0, "match_method"] == "override"
