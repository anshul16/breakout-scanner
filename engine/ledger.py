"""Trade log: every signal the scanner publishes is recorded once, then
followed bar by bar on later runs until it hits its stop, its target or the
time limit. Rules are identical to the backtest, so live results can be
compared with history:

* entry  = open of the bar after the signal (skipped if it gaps past stop/target)
* exit   = stop-loss or Target 1, whichever is touched first (stop first if
           both in one bar); otherwise the close after `max_hold_bars`
* also tracked: whether Target 2 was reached before the stop, best / worst
  excursion (MFE / MAE) in R, and open P&L for trades still running
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

FINAL = {"Target hit", "Stopped", "Time exit", "No fill"}

COLUMNS = ["id", "sym", "name", "segment", "sector", "tf", "pattern", "pname", "dir", "with_bias", "trend_ok",
           "regime_ok", "shortable", "vol", "rsi", "score", "conf", "exp", "signal_time", "signal_close", "level",
           "sl", "t1", "t2", "risk_pct", "first_seen", "seen_age", "status", "entry_time", "entry", "exit_time",
           "exit", "exit_reason", "r", "ret_pct", "bars", "mfe_r", "mae_r", "t2_hit", "last", "last_time", "open_r", "tv_url"]


def load(path):
    if path and os.path.exists(path):
        df = pd.read_csv(path, dtype={"id": str})
        for c in COLUMNS:
            if c not in df:
                df[c] = None
        return df[COLUMNS]
    return pd.DataFrame(columns=COLUMNS)


def save(df, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    df.sort_values(["signal_time", "id"]).to_csv(path, index=False, float_format="%.6g")


def add_signals(ledger, records, now):
    known = set(ledger["id"])
    rows = []
    for r in records:
        if r["id"] in known:
            continue
        rows.append(dict(
            id=r["id"], sym=r["sym"], name=r["name"], segment=r["segment"], sector=r["sector"], tf=r["tf"],
            pattern=r["pattern"], pname=r["pname"], dir=r["dir"], with_bias=r["with_bias"],
            trend_ok=None if r["above200"] is None else (r["above200"] == (r["dir"] == "LONG")),
            regime_ok=r["regime_ok"], shortable=r["shortable"], vol=r["vol"], rsi=r["rsi"], score=r["score"],
            conf=r["conf"], exp=r["exp"], signal_time=r["date"], signal_close=r["close"], level=r["level"],
            sl=r["sl"], t1=r["t1"], t2=r["t2"], risk_pct=r["risk_pct"], first_seen=now, seen_age=r["age"],
            status="Waiting entry", tv_url=r.get("tv_url")))
    if rows:
        new = pd.DataFrame(rows, columns=COLUMNS)
        ledger = new if ledger.empty else pd.concat([ledger, new], ignore_index=True)
    return ledger, [r["id"] for r in rows]


def _evaluate(row, d, hold, cost_bps, fmt):
    """Returns the updated fields for one trade, or None if its bar isn't in the data."""
    t = pd.Timestamp(row["signal_time"])
    pos = d.index.searchsorted(t)
    if pos >= len(d) or d.index[pos] != t:
        return None
    O, H, L, C = (d[c].to_numpy() for c in ("Open", "High", "Low", "Close"))
    n, i = len(d), int(pos)
    dirn = 1 if row["dir"] == "LONG" else -1
    sl, t1, t2 = float(row["sl"]), float(row["t1"]), float(row["t2"])
    out = dict(last=float(C[-1]), last_time=d.index[-1].strftime(fmt))
    if i + 1 >= n:
        return out | dict(status="Waiting entry")
    entry = float(O[i + 1])
    if not ((sl < entry < t1) if dirn == 1 else (t1 < entry < sl)):
        return out | dict(status="No fill", entry_time=d.index[i + 1].strftime(fmt), entry=entry,
                          exit_reason="Gapped past stop or target")
    risk = abs(entry - sl)
    last = min(i + hold, n - 1)
    mfe = mae = 0.0
    exit_px = reason = None
    j = i + 1
    for j in range(i + 1, last + 1):
        fav = (H[j] - entry) if dirn == 1 else (entry - L[j])
        adv = (entry - L[j]) if dirn == 1 else (H[j] - entry)
        if dirn == 1:
            if L[j] <= sl:
                exit_px, reason = min(O[j], sl), "Stopped"
            elif H[j] >= t1:
                exit_px, reason = max(O[j], t1), "Target hit"
        else:
            if H[j] >= sl:
                exit_px, reason = max(O[j], sl), "Stopped"
            elif L[j] <= t1:
                exit_px, reason = min(O[j], t1), "Target hit"
        mae = max(mae, min(max(adv, 0), risk) / risk)  # worst move against, capped at the stop (1R)
        if reason == "Target hit":
            fav = abs(t1 - entry)
        elif reason == "Stopped":
            fav = 0.0  # stop assumed hit first within that bar
        mfe = max(mfe, max(fav, 0) / risk)  # best move in favour
        if reason:
            break
    # did price go on to Target 2 before the original stop? (information only)
    t2_hit = False
    if reason == "Target hit":
        for k in range(j, min(j + 2 * hold, n)):
            if (L[k] <= sl) if dirn == 1 else (H[k] >= sl):
                break
            if (H[k] >= t2) if dirn == 1 else (L[k] <= t2):
                t2_hit = True
                break
    base = out | dict(entry_time=d.index[i + 1].strftime(fmt), entry=entry, mfe_r=round(mfe, 2), mae_r=round(mae, 2),
                      t2_hit=t2_hit)
    if reason is None:
        if last - i < hold:  # still running
            open_r = (C[-1] - entry) / risk * dirn
            return base | dict(status="Open", open_r=round(float(open_r), 2), bars=int(n - 1 - i))
        exit_px, reason, j = C[last], "Time exit", last
    r = (exit_px - entry) / risk * dirn - (entry + exit_px) * cost_bps / 1e4 / risk
    return base | dict(status=reason, exit_time=d.index[j].strftime(fmt), exit=float(exit_px), exit_reason=reason,
                       r=round(float(r), 3), ret_pct=round(float((exit_px / entry - 1) * 100 * dirn), 3),
                       bars=int(j - i), open_r=None)


def update(ledger, data_by_tf, cfg_by_tf, time_fmt):
    """Re-evaluate every trade that isn't finished yet. Returns (ledger, ids closed in this run)."""
    closed = []
    if ledger.empty:
        return ledger, closed
    ledger = ledger.astype(object)
    for idx, row in ledger.iterrows():
        if row["status"] in FINAL:
            continue
        d = data_by_tf.get(row["tf"], {}).get(row["sym"])
        if d is None:
            continue
        cfg = cfg_by_tf[row["tf"]]
        res = _evaluate(row, d, cfg.max_hold_bars, cfg.cost_bps_per_side, time_fmt[row["tf"]])
        if res is None:
            continue
        for k, v in res.items():
            ledger.at[idx, k] = v
        if res.get("status") in FINAL:
            closed.append(row["id"])
    return ledger, closed


def to_json(ledger, max_rows=25000):
    """Column-oriented export for the dashboard: every unfinished trade plus the
    most recent finished ones (the full history stays in the CSV)."""
    df = ledger.astype(object).where(ledger.notna(), None)
    if len(df) > max_rows:
        live = df[~df["status"].isin(FINAL)]
        done = df[df["status"].isin(FINAL)].sort_values("signal_time").tail(max(max_rows - len(live), 0))
        df = pd.concat([done, live])
    return {c: df[c].tolist() for c in COLUMNS}
