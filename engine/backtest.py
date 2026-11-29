"""Event-driven backtest of the signals, plus the calibration that turns a
signal's score into an honest, history-based confidence %.

Assumptions (deliberately conservative):
* signal is seen at the close; entry is the NEXT bar's open
* stop / target are fixed price levels computed at the signal close
* if a bar touches both stop and target, the STOP is assumed to hit first
* gaps through the stop fill at the open (worse than the stop)
* costs are charged on both sides
* one open trade per symbol (per timeframe) at a time
"""
from __future__ import annotations

import json
import math

import pandas as pd

from .patterns import LONG


def simulate(d, signals, cfg, symbol, market, tf="1d"):
    O, H, L, C = (d[c].to_numpy() for c in ("Open", "High", "Low", "Close"))
    n = len(d)
    busy_until = -1
    trades = []
    for s in signals:
        i = s["idx"]
        if i <= busy_until or i + 1 >= n:
            continue
        dirn, sl, tgt = s["direction"], s["sl"], s["t1"]
        entry = O[i + 1]
        if dirn == LONG and not (sl < entry < tgt):
            continue
        if dirn != LONG and not (tgt < entry < sl):
            continue
        risk = abs(entry - sl)
        last = min(i + cfg.max_hold_bars, n - 1)
        exit_px, reason, j = None, None, i + 1
        for j in range(i + 1, last + 1):
            if dirn == LONG:
                if L[j] <= sl:
                    exit_px, reason = min(O[j], sl), "STOP"
                elif H[j] >= tgt:
                    exit_px, reason = max(O[j], tgt), "TARGET"
            else:
                if H[j] >= sl:
                    exit_px, reason = max(O[j], sl), "STOP"
                elif L[j] <= tgt:
                    exit_px, reason = min(O[j], tgt), "TARGET"
            if reason:
                break
        if reason is None:
            if last - i < cfg.max_hold_bars:
                continue  # still open at the end of the data
            exit_px, reason, j = C[last], "TIME", last
        r = (exit_px - entry) / risk * dirn - (entry + exit_px) * cfg.cost_bps_per_side / 1e4 / risk
        trades.append(dict(
            symbol=symbol, market=market, tf=tf, pattern=s["pattern"],
            direction="LONG" if dirn == LONG else "SHORT", with_bias=bool(s["with_bias"]),
            trend_ok=s.get("trend_ok"), regime_ok=s.get("regime_ok"),
            signal_date=d.index[i], entry_date=d.index[i + 1], exit_date=d.index[j], bars=int(j - i),
            entry=float(entry), stop=float(sl), target=float(tgt), exit=float(exit_px), reason=reason,
            r=float(r), win=bool(r > 0), score=float(s["score"]), risk_pct=float(risk / entry * 100),
            vol_ratio=s["vol_ratio"], also="+".join(s["also"]),
            **{f"f_{k}": v for k, v in s["features"].items()},
        ))
        busy_until = j
    return trades


def stats(t: pd.DataFrame) -> dict:
    if t.empty:
        return dict(trades=0)
    wins, losses = t[t.r > 0], t[t.r <= 0]
    eq = t.sort_values("exit_date").r.cumsum()
    dd = (eq - eq.cummax()).min()
    pf = wins.r.sum() / abs(losses.r.sum()) if len(losses) and losses.r.sum() != 0 else float("inf")
    return dict(
        trades=int(len(t)), win_rate=round(100 * len(wins) / len(t), 1),
        target_hit_rate=round(100 * (t.reason == "TARGET").mean(), 1),
        avg_win_r=round(wins.r.mean(), 2) if len(wins) else 0.0,
        avg_loss_r=round(losses.r.mean(), 2) if len(losses) else 0.0,
        expectancy_r=round(t.r.mean(), 3),
        profit_factor=round(pf, 2) if math.isfinite(pf) else None,
        total_r=round(t.r.sum(), 1), max_drawdown_r=round(float(dd), 1), avg_bars=round(t.bars.mean(), 1),
    )


def bucket_of(score, edges):
    for lo, hi in zip(edges[:-1], edges[1:]):
        if lo <= score < hi:
            return f"{lo}-{hi - 1 if hi == 101 else hi}"
    return f"{edges[-2]}-100"


# calibration hierarchy, coarse -> fine. Each level is shrunk toward its parent.
LEVELS = [("pattern", "direction"), ("tf", "pattern", "direction"), ("tf", "market", "pattern", "direction"),
          ("tf", "market", "pattern", "direction", "bucket")]


def _key(vals):
    return "|".join(str(v) for v in vals)


