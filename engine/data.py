"""OHLCV loading: Yahoo Finance (default), a folder of CSVs (e.g. exported from
your broker), or synthetic data for testing the pipeline offline."""
from __future__ import annotations

import os
import sys
import time

import numpy as np
import pandas as pd

COLS = ["Open", "High", "Low", "Close", "Volume"]


def _clean(df: pd.DataFrame, intraday: bool = False) -> pd.DataFrame:
    df = df[[c for c in COLS if c in df.columns]].copy()
    if "Volume" not in df:
        df["Volume"] = 0.0
    df = df.dropna(subset=["Open", "High", "Low", "Close"])
    df = df[(df["High"] >= df["Low"]) & (df["Close"] > 0)]
    idx = pd.to_datetime(df.index)
    if idx.tz is not None:  # intraday bars are kept in UTC; daily bars keep their exchange-local date
        idx = (idx.tz_convert("UTC") if intraday else idx).tz_localize(None)
    df.index = idx if intraday else idx.normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    return df.astype(float)


def resample(df: pd.DataFrame, rule: str) -> pd.DataFrame:
    out = df.resample(rule).agg({"Open": "first", "High": "max", "Low": "min", "Close": "last", "Volume": "sum"})
    return out.dropna(subset=["Close"])


def _cache_path(cache_dir: str, sym: str) -> str:
    safe = sym.replace("^", "IDX_").replace("/", "_").replace("&", "and")
    return os.path.join(cache_dir, f"{safe}.pkl")


def load_yahoo(symbols, period, interval, cache_dir, cache_hours, batch=80):
    import yfinance as yf

    cache_dir = os.path.join(cache_dir, f"{interval}_{period}")
    os.makedirs(cache_dir, exist_ok=True)
    intraday = interval not in ("1d", "1wk", "1mo")
    out, todo = {}, []
    for s in symbols:
        p = _cache_path(cache_dir, s)
        if os.path.exists(p) and (time.time() - os.path.getmtime(p)) < cache_hours * 3600:
            out[s] = pd.read_pickle(p)
        else:
            todo.append(s)

    for i in range(0, len(todo), batch):
        chunk = todo[i:i + batch]
        print(f"[data] {interval}: downloading {i + 1}-{i + len(chunk)} of {len(todo)} ...", file=sys.stderr)
        raw = None
        for attempt in range(4):  # Yahoo rate-limits shared IPs (e.g. Colab): back off and retry
            try:
                raw = yf.download(chunk, period=period, interval=interval, auto_adjust=True,
                                  group_by="ticker", threads=True, progress=False)
                if raw is not None and not raw.dropna(how="all").empty:
                    break
            except Exception as e:
                print(f"[data] batch failed ({e}), retrying ...", file=sys.stderr)
            time.sleep(5 * (attempt + 1))
        if raw is None or raw.empty:
            print("[data] giving up on this batch", file=sys.stderr)
            continue
        for s in chunk:
            try:
                df = raw[s] if isinstance(raw.columns, pd.MultiIndex) else raw
                df = _clean(df, intraday)
            except Exception:
                continue
            if len(df) > 60:
                df.to_pickle(_cache_path(cache_dir, s))
                out[s] = df
    missing = [s for s in symbols if s not in out]
    if missing:
        print(f"[data] no data for {len(missing)} symbols (delisted/renamed?): "
              f"{', '.join(missing[:15])}{' ...' if len(missing) > 15 else ''}", file=sys.stderr)
    return out


def load_csv_dir(symbols, folder):
    """Expects <folder>/<SYMBOL>.csv with Date,Open,High,Low,Close,Volume columns."""
    out = {}
    for s in symbols:
        p = os.path.join(folder, f"{s}.csv")
        if os.path.exists(p):
            df = pd.read_csv(p)
            df.columns = [c.strip().title() for c in df.columns]
            date_col = next(c for c in df.columns if c.lower() in ("date", "datetime", "timestamp"))
            df = df.set_index(date_col)
            out[s] = _clean(df, intraday=True)
    return out


