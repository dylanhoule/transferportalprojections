"""Phase 6: holdout evaluation -> reports/evaluation.md (+ reports/evaluation.json for the site)."""
import json
import logging
import pickle

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import shap  # noqa: E402

from portal.clean import CLEAN  # noqa: E402
from portal.features import ALL_EFF, EFF, VOLUME  # noqa: E402
from portal.match import REPORTS  # noqa: E402
from portal.models import (MODELS, SEASON_GAMES, _xy, baseline_eff, baseline_volume, eff_rows,  # noqa: E402
                           predict_baseline, predict_components, simulate)

log = logging.getLogger("portal.evaluate")
PRIMARY_VOL = {"QB": "pass_att", "RB": "rush_car", "WR": "rec", "TE": "rec"}
PRIMARY_EFF = {"QB": "ypa", "RB": "ypc", "WR": "ypr", "TE": "ypr"}
LABEL = {"pass_att": "Pass att", "pass_cmp": "Completions", "pass_yds": "Pass yds", "pass_td": "Pass TD",
         "pass_int": "INT", "rush_car": "Carries", "rush_yds": "Rush yds", "rush_td": "Rush TD",
         "rec": "Receptions", "rec_yds": "Rec yds", "rec_td": "Rec TD"}


def season_stats(pos):
    return VOLUME[pos] + [ALL_EFF[s][0] for s in EFF[pos]]


def holdout_eval(art, pos, d):
    """Counting stats per 12 games: model MC median and 80% interval vs Marcel baseline."""
    vol, eff = predict_components(art, pos, d)
    bvol, beff = predict_baseline(art, pos, d)
    rows = []
    sims_med, sims_lo, sims_hi = {}, {}, {}
    for i in range(len(d)):
        sims = simulate(pos, {c: vol[c][i] for c in vol}, {s: eff[s][i] for s in eff}, art["unc"])
        for k, v in sims.items():
            q = np.percentile(v, [10, 50, 90])
            sims_lo.setdefault(k, []).append(q[0]); sims_med.setdefault(k, []).append(q[1])
            sims_hi.setdefault(k, []).append(q[2])
    for stat in season_stats(pos):
        actual = d[f"y_{stat}"].values / d["y_team_games"].values * SEASON_GAMES
        if stat in VOLUME[pos]:
            base = bvol[stat] * SEASON_GAMES
        else:
            s = next(k for k in EFF[pos] if ALL_EFF[k][0] == stat)
            base = bvol[ALL_EFF[s][1]] * beff[s] * SEASON_GAMES
        med, lo, hi = map(np.array, (sims_med[stat], sims_lo[stat], sims_hi[stat]))
        mm, mb = np.abs(med - actual).mean(), np.abs(base - actual).mean()
        rows.append({"position": pos, "stat": stat, "n": len(d), "model_mae": mm, "baseline_mae": mb,
                     "skill": 1 - mm / mb, "coverage80": float(((actual >= lo) & (actual <= hi)).mean()),
                     "mean_actual": actual.mean()})
    return rows


def component_eval(art, pos, d):
    vol, eff = predict_components(art, pos, d)
    bvol, beff = predict_baseline(art, pos, d)
    rows = []
    for c in VOLUME[pos]:
        a = d[f"y_{c}_pg"].values
        rows.append({"position": pos, "component": f"{c} per game", "n": len(d),
                     "model_mae": np.abs(vol[c] - a).mean(), "baseline_mae": np.abs(bvol[c] - a).mean()})
    for s in EFF[pos]:
        m = eff_rows(d, s).values
        a = d.loc[m, f"y_{s}"].values
        rows.append({"position": pos, "component": s, "n": int(m.sum()),
                     "model_mae": np.abs(eff[s][m] - a).mean(), "baseline_mae": np.abs(beff[s][m] - a).mean()})
    for r in rows:
        r["skill"] = 1 - r["model_mae"] / r["baseline_mae"]
    return rows


def starter_eval(art, d, pos="QB"):
    """Primary volume MAE of the "if he starts" model on holdout players who reached the role threshold."""
    d = d[d.y_role == 1]
    c = PRIMARY_VOL[pos]
    vol, _ = predict_components(art, pos, d, starter=True)
    bvol, _ = predict_baseline(art, pos, d)
    a = d[f"y_{c}_pg"].values
    return {"n": len(d), "model_mae": float(np.abs(vol[c] - a).mean()),
            "baseline_mae": float(np.abs(bvol[c] - a).mean())}