def build_calibration(t, cfg):
    m = cfg.shrink_strength
    t = t.assign(bucket=t.score.apply(lambda s: bucket_of(s, cfg.score_buckets)))
    cal = {"_global": dict(n=int(len(t)), win_rate=float(t.win.mean()), expectancy_r=float(t.r.mean())),
           "_buckets": cfg.score_buckets}
    for lvl_i, cols in enumerate(LEVELS):
        for vals, g in t.groupby(list(cols)):
            vals = vals if isinstance(vals, tuple) else (vals,)
            named = dict(zip(cols, vals))
            parent = cal["_global"] if lvl_i == 0 else \
                cal.get(_key([named[c] for c in LEVELS[lvl_i - 1]]), cal["_global"])
            n = len(g)
            cal[_key(vals)] = dict(n=int(n),
                                   win_rate=float((g.win.sum() + m * parent["win_rate"]) / (n + m)),
                                   expectancy_r=float((g.r.sum() + m * parent["expectancy_r"]) / (n + m)),
                                   raw_win_rate=float(g.win.mean()))
    return cal


def lookup_confidence(cal, market, pattern, direction, score, tf="1d"):
    """Returns (confidence %, expectancy R, sample size, key used) or Nones."""
    if not cal:
        return None, None, None, None
    b = bucket_of(score, cal.get("_buckets", [0, 40, 55, 70, 101]))
    for vals in ((tf, market, pattern, direction, b), (tf, market, pattern, direction), (tf, pattern, direction),
                 (pattern, direction)):
        k = _key(vals)
        if k in cal:
            c = cal[k]
            return round(100 * c["win_rate"], 1), round(c["expectancy_r"], 2), c["n"], k
    return None, None, None, None


def split_oos(t, cfg):
    cut = t.entry_date.quantile(1 - cfg.oos_fraction)
    return t[t.entry_date < cut], t[t.entry_date >= cut], cut


def oos_check(t, cfg):
    """Calibrate on the older part of history, then see how predicted win rates
    held up on the unseen recent part. This is the number to trust."""
    rows = []
    cut_any = None
    for tf, g in t.groupby("tf"):
        ins, oos, cut = split_oos(g, cfg)
        cut_any = cut
        if ins.empty or oos.empty:
            continue
        cal = build_calibration(ins, cfg)
        pred = oos.apply(lambda r: lookup_confidence(cal, r.market, r.pattern, r.direction, r.score, r.tf)[0], axis=1)
        oos = oos.assign(predicted=pred, bucket=oos.score.apply(lambda s: bucket_of(s, cfg.score_buckets)))
        for (pat, dr, b), gg in oos.groupby(["pattern", "direction", "bucket"]):
            rows.append(dict(tf=tf, pattern=pat, direction=dr, score_bucket=b, oos_trades=len(gg),
                             predicted_win_rate=round(gg.predicted.mean(), 1),
                             actual_win_rate=round(100 * gg.win.mean(), 1),
                             actual_expectancy_r=round(gg.r.mean(), 3)))
    out = pd.DataFrame(rows)
    out.attrs["cut"] = str(pd.Timestamp(cut_any).date()) if cut_any is not None else ""
    return out


def pattern_stats(t, cfg):
    """One row per timeframe/pattern/direction: full-history and out-of-sample results."""
    rows = []
    for tf, g in t.groupby("tf"):
        _, oos, _ = split_oos(g, cfg)
        for (pat, dr), gg in g.groupby(["pattern", "direction"]):
            o = oos[(oos.pattern == pat) & (oos.direction == dr)]
            rows.append(dict(tf=tf, pattern=pat, direction=dr, trades=int(len(gg)),
                             win_rate=round(100 * gg.win.mean(), 1), expectancy_r=round(gg.r.mean(), 3),
                             profit_factor=stats(gg)["profit_factor"], oos_trades=int(len(o)),
                             oos_win_rate=round(100 * o.win.mean(), 1) if len(o) else None,
                             oos_expectancy_r=round(o.r.mean(), 3) if len(o) else None))
    return rows


def compact_trades(t, limit=50000):
    """Column-oriented, rounded export of backtest trades for the Performance tab."""
    t = t.sort_values("entry_date").tail(limit)
    fmt = lambda x: pd.Timestamp(x).strftime("%Y-%m-%d %H:%M")  # noqa: E731
    cols = dict(seg=t.market.tolist(), tf=t.tf.tolist(), pat=t.pattern.tolist(), dir=t.direction.tolist(),
                sym=t.symbol.tolist(), et=[fmt(x) for x in t.entry_date], xt=[fmt(x) for x in t.exit_date],
                r=[round(x, 3) for x in t.r], ret=[round(x, 3) for x in (t.exit / t.entry - 1) * 100 *
                                                   t.direction.map({"LONG": 1, "SHORT": -1})],
                why=t.reason.map({"TARGET": "T", "STOP": "S", "TIME": "X"}).tolist(), sc=[round(x) for x in t.score], bars=t.bars.tolist(),
                bias=[int(x) for x in t.with_bias],
                trend=[None if x is None or x != x else int(x) for x in t.trend_ok],
                reg=[None if x is None or x != x else int(x) for x in t.regime_ok],
                vol=[None if x is None or x != x else round(x, 2) for x in t.vol_ratio])
    return cols


def save_json(obj, path):
    import os
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w") as f:
        json.dump(obj, f, indent=1, default=str)
