"""Phase 2: raw JSON -> Parquet tables in data/clean/ (player_season, team_season, portal, recruits)."""
import json
import logging
from pathlib import Path

import pandas as pd

from portal.ingest import RAW, ROOT

log = logging.getLogger("portal.clean")
CLEAN = ROOT / "data" / "clean"

# (category, statType) -> column. Only offensive skill stats are kept.
STAT_COLS = {
    ("passing", "COMPLETIONS"): "pass_cmp", ("passing", "ATT"): "pass_att",
    ("passing", "YDS"): "pass_yds", ("passing", "TD"): "pass_td", ("passing", "INT"): "pass_int",
    ("rushing", "CAR"): "rush_car", ("rushing", "YDS"): "rush_yds", ("rushing", "TD"): "rush_td",
    ("receiving", "REC"): "rec", ("receiving", "YDS"): "rec_yds", ("receiving", "TD"): "rec_td",
    ("fumbles", "LOST"): "fum_lost",
}
P4 = {"SEC", "Big Ten", "Big 12", "ACC"}


def _load(endpoint: str) -> list:
    rows = []
    for p in sorted((RAW / endpoint).glob("*.json")):
        rows.extend(json.loads(p.read_text()))
    return rows


def pivot_box(long: pd.DataFrame) -> pd.DataFrame:
    """Long CFBD box stats -> one row per (season, player_id, team), numeric columns."""
    df = long.rename(columns={"playerId": "player_id", "statType": "stat_type"})
    df["col"] = [STAT_COLS.get(k) for k in zip(df["category"], df["stat_type"])]
    df = df[df["col"].notna()].copy()
    df["stat"] = pd.to_numeric(df["stat"], errors="coerce")
    keys = ["season", "player_id", "team"]
    wide = df.pivot_table(index=keys, columns="col", values="stat", aggfunc="sum").reset_index()
    for c in STAT_COLS.values():
        if c not in wide:
            wide[c] = 0.0
    wide[list(STAT_COLS.values())] = wide[list(STAT_COLS.values())].fillna(0.0)
    meta = df.groupby(keys).agg(player=("player", "first"), position=("position", "first"),
                                conference=("conference", "first")).reset_index()
    return meta.merge(wide, on=keys).rename_axis(None, axis=1)


def games_played(weekly: list) -> pd.DataFrame:
    """Distinct games with any recorded stat, per (season, player_id, team)."""
    seen = set()
    for season, games in weekly:
        for g in games:
            for t in g["teams"]:
                for cat in t["categories"]:
                    for typ in cat["types"]:
                        for a in typ["athletes"]:
                            seen.add((season, str(a["id"]), t["team"], g["id"]))
    df = pd.DataFrame(list(seen), columns=["season", "player_id", "team", "game_id"])
    return df.groupby(["season", "player_id", "team"]).size().rename("games").reset_index()


def build_player_season() -> pd.DataFrame:
    box = pivot_box(pd.DataFrame(_load("player_season_stats")))
    weekly = [(int(p.name[:4]), json.loads(p.read_text()))
              for p in sorted((RAW / "game_player_stats").glob("*.json"))]
    gp = games_played(weekly)

    ppa = pd.json_normalize(_load("ppa_player_season")).rename(columns={"id": "player_id"})
    ppa = ppa[["season", "player_id", "team", "averagePPA.all", "averagePPA.pass", "averagePPA.rush",
               "totalPPA.all"]]
    ppa.columns = ["season", "player_id", "team", "ppa_all", "ppa_pass", "ppa_rush", "ppa_total"]

    use = pd.json_normalize(_load("player_usage")).rename(columns={"id": "player_id"})
    use = use[["season", "player_id", "team", "usage.overall", "usage.pass", "usage.rush"]]
    use.columns = ["season", "player_id", "team", "usage", "usage_pass", "usage_rush"]

    out = box
    for t in (gp, ppa, use):
        t["player_id"] = t["player_id"].astype(str)
        out = out.merge(t.drop_duplicates(["season", "player_id", "team"]),
                        on=["season", "player_id", "team"], how="left")
    # a player with box stats played at least one game even if the weekly feed missed him
    out["games"] = out["games"].fillna(0).clip(lower=1)
    return out


