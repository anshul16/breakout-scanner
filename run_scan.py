#!/usr/bin/env python3
"""Scan for breakouts / breakdowns, update the trade log, and write the
interactive dashboard.

Two output modes
  --site DIR   a small website: DIR/index.html + DIR/data/*.json (used by GitHub Pages)
  --html FILE  one self-contained HTML file with everything embedded (used by Colab)

Only finished candles are used, so it is safe to run at any time of day.

Examples
  python run_scan.py --universe all --timeframes 4h,1d,1wk --site site --ledger state/ledger.csv
  python run_scan.py --universe india_fno,indices --html reports/scan.html
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from datetime import datetime, timezone

import pandas as pd

from engine import ledger as ledger_mod
from engine.alerts import send_digest
from engine.backtest import lookup_confidence
from engine.config import Config, TIMEFRAMES
from engine.dashboard import build_page, build_payload
from engine.pipeline import load_and_prepare, scan_symbol, regime_summary, to_record, TIME_FMT
from engine.report import DISCLAIMER
from engine.universe import resolve, SEGMENT_LABELS

SCAN_BARS = 700


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--universe", default="all")
    ap.add_argument("--timeframes", default="4h,1d,1wk")
    ap.add_argument("--source", default="yahoo", choices=["yahoo", "csv", "synthetic"])
    ap.add_argument("--csv-dir")
    ap.add_argument("--config")
    ap.add_argument("--calibration", default="state/calibration.json")
    ap.add_argument("--backtest-trades", default="state/backtest_trades.json")
    ap.add_argument("--ledger", default="state/ledger.csv", help="trade log CSV ('' to disable)")
    ap.add_argument("--site", help="write a website into this folder")
    ap.add_argument("--html", help="write one self-contained HTML file")
    ap.add_argument("--csv", help="also write the current signals as CSV")
    ap.add_argument("--site-url", default=os.getenv("SITE_URL", ""), help="public link, used in Telegram messages")
    ap.add_argument("--telegram", action="store_true")
    a = ap.parse_args()
    if not a.site and not a.html:
        a.html = os.path.join("reports", f"scan_{datetime.now():%Y-%m-%d}.html")

    base_cfg = Config.load(a.config)
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    now_s = now.strftime("%Y-%m-%d %H:%M")
    cal = json.load(open(a.calibration)) if os.path.exists(a.calibration) else None
    if not cal:
        print(f"[scan] {a.calibration} not found - run run_backtest.py to get confidence %", file=sys.stderr)

    symbols = resolve(a.universe)
    tfs = [x.strip() for x in a.timeframes.split(",") if x.strip()]
    print(f"[scan] {len(symbols)} symbols, timeframes {tfs}", file=sys.stderr)

    records, data_by_tf, cfg_by_tf, regime = [], {}, {}, []
    for tf in tfs:
        cfg = base_cfg.for_tf(tf)
        cfg_by_tf[tf] = cfg
        prepared, bench = load_and_prepare(symbols, a.source, cfg, tf, "scan", a.csv_dir)
        data_by_tf[tf] = prepared
        if tf == "1d" or not regime:
            regime = regime_summary(bench)
        keep = max(cfg.recent_bars, cfg.log_bars.get(tf, 1))
        for sym, full in prepared.items():
            d = full.iloc[-SCAN_BARS:]
            for s in scan_symbol(sym, d, cfg, tf):
                if s["idx"] < len(d) - keep:
                    continue
                conf, exp_r, n, _ = lookup_confidence(cal, s["segment"], s["pattern"], s["dir_label"], s["score"], tf)
                s.update(confidence=conf, expectancy_r=exp_r, hist_n=n)
                records.append(to_record(d, s, cfg))

    # ---- trade log -----------------------------------------------------------
    new_ids, closed_ids = [], []
    led = ledger_mod.load(a.ledger) if a.ledger else ledger_mod.pd.DataFrame(columns=ledger_mod.COLUMNS)
    if a.ledger is not None and a.ledger != "":
        loggable = [r for r in records if r["age"] < cfg_by_tf[r["tf"]].log_bars.get(r["tf"], 1)]
        led, new_ids = ledger_mod.add_signals(led, loggable, now_s)
        led, closed_ids = ledger_mod.update(led, data_by_tf, cfg_by_tf, TIME_FMT)
        ledger_mod.save(led, a.ledger)
        print(f"[ledger] {len(led)} trades logged, {len(new_ids)} new, {len(closed_ids)} closed this run", file=sys.stderr)

    # the Signals tab shows the last `recent_bars` bars per timeframe
    shown = [r for r in records if r["age"] < cfg_by_tf[r["tf"]].recent_bars]
    bt = json.load(open(a.backtest_trades)) if a.backtest_trades and os.path.exists(a.backtest_trades) else None
    counts = pd.Series([r["segment"] for r in shown]).value_counts().to_dict() if shown else {}
    meta = dict(
        updated=now_s + " UTC", universe=a.universe if len(a.universe) <= 60 else "custom list",
        symbols=len(symbols), timeframes=tfs, segments=SEGMENT_LABELS, counts=counts,
        calibrated=(cal or {}).get("_meta", {}).get("trades"), demo=a.source == "synthetic", disclaimer=DISCLAIMER,
        tv_layout=os.getenv("TV_LAYOUT", "").strip(),
        line=f"Updated {now_s} UTC · {len(symbols)} symbols · timeframes: {', '.join(TIMEFRAMES[t]['label'] for t in tfs)}"
             + (f" · confidence calibrated on {cal['_meta'].get('trades')} backtest trades" if cal and "_meta" in cal
                else " · no backtest calibration yet")
             + (" · DEMO: synthetic random data, not real prices" if a.source == "synthetic" else ""))
    latest = build_payload(shown, regime, (cal or {}).get("_pattern_stats"), base_cfg, meta)
    led_json = ledger_mod.to_json(led) if a.ledger else None

    if a.site:
        os.makedirs(os.path.join(a.site, "data"), exist_ok=True)
        with open(os.path.join(a.site, "index.html"), "w") as f:
            f.write(build_page(None))
        for name, obj in (("latest", latest), ("ledger", led_json), ("backtest", bt)):
            with open(os.path.join(a.site, "data", f"{name}.json"), "w") as f:
                json.dump(obj, f, separators=(",", ":"), default=str)
        open(os.path.join(a.site, ".nojekyll"), "w").close()
        print(f"[scan] website written to {a.site}/", file=sys.stderr)
    if a.html:
        os.makedirs(os.path.dirname(os.path.abspath(a.html)), exist_ok=True)
        with open(a.html, "w") as f:
            f.write(build_page(dict(latest=latest, ledger=led_json, backtest=bt)))
        print(f"[scan] page written to {a.html}", file=sys.stderr)
    if a.csv:
        cols = ["date", "sym", "name", "segment", "tf", "pname", "dir", "age", "close", "sl", "t1", "t2", "score", "conf"]
        pd.DataFrame(shown, columns=list(shown[0]) if shown else cols)[cols].to_csv(a.csv, index=False)

    fresh = sorted([r for r in records if r["id"] in set(new_ids) and r["age"] == 0],
                   key=lambda r: (r["conf"] or -1, r["score"]), reverse=True)
    print(f"\n{len(shown)} signals on the page; {len(fresh)} brand-new on the latest finished bar.")
    for r in fresh[:25]:
        print(f"  {r['dir']:5} {r['name'][:22]:22} {r['tf']:3} {r['pname'][:26]:26} close {r['close']:>10} "
              f"SL {r['sl']:>10} T1 {r['t1']:>10} conf {r['conf']}")
    if a.telegram:
        closed = led[led["id"].isin(closed_ids)].to_dict("records") if closed_ids else []
        send_digest(fresh, closed, f"Scan {now_s} UTC", a.site_url)


if __name__ == "__main__":
    main()
