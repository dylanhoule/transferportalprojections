"""Phase 5: baseline, LightGBM volume/efficiency models, Monte Carlo stat lines, comps.

Validation is time-based only: rolling-origin folds (train < Y, validate on Y).
"""
import logging
import pickle

import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.optimize import nnls
from sklearn.neighbors import NearestNeighbors

from portal.clean import CLEAN
from portal.features import ALL_EFF, EFF, FEATURES, MOVE_TYPES, VOLUME
from portal.ingest import CURRENT_CYCLE, ROOT

log = logging.getLogger("portal.models")
MODELS = ROOT / "data" / "models"
SEED = 42
N_SIMS = 1000
SEASON_GAMES = 12
TWEEDIE_P = 1.5
MIN_DEN = {"pass_att": 50, "rush_car": 20, "rec": 8}
K_GRID = [0, 2, 4, 8, 16, 32, 64, 128, 256, 512]
# eff stat -> (volume component it rides on, how counts are drawn)
EFF_KIND = {"cmp_rate": "binom", "ypa": "yards", "pass_td_rate": "pois", "int_rate": "pois",
            "ypc": "yards", "rush_td_rate": "pois", "ypr": "yards", "rec_td_rate": "pois"}

VOL_PARAMS = dict(objective="tweedie", tweedie_variance_power=TWEEDIE_P, learning_rate=0.03,
                  num_leaves=15, max_depth=4, min_data_in_leaf=25, lambda_l2=5.0, feature_fraction=0.8,
                  bagging_fraction=0.8, bagging_freq=1, seed=SEED, deterministic=True, verbose=-1,
                  num_threads=1)
START_PARAMS = dict(objective="binary", learning_rate=0.03, num_leaves=7, max_depth=3, min_data_in_leaf=30,
                    lambda_l2=10.0, feature_fraction=0.8, bagging_fraction=0.8, bagging_freq=1, seed=SEED,
                    deterministic=True, verbose=-1, num_threads=1)
EFF_PARAMS = dict(objective="regression", learning_rate=0.02, num_leaves=7, max_depth=3,
                  min_data_in_leaf=40, lambda_l2=20.0, feature_fraction=0.7, bagging_fraction=0.8,
                  bagging_freq=1, seed=SEED, deterministic=True, verbose=-1, num_threads=1)


# ---------- baseline (Marcel-style) ----------

def marcel(num1, den1, num2, den2, mean, k):
    """(Y-1 + 0.5*Y-2 counts + k*mean) / (Y-1 + 0.5*Y-2 sample + k). Missing seasons count as 0."""
    num = np.nan_to_num(num1) + 0.5 * np.nan_to_num(num2)
    den = np.nan_to_num(den1) + 0.5 * np.nan_to_num(den2)
    return (num + k * mean) / (den + k) if k > 0 else np.where(den > 0, num / np.maximum(den, 1e-9), mean)


def baseline_volume(df, comp, mean, k):
    return marcel(df[f"o1n_{comp}"], df["o1_team_games"].fillna(0),
                  df[f"o2n_{comp}"], df["o2n_team_games"].fillna(0), mean, k)


def baseline_eff(df, stat, mean, k):
    n, d = ALL_EFF[stat]
    return marcel(df[f"o1n_{n}"], df[f"o1n_{d}"], df[f"o2n_{n}"], df[f"o2n_{d}"], mean, k)


def eff_rows(df, stat):
    d = ALL_EFF[stat][1]
    return df[f"y_{d}"] >= MIN_DEN[d]


def pos_means(train, pos):
    vol = {c: train[f"y_{c}_pg"].mean() for c in VOLUME[pos]}
    eff = {}
    for s in EFF[pos]:
        n, d = ALL_EFF[s]
        eff[s] = train[f"y_{n}"].sum() / max(train[f"y_{d}"].sum(), 1)
    return vol, eff


# ---------- folds ----------

def folds(seasons, test_seasons):
    return [(seasons < y, seasons == y) for y in test_seasons]


def tune_k(df, cv_seasons, fn, target, mask=None):
    """Pick the shrinkage k with the lowest rolling-CV MAE."""
    best = None
    for k in K_GRID:
        errs = []
        for tr, va in folds(df.season, cv_seasons):
            m = va if mask is None else (va & mask)
            mean = fn("mean", df[tr])
            pred = fn(k, df[m], mean)
            errs.append(np.abs(pred - df.loc[m, target]).mean())
        e = float(np.mean(errs))
        if best is None or e < best[1]:
            best = (k, e)
    return best[0]