def era_eval(art, pos, train, cv, hold):
    """Primary volume MAE by cycle: rolling-CV out-of-fold predictions plus the holdout."""
    c = PRIMARY_VOL[pos]
    tgt = f"y_{c}_pg"
    d = train[train.position == pos].reset_index(drop=True)
    oof = art["oof"][tgt]
    base = baseline_volume(d, c, art["vol_mean"][c], art["k_vol"][c])
    rows = []
    for s in cv:
        m = (d.season == s).values & oof.notna().values
        rows.append({"position": pos, "cycle": s, "n": int(m.sum()),
                     "model_mae": np.abs(oof[m] - d.loc[m, tgt]).mean(),
                     "baseline_mae": np.abs(base[m] - d.loc[m, tgt]).mean()})
    vol, _ = predict_components(art, pos, hold)
    bvol, _ = predict_baseline(art, pos, hold)
    rows.append({"position": pos, "cycle": int(hold.season.iloc[0]), "n": len(hold),
                 "model_mae": np.abs(vol[c] - hold[tgt]).mean(), "baseline_mae": np.abs(bvol[c] - hold[tgt]).mean()})
    return rows


def shap_summary(art, pos, d, out_dir):
    tops = {}
    for kind, key in (("vol", PRIMARY_VOL[pos]), ("eff", PRIMARY_EFF[pos])):
        model = art[kind][key]
        if kind == "vol":
            X = _xy(d, f"prior_{key}", baseline_volume(d, key, art["vol_mean"][key], art["k_vol"][key]))
        else:
            X = _xy(d, f"prior_{key}", baseline_eff(d, key, art["eff_mean"][key], art["k_eff"][key]))
        sv = shap.TreeExplainer(model).shap_values(X)
        imp = pd.Series(np.abs(sv).mean(0), index=X.columns).sort_values(ascending=False)
        tops[f"{kind}:{key}"] = imp.head(8).round(4).to_dict()
        plt.figure()
        shap.summary_plot(sv, X, show=False, max_display=12)
        plt.title(f"{pos} {key}")
        plt.tight_layout()
        plt.savefig(out_dir / f"shap_{pos}_{kind}_{key}.png", dpi=90)
        plt.close("all")
    return tops


def fmt_table(df, cols):
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for r in df[cols].itertuples(index=False):
        lines.append("| " + " | ".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in r) + " |")
    return "\n".join(lines)


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    bundle = pickle.loads((MODELS / "eval.pkl").read_bytes())
    arts, holdout, cv = bundle["arts"], bundle["holdout"], bundle["cv"]
    df = pd.read_parquet(CLEAN / "training.parquet")
    train, hold = df[df.season < holdout], df[df.season == holdout]
    shap_dir = REPORTS / "shap"
    shap_dir.mkdir(parents=True, exist_ok=True)

    stats, comps, eras, tops = [], [], [], {}
    for pos in VOLUME:
        d = hold[hold.position == pos].reset_index(drop=True)
        stats += holdout_eval(arts[pos], pos, d)
        comps += component_eval(arts[pos], pos, d)
        eras += era_eval(arts[pos], pos, train, cv, d)
        tops[pos] = shap_summary(arts[pos], pos, d, shap_dir)
    starter = starter_eval(arts["QB"], hold[hold.position == "QB"].reset_index(drop=True))
    starter_all = {pos: starter_eval(arts[pos], hold[hold.position == pos].reset_index(drop=True), pos)
                   for pos in arts}
    stats, comps, eras = pd.DataFrame(stats), pd.DataFrame(comps), pd.DataFrame(eras)
    eras = eras[eras.n > 0]  # a CV fold is skipped when its training window has < 30 rows
    stats["label"] = stats.stat.map(LABEL)
    eras["skill"] = 1 - eras.model_mae / eras.baseline_mae
    eras["era"] = np.where(eras.cycle <= 2022, "2021-22 (pre clock rule)", "2023+ (clock rule)")
    era_sum = eras.groupby(["position", "era"]).apply(
        lambda g: pd.Series({"n": g.n.sum(), "model_mae": np.average(g.model_mae, weights=g.n),
                             "baseline_mae": np.average(g.baseline_mae, weights=g.n)}),
        include_groups=False).reset_index()
    era_sum["skill"] = 1 - era_sum.model_mae / era_sum.baseline_mae
    era_sum["n"] = era_sum["n"].astype(int)

    out = {"holdout": int(holdout), "cv_cycles": [int(c) for c in cv], "stats": stats.to_dict("records"),
           "components": comps.to_dict("records"), "eras": era_sum.to_dict("records"),
           "starter": starter, "starter_by_pos": starter_all, "shap": tops,
           "eff_use_prior": {p: arts[p]["eff_use_prior"] for p in arts},
           "train_counts": train.groupby("position").size().to_dict(),
           "holdout_counts": hold.groupby("position").size().to_dict()}
    (REPORTS / "evaluation.json").write_text(json.dumps(out, indent=1, default=float))
    write_markdown(out, stats, comps, era_sum, eras)
    log.info("\n%s", stats[["position", "stat", "model_mae", "baseline_mae", "skill", "coverage80"]].round(3)
             .to_string(index=False))


