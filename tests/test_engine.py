"""Offline checks: python -m pytest tests  (or python tests/test_engine.py)."""
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.backtest import simulate, stats  # noqa: E402
from engine.config import Config  # noqa: E402
from engine.data import synthetic  # noqa: E402
from engine.patterns import prepare, detect_all, LONG  # noqa: E402


def _box_breakout_frame():
    """250 bars of uptrend, a tight 25-bar box, then a high-volume breakout."""
    n = 300
    idx = pd.bdate_range("2022-01-03", periods=n)
    close = np.concatenate([np.linspace(50, 100, 260), 100 + np.sin(np.arange(39)) * 0.8, [102.0]])
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) + 0.6
    low = np.minimum(open_, close) - 0.6
    high[-1] = close[-1] + 0.1
    vol = np.full(n, 1e6)
    vol[-1] = 3e6
    return pd.DataFrame(dict(Open=open_, High=high, Low=low, Close=close, Volume=vol), index=idx)


def test_box_breakout_detected_with_sane_levels():
    cfg = Config()
    d = prepare(_box_breakout_frame(), cfg)
    sigs = [s for s in detect_all(d, cfg) if s["idx"] == len(d) - 1]
    assert sigs, "expected a breakout on the last bar"
    s = sigs[0]
    assert s["direction"] == LONG and "TIGHT_BASE" in [s["pattern"]] + s["also"]
    assert s["sl"] < s["level"] < s["close"] < s["t1"] < s["t2"]
    h = abs(s["measured"] - s["level"])
    assert abs(s["t1"] - (s["level"] + h)) < 1e-9                # T1 = broken level + pattern height
    assert abs(s["t2"] - (s["level"] + cfg.t2_mult * h)) < 1e-9  # T2 = broken level + 1.618 x height
    assert s["sl"] >= s["level"] - 0.5 * h - 1e-9 or s["close"] - s["sl"] <= cfg.min_stop_atr * s["atr"] + 1e-9
    assert (s["t1"] - s["close"]) >= cfg.min_rr * (s["close"] - s["sl"]) - 1e-9


def test_no_lookahead_on_random_walk():
    """On pure random walks there is no edge, so gross expectancy must be ~0.
    A clearly positive number would mean the code peeks at future bars."""
    cfg = Config(cost_bps_per_side=0.0)
    trades = []
    for sym, df in synthetic([f"X{i}" for i in range(40)], bars=1200, seed=11).items():
        d = prepare(df, cfg)
        trades += simulate(d, detect_all(d, cfg), cfg, sym, "us")
    t = pd.DataFrame(trades)
    assert len(t) > 300
    assert t.r.mean() < 0.08, f"suspicious edge on random data: {t.r.mean():.3f}R"


def test_stop_checked_before_target_on_same_bar():
    cfg = Config(cost_bps_per_side=0.0)
    idx = pd.bdate_range("2024-01-01", periods=3)
    d = pd.DataFrame(dict(Open=[100, 100, 100], High=[101, 101, 120], Low=[99, 99, 80],
                          Close=[100, 100, 100], Volume=[1, 1, 1]), index=idx)
    sig = dict(idx=0, direction=LONG, sl=95.0, t1=110.0, pattern="TIGHT_BASE", score=50, vol_ratio=1, also=[],
               features={}, with_bias=True)
    t = simulate(d, [sig], Config(max_hold_bars=2, cost_bps_per_side=0), "T", "us")
    assert t and t[0]["reason"] == "STOP" and t[0]["r"] == -1.0
    assert stats(pd.DataFrame(t))["win_rate"] == 0


def _zigzag(points, n_per=8):
    """Piecewise-linear close path through the given turning points."""
    out = []
    for a, b in zip(points[:-1], points[1:]):
        out += list(np.linspace(a, b, n_per, endpoint=False))
    return np.array(out + [points[-1]])


def _frame(close, last_vol=3.0):
    n = len(close)
    idx = pd.bdate_range("2021-01-04", periods=n)
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) + 0.3
    low = np.minimum(open_, close) - 0.3
    vol = np.full(n, 1e6)
    vol[-1] = last_vol * 1e6
    return pd.DataFrame(dict(Open=open_, High=high, Low=low, Close=close, Volume=vol), index=idx)


def _last_patterns(close):
    cfg = Config()
    d = prepare(_frame(close), cfg)
    return [(s["pattern"], s["direction"], s["also"]) for s in detect_all(d, cfg) if s["idx"] == len(d) - 1]


def test_falling_wedge_breakout():
    warm = np.linspace(80, 100, 260)
    wedge = _zigzag([100, 90, 96.5, 87.5, 93, 85.5, 90, 84.5, 86.2], 9)  # falling, converging
    close = np.r_[warm, wedge, [89.0]]
    found = _last_patterns(close)
    assert any(p == "FALLING_WEDGE" and d == LONG for p, d, _ in found), found


def test_ascending_triangle_breakout():
    warm = np.linspace(70, 95, 260)
    tri = _zigzag([100, 90, 100, 93, 100, 95.5, 100, 97.5, 99.6], 9)  # flat top, rising lows
    close = np.r_[warm, tri, [102.0]]
    found = _last_patterns(close)
    assert any(p in ("ASC_TRIANGLE", "SR_LEVEL") and d == LONG for p, d, _ in found), found


def test_double_bottom_breakout():
    warm = np.linspace(130, 110, 260)
    dbl = _zigzag([110, 100, 108, 100.2, 106], 12)
    close = np.r_[warm, dbl, [110.0]]
    found = _last_patterns(close)
    assert any(p == "DBL_BOTTOM" and d == LONG for p, d, _ in found), found


def test_ledger_follows_trade_to_outcome():
    from engine import ledger
    cfg = Config(cost_bps_per_side=0.0)
    idx = pd.bdate_range("2024-01-01", periods=6)
    d = pd.DataFrame(dict(Open=[100, 101, 102, 104, 107, 111], High=[101, 102, 104, 108, 112, 113],
                          Low=[99, 100, 101, 103, 106, 109], Close=[100, 101, 103, 107, 111, 112], Volume=1.0), index=idx)
    rec = dict(id="T|1d|2024-01-01|LONG", sym="T", name="T", segment="us", sector="x", tf="1d", pattern="TRENDLINE",
               pname="Trendline break", dir="LONG", with_bias=True, above200=True, regime_ok=True, shortable=True, vol=2.0,
               rsi=60.0, score=70.0, conf=50.0, exp=0.2, date="2024-01-01", close=100.0, level=99.0, sl=97.0, t1=109.0,
               t2=112.0, risk_pct=3.0, age=0)
    led, new = ledger.add_signals(ledger.load(None), [rec], "now")
    assert new == [rec["id"]]
    led, _ = ledger.add_signals(led, [rec], "later")          # never logged twice
    assert len(led) == 1
    led, closed = ledger.update(led, {"1d": {"T": d.iloc[:3]}}, {"1d": cfg}, {"1d": "%Y-%m-%d"})
    assert led.iloc[0]["status"] == "Open" and not closed
    led, closed = ledger.update(led, {"1d": {"T": d}}, {"1d": cfg}, {"1d": "%Y-%m-%d"})
    r = led.iloc[0]
    assert r["status"] == "Target hit" and closed == [rec["id"]]
    assert r["entry"] == 101 and abs(r["r"] - (109 - 101) / 4) < 1e-9 and bool(r["t2_hit"])


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