def level_of(conference) -> str:
    if conference in P4:
        return "P4"
    return "G5"


def build_team_season() -> pd.DataFrame:
    fbs = pd.DataFrame([{"season": int(p.stem), "team": t["school"], "conference": t["conference"]}
                        for p in sorted((RAW / "fbs_teams").glob("*.json"))
                        for t in json.loads(p.read_text())])
    pac_p4 = (fbs.conference == "Pac-12") & (fbs.season <= 2023)
    nd = fbs.team == "Notre Dame"
    fbs["level"] = ["P4" if (p or n) else level_of(c) for c, p, n in zip(fbs.conference, pac_p4, nd)]

    adv = pd.json_normalize(_load("advanced_season_stats"))
    adv = adv[["season", "team", "offense.plays", "offense.successRate", "offense.ppa",
               "offense.passingPlays.rate", "offense.passingPlays.ppa", "offense.passingPlays.successRate",
               "offense.rushingPlays.successRate", "offense.stuffRate", "offense.lineYards"]]
    adv.columns = ["season", "team", "off_plays", "success_rate", "off_ppa", "pass_rate",
                   "pass_ppa", "pass_success", "rush_success", "stuff_rate", "line_yards"]

    ts = pd.DataFrame(_load("team_stats"))
    ts = ts[ts.statName.isin(["games", "passAttempts", "rushingAttempts"])]
    ts = ts.pivot_table(index=["season", "team"], columns="statName", values="statValue").reset_index()
    ts = ts.rename_axis(None, axis=1).rename(columns={"passAttempts": "team_pass_att",
                                                     "rushingAttempts": "team_rush_att"})
    tal = pd.DataFrame(_load("talent")).rename(columns={"year": "season"})
    ret = pd.DataFrame(_load("returning_production"))[
        ["season", "team", "percentPPA", "passingUsage", "receivingUsage", "rushingUsage"]]
    ret.columns = ["season", "team", "ret_ppa", "ret_pass_usage", "ret_rec_usage", "ret_rush_usage"]

    out = fbs
    for t in (adv, ts, tal, ret):
        out = out.merge(t, on=["season", "team"], how="left")
    out["plays_pg"] = out["off_plays"] / out["games"]
    return out


def build_portal() -> pd.DataFrame:
    df = pd.DataFrame(_load("transfer_portal"))
    df = df.rename(columns={"firstName": "first_name", "lastName": "last_name",
                            "transferDate": "transfer_date", "rating": "transfer_rating",
                            "stars": "transfer_stars"})
    df["name"] = (df["first_name"].fillna("") + " " + df["last_name"].fillna("")).str.strip()
    df = df.drop_duplicates(["season", "name", "origin", "position"], keep="last")
    df["transfer_id"] = (df["season"].astype(str) + "-" + df["name"].str.lower()
                         .str.replace(r"[^a-z0-9]+", "-", regex=True) + "-"
                         + df["origin"].str.lower().str.replace(r"[^a-z0-9]+", "-", regex=True))
    return df.reset_index(drop=True)


def build_recruits() -> pd.DataFrame:
    df = pd.DataFrame(_load("recruits"))
    df = df[df.athleteId.notna()].rename(columns={"athleteId": "player_id", "year": "recruit_year",
                                                  "rating": "recruit_rating", "stars": "recruit_stars"})
    return (df.sort_values("recruit_rating", ascending=False)
              .drop_duplicates("player_id")[["player_id", "recruit_year", "recruit_rating", "recruit_stars"]])


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    CLEAN.mkdir(parents=True, exist_ok=True)
    for name, fn in [("player_season", build_player_season), ("team_season", build_team_season),
                     ("portal", build_portal), ("recruits", build_recruits)]:
        df = fn()
        df.to_parquet(CLEAN / f"{name}.parquet", index=False)
        log.info("%s: %d rows", name, len(df))


if __name__ == "__main__":
    main()
