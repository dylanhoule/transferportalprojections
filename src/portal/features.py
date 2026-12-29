"""Phase 4: one row per skill-position transfer in season Y.

Every feature comes from season Y-1 or Y-2, or from the portal/recruiting record
(known before Y). Targets come from season Y at the destination. FEATURE_SOURCE
tags each feature with its season offset; tests/test_leakage.py enforces it.

Volume is per TEAM game (team games = most games any player on that team logged),
so missed games and benchwarming show up as low volume instead of disappearing.
"""
import logging

import numpy as np
import pandas as pd

from portal.clean import CLEAN
from portal.match import SKILL

log = logging.getLogger("portal.features")

LEVEL_NUM = {"FCS": 0, "G5": 1, "P4": 2}
ELIG = {"Immediate": 0, "TBD": 1, "PendingAppeal": 1, "SittingOne": 2, "Withdrawn": 3}

# per position: volume components (count column) and efficiency components (num, den)
VOLUME = {"QB": ["pass_att", "rush_car"], "RB": ["rush_car", "rec"], "WR": ["rec"], "TE": ["rec"]}
EFF = {
    "QB": {"cmp_rate": ("pass_cmp", "pass_att"), "ypa": ("pass_yds", "pass_att"),
           "pass_td_rate": ("pass_td", "pass_att"), "int_rate": ("pass_int", "pass_att"),
           "ypc": ("rush_yds", "rush_car"), "rush_td_rate": ("rush_td", "rush_car")},
    "RB": {"ypc": ("rush_yds", "rush_car"), "rush_td_rate": ("rush_td", "rush_car"),
           "ypr": ("rec_yds", "rec"), "rec_td_rate": ("rec_td", "rec")},
    "WR": {"ypr": ("rec_yds", "rec"), "rec_td_rate": ("rec_td", "rec")},
    "TE": {"ypr": ("rec_yds", "rec"), "rec_td_rate": ("rec_td", "rec")},
}
ALL_EFF = {k: v for d in EFF.values() for k, v in d.items()}
COUNTS = ["pass_cmp", "pass_att", "pass_yds", "pass_td", "pass_int", "rush_car", "rush_yds",
          "rush_td", "rec", "rec_yds", "rec_td"]
# "meaningful role" thresholds on season counts (no targets in CFBD box stats, so receptions)
ROLE = {"QB": ("pass_att", 150), "RB": ("rush_car", 60), "WR": ("rec", 25), "TE": ("rec", 15)}
PLAYER_METRICS = ["ppa_all", "ppa_pass", "ppa_rush", "usage", "usage_pass", "usage_rush"]
RET_USAGE = {"QB": "ret_pass_usage", "RB": "ret_rush_usage", "WR": "ret_rec_usage", "TE": "ret_rec_usage"}

TEAM_CTX = ["plays_pg", "pass_rate", "talent", "level_num", "off_ppa", "pass_ppa", "stuff_rate",
            "line_yards"]

FEATURE_SOURCE: dict[str, int | str] = {}  # feature -> season offset (-1, -2) or "pre_Y"
for c in ["games", "team_games"] + [f"{v}_pg" for v in ["pass_att", "rush_car", "rec"]] + list(ALL_EFF) + \
         ["ppa_all", "ppa_pass", "ppa_rush", "usage", "usage_pass", "usage_rush"]:
    FEATURE_SOURCE[f"o1_{c}"] = -1
for c in ["games"] + [f"{v}_pg" for v in ["pass_att", "rush_car", "rec"]] + ["ypa", "ypc", "ypr", "ppa_all"]:
    FEATURE_SOURCE[f"o2_{c}"] = -2
for c in TEAM_CTX:
    FEATURE_SOURCE[f"orig_{c}"] = -1
    FEATURE_SOURCE[f"dest_{c}"] = -1
FEATURE_SOURCE["dest_pos_usage_prev"] = -1       # Y-1 usage held at his position by dest players
FEATURE_SOURCE["dest_pos_usage_leaving"] = "pre_Y"  # of that, share entering the portal in cycle Y
# CFBD returning production for Y is not a feature: it is published months after the
# portal opens (2027 returned [] on 2026-12-17), so it cannot be computed at prediction time.
FEATURE_SOURCE["dest_incoming_same_pos"] = "pre_Y"
for c in ["recruit_rating", "years_since_hs", "transfer_stars", "eligibility", "move_type"]:
    FEATURE_SOURCE[c] = "pre_Y"