# ---------- LightGBM with rolling-CV early stopping ----------

def _xy(df, prior_col, prior):
    X = df[FEATURES].copy()
    X["move_type"] = pd.Categorical(X["move_type"], categories=MOVE_TYPES)
    X[prior_col] = prior
    return X


def fit_lgb(df, target, prior, prior_col, params, cv_seasons, weight=None):
    """Tune n_estimators by rolling CV; return final booster, OOF preds over CV seasons."""
    X = _xy(df, prior_col, prior)
    y = df[target].values
    w = None if weight is None else np.asarray(weight)
    best_iters, oof = [], pd.Series(np.nan, index=df.index)
    for tr, va in folds(df.season, cv_seasons):
        if tr.sum() < 30 or va.sum() < 5:
            continue
        dtr = lgb.Dataset(X[tr], y[tr], weight=None if w is None else w[tr])
        dva = lgb.Dataset(X[va], y[va], weight=None if w is None else w[va], reference=dtr)
        b = lgb.train(params, dtr, num_boost_round=1500, valid_sets=[dva],
                      callbacks=[lgb.early_stopping(100, verbose=False)])
        best_iters.append(b.best_iteration or 1500)
        oof[va] = b.predict(X[va], num_iteration=b.best_iteration)
    n = int(np.median(best_iters)) if best_iters else 200
    final = lgb.train(params, lgb.Dataset(X, y, weight=w), num_boost_round=max(n, 20))
    return final, oof


# ---------- uncertainty ----------

def tweedie_phi(y, mu, p=TWEEDIE_P):
    mu = np.maximum(mu, 1e-3)
    return float(np.mean((y - mu) ** 2 / mu ** p))


def eff_variance(resid, n):
    """resid^2 ~ tau2 + sigma2/n  (talent uncertainty + per-play sampling noise), nonnegative fit."""
    A = np.column_stack([np.ones_like(n), 1.0 / n])
    (tau2, sigma2), _ = nnls(A * np.sqrt(n)[:, None], resid ** 2 * np.sqrt(n))
    return float(tau2), float(sigma2)


def calibrate_phi(y, mu, phi, target=0.8, seed=SEED):
    """Scale phi so CV out-of-fold 10-90% Tweedie intervals cover `target` of outcomes.
    Raw phi comes from fold models trained on fewer cycles, which overstates final-model error."""
    rng = np.random.default_rng(seed)
    best = (1.0, 1.0)
    for m in np.arange(0.2, 1.55, 0.05):
        cov = []
        for yi, mi in zip(y, mu):
            q = np.percentile(draw_tweedie(mi, m * phi, 400, rng), [10, 90])
            cov.append(q[0] <= yi <= q[1])
        gap = abs(np.mean(cov) - target)
        if gap < best[1]:
            best = (float(m), gap)
    return best[0] * phi


def draw_tweedie(mu, phi, size, rng, p=TWEEDIE_P):
    """Compound Poisson-gamma draw with mean mu, variance phi*mu^p (exact zeros allowed)."""
    mu = max(mu, 1e-6)
    lam = mu ** (2 - p) / (phi * (2 - p))
    alpha = (2 - p) / (p - 1)
    theta = phi * (p - 1) * mu ** (p - 1)
    n = rng.poisson(lam, size)
    out = np.zeros(size)
    pos = n > 0
    out[pos] = rng.gamma(alpha * n[pos], theta)
    return out


def simulate(pos, vol_mu, eff_mu, unc, n=N_SIMS, games=SEASON_GAMES, seed=SEED):
    """Monte Carlo season line. vol_mu: per-team-game volume; eff_mu: rates.
    Returns {stat: array of season totals over `games` games}."""
    rng = np.random.default_rng(seed)
    sims = {}
    for c in VOLUME[pos]:
        sims[c] = np.round(draw_tweedie(vol_mu[c], unc["vol"][c], n, rng) * games)
    for s in EFF[pos]:
        num, den = ALL_EFF[s]
        tau2, sigma2 = unc["eff"][s]
        N = sims[den]
        talent = rng.normal(eff_mu[s], np.sqrt(tau2), n)
        kind = EFF_KIND[s]
        if kind == "yards":
            sims[num] = N * talent + rng.normal(0, 1, n) * np.sqrt(sigma2 * N)
        elif kind == "binom":
            sims[num] = rng.binomial(N.astype(int), np.clip(talent, 0, 1)).astype(float)
        else:
            sims[num] = rng.poisson(N * np.clip(talent, 0, None)).astype(float)
    return sims


