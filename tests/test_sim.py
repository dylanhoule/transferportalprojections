import numpy as np

from portal.features import EFF, VOLUME
from portal.models import N_SIMS, draw_tweedie, eff_variance, simulate, summarize

UNC = {"vol": {"pass_att": 3.0, "rush_car": 2.0, "rec": 1.0},
       "eff": {"cmp_rate": (0.002, 0.2), "ypa": (0.5, 60.0), "pass_td_rate": (1e-4, 0.0),
               "int_rate": (5e-5, 0.0), "ypc": (0.5, 30.0), "rush_td_rate": (1e-4, 0.0),
               "ypr": (2.0, 80.0), "rec_td_rate": (1e-3, 0.0)}}
EFF_MU = {"cmp_rate": 0.62, "ypa": 7.5, "pass_td_rate": 0.05, "int_rate": 0.025, "ypc": 4.5,
          "rush_td_rate": 0.03, "ypr": 12.0, "rec_td_rate": 0.08}


def test_shapes_and_order():
    for pos in VOLUME:
        sims = simulate(pos, {c: 10.0 for c in VOLUME[pos]}, EFF_MU, UNC)
        assert all(v.shape == (N_SIMS,) for v in sims.values())
        s = summarize(sims)
        for stat, q in s.items():
            assert q["season"][0] <= q["season"][1] <= q["season"][2], (pos, stat)
            assert np.isclose(q["per_game"][1], q["season"][1] / 12, atol=0.01)
        assert {n for n, _ in [(k, None) for k in sims]} >= set(VOLUME[pos])
        assert len(sims) == len(VOLUME[pos]) + len(EFF[pos])


def test_counts_scale_with_volume():
    lo = summarize(simulate("QB", {"pass_att": 10.0, "rush_car": 3.0}, EFF_MU, UNC))
    hi = summarize(simulate("QB", {"pass_att": 30.0, "rush_car": 3.0}, EFF_MU, UNC))
    for stat in ["pass_att", "pass_cmp", "pass_yds", "pass_td", "pass_int"]:
        assert hi[stat]["season"][1] > 2 * lo[stat]["season"][1], stat
    assert hi["pass_cmp"]["season"][1] <= hi["pass_att"]["season"][1]
    # TD/attempt ratio stays near the input rate
    assert abs(hi["pass_td"]["season"][1] / hi["pass_att"]["season"][1] - 0.05) < 0.01


def test_seeded_and_tweedie_moments():
    a = simulate("WR", {"rec": 4.0}, EFF_MU, UNC)
    b = simulate("WR", {"rec": 4.0}, EFF_MU, UNC)
    assert all(np.array_equal(a[k], b[k]) for k in a)
    x = draw_tweedie(4.0, 1.5, 200_000, np.random.default_rng(1))
    assert abs(x.mean() - 4.0) < 0.05 and abs(x.var() - 1.5 * 4.0 ** 1.5) < 0.5
    assert (draw_tweedie(0.05, 1.5, 10_000, np.random.default_rng(1)) == 0).mean() > 0.5


def test_eff_variance_recovers_components():
    rng = np.random.default_rng(0)
    n = rng.integers(20, 400, 5000).astype(float)
    resid = rng.normal(0, np.sqrt(0.4 + 50 / n))
    tau2, sigma2 = eff_variance(resid, n)
    assert abs(tau2 - 0.4) < 0.1 and abs(sigma2 - 50) < 8