FEATURES = list(FEATURE_SOURCE)
MOVE_TYPES = [f"{a}->{b}" for a in LEVEL_NUM for b in ("G5", "P4")]


def player_rows(ps: pd.DataFrame) -> pd.DataFrame:
    """Collapse to one row per (season, player_id, team) with team games and per-game rates."""
    tg = ps.groupby(["season", "team"])["games"].max().rename("team_games")
    ps = ps.merge(tg, on=["season", "team"])
    return ps


def rates(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame(index=df.index)
    for v in ["pass_att", "rush_car", "rec"]:
        out[f"{v}_pg"] = df[v] / df["team_games"]
    for k, (n, d) in ALL_EFF.items():
        out[k] = np.where(df[d] > 0, df[n] / df[d].where(df[d] > 0), np.nan)
    return out


def team_ctx(ts: pd.DataFrame) -> pd.DataFrame:
    t = ts.copy()
    t["level_num"] = t["level"].map(LEVEL_NUM)
    return t


def build(matched: pd.DataFrame, ps: pd.DataFrame, ts: pd.DataFrame, recruits: pd.DataFrame,
          seasons=None, with_targets=True, portal_all=None) -> pd.DataFrame:
    """Feature (+target) table. `matched` = portal rows with player_id (may be None).
    `portal_all` = the full portal used for depth-chart counts (defaults to `matched`)."""
    ps = player_rows(ps)
    ts = team_ctx(ts)
    fbs_level = ts.set_index(["season", "team"])["level"]
    tsi = ts.set_index(["season", "team"])
    portal_all = matched if portal_all is None else portal_all
    df = matched[matched.position.isin(SKILL)].copy()
    if seasons is not None:
        df = df[df.season.isin(seasons)]
    df = df.reset_index(drop=True)
    Y = df["season"]

    def origin_stats(offset: int, prefix: str, cols: list) -> pd.DataFrame:
        """Player's season Y+offset row: at origin team if present, else summed over teams."""
        key = ps.assign(season=ps.season - offset)  # align season Y+offset to Y
        raw = COUNTS + ["games", "team_games"] + PLAYER_METRICS
        at_team = df[["season", "player_id", "origin"]].merge(
            key, left_on=["season", "player_id", "origin"], right_on=["season", "player_id", "team"], how="left")
        agg = key.groupby(["season", "player_id"]).agg(
            {**{c: "sum" for c in COUNTS + ["games"]}, "team_games": "max",
             **{c: "first" for c in PLAYER_METRICS}}).reset_index()
        use = df[["season", "player_id"]].merge(agg, on=["season", "player_id"], how="left")[raw]
        hit = at_team["games"].notna().values
        use.loc[hit, raw] = at_team.loc[hit, raw].values  # prefer the origin-team row
        r = pd.concat([use, rates(use)], axis=1)
        r["games"] = r["games"].fillna(0)
        for v in ["pass_att_pg", "rush_car_pg", "rec_pg"]:
            r[v] = r[v].fillna(0)
        return r[cols].add_prefix(prefix)

    o1_cols = ["games", "team_games", "pass_att_pg", "rush_car_pg", "rec_pg"] + list(ALL_EFF) + \
              ["ppa_all", "ppa_pass", "ppa_rush", "usage", "usage_pass", "usage_rush"]
    o1 = origin_stats(-1, "o1_", o1_cols)
    o2 = origin_stats(-2, "o2_", ["games", "pass_att_pg", "rush_car_pg", "rec_pg", "ypa", "ypc", "ypr", "ppa_all"])
    # raw Y-1 counts, used by the baseline's sample-size weights
    o1_counts = origin_stats(-1, "o1n_", COUNTS)
    o2_counts = origin_stats(-2, "o2n_", COUNTS + ["team_games"])
    df = pd.concat([df, o1, o2, o1_counts, o2_counts], axis=1)

    def ctx(team_col: str, prefix: str):
        idx = list(zip(Y - 1, df[team_col]))
        block = tsi.reindex(idx)[TEAM_CTX].reset_index(drop=True)
        return block.add_prefix(prefix)

    df = pd.concat([df, ctx("origin", "orig_"), ctx("destination", "dest_")], axis=1)
    # non-FBS origins are absent from team_season: treat as FCS/lower
    orig_level = pd.Series([fbs_level.get((y - 1, t), "FCS") for y, t in zip(Y, df.origin)])
    df["orig_level_num"] = orig_level.map(LEVEL_NUM)
    dest_level = pd.Series([fbs_level.get((y - 1, t)) for y, t in zip(Y, df.destination)])
    df["dest_level"] = dest_level
    df["move_type"] = (orig_level + "->" + dest_level).where(dest_level.notna())

    # destination depth chart at his position
    ret = ts.set_index(["season", "team"])[["ret_pass_usage", "ret_rush_usage", "ret_rec_usage"]]
    df["dest_ret_usage"] = [ret[RET_USAGE[p]].get((y, t), np.nan) for y, t, p in zip(Y, df.destination, df.position)]
    pos_use = ps.assign(pg=ps["position"].replace({"FB": "RB"}))
    pos_use = pos_use[pos_use.pg.isin(SKILL)]
    prev_use = pos_use.groupby(["season", "team", "pg"])["usage"].sum()
    df["dest_pos_usage_prev"] = [prev_use.get((y - 1, t, p), 0.0) for y, t, p in zip(Y, df.destination, df.position)]
    leaving = portal_all[portal_all.player_id.notna()][["season", "origin", "position", "player_id"]].merge(
        pos_use.assign(season=pos_use.season + 1)[["season", "player_id", "team", "usage"]],
        left_on=["season", "player_id", "origin"], right_on=["season", "player_id", "team"])
    leave = leaving.groupby(["season", "origin", "position"])["usage"].sum()
    df["dest_pos_usage_leaving"] = [leave.get((y, t, p), 0.0) for y, t, p in zip(Y, df.destination, df.position)]
    inc = portal_all.groupby(["season", "destination", "position"]).size()
    actual_dest = portal_all.drop_duplicates("transfer_id").set_index("transfer_id")["destination"]
    is_self = (df.transfer_id.map(actual_dest) == df.destination).astype(int)  # don't count himself
    df["dest_incoming_same_pos"] = [inc.get((y, t, p), 0) for y, t, p in zip(Y, df.destination, df.position)] - is_self

    rec = recruits.set_index("player_id")
    df["recruit_rating"] = df.player_id.map(rec["recruit_rating"])
    df["years_since_hs"] = Y - df.player_id.map(rec["recruit_year"])
    df["eligibility"] = df["eligibility"].map(ELIG)
    df["move_type"] = pd.Categorical(df["move_type"], categories=MOVE_TYPES)

    if with_targets:
        df = pd.concat([df, targets(df, ps)], axis=1)
    return df


def targets(df: pd.DataFrame, ps: pd.DataFrame) -> pd.DataFrame:
    """Season Y at the destination team. No row = did not record a stat: zero volume."""
    y = df[["season", "player_id", "destination"]].merge(
        ps, left_on=["season", "player_id", "destination"], right_on=["season", "player_id", "team"], how="left")
    dest_games = ps.groupby(["season", "team"])["games"].max()
    y["team_games"] = [dest_games.get((s, t), np.nan) for s, t in zip(df.season, df.destination)]
    for c in COUNTS:
        y[c] = y[c].fillna(0.0)
    out = pd.DataFrame(index=df.index)
    for c in COUNTS:
        out[f"y_{c}"] = y[c].values
    out["y_team_games"] = y["team_games"].values
    r = rates(y.reset_index(drop=True))
    for c in r.columns:
        out[f"y_{c}"] = r[c].values
    out["y_role"] = [float(out.at[i, f"y_{ROLE[p][0]}"] >= ROLE[p][1]) for i, p in zip(df.index, df.position)]
    return out


def load_inputs():
    """Unmatched transfers recorded no stat at origin or destination. They stay in, with a
    placeholder id that joins to nothing: zero origin production, zero destination volume."""
    matched = pd.read_parquet(CLEAN / "portal_matched.parquet")
    matched["player_id"] = matched["player_id"].fillna("none:" + matched["transfer_id"])
    return (matched, pd.read_parquet(CLEAN / "player_season.parquet"),
            pd.read_parquet(CLEAN / "team_season.parquet"), pd.read_parquet(CLEAN / "recruits.parquet"))


def training_table() -> pd.DataFrame:
    matched, ps, ts, recruits = load_inputs()
    df = build(matched, ps, ts, recruits)
    # trainable: landed at an FBS team and the destination season has been played
    keep = df.dest_level.notna() & df.y_team_games.notna()
    log.info("training rows: %d of %d skill transfers", keep.sum(), len(df))
    return df[keep].reset_index(drop=True)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    df = training_table()
    df.to_parquet(CLEAN / "training.parquet", index=False)
    log.info("by season/position:\n%s", df.groupby(["season", "position"]).size().unstack().to_string())


if __name__ == "__main__":
    main()