def synthetic(symbols, bars=1500, seed=7):
    """Random-walk prices with regime changes and volatility squeezes. Only for
    checking that the code runs - results on this data mean nothing."""
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=bars)
    out = {}
    for s in symbols:
        drift = rng.normal(0.0003, 0.0004)
        vol = np.abs(rng.normal(0.018, 0.004))
        regime = np.repeat(rng.choice([0.4, 1.0, 1.6], size=bars // 40 + 1), 40)[:bars]
        rets = rng.normal(drift, vol * regime)
        close = 100 * np.exp(np.cumsum(rets))
        open_ = close * np.exp(rng.normal(0, vol * 0.3, bars))
        high = np.maximum(open_, close) * np.exp(np.abs(rng.normal(0, vol * 0.5, bars)))
        low = np.minimum(open_, close) * np.exp(-np.abs(rng.normal(0, vol * 0.5, bars)))
        volume = rng.lognormal(13, 0.4, bars) * (1 + 2 * np.abs(rets) / vol)
        out[s] = pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close,
                               "Volume": volume}, index=idx)
    return out


def resample_4h(df, region, now=None):
    """Four-hour candles from hourly ones.

    Exchange sessions (India, US, Europe, Asia) are split per trading day into
    blocks of four hourly bars: NSE 09:15-13:15 and 13:15-15:30 IST, NYSE
    09:30-13:30 and 13:30-16:00 ET. 24-hour markets (crypto, commodity futures)
    use clock blocks 00-04, 04-08 ... UTC. A `slot` column records the position
    in the day, so volume is compared with the same slot on earlier days.
    The last candle is dropped while it is still forming."""
    from .universe import SESSION_CLOSE_UTC
    if df.empty:
        return df
    now = now or pd.Timestamp.utcnow().tz_localize(None)
    d = df.copy()
    if region in ("crypto", "commodities"):
        key = d.index.floor("4h")
        d["slot"] = (key.hour // 4).astype(int)
    else:
        day = d.index.normalize()
        rank = d.groupby(day).cumcount()
        d["slot"] = (rank // 4).astype(int).to_numpy()
        key = pd.Series(d.index, index=d.index).groupby([day, d["slot"].to_numpy()]).transform("first")
    g = d.groupby(key)
    out = g.agg(Open=("Open", "first"), High=("High", "max"), Low=("Low", "min"), Close=("Close", "last"),
                Volume=("Volume", "sum"), slot=("slot", "first"))
    out["n"] = g.size()
    out.index.name = None
    if len(out) and now is not None:
        last_start, last_n = out.index[-1], out["n"].iat[-1]
        if region in ("crypto", "commodities"):
            done = now >= last_start + pd.Timedelta(hours=4)
        else:
            done = last_n >= 4 or now >= last_start.normalize() + pd.Timedelta(hours=SESSION_CLOSE_UTC.get(region, 22.0))
        if not done:
            out = out.iloc[:-1]
    return out.drop(columns="n")


def drop_incomplete(df, tf, region, now=None):
    """Remove the last bar if it is still forming, so signals and the trade log
    only ever use finished candles (scheduled runs can happen mid-session)."""
    from .universe import SESSION_CLOSE_UTC
    if df.empty:
        return df
    now = now or pd.Timestamp.utcnow().tz_localize(None)
    last = df.index[-1]
    if tf in ("1h", "60m"):
        end = last + pd.Timedelta(hours=1)
    else:
        end = last.normalize() + pd.Timedelta(hours=SESSION_CLOSE_UTC.get(region, 22.0))
    return df.iloc[:-1] if now < end else df


def load(symbols, source, cfg, tf="1d", mode="scan", csv_dir=None, region_fn=None, now=None):
    from .config import TIMEFRAMES
    spec = TIMEFRAMES[tf]
    if source == "yahoo":
        period = spec["scan_period"] if mode == "scan" else spec["bt_period"]
        data = load_yahoo(symbols, period, spec["interval"], cfg.cache_dir, cfg.cache_hours)
    elif source == "csv":
        if not csv_dir:
            raise SystemExit("--csv-dir is required with --source csv")
        data = load_csv_dir(symbols, csv_dir)
    elif source == "synthetic":
        data = synthetic(symbols, bars=3000 if tf == "1wk" else 1500, seed={"1h": 3, "4h": 4, "1d": 7, "1wk": 5}[tf])
    else:
        raise SystemExit(f"unknown data source {source}")
    live = source == "yahoo" and region_fn is not None
    if live:
        base_tf = "1h" if spec["interval"] == "60m" else "1d"
        data = {s: drop_incomplete(df, base_tf, region_fn(s), now) for s, df in data.items()}
    if spec["resample"] == "4h":
        rf = region_fn or (lambda _s: "us")
        return {s: resample_4h(df, rf(s), now if live else None) for s, df in data.items()}
    if spec["resample"]:
        data = {s: resample(df, spec["resample"]) for s, df in data.items()}
        if live:
            data = {s: drop_incomplete(df, "1wk", region_fn(s), now) for s, df in data.items()}
    return data