def write_markdown(out, stats, comps, era_sum, eras):
    losers = stats[stats.skill < 0]
    weak = stats[(stats.skill >= 0) & (stats.skill < 0.03)]
    md = [f"# Evaluation\n",
          f"Holdout: the **{out['holdout']} transfer cycle** (transfers who played season {out['holdout']}), "
          f"never seen in training or tuning. Models trained on cycles before it; hyperparameters "
          f"(boosting rounds, Marcel shrinkage k) tuned with rolling-origin CV on cycles {out['cv_cycles']}.\n",
          f"Training rows by position: {out['train_counts']}. Holdout rows: {out['holdout_counts']}.\n",
          "Counting stats are compared per 12 games (actual season total / team games x 12). "
          "The model value is the Monte Carlo median; the baseline is Marcel volume x Marcel efficiency. "
          "Skill = 1 - model MAE / baseline MAE (positive = model better).\n",
          "## Counting stats (holdout)\n",
          fmt_table(stats, ["position", "label", "n", "mean_actual", "model_mae", "baseline_mae", "skill",
                            "coverage80"]),
          "\n## Where the model does not beat the baseline\n"]
    if len(losers):
        md.append("The model is **worse than the Marcel baseline** on: " + ", ".join(
            f"{r.position} {r.label} (skill {r.skill:+.3f})" for r in losers.itertuples()) + ".\n")
    else:
        md.append("The model beats the baseline on every counting stat in the holdout.\n")
    if len(weak):
        md.append("Essentially tied (skill under 0.03): " + ", ".join(
            f"{r.position} {r.label}" for r in weak.itertuples()) + ".\n")
    cdf = pd.DataFrame(out["components"])
    prior_used = [f"{pos} {st}" for pos, d in out["eff_use_prior"].items() for st, v in d.items() if v]
    md.append("**Efficiency models mostly do not add value over the shrunk prior.** Rolling CV picked the "
              "Marcel prior instead of LightGBM for: " + (", ".join(prior_used) or "none") + ". For those, the "
              "projection's efficiency is the baseline's, so any counting-stat edge comes from volume.\n")
    closs = cdf[cdf.skill < 0]
    if len(closs):
        md.append("Holdout components where the model is worse than the baseline: " + ", ".join(
            f"{r.position} {r.component} ({r.skill:+.3f})" for r in closs.itertuples()) + ".\n")
    cov = stats.coverage80
    md += [f"\n## Interval calibration\n",
           f"80% intervals cover {cov.mean():.1%} of holdout outcomes on average "
           f"(range {cov.min():.1%} to {cov.max():.1%} across position x stat). "
           + ("Intervals are too narrow." if cov.mean() < 0.75 else "Intervals are too wide." if cov.mean() > 0.85
              else "That is close to nominal.") + "\n",
           "\n## Components (holdout)\n",
           "Volume is per team game; efficiency rows require a minimum destination sample "
           "(50 att / 20 carries / 8 rec).\n",
           fmt_table(pd.DataFrame(out["components"]), ["position", "component", "n", "model_mae", "baseline_mae",
                                                       "skill"]),
           f"\n## \"If he starts\" volume\n",
           "On holdout players who reached the role threshold, primary volume per game MAE (starter model vs baseline):\n",
           *[f"- {pos} (n={v['n']}): {v['model_mae']:.2f} vs {v['baseline_mae']:.2f}" for pos, v in out["starter_by_pos"].items()],
           "\n## Era drift\n",
           "CFBD portal data starts with the 2021 cycle, so no pre-2021 transfers exist to compare. "
           "The split here is 2021-22 cycles vs 2023+ (the 2023 clock rule cut plays per game; 2021 also "
           "carried the COVID-shortened 2020 origin season). Primary volume component, rolling-CV "
           "out-of-fold plus holdout.\n",
           fmt_table(era_sum, ["position", "era", "n", "model_mae", "baseline_mae", "skill"]),
           "\nBy cycle:\n",
           fmt_table(eras, ["position", "cycle", "n", "model_mae", "baseline_mae", "skill"]),
           "\n## SHAP: top features (mean |SHAP|, holdout)\n"]
    for pos, t in out["shap"].items():
        for model, feats in t.items():
            md.append(f"- **{pos} {model}**: " + ", ".join(f"{k} ({v})" for k, v in feats.items()))
    md.append("\nBeeswarm plots: `reports/shap/`.\n")
    (REPORTS / "evaluation.md").write_text("\n".join(md))


if __name__ == "__main__":
    main()