def summarize(sims, games=SEASON_GAMES):
    out = {}
    for k, v in sims.items():
        q = np.percentile(v, [10, 50, 90])
        out[k] = {"season": [round(float(x), 1) for x in q],
                  "per_game": [round(float(x) / games, 2) for x in q]}
    return out


# ---------- comps ----------

COMP_COLS = {
    "QB": ["o1_pass_att_pg", "o1_rush_car_pg", "o1_ypa", "o1_pass_td_rate", "o1_int_rate", "o1_ypc"],
    "RB": ["o1_rush_car_pg", "o1_rec_pg", "o1_ypc", "o1_ypr"],
    "WR": ["o1_rec_pg", "o1_ypr", "o1_rec_td_rate"],
    "TE": ["o1_rec_pg", "o1_ypr", "o1_rec_td_rate"],
}
COMP_COMMON = ["o1_ppa_all", "o1_usage", "orig_level_num", "recruit_rating"]


def comp_matrix(df, pos, med, sd):
    cols = COMP_COLS[pos] + COMP_COMMON
    X = (df[cols].astype(float).fillna(med) - med) / sd
    dest = df["move_type"].astype(str).str.split("->").str[1]
    X["to_p4"] = (dest == "P4").astype(float) * 1.5  # move type weighs like ~1.5 sd
    return X.values


# ---------- training driver ----------

def train_position(df, pos, cv_seasons):
    d = df[df.position == pos].reset_index(drop=True)
    vol_mean, eff_mean = pos_means(d, pos)
    art = {"vol": {}, "eff": {}, "eff_use_prior": {}, "starter": {}, "k_vol": {}, "k_eff": {}, "vol_mean": vol_mean,
           "eff_mean": eff_mean, "unc": {"vol": {}, "eff": {}, "starter": {}}, "oof": {}}

    for c in VOLUME[pos]:
        tgt = f"y_{c}_pg"
        k = tune_k(d, cv_seasons, lambda kk, x, m=None: (x[tgt].mean() if kk == "mean"
                                                         else baseline_volume(x, c, m, kk)), tgt)
        art["k_vol"][c] = k
        prior = baseline_volume(d, c, vol_mean[c], k)
        booster, oof = fit_lgb(d, tgt, prior, f"prior_{c}", VOL_PARAMS, cv_seasons)
        art["vol"][c] = booster
        ok = oof.notna()
        yv, mv = d.loc[ok, tgt].values, oof[ok].values
        art["unc"]["vol"][c] = calibrate_phi(yv, mv, tweedie_phi(yv, mv))
        art["oof"][tgt] = oof
        if True:  # "if he starts": same model family fit only on role seasons (every position)
            s = d[d.y_role == 1].reset_index(drop=True)
            sb, soof = fit_lgb(s, tgt, baseline_volume(s, c, vol_mean[c], k), f"prior_{c}", VOL_PARAMS, cv_seasons)
            art["starter"][c] = sb
            ok = soof.notna()
            yv, mv = s.loc[ok, tgt].values, soof[ok].values
            art["unc"]["starter"][c] = calibrate_phi(yv, mv, tweedie_phi(yv, mv))

    # chance he wins the job (reaches the ROLE threshold), from the same features
    start, soof = fit_lgb(d, "y_role", np.zeros(len(d)), "prior_start", START_PARAMS, cv_seasons)
    art["start"] = start
    ok = soof.notna().values
    if ok.any() and 0 < d.y_role[ok].mean() < 1:
        from sklearn.metrics import roc_auc_score
        log.info("%s start model: out-of-fold AUC %.3f (n=%d, base rate %.2f)", pos,
                 roc_auc_score(d.y_role[ok], soof[ok]), ok.sum(), d.y_role.mean())
    art["oof"]["y_role"] = soof

    for st in EFF[pos]:
        tgt = f"y_{st}"
        mask = eff_rows(d, st)
        k = tune_k(d, cv_seasons,
                   lambda kk, x, m=None, st=st: (pos_means(x, pos)[1][st] if kk == "mean"
                                                  else baseline_eff(x, st, m, kk)), tgt, mask)
        art["k_eff"][st] = k
        e = d[mask].reset_index(drop=True)
        prior = baseline_eff(e, st, eff_mean[st], k)
        den = e[f"y_{ALL_EFF[st][1]}"].values
        booster, oof = fit_lgb(e, tgt, prior, f"prior_{st}", EFF_PARAMS, cv_seasons, weight=np.minimum(den, 400))
        art["eff"][st] = booster
        ok = oof.notna().values
        # model selection on CV only: keep LightGBM only if it beats the Marcel prior out of fold
        w = np.minimum(den[ok], 400)
        lgb_mae = np.average(np.abs(e[tgt].values[ok] - oof.values[ok]), weights=w)
        prior_mae = np.average(np.abs(e[tgt].values[ok] - prior[ok]), weights=w)
        use_prior = bool(prior_mae <= lgb_mae)
        art["eff_use_prior"][st] = use_prior
        pred = np.where(use_prior, prior, oof.values)
        art["unc"]["eff"][st] = eff_variance((e[tgt].values - pred)[ok], den[ok].astype(float))
        art["oof"][tgt] = oof

    # comps pool: every transfer with an observed outcome
    cols = COMP_COLS[pos] + COMP_COMMON
    med = d[cols].astype(float).median()
    sd = d[cols].astype(float).std().replace(0, 1).fillna(1)
    # two pools: past transfers who won the job and who did not, so comps can show both outcomes
    pools = {}
    for flag, n in ((True, 5), (False, 3)):
        sub = d[d.y_role == float(flag)].reset_index(drop=True)
        pools[flag] = (sub, NearestNeighbors(n_neighbors=min(n, len(sub))).fit(comp_matrix(sub, pos, med, sd)))
    art["comp"] = {"med": med, "sd": sd, "pools": pools}
    art["move_counts"] = d["move_type"].astype(str).value_counts().to_dict()
    return art


