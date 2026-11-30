from __future__ import annotations

import sys

import numpy as np
import pandas as pd

from . import data as data_mod
from .indicators import ema
from .patterns import prepare, detect_all, LONG, PATTERNS
from .universe import (BENCHMARK, segment_of, region_of, benchmark_of, name_of, sector_of, shortable,
                       uses_liquidity_filter, SEGMENT_LABELS, tv_symbol, tv_url)

TIME_FMT = {"1h": "%Y-%m-%d %H:%M", "4h": "%Y-%m-%d %H:%M", "1d": "%Y-%m-%d", "1wk": "%Y-%m-%d"}


def load_and_prepare(symbols, source, cfg, tf="1d", mode="scan", csv_dir=None, now=None):
    bench_syms = list(BENCHMARK.values())
    raw = data_mod.load(list(dict.fromkeys(symbols + bench_syms)), source, cfg, tf, mode, csv_dir,
                        region_fn=region_of, now=now)
    bench = {rg: raw[s]["Close"] for rg, s in BENCHMARK.items() if s in raw}
    if source == "synthetic" and raw:
        first = next(iter(raw.values()))["Close"]
        bench = {rg: first for rg in BENCHMARK}
    prepared = {}
    for s in symbols:
        if s not in raw or len(raw[s]) < 260:
            continue
        b = benchmark_of(s)
        bc = bench.get(region_of(s)) if b else None
        prepared[s] = prepare(raw[s], cfg, bc, liquidity=uses_liquidity_filter(s))
    print(f"[pipeline] {tf}: prepared {len(prepared)}/{len(symbols)} symbols", file=sys.stderr)
    return prepared, bench


def scan_symbol(sym, d, cfg, tf="1d"):
    sigs = detect_all(d, cfg)
    for s in sigs:
        s["symbol"] = sym
        s["name"] = name_of(sym)
        s["segment"] = segment_of(sym)
        s["market"] = s["segment"]
        s["sector"] = sector_of(sym)
        s["shortable"] = shortable(sym)
        s["tf"] = tf
        s["dir_label"] = "LONG" if s["direction"] == LONG else "SHORT"
        s["time"] = pd.Timestamp(s["date"]).strftime(TIME_FMT[tf])
        s["id"] = f'{sym}|{tf}|{s["time"]}|{s["dir_label"]}'
    return sigs


def trade_status(d, s):
    i, n = s["idx"], len(d)
    if i >= n - 1:
        return "New"
    H, L = d["High"].to_numpy()[i + 1:], d["Low"].to_numpy()[i + 1:]
    for h, l in zip(H, L):
        if s["direction"] == LONG:
            if l <= s["sl"]:
                return "Stopped"
            if h >= s["t1"]:
                return "T1 hit"
        else:
            if h >= s["sl"]:
                return "Stopped"
            if l <= s["t1"]:
                return "T1 hit"
    return "Active"


def _r(x, nd=5):
    return None if x is None or (isinstance(x, float) and not np.isfinite(x)) else float(f"{x:.{nd}g}")


