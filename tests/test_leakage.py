import pandas as pd

from portal.features import FEATURE_SOURCE, FEATURES, build

# Features allowed to come from the portal/recruiting record or preseason-Y roster info.
# Adding to this list is a deliberate decision: each must be knowable before season Y kicks off.
PRE_Y_ALLOWED = {"dest_pos_usage_leaving", "dest_incoming_same_pos", "recruit_rating",
                 "years_since_hs", "transfer_stars", "eligibility", "move_type"}


def test_feature_tags_are_prior_seasons():
    for f, src in FEATURE_SOURCE.items():
        if src == "pre_Y":
            assert f in PRE_Y_ALLOWED, f"{f} is tagged pre_Y but not whitelisted"
        else:
            assert src in (-1, -2), f"{f} has source offset {src}"
    assert not any(f.startswith("y_") for f in FEATURES)


def test_season_y_data_cannot_change_features(toy):
    portal, ps, ts, recruits = toy
    base = build(portal, ps, ts, recruits)

    ps2 = ps.copy()
    num = ps2.select_dtypes("number").columns.drop("season")
    ps2.loc[ps2.season == 2024, num] *= 10
    ts2 = ts.copy()
    season_y_cols = [c for c in ts2.select_dtypes("number").columns
                     if c != "season" and not c.startswith("ret_")]  # ret_* is preseason-Y by design
    ts2.loc[ts2.season == 2024, season_y_cols] *= 10
    mutated = build(portal, ps2, ts2, recruits)

    pd.testing.assert_frame_equal(base[FEATURES], mutated[FEATURES])
    assert not base["y_rec"].equals(mutated["y_rec"])  # targets do see season Y
    assert set(FEATURES) <= set(base.columns)