def predict_components(art, pos, X: pd.DataFrame, starter=False):
    """Vectorized: per-row volume means and efficiency means."""
    vol, eff = {}, {}
    for c in VOLUME[pos]:
        prior = baseline_volume(X, c, art["vol_mean"][c], art["k_vol"][c])
        model = art["starter"][c] if starter else art["vol"][c]
        vol[c] = model.predict(_xy(X, f"prior_{c}", prior))
    for st in EFF[pos]:
        prior = baseline_eff(X, st, art["eff_mean"][st], art["k_eff"][st])
        eff[st] = (np.asarray(prior, float) if art["eff_use_prior"][st]
                   else art["eff"][st].predict(_xy(X, f"prior_{st}", prior)))
    return vol, eff


def predict_start(art, X: pd.DataFrame):
    """P(he reaches a meaningful role) for each row."""
    return art["start"].predict(_xy(X, "prior_start", np.zeros(len(X))))


def predict_baseline(art, pos, X):
    vol = {c: baseline_volume(X, c, art["vol_mean"][c], art["k_vol"][c]) for c in VOLUME[pos]}
    eff = {st: baseline_eff(X, st, art["eff_mean"][st], art["k_eff"][st]) for st in EFF[pos]}
    return vol, eff


def train_all(df, cv_seasons):
    return {pos: train_position(df, pos, cv_seasons) for pos in VOLUME}


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    df = pd.read_parquet(CLEAN / "training.parquet")
    MODELS.mkdir(parents=True, exist_ok=True)
    seasons = sorted(df.season.unique())
    holdout = HOLDOUT
    # evaluation models: train strictly before the holdout cycle
    ev = df[df.season < holdout]
    cv = [int(s) for s in seasons if s < holdout][-3:]
    (MODELS / "eval.pkl").write_bytes(pickle.dumps({"arts": train_all(ev, cv), "holdout": holdout, "cv": cv}))
    # production models: every cycle with outcomes
    cv_prod = [int(s) for s in seasons[-3:]]
    (MODELS / "prod.pkl").write_bytes(pickle.dumps({"arts": train_all(df, cv_prod), "cv": cv_prod}))
    log.info("trained eval (holdout %d, cv %s) and prod (cv %s)", holdout, cv, cv_prod)


HOLDOUT = CURRENT_CYCLE - 2  # latest cycle whose destination season is fully played

if __name__ == "__main__":
    main()
