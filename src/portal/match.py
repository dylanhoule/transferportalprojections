"""Phase 3: link portal rows (names only) to player_season rows (player ids).

Rule order, first hit wins:
  0. manual override (overrides/manual_matches.csv: transfer_id,player_id)
  1. exact normalized name + origin team + season Y-1
  2. fuzzy within origin team + position group, season Y-1 (needs a unique candidate):
       a. token_sort_ratio >= 90 (typos: Juwaun/Juwuan), else
       b. same last name and (ratio >= 85, or first names share a 3-letter prefix, or a
          known nickname pair: Mike/Michael, Joey/Joseph), else
       c. same first name and one last name is a hyphen-part of the other (Fleming-Page/Fleming)
     Thresholds come from reviewing the 80-90 band in reports: below 85 with a different
     last name the pairs were different people (Damien Morgan vs Damien Moun).
  3. same two rules at the destination team in season Y (player had no origin stats
     but did play after transferring; gives an id and a target, origin features stay empty)
"""
import logging
import re
import unicodedata

import pandas as pd
from rapidfuzz import fuzz, process

from portal.clean import CLEAN
from portal.ingest import ROOT

log = logging.getLogger("portal.match")
REPORTS = ROOT / "reports"
OVERRIDES = ROOT / "overrides" / "manual_matches.csv"
SKILL = ["QB", "RB", "WR", "TE"]
FUZZY_CUTOFF = 90
POS_GROUP = {"QB": "QB", "RB": "RB", "FB": "RB", "WR": "WR", "TE": "TE"}
SUFFIXES = {"jr", "sr", "ii", "iii", "iv", "v"}


def normalize_name(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = re.sub(r"[-_/]", " ", s)
    s = re.sub(r"[^a-z ]", "", s)
    return " ".join(t for t in s.split() if t not in SUFFIXES)


NICKNAMES = [{"michael", "mike"}, {"joseph", "joe", "joey"}, {"matthew", "matt"}, {"christopher", "chris"},
             {"nicholas", "nick"}, {"william", "will", "bill", "billy"}, {"robert", "rob", "bob", "bobby"},
             {"anthony", "tony"}, {"james", "jim", "jimmy"}, {"daniel", "dan", "danny"}, {"benjamin", "ben"},
             {"samuel", "sam"}, {"alexander", "alex"}, {"zachary", "zach", "zack"}, {"jacob", "jake"},
             {"thomas", "tom", "tommy"}, {"david", "dave"}, {"andrew", "andy", "drew"}, {"edward", "ed", "eddie"},
             {"gregory", "greg"}, {"jonathan", "jon"}, {"timothy", "tim"}, {"stephen", "steven", "steve"},
             {"kenneth", "ken", "kenny"}, {"ronald", "ron"}, {"richard", "rick", "ricky", "rich"},
             {"charles", "charlie", "chuck"}, {"joshua", "josh"}, {"cameron", "cam"}, {"nathaniel", "nate"},
             {"patrick", "pat"}, {"jeffrey", "jeff"}, {"theodore", "teddy", "ted"}]


def _first_equiv(a: str, b: str) -> bool:
    return a[:3] == b[:3] or any(a in g and b in g for g in NICKNAMES)


def _compatible(a: str, b: str) -> bool:
    """Rules 2b/2c on normalized names."""
    ta, tb = a.split(), b.split()
    if len(ta) < 2 or len(tb) < 2:
        return False
    if ta[-1] == tb[-1]:
        return fuzz.token_sort_ratio(a, b) >= 85 or _first_equiv(ta[0], tb[0])
    if ta[0] == tb[0]:
        la, lb = set(ta[1:]), set(tb[1:])
        return la < lb or lb < la
    return False


def _fuzzy(name: str, cands: pd.DataFrame):
    """Return (player_id, score, method) or None. cands has columns norm, player_id."""
    if cands.empty:
        return None
    hit = process.extractOne(name, cands["norm"].tolist(), scorer=fuzz.token_sort_ratio,
                             score_cutoff=FUZZY_CUTOFF)
    if hit:
        return cands.iloc[hit[2]]["player_id"], hit[1], "fuzzy"
    ok = cands[cands["norm"].map(lambda n: _compatible(name, n))]
    if ok["player_id"].nunique() == 1:
        return ok.iloc[0]["player_id"], fuzz.token_sort_ratio(name, ok.iloc[0]["norm"]), "nickname"
    return None


def match_transfers(portal: pd.DataFrame, ps: pd.DataFrame, overrides: pd.DataFrame | None = None):
    """Return portal skill rows with player_id, match_method, match_score."""
    ps = ps.assign(norm=ps["player"].map(normalize_name),
                   pos_group=ps["position"].map(POS_GROUP))
    by_team = {k: g for k, g in ps.groupby(["season", "team"])}
    ov = {} if overrides is None else dict(zip(overrides.transfer_id, overrides.player_id.astype(str)))

    out = []
    for r in portal[portal.position.isin(SKILL)].itertuples():
        norm = normalize_name(r.name)
        res = None
        if r.transfer_id in ov:
            res = (ov[r.transfer_id], 100, "override")
        for team, season, tag in ((r.origin, r.season - 1, "origin"), (r.destination, r.season, "dest")):
            if res or not isinstance(team, str):
                continue
            g = by_team.get((season, team))
            if g is None:
                continue
            exact = g[g["norm"] == norm]
            if len(exact):
                res = (exact.iloc[0]["player_id"], 100, f"exact_{tag}")
                continue
            same_pos = g[g["pos_group"] == r.position]
            f = _fuzzy(norm, same_pos)
            if f:
                res = (f[0], f[1], f"{f[2]}_{tag}")
        pid, score, method = res if res else (None, None, "unmatched")
        out.append({"transfer_id": r.transfer_id, "player_id": pid,
                    "match_method": method, "match_score": score})
    return portal.merge(pd.DataFrame(out), on="transfer_id")


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    portal = pd.read_parquet(CLEAN / "portal.parquet")
    ps = pd.read_parquet(CLEAN / "player_season.parquet")
    overrides = pd.read_csv(OVERRIDES, dtype=str) if OVERRIDES.exists() else None
    m = match_transfers(portal, ps, overrides)
    m.to_parquet(CLEAN / "portal_matched.parquet", index=False)

    REPORTS.mkdir(exist_ok=True)
    m[m.match_method == "unmatched"].to_csv(REPORTS / "unmatched_transfers.csv", index=False)
    m["matched"] = m.match_method != "unmatched"
    m["origin_matched"] = m.match_method.str.endswith("_origin") | (m.match_method == "override")
    rate = (m.groupby(["season", "position"])
              .agg(n=("matched", "size"), matched=("matched", "mean"), origin_matched=("origin_matched", "mean"))
              .round(3).reset_index())
    rate.to_csv(REPORTS / "match_rate.csv", index=False)
    log.info("methods:\n%s", m.match_method.value_counts().to_string())
    log.info("overall match rate %.3f", m.matched.mean())


if __name__ == "__main__":
    main()
