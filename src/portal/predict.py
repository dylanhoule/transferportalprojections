"""Phase 7: every current-cycle QB/RB/WR/TE x every FBS team -> site/public/data/.

Destination traits come from the latest complete season (CURRENT_CYCLE - 1), the
same Y-1 convention the models were trained on.
"""
import json
import logging
import pickle
import shutil

import numpy as np
import pandas as pd

from portal.features import COUNTS, VOLUME, build, load_inputs
from portal.ingest import CURRENT_CYCLE, ROOT
from portal.match import SKILL
from portal.assets import IMG
from portal.models import MODELS, comp_matrix, predict_components, predict_start, simulate

log = logging.getLogger("portal.predict")
OUT = ROOT / "site" / "public" / "data"
# Low confidence: fewer than 50 training transfers at this position with this move type.
# The volume model needs 25 rows per leaf, so under 50 a move type cannot fill two leaves.
LOW_CONF_MIN = 50
STAT_KEYS = COUNTS


def stayed_share(prev, leaving):
    """Fraction of last season's usage at a position that did not enter the portal (None if there was none)."""
    return round(float(min(max(1 - leaving / prev, 0), 1)), 2) if prev > 0 else None


def quantiles(sims):
    return {k: [round(float(x), 1) for x in np.percentile(v, [10, 50, 90])] for k, v in sims.items()}


def nonzero(row, prefix):
    """{stat: value} for stats that are present and nonzero (NaN-safe, JSON-safe)."""
    out = {}
    for k in STAT_KEYS:
        v = row.get(f"{prefix}{k}")
        if v is not None and v == v and v != 0:
            out[k] = float(v)
    return out


def origin_line(r):
    if not r.get("o1_games") or r["o1_games"] != r["o1_games"]:
        return None
    line = nonzero(r, "o1n_")
    tg = r.get("o1_team_games")
    return {"season": int(r["season"]) - 1, "team": r["origin"], "games": int(r["o1_games"]),
            "team_games": int(tg) if tg == tg and tg else int(r["o1_games"]), "stats": line}


def comps_for(art, pos, rows):
    """Nearest past transfers per destination level: 5 who won the job, 3 who did not."""
    c = art["comp"]
    M = comp_matrix(rows, pos, c["med"], c["sd"])
    out = {lvl: [] for lvl in rows["dest_level"]}
    for started, (pool, nn) in c["pools"].items():
        _, idx = nn.kneighbors(M)
        for lvl, ix in zip(rows["dest_level"], idx):
            for j in ix:
                p = pool.iloc[j]
                out[lvl].append({"name": p["name"], "cycle": int(p["season"]), "origin": p["origin"],
                                 "destination": p["destination"], "move_type": str(p["move_type"]),
                                 "team_games": int(p["y_team_games"]), "started": started,
                                 "before": nonzero(p, "o1n_"), "after": nonzero(p, "y_")})
    return out


def player_payload(meta, origin, dests, comps):
    return {"id": meta["id"], "name": meta["name"], "position": meta["position"], "origin": meta["origin"],
            "origin_level": meta["origin_level"], "cycle": meta["cycle"], "committed_to": meta["committed_to"],
            "origin_line": origin, "destinations": dests, "comps": comps}


def validate_player(obj):
    """Schema check for one exported player file. Raises AssertionError on a bad shape."""
    for k in ("id", "name", "position", "origin", "destinations", "comps", "origin_line"):
        assert k in obj, k
    assert obj["position"] in SKILL
    assert obj["destinations"], "no destinations"
    for team, d in obj["destinations"].items():
        assert isinstance(d["low_confidence"], bool)
        assert d["move_type"].count("->") == 1
        assert 0 <= d["p_start"] <= 1 and 0 <= d["pass_rate"] <= 1
        for block in [d["line"]] + ([d["starter"]] if d.get("starter") else []):
            assert set(VOLUME[obj["position"]]) <= set(block), team
            for stat, q in block.items():
                assert stat in STAT_KEYS and len(q) == 3 and q[0] <= q[1] <= q[2], (team, stat, q)
        assert d.get("starter") is not None
    for lvl, cs in obj["comps"].items():
        assert lvl in ("P4", "G5") and len(cs) <= 8
        for c in cs:
            assert {"name", "cycle", "before", "after", "team_games"} <= set(c)
    return True


