"""All tunable parameters in one place.

Change values here (or pass a JSON file with --config) rather than editing the
pattern code. Every time you change a parameter, RE-RUN THE BACKTEST so that the
confidence numbers in the daily scan stay honest.
"""
from __future__ import annotations

import copy
import json
from dataclasses import dataclass, field, asdict

# Timeframes: how data is fetched and which settings change per timeframe.
TIMEFRAMES = {
    "1h":  dict(label="Hourly", interval="60m", scan_period="180d", bt_period="729d", resample=None),
    "4h":  dict(label="4-hour", interval="60m", scan_period="420d", bt_period="729d", resample="4h"),
    "1d":  dict(label="Daily", interval="1d", scan_period="3y", bt_period="6y", resample=None),
    "1wk": dict(label="Weekly", interval="1d", scan_period="10y", bt_period="15y", resample="W-FRI"),
}

TF_OVERRIDES = {
    "1h": dict(hl52_lookback=0, max_hold_bars=35, min_avg_turnover=3e6, tl_lookback=200,
               pattern_max_bars=200, box_lookback=28, vol_avg_period=70, flag_max_bars=35, pole_bars=20),
    "4h": dict(hl52_lookback=0, max_hold_bars=30, min_avg_turnover=1e7, vol_avg_period=40),
    "1d": dict(),
    "1wk": dict(hl52_lookback=52, max_hold_bars=12, min_avg_turnover=1e8, tl_lookback=120,
                pattern_max_bars=120, box_lookback=10, vol_avg_period=20, pattern_min_bars=12,
                pattern_max_age=20, dbl_max_gap=80, flag_max_bars=15, pole_bars=8),
}


@dataclass
class Config:
    # ---- data -------------------------------------------------------------
    cache_dir: str = "data_cache"
    cache_hours: float = 10.0

    # ---- shared filters -------------------------------------------------
    min_price: float = 20.0             # ignore penny stocks (local currency)
    min_avg_turnover: float = 2e7       # avg (price*volume) per bar; ~2 Cr INR / $20M a day. 0 = off
    atr_period: int = 14
    vol_avg_period: int = 50
    breakout_buffer: float = 0.002      # close must clear the line by 0.2 %

    # ---- swing pivots (used by every line-based pattern) -----------------
    pivot_k: int = 5                    # a swing high is the highest high of k bars either side

    # ---- tight base (volatility contraction box) -------------------------
    box_lookback: int = 20
    box_max_width_atr: float = 7.0
    box_min_width_atr: float = 1.5
    box_vol_ratio: float = 1.5
    min_close_location: float = 0.55

    # ---- 52-week high / low ----------------------------------------------
    hl52_lookback: int = 252            # 0 disables the pattern
    hl52_vol_ratio: float = 1.3

    # ---- single trendline ------------------------------------------------
    tl_lookback: int = 150
    tl_min_gap: int = 10
    tl_min_age: int = 3
    tl_tolerance: float = 0.005         # closes may poke 0.5 % through a line without breaking it
    tl_vol_ratio: float = 1.3

    # ---- two-line patterns: triangles, wedges, rectangles, channels, flags
    pattern_vol_ratio: float = 1.3
    pattern_min_bars: int = 15
    pattern_max_bars: int = 150
    pattern_min_gap: int = 5            # bars between two pivots on the same line
    pattern_max_age: int = 40           # pattern expires this many bars after its last pivot
    flat_atr: float = 1.0               # a line is "flat" if it moves < 1 ATR over the pattern
    converge_ratio: float = 0.7         # end width / start width below this = converging
    expand_ratio: float = 1.4           # above this = broadening
    flag_max_bars: int = 25
    pole_bars: int = 15
    pole_atr: float = 4.0               # the flagpole must be at least 4 ATR

    # ---- double top / bottom, head & shoulders ---------------------------
    dbl_min_gap: int = 10
    dbl_max_gap: int = 120
    dbl_tol_atr: float = 0.75           # the two tops/bottoms within 0.75 ATR of each other
    dbl_min_depth_atr: float = 2.0      # neckline at least 2 ATR from the tops/bottoms
    hs_head_atr: float = 0.5            # head at least 0.5 ATR beyond both shoulders
    hs_shoulder_tol_atr: float = 1.5

    # ---- horizontal support / resistance ----------------------------------
    sr_tol_atr: float = 0.5
    sr_min_touches: int = 3

    # ---- trade levels ------------------------------------------------------
    stop_buffer_atr: float = 0.1
    max_stop_atr: float = 2.5
    min_stop_atr: float = 0.75
    target_mode: str = "pattern"        # "pattern" = measured move from the pattern; "r" = fixed R multiples
    t1_mult: float = 1.0                # T1 = broken level + 1.0 x pattern height
    t2_mult: float = 1.618              # T2 = broken level + 1.618 x pattern height
    flag_t1_frac: float = 0.5           # flags/pennants: T1 = half the pole, T2 = the full pole
    stop_pattern_frac: float = 0.5      # stop never more than half the pattern height back inside it
    min_rr: float = 1.0                 # skip signals whose T1 is closer than 1 x risk
    target_r: float = 2.0               # fallback (no pattern height, or target_mode "r")
    max_hold_bars: int = 20

    # ---- backtest ----------------------------------------------------------
    cost_bps_per_side: float = 10.0
    oos_fraction: float = 0.30
    score_buckets: list = field(default_factory=lambda: [0, 40, 55, 70, 101])
    shrink_strength: float = 25.0

    # ---- live scan --------------------------------------------------------
    recent_bars: int = 10               # dashboard keeps signals from the last N bars (filter by age)
    log_bars: dict = field(default_factory=lambda: {"1h": 30, "4h": 12, "1d": 5, "1wk": 2})  # trade log picks up signals this fresh
    min_score: float = 0.0
    chart_bars: int = 130

    @classmethod
    def load(cls, path: str | None) -> "Config":
        cfg = cls()
        if path:
            with open(path) as f:
                for k, v in json.load(f).items():
                    if not hasattr(cfg, k):
                        raise KeyError(f"Unknown config key: {k}")
                    setattr(cfg, k, v)
        return cfg

    def for_tf(self, tf: str) -> "Config":
        c = copy.deepcopy(self)
        for k, v in TF_OVERRIDES.get(tf, {}).items():
            setattr(c, k, v)
        return c

    def to_dict(self) -> dict:
        return asdict(self)