def chart_payload(d, s, bars):
    i, n = s["idx"], len(d)
    dr = s["draw"]
    first = min([x[0] for x in dr["lines"]] + [p[0] for p in dr["points"]] + ([dr["zone"][0]] if dr["zone"] else []),
                default=i)
    lo = max(0, min(n - bars, first - 8, i - bars + 15))
    w = d.iloc[lo:]
    fmt = "%d %b %H:%M" if s["tf"] in ("1h", "4h") else "%d %b %y"
    step = max(len(w) // 6, 1)
    return dict(
        o=[_r(v) for v in w.Open], h=[_r(v) for v in w.High], l=[_r(v) for v in w.Low], c=[_r(v) for v in w.Close],
        v=[_r(v, 3) for v in w.Volume], e50=[_r(v) for v in w.ema50], e200=[_r(v) for v in w.ema200],
        ticks=[[j, w.index[j].strftime(fmt)] for j in range(0, len(w), step)],
        sig=i - lo,
        lines=[[a - lo, _r(b), c - lo, _r(e)] for a, b, c, e in dr["lines"]],
        points=[[a - lo, _r(b)] for a, b in dr["points"]],
        zone=[dr["zone"][0] - lo, dr["zone"][1] - lo, _r(dr["zone"][2]), _r(dr["zone"][3])] if dr["zone"] else None,
    )


def _drawing_points(d, s):
    """Pattern lines and pivots as dated price points, so they can be redrawn in TradingView."""
    fmt = "%d %b %Y %H:%M" if s["tf"] in ("1h", "4h") else "%d %b %Y"
    dt = lambda i: d.index[min(max(int(i), 0), len(d) - 1)].strftime(fmt)  # noqa: E731
    out = [f"Line: {dt(a)} @ {b:,.2f}  →  {dt(c)} @ {e:,.2f}" for a, b, c, e in s["draw"]["lines"]]
    if s["draw"]["points"]:
        out.append("Swing points: " + ";  ".join(f"{dt(a)} @ {b:,.2f}" for a, b in s["draw"]["points"]))
    z = s["draw"]["zone"]
    if z:
        out.append(f"Box: {dt(z[0])} → {dt(z[1])}, {z[2]:,.2f} – {z[3]:,.2f}")
    return out


def to_record(d, s, cfg):
    last = float(d["Close"].iat[-1])
    row = d.iloc[s["idx"]]
    risk = abs(s["close"] - s["sl"])
    return dict(
        id=s["id"], sym=s["symbol"], name=s["name"], sector=s["sector"], market=s["segment"], segment=s["segment"],
        shortable=bool(s["shortable"]), tf=s["tf"], pattern=s["pattern"], pname=PATTERNS[s["pattern"]]["name"],
        group=PATTERNS[s["pattern"]]["group"], dir=s["dir_label"], with_bias=bool(s["with_bias"]), also=s["also"],
        date=s["time"], age=int(len(d) - 1 - s["idx"]), status=trade_status(d, s), last=_r(last),
        move_pct=round((last / s["close"] - 1) * 100 * s["direction"], 2),
        close=_r(s["close"]), level=_r(s["level"]), sl=_r(s["sl"]), t1=_r(s["t1"]), t2=_r(s["t2"]),
        risk_pct=round(risk / s["close"] * 100, 2), rr1=s["rr1"], rr2=round(abs(s["t2"] - s["close"]) / risk, 2),
        target_basis=s["target_basis"],
        score=s["score"], features={k: round(v, 1) for k, v in s["features"].items()},
        conf=s.get("confidence"), exp=s.get("expectancy_r"), n=s.get("hist_n"),
        vol=None if s["vol_ratio"] is None else round(s["vol_ratio"], 2),
        rsi=None if s["rsi"] is None else round(s["rsi"], 1),
        above200=None if np.isnan(row["ema200"]) else bool(row["Close"] > row["ema200"]),
        regime_ok=s["regime_ok"],
        rs63=None if np.isnan(row["rs63"]) else round(float(row["rs63"]) * 100, 1),
        chart=chart_payload(d, s, cfg.chart_bars),
        tv=tv_symbol(s["symbol"]), tv_url=tv_url(s["symbol"], s["tf"]), drawing=_drawing_points(d, s),
    )


def regime_summary(bench):
    names = {"india": "Nifty 50", "us": "S&P 500", "crypto": "Bitcoin"}
    rows = []
    for rg, c in bench.items():
        c = c.dropna()
        if len(c) < 210:
            continue
        e50, e200 = ema(c, 50).iloc[-1], ema(c, 200).iloc[-1]
        last = c.iloc[-1]
        state = "Uptrend" if last > e50 > e200 else "Downtrend" if last < e50 < e200 else "Mixed"
        rows.append(dict(market=rg, name=names.get(rg, rg), benchmark=BENCHMARK[rg], close=round(float(last), 2),
                         vs_ema50=round(100 * (last / e50 - 1), 1), vs_ema200=round(100 * (last / e200 - 1), 1),
                         state=state))
    return rows


__all__ = ["load_and_prepare", "scan_symbol", "to_record", "regime_summary", "SEGMENT_LABELS"]
