#!/usr/bin/env python3
"""Backtest every pattern over history and write calibration.json, which the
daily scan uses to turn a signal score into a confidence %.

Examples
  python run_backtest.py                                        # Nifty 200 + Nasdaq 100 + indices, daily + weekly
  python run_backtest.py --universe nifty500,sp500,indices --timeframes 4h,1d,1wk
  python run_backtest.py --universe watchlist.txt
"""
from __future__ import annotations

import argparse
import os
import sys

import pandas as pd

from engine.backtest import simulate, stats, build_calibration, oos_check, bucket_of, save_json, pattern_stats, compact_trades
from engine.config import Config
from engine.pipeline import load_and_prepare, scan_symbol
from engine.report import backtest_report
from engine.universe import resolve, segment_of


def group_stats(t, cols):
    rows = []
    for key, g in t.groupby(cols):
        key = key if isinstance(key, tuple) else (key,)
        rows.append({**dict(zip(cols, key)), **stats(g)})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--universe", default="all")
    ap.add_argument("--timeframes", default="4h,1d,1wk", help="comma list of 4h,1d,1wk (1h also available)")
    ap.add_argument("--trades-json", help="also write a compact trade list for the dashboard's Performance tab")
    ap.add_argument("--source", default="yahoo", choices=["yahoo", "csv", "synthetic"])
    ap.add_argument("--csv-dir")
    ap.add_argument("--config")
    ap.add_argument("--out", default="reports")
    ap.add_argument("--calibration", default="calibration.json")
    a = ap.parse_args()

    base_cfg = Config.load(a.config)
    os.makedirs(a.out, exist_ok=True)
    symbols = resolve(a.universe)
    tfs = [x.strip() for x in a.timeframes.split(",") if x.strip()]
    print(f"[backtest] universe: {len(symbols)} symbols, timeframes: {tfs}", file=sys.stderr)

    trades = []
    for tf in tfs:
        cfg = base_cfg.for_tf(tf)
        prepared, _ = load_and_prepare(symbols, a.source, cfg, tf, "backtest", a.csv_dir)
        for n, (sym, d) in enumerate(prepared.items(), 1):
            trades += simulate(d, scan_symbol(sym, d, cfg, tf), cfg, sym, segment_of(sym), tf)
            if n % 50 == 0:
                print(f"[backtest] {tf}: {n}/{len(prepared)} symbols, {len(trades)} trades", file=sys.stderr)
    if not trades:
        raise SystemExit("No trades generated - check the universe / data source.")

    cfg = base_cfg
    t = pd.DataFrame(trades)
    t["bucket"] = t.score.apply(lambda s: bucket_of(s, cfg.score_buckets))
    t["year"] = pd.to_datetime(t.entry_date).dt.year
    t.to_csv(os.path.join(a.out, "backtest_trades.csv"), index=False)

    summary = stats(t)
    by_group = group_stats(t, ["tf", "market", "pattern", "direction"])
    by_bucket = group_stats(t, ["tf", "bucket"])
    by_year = group_stats(t, ["year"])
    oos = oos_check(t, cfg)

    cal = build_calibration(t, cfg)
    cal["_pattern_stats"] = pattern_stats(t, cfg)
    cal["_meta"] = dict(universe=a.universe, timeframes=tfs, symbols=len(symbols), source=a.source,
                        first_trade=str(t.entry_date.min()), last_trade=str(t.entry_date.max()),
                        trades=len(t), config=cfg.to_dict())
    save_json(cal, a.calibration)
    if a.trades_json:
        import json
        with open(a.trades_json, "w") as f:
            json.dump(dict(meta=cal["_meta"] | {"config": None}, cols=compact_trades(t)), f, separators=(",", ":"))

    html = backtest_report(t, summary, by_group, by_bucket, by_year, oos, cfg,
                           f"Backtest — {a.universe} — {', '.join(tfs)}")
    path = os.path.join(a.out, "backtest_report.html")
    with open(path, "w") as f:
        f.write(html)

    pd.set_option("display.width", 220)
    print("\nOVERALL:", summary)
    print("\n", by_group[["tf", "market", "pattern", "direction", "trades", "win_rate", "expectancy_r", "profit_factor"]]
          .to_string(index=False))
    print(f"\nWrote {a.calibration}, {path}, {a.out}/backtest_trades.csv")


if __name__ == "__main__":
    main()