def headshot(pid):
    """ESPN id if a headshot was downloaded for this player (portal.assets), else None."""
    try:
        return str(int(pid)) if (IMG / "players" / f"{int(pid)}.png").exists() else None
    except (TypeError, ValueError):
        return None


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    arts = pickle.loads((MODELS / "prod.pkl").read_bytes())["arts"]
    matched, ps, ts, recruits = load_inputs()
    fbs_raw = json.loads((ROOT / "data" / "raw" / "fbs_teams" / f"{CURRENT_CYCLE - 1}.json").read_text())

    teams = ts[ts.season == CURRENT_CYCLE - 1][["team", "conference", "level"]].sort_values("team")
    current = matched[(matched.season == CURRENT_CYCLE) & matched.position.isin(SKILL)].reset_index(drop=True)
    log.info("%d current skill transfers x %d FBS teams", len(current), len(teams))

    committed = {t: d for t, d in zip(current.transfer_id, current.destination) if isinstance(d, str)}
    cross = current.drop(columns="destination").merge(teams[["team"]].rename(columns={"team": "destination"}),
                                                      how="cross")
    X = build(cross, ps, ts, recruits, with_targets=False, portal_all=matched)

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "players").mkdir(parents=True)
    index = []
    for pos in SKILL:
        art = arts[pos]
        Xp = X[X.position == pos].reset_index(drop=True)
        if Xp.empty:
            continue
        vol, eff = predict_components(art, pos, Xp)
        pstart = predict_start(art, Xp)
        svol = predict_components(art, pos, Xp, starter=True)[0]
        for tid, g in Xp.groupby("transfer_id", sort=False):
            r0 = g.iloc[0].to_dict()
            dests = {}
            for i, r in g.iterrows():
                mt = str(r["move_type"])
                line = quantiles(simulate(pos, {c: vol[c][i] for c in vol}, {s: eff[s][i] for s in eff}, art["unc"]))
                starter = None
                if svol is not None:
                    unc = {**art["unc"], "vol": art["unc"]["starter"]}
                    starter = quantiles(simulate(pos, {c: svol[c][i] for c in svol},
                                                 {s: eff[s][i] for s in eff}, unc))
                dests[r["destination"]] = {"line": line, "starter": starter, "move_type": mt,
                                           "p_start": round(float(pstart[i]), 3),
                                           "pass_rate": round(float(r["dest_pass_rate"]), 3),
                                           "ret_share": stayed_share(r["dest_pos_usage_prev"], r["dest_pos_usage_leaving"]),
                                           "incoming": int(r["dest_incoming_same_pos"]),
                                           "low_confidence": art["move_counts"].get(mt, 0) < LOW_CONF_MIN}
            lv = g.drop_duplicates("dest_level").reset_index(drop=True)
            orig_level = str(r0["move_type"]).split("->")[0]
            meta = {"id": tid, "name": r0["name"], "position": pos, "origin": r0["origin"],
                    "origin_level": orig_level, "cycle": CURRENT_CYCLE,
                    "committed_to": committed.get(tid)}
            payload = player_payload(meta, origin_line(r0), dests, comps_for(art, pos, lv))
            validate_player(payload)
            (OUT / "players" / f"{tid}.json").write_text(json.dumps(payload, separators=(",", ":")))
            index.append({k: meta[k] for k in ("id", "name", "position", "origin", "origin_level", "committed_to")}
                         | {"has_stats": payload["origin_line"] is not None,
                            "stars": None if pd.isna(r0["transfer_stars"]) else int(r0["transfer_stars"]),
                            "img": headshot(r0.get("player_id"))})
    ps_ = pd.read_parquet(ROOT / "data" / "clean" / "player_season.parquet")
    p4 = set(ts[(ts.season == CURRENT_CYCLE - 1) & (ts.level == "P4")].team)
    scales = {}
    for pos in SKILL:
        sub = ps_[(ps_.position == pos) & ps_.team.isin(p4) & (ps_.season >= CURRENT_CYCLE - 5)]
        scales[pos] = {k: round(float(sub[k].quantile(0.99)), 1) for k in STAT_KEYS if k in sub and sub[k].notna().any()}
    colors = {t["school"]: t.get("color") for t in fbs_raw}
    (OUT / "players.json").write_text(json.dumps(sorted(index, key=lambda p: p["name"]), separators=(",", ":")))
    (OUT / "teams.json").write_text(json.dumps(
        [{"team": t.team, "conference": t.conference, "level": t.level, "color": colors.get(t.team)}
         for t in teams.itertuples()], separators=(",", ":")))
    (OUT / "meta.json").write_text(json.dumps({"cycle": CURRENT_CYCLE, "context_season": CURRENT_CYCLE - 1,
                                               "low_conf_min": LOW_CONF_MIN, "scales": scales,
                                               "generated": pd.Timestamp.now().strftime("%Y-%m-%d")}))
    shutil.copy(ROOT / "reports" / "evaluation.json", OUT / "evaluation.json")
    log.info("wrote %d players", len(index))


if __name__ == "__main__":
    main()
