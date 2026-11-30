"""Pattern detection. Every rule uses only data available at the close of the
signal bar (no look-ahead): swing pivots only count once `pivot_k` later bars
have confirmed them. The same code drives the live scan and the backtest.

Each detector returns raw signals; `detect_all` de-duplicates them (one label
per bar and direction, the others listed as "also"), sets stop/targets and
scores them.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .indicators import atr, ema, rsi

LONG, SHORT = 1, -1

# --------------------------------------------------------------------------
# Pattern catalogue - single source of truth for names, grouping, bias and
# the plain-English rules shown on the dashboard's "How it works" tab.
# bias: +1 normally bullish, -1 normally bearish, 0 either way
# --------------------------------------------------------------------------
PATTERNS = {
    "IHS": dict(name="Inverse head & shoulders", group="Reversal", bias=1,
                rule="Three swing lows, the middle (head) at least 0.5 ATR below both shoulders, shoulders within 1.5 ATR "
                     "of each other. Neckline drawn through the two swing highs between them. Signal: first close above "
                     "the neckline. Target: neckline + head depth."),
    "HS": dict(name="Head & shoulders", group="Reversal", bias=-1,
               rule="Mirror of the inverse version: three swing highs with the middle highest, neckline through the two "
                    "swing lows between them. Signal: first close below the neckline."),
    "DBL_BOTTOM": dict(name="Double bottom", group="Reversal", bias=1,
                       rule="Two swing lows 10–120 bars apart within 0.75 ATR of each other, with a peak (neckline) at "
                            "least 2 ATR above them. Signal: first close above the neckline. Target: neckline + depth."),
    "DBL_TOP": dict(name="Double top", group="Reversal", bias=-1,
                    rule="Two swing highs within 0.75 ATR of each other with a trough at least 2 ATR below. Signal: "
                         "first close below the trough (neckline)."),
    "BULL_FLAG": dict(name="Bull flag", group="Continuation", bias=1,
                      rule="A sharp rise of at least 4 ATR (the pole), then a short (≤25 bars) flat or down-sloping "
                           "channel/wedge. Signal: close above the flag's upper line. Targets: half the pole (T1) and the full pole (T2) from the break."),
    "BEAR_FLAG": dict(name="Bear flag", group="Continuation", bias=-1,
                      rule="A sharp fall of at least 4 ATR, then a short flat or up-sloping channel. Signal: close below "
                           "the flag's lower line."),
    "PENNANT": dict(name="Pennant", group="Continuation", bias=0,
                    rule="A short symmetrical triangle right after a 4+ ATR pole. Expected to break in the pole's "
                         "direction (that is what 'with-bias' checks)."),
    "FALLING_WEDGE": dict(name="Falling wedge", group="Triangles & wedges", bias=1,
                          rule="Both lines slope down and converge (end width < 70 % of start width). Usually resolves "
                               "upward. Signal: close above the upper line."),
    "RISING_WEDGE": dict(name="Rising wedge", group="Triangles & wedges", bias=-1,
                         rule="Both lines slope up and converge. Usually resolves downward. Signal: close below the lower line."),
    "ASC_TRIANGLE": dict(name="Ascending triangle", group="Triangles & wedges", bias=1,
                         rule="Flat resistance (moves < 1 ATR across the pattern) and rising support, converging. "
                              "Signal: close above resistance (bullish) or below support (failed pattern)."),
    "DESC_TRIANGLE": dict(name="Descending triangle", group="Triangles & wedges", bias=-1,
                          rule="Falling resistance and flat support, converging. Signal: close below support (bearish) "
                               "or above resistance."),
    "SYM_TRIANGLE": dict(name="Symmetrical triangle", group="Triangles & wedges", bias=0,
                         rule="Falling resistance and rising support, converging. Neutral – trade the side that breaks."),
    "RECTANGLE": dict(name="Rectangle / range", group="Channels & ranges", bias=0,
                      rule="Flat resistance and flat support (both move < 1 ATR), roughly parallel. Signal: close "
                           "outside the range. Target: range height projected."),
    "ASC_CHANNEL": dict(name="Ascending channel", group="Channels & ranges", bias=0,
                        rule="Two parallel rising lines. A close above the top line is an acceleration breakout; a close "
                             "below the bottom line is a trend-break breakdown."),
    "DESC_CHANNEL": dict(name="Descending channel", group="Channels & ranges", bias=0,
                         rule="Two parallel falling lines. A close above the top line ends the downtrend (breakout); below "
                              "the bottom line is an acceleration breakdown."),
    "BROADENING": dict(name="Broadening formation", group="Channels & ranges", bias=0,
                       rule="Upper line rising and lower line falling (widening by > 40 %). Volatile – trade the break."),
    "SR_LEVEL": dict(name="Horizontal S/R (3+ touches)", group="Levels & lines", bias=0,
                     rule="At least 3 swing highs (or lows) within 0.5 ATR of one price, with no close beyond it since the "
                          "first touch. Signal: first close through that level."),
    "TIGHT_BASE": dict(name="Tight base / consolidation", group="Levels & lines", bias=0,
                       rule="The last 20 bars sit in a box 1.5–7 ATR tall (volatility contraction). Signal: close outside "
                            "the box on 1.5× volume, closing in the outer 45 % of the day's range."),
    "TRENDLINE": dict(name="Trendline break", group="Levels & lines", bias=0,
                      rule="A falling resistance line through the last two lower swing highs (or rising support through two "
                           "higher swing lows) that price has respected. Signal: first close through it."),
    "HL52": dict(name="52-week high / low", group="Levels & lines", bias=0,
                 rule="First close above the highest high (or below the lowest low) of the last 52 weeks on 1.3× volume. "
                      "Target: the height of the base of the last 20 bars, projected from the break."),
}
PRIORITY = list(PATTERNS)  # order above = which label wins when several fire on the same bar


def prepare(df: pd.DataFrame, cfg, bench_close: pd.Series | None = None, liquidity: bool = True) -> pd.DataFrame:
    d = df.copy()
    c = d["Close"]
    d["atr"] = atr(d, cfg.atr_period)
    d["ema20"], d["ema50"], d["ema200"] = ema(c, 20), ema(c, 50), ema(c, 200)
    d["rsi"] = rsi(c, 14)
    has_vol = d["Volume"].tail(250).median() > 0
    d.attrs["has_volume"] = bool(has_vol)
    if has_vol:
        if "slot" in d:  # intraday candles: compare with the same time-of-day slot on earlier days
            per_slot = max(cfg.vol_avg_period // max(d["slot"].nunique(), 1), 10)
            vavg = d.groupby("slot")["Volume"].transform(lambda v: v.rolling(per_slot).mean().shift(1))
        else:
            vavg = d["Volume"].rolling(cfg.vol_avg_period).mean().shift(1)
        d["vol_ratio"] = d["Volume"] / vavg.replace(0, np.nan)
        d["turnover"] = (c * d["Volume"]).rolling(cfg.vol_avg_period).mean() if liquidity else np.inf
    else:  # indices on Yahoo often carry no volume
        d["vol_ratio"] = np.nan
        d["turnover"] = np.inf
    rng = (d["High"] - d["Low"]).replace(0, np.nan)
    d["clv"] = ((c - d["Low"]) / rng).fillna(0.5)
    d["ret63"] = c.pct_change(63)
    if bench_close is not None and len(bench_close):
        b = bench_close.reindex(d.index).ffill()
        eb = ema(b, 200)
        d["rs63"] = d["ret63"] - b.pct_change(63)
        d["bench_up"] = (b > eb).astype(float).where(eb.notna())
    else:
        d["rs63"] = np.nan
        d["bench_up"] = np.nan
    return d


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _liquid(d, cfg):
    return ((d["Close"] >= cfg.min_price) & (d["turnover"] >= cfg.min_avg_turnover)).to_numpy()


def _vol_ok(d, thresh):
    vr = d["vol_ratio"]
    if not d.attrs.get("has_volume", True):
        return np.ones(len(d), dtype=bool)
    return (vr >= thresh).fillna(False).to_numpy()


def _pivots(x: np.ndarray, k: int, highs: bool) -> np.ndarray:
    s = pd.Series(x)
    w = s.rolling(2 * k + 1, center=True)
    ext = w.max() if highs else w.min()
    raw = np.flatnonzero((s == ext).to_numpy() & ext.notna().to_numpy())
    keep = []  # equal highs/lows on neighbouring bars are one swing point, not two
    for p in raw:
        if not keep or p - keep[-1] > k:
            keep.append(p)
    return np.array(keep, dtype=int)


class _PivotFeed:
    """Releases each pivot only once it is confirmed (k bars later)."""

    def __init__(self, piv, k):
        self.piv, self.k, self.i, self.conf = piv, k, 0, []

    def update(self, t):
        new = False
        while self.i < len(self.piv) and self.piv[self.i] + self.k < t:
            self.conf.append(int(self.piv[self.i]))
            self.i += 1
            new = True
        return new


def _arrays(d):
    return (d["High"].to_numpy(), d["Low"].to_numpy(), d["Close"].to_numpy(), d["atr"].to_numpy())


def _sig(t, pattern, direction, level, struct, measured, structure, lines=(), points=(), zone=None, bias=None):
    return dict(idx=int(t), pattern=pattern, direction=direction, level=float(level), struct_stop=float(struct),
                measured=None if measured is None else float(measured), structure=float(structure),
                bias=PATTERNS[pattern]["bias"] if bias is None else bias,
                draw=dict(lines=[[int(a), float(b), int(c), float(e)] for a, b, c, e in lines],
                          points=[[int(a), float(b)] for a, b in points], zone=zone))


def _recent_extreme(H, L, t, x0, direction, n=5):
    lo = max(x0, t - n)
    return L[lo:t + 1].min() if direction == LONG else H[lo:t + 1].max()


# --------------------------------------------------------------------------
# 1. two-line patterns: triangles, wedges, rectangles, channels, flags, pennants
# --------------------------------------------------------------------------
def _classify(gu, gl, ratio, cfg):
    if ratio > cfg.expand_ratio:
        return "BROADENING" if gu >= 0 >= gl and (gu, gl) != (0, 0) else None
    if ratio < cfg.converge_ratio:
        return {(0, 1): "ASC_TRIANGLE", (-1, 0): "DESC_TRIANGLE", (-1, 1): "SYM_TRIANGLE",
                (-1, -1): "FALLING_WEDGE", (1, 1): "RISING_WEDGE"}.get((gu, gl))
    return {(0, 0): "RECTANGLE", (1, 1): "ASC_CHANNEL", (-1, -1): "DESC_CHANNEL"}.get((gu, gl))


def _geom_state(cH, cL, t, H, L, C, A, cfg):
    if len(cH) < 2 or len(cL) < 2:
        return None
    h1, h2, l1, l2 = cH[-2], cH[-1], cL[-2], cL[-1]
    if h2 - h1 < cfg.pattern_min_gap or l2 - l1 < cfg.pattern_min_gap:
        return None
    x0 = min(h1, l1)
    span = t - x0
    a = A[t - 1]
    if span < cfg.pattern_min_bars or span > cfg.pattern_max_bars or not a > 0:
        return None
    su, sl = (H[h2] - H[h1]) / (h2 - h1), (L[l2] - L[l1]) / (l2 - l1)
    xs = np.arange(x0, t)
    up, lo = H[h1] + su * (xs - h1), L[l1] + sl * (xs - l1)
    tol = cfg.tl_tolerance
    if np.any(C[x0:t] > up * (1 + tol)) or np.any(C[x0:t] < lo * (1 - tol)):
        return None
    U = lambda x: H[h1] + su * (x - h1)  # noqa: E731
    Lo = lambda x: L[l1] + sl * (x - l1)  # noqa: E731
    w0, wt = U(x0) - Lo(x0), U(t) - Lo(t)
    if w0 <= 0 or wt < 0.5 * a:
        return None
    g = lambda v: 0 if abs(v) < cfg.flat_atr else (1 if v > 0 else -1)  # noqa: E731
    gu, gl = g(su * span / a), g(sl * span / a)
    kind = _classify(gu, gl, wt / w0, cfg)
    if kind is None:
        return None
    bias, height = None, w0
    if span <= cfg.flag_max_bars and x0 >= cfg.pole_bars:
        pole = C[x0] - C[x0 - cfg.pole_bars]
        if pole >= cfg.pole_atr * a and kind in ("DESC_CHANNEL", "FALLING_WEDGE", "RECTANGLE"):
            kind, height = "BULL_FLAG", pole
        elif pole <= -cfg.pole_atr * a and kind in ("ASC_CHANNEL", "RISING_WEDGE", "RECTANGLE"):
            kind, height = "BEAR_FLAG", -pole
        elif abs(pole) >= cfg.pole_atr * a and kind == "SYM_TRIANGLE":
            kind, height, bias = "PENNANT", abs(pole), int(np.sign(pole))
    touches = sum(abs(H[p] - U(p)) <= 0.35 * a for p in cH if p >= x0) + \
        sum(abs(L[p] - Lo(p)) <= 0.35 * a for p in cL if p >= x0)
    structure = float(np.clip((touches - 4) * 2.5 + span / cfg.pattern_max_bars * 5 + 2.5, 0, 10))
    return dict(kind=kind, x0=x0, h1=h1, l1=l1, U=U, L=Lo, height=height, last=max(h2, l2), bias=bias, structure=structure)


def detect_geometric(d, cfg):
    H, L, C, A = _arrays(d)
    n, k = len(d), cfg.pivot_k
    fh, fl = _PivotFeed(_pivots(H, k, True), k), _PivotFeed(_pivots(L, k, False), k)
    liquid, vok = _liquid(d, cfg), _vol_ok(d, cfg.pattern_vol_ratio)
    tol, buf = cfg.tl_tolerance, cfg.breakout_buffer
    out, st = [], None
    for t in range(2 * k + 2, n):
        if fh.update(t) | fl.update(t):
            st = _geom_state(fh.conf, fl.conf, t, H, L, C, A, cfg)
        if st is None:
            continue
        if t - st["last"] > cfg.pattern_max_age:
            st = None
            continue
        u, lo, up, lp = st["U"](t), st["L"](t), st["U"](t - 1), st["L"](t - 1)
        if C[t] > u * (1 + buf) and C[t - 1] <= up * (1 + tol):
            dirn = LONG
        elif C[t] < lo * (1 - buf) and C[t - 1] >= lp * (1 - tol):
            dirn = SHORT
        elif C[t] > u * (1 + tol) or C[t] < lo * (1 - tol):
            st = None
            continue
        else:
            continue
        if liquid[t] and vok[t] and A[t] > 0:
            x0 = st["x0"]
            level = u if dirn == LONG else lo
            measured = level + dirn * st["height"]
            out.append(_sig(t, st["kind"], dirn, level, _recent_extreme(H, L, t, x0, dirn), measured,
                            st["structure"], lines=[(st["h1"], st["U"](st["h1"]), t, u), (st["l1"], st["L"](st["l1"]), t, lo)],
                            bias=st["bias"]))
        st = None
    return out


# --------------------------------------------------------------------------
# 2. double top / bottom
# --------------------------------------------------------------------------
def detect_double(d, cfg):
    H, L, C, A = _arrays(d)
    n, k = len(d), cfg.pivot_k
    liquid, vok = _liquid(d, cfg), _vol_ok(d, cfg.pattern_vol_ratio)
    tol, buf = cfg.tl_tolerance, cfg.breakout_buffer
    out = []
    for dirn, P, code in ((LONG, L, "DBL_BOTTOM"), (SHORT, H, "DBL_TOP")):
        feed = _PivotFeed(_pivots(P, k, dirn == SHORT), k)
        st = None
        for t in range(2 * k + 2, n):
            if feed.update(t) and len(feed.conf) >= 2:
                a_, b_ = feed.conf[-2], feed.conf[-1]
                atr_b = A[b_]
                st = None
                if cfg.dbl_min_gap <= b_ - a_ <= cfg.dbl_max_gap and atr_b > 0 \
                        and abs(P[a_] - P[b_]) <= cfg.dbl_tol_atr * atr_b:
                    if dirn == LONG:
                        neck, floor = H[a_:b_ + 1].max(), min(L[a_], L[b_])
                        depth = neck - floor
                        ok = depth >= cfg.dbl_min_depth_atr * atr_b and C[b_:t].max() <= neck * (1 + tol) \
                            and C[b_:t].min() >= floor * (1 - tol)
                    else:
                        neck, floor = L[a_:b_ + 1].min(), max(H[a_], H[b_])
                        depth = floor - neck
                        ok = depth >= cfg.dbl_min_depth_atr * atr_b and C[b_:t].min() >= neck * (1 - tol) \
                            and C[b_:t].max() <= floor * (1 + tol)
                    if ok:
                        st = dict(a=a_, b=b_, neck=neck, floor=floor, depth=depth)
            if st is None:
                continue
            if t - st["b"] > cfg.pattern_max_age:
                st = None
                continue
            neck, floor = st["neck"], st["floor"]
            broke = C[t] > neck * (1 + buf) and C[t - 1] <= neck * (1 + tol) if dirn == LONG \
                else C[t] < neck * (1 - buf) and C[t - 1] >= neck * (1 - tol)
            failed = C[t] < floor * (1 - tol) if dirn == LONG else C[t] > floor * (1 + tol)
            if broke:
                if liquid[t] and vok[t] and A[t] > 0:
                    out.append(_sig(t, code, dirn, neck, _recent_extreme(H, L, t, st["b"], dirn),
                                    neck + dirn * st["depth"], 7.0,
                                    lines=[(st["a"], neck, t, neck)],
                                    points=[(st["a"], P[st["a"]]), (st["b"], P[st["b"]])]))
                st = None
            elif failed:
                st = None
    return out


# --------------------------------------------------------------------------
# 3. head & shoulders (and inverse)
# --------------------------------------------------------------------------
def detect_hs(d, cfg):
    H, L, C, A = _arrays(d)
    n, k = len(d), cfg.pivot_k
    liquid, vok = _liquid(d, cfg), _vol_ok(d, cfg.pattern_vol_ratio)
    tol, buf = cfg.tl_tolerance, cfg.breakout_buffer
    out = []
    # inverse H&S uses swing lows (bullish, neckline from highs); H&S top uses swing highs
    for dirn, P, Q, code in ((LONG, L, H, "IHS"), (SHORT, H, L, "HS")):
        feed = _PivotFeed(_pivots(P, k, dirn == SHORT), k)
        st = None
        for t in range(2 * k + 2, n):
            if feed.update(t) and len(feed.conf) >= 3:
                a_, b_, c_ = feed.conf[-3:]
                st = None
                at = A[c_]
                span = c_ - a_
                if at > 0 and cfg.pattern_min_bars <= span <= cfg.pattern_max_bars and b_ - a_ >= 3 and c_ - b_ >= 3:
                    head_ok = (P[b_] < min(P[a_], P[c_]) - cfg.hs_head_atr * at) if dirn == LONG \
                        else (P[b_] > max(P[a_], P[c_]) + cfg.hs_head_atr * at)
                    if head_ok and abs(P[a_] - P[c_]) <= cfg.hs_shoulder_tol_atr * at:
                        seg1, seg2 = Q[a_:b_ + 1], Q[b_:c_ + 1]
                        n1 = a_ + int(np.argmax(seg1) if dirn == LONG else np.argmin(seg1))
                        n2 = b_ + int(np.argmax(seg2) if dirn == LONG else np.argmin(seg2))
                        if n2 > n1:
                            slope = (Q[n2] - Q[n1]) / (n2 - n1)
                            neck = lambda x, q=Q[n1], x1=n1, s=slope: q + s * (x - x1)  # noqa: E731
                            xs = np.arange(c_, t)
                            nl = neck(xs)
                            intact = np.all(C[c_:t] <= nl * (1 + tol)) if dirn == LONG \
                                else np.all(C[c_:t] >= nl * (1 - tol))
                            if intact:
                                st = dict(a=a_, b=b_, c=c_, n1=n1, neck=neck, depth=abs(neck(b_) - P[b_]))
            if st is None:
                continue
            if t - st["c"] > cfg.pattern_max_age:
                st = None
                continue
            nt, np_ = st["neck"](t), st["neck"](t - 1)
            if dirn == LONG:
                broke = C[t] > nt * (1 + buf) and C[t - 1] <= np_ * (1 + tol)
                failed = C[t] < P[st["b"]]
            else:
                broke = C[t] < nt * (1 - buf) and C[t - 1] >= np_ * (1 - tol)
                failed = C[t] > P[st["b"]]
            if broke:
                if liquid[t] and vok[t] and A[t] > 0:
                    out.append(_sig(t, code, dirn, nt, _recent_extreme(H, L, t, st["c"], dirn),
                                    nt + dirn * st["depth"], 9.0,
                                    lines=[(st["n1"], st["neck"](st["n1"]), t, nt)],
                                    points=[(st[x], P[st[x]]) for x in ("a", "b", "c")]))
                st = None
            elif failed:
                st = None
    return out


# --------------------------------------------------------------------------
# 4. horizontal support / resistance with 3+ touches
# --------------------------------------------------------------------------
def detect_sr(d, cfg):
    H, L, C, A = _arrays(d)
    n, k = len(d), cfg.pivot_k
    liquid, vok = _liquid(d, cfg), _vol_ok(d, cfg.pattern_vol_ratio)
    tol, buf = cfg.tl_tolerance, cfg.breakout_buffer
    out = []
    for dirn, P in ((LONG, H), (SHORT, L)):  # resistance from highs -> breakout; support from lows -> breakdown
        feed = _PivotFeed(_pivots(P, k, dirn == LONG), k)
        st = None
        for t in range(2 * k + 2, n):
            if feed.update(t):
                st = None
                a = A[t - 1]
                piv = [p for p in feed.conf if t - p <= cfg.tl_lookback]
                best = None
                if a > 0 and len(piv) >= cfg.sr_min_touches:
                    vals = P[piv]
                    for p, v in zip(piv, vals):
                        members = [q for q, w in zip(piv, vals) if abs(w - v) <= cfg.sr_tol_atr * a]
                        if len(members) < cfg.sr_min_touches:
                            continue
                        level = float(np.mean(P[members]))
                        first = min(members)
                        intact = np.all(C[first:t] <= level * (1 + tol)) if dirn == LONG \
                            else np.all(C[first:t] >= level * (1 - tol))
                        if intact and (best is None or len(members) > len(best[1])):
                            best = (level, members)
                if best:
                    st = dict(level=best[0], members=best[1])
            if st is None:
                continue
            lv = st["level"]
            if dirn == LONG:
                broke, gone = C[t] > lv * (1 + buf) and C[t - 1] <= lv * (1 + tol), C[t] > lv * (1 + tol)
            else:
                broke, gone = C[t] < lv * (1 - buf) and C[t - 1] >= lv * (1 - tol), C[t] < lv * (1 - tol)
            if broke:
                if liquid[t] and vok[t] and A[t] > 0:
                    m = st["members"]
                    first = min(m)
                    rng_h = (lv - L[first:t].min()) if dirn == LONG else (H[first:t].max() - lv)
                    out.append(_sig(t, "SR_LEVEL", dirn, lv, _recent_extreme(H, L, t, min(m), dirn),
                                    lv + dirn * rng_h if rng_h > 0 else None,
                                    float(np.clip(len(m) * 2.5, 0, 10)), lines=[(min(m), lv, t, lv)],
                                    points=[(p, P[p]) for p in m]))
                st = None
            elif gone:
                st = None
    return out


# --------------------------------------------------------------------------
# 5. tight base, single trendline, 52-week high/low
# --------------------------------------------------------------------------
def detect_box(d, cfg):
    Lb = cfg.box_lookback
    hi = d["High"].rolling(Lb).max().shift(1)
    lo = d["Low"].rolling(Lb).min().shift(1)
    width = (hi - lo) / d["atr"].shift(1)
    base_ok = ((width <= cfg.box_max_width_atr) & (width >= cfg.box_min_width_atr)).to_numpy()
    c = d["Close"]
    common = base_ok & _vol_ok(d, cfg.box_vol_ratio) & _liquid(d, cfg)
    up = common & (c > hi * (1 + cfg.breakout_buffer)).to_numpy() & ~(c.shift(1) > hi.shift(1)).to_numpy() \
        & (d["clv"] >= cfg.min_close_location).to_numpy()
    dn = common & (c < lo * (1 - cfg.breakout_buffer)).to_numpy() & ~(c.shift(1) < lo.shift(1)).to_numpy() \
        & (d["clv"] <= 1 - cfg.min_close_location).to_numpy()
    out = []
    for dirn, mask in ((LONG, up), (SHORT, dn)):
        for i in np.flatnonzero(mask):
            h, l = hi.iat[i], lo.iat[i]
            w = width.iat[i]
            structure = float(np.clip((cfg.box_max_width_atr - w) / (cfg.box_max_width_atr - cfg.box_min_width_atr), 0, 1) * 10)
            out.append(_sig(i, "TIGHT_BASE", dirn, h if dirn == LONG else l, l if dirn == LONG else h,
                            h + (h - l) if dirn == LONG else l - (h - l), structure,
                            zone=[int(i - Lb), int(i - 1), float(l), float(h)]))
    return out


def detect_trendline(d, cfg):
    H, L, C, A = _arrays(d)
    n, k = len(d), cfg.pivot_k
    liquid, vok = _liquid(d, cfg), _vol_ok(d, cfg.tl_vol_ratio)
    tol, buf = cfg.tl_tolerance, cfg.breakout_buffer
    out = []
    for dirn, P in ((LONG, H), (SHORT, L)):
        feed = _PivotFeed(_pivots(P, k, dirn == LONG), k)
        for t in range(2 * k + 2, n):
            feed.update(t)
            conf = feed.conf
            if len(conf) < 2 or not (liquid[t] and vok[t]) or not A[t] > 0:
                continue
            p2 = conf[-1]
            if t - p2 < cfg.tl_min_age:
                continue
            for p1 in reversed(conf[:-1]):
                if t - p1 > cfg.tl_lookback:
                    break
                if p2 - p1 < cfg.tl_min_gap:
                    continue
                v1, v2 = P[p1], P[p2]
                if (dirn == LONG and not v2 < v1) or (dirn == SHORT and not v2 > v1):
                    continue
                slope = (v2 - v1) / (p2 - p1)
                line = v1 + slope * (np.arange(p1, t) - p1)
                lt = v1 + slope * (t - p1)
                if lt <= 0:
                    break
                if dirn == LONG:
                    ok = np.all(C[p1:t] <= line * (1 + tol)) and C[t] > lt * (1 + buf) and C[t - 1] <= line[-1]
                else:
                    ok = np.all(C[p1:t] >= line * (1 - tol)) and C[t] < lt * (1 - buf) and C[t - 1] >= line[-1]
                if ok:
                    # height = the widest gap between the line and price while the line held
                    xs = np.arange(p1, t)
                    ln = v1 + slope * (xs - p1)
                    height = float(np.max(ln - L[p1:t])) if dirn == LONG else float(np.max(H[p1:t] - ln))
                    out.append(_sig(t, "TRENDLINE", dirn, lt, _recent_extreme(H, L, t, p2, dirn, 10),
                                    lt + dirn * height, float(np.clip((t - p1) / 80, 0, 1) * 10),
                                    lines=[(p1, v1, t, lt)], points=[(p1, v1), (p2, v2)]))
                break
    return out


def detect_52w(d, cfg):
    N = cfg.hl52_lookback
    if not N or len(d) <= N:
        return []
    hi = d["High"].rolling(N).max().shift(1)
    lo = d["Low"].rolling(N).min().shift(1)
    c = d["Close"]
    common = _vol_ok(d, cfg.hl52_vol_ratio) & _liquid(d, cfg)
    up = common & (c > hi).to_numpy() & ~(c.shift(1) > hi.shift(1)).to_numpy()
    dn = common & (c < lo).to_numpy() & ~(c.shift(1) < lo.shift(1)).to_numpy()
    H, L, _, _ = _arrays(d)
    out = []
    for dirn, mask, lvl in ((LONG, up, hi), (SHORT, dn, lo)):
        for i in np.flatnonzero(mask):
            v = lvl.iat[i]
            base = L[max(0, i - cfg.box_lookback):i].min() if dirn == LONG else H[max(0, i - cfg.box_lookback):i].max()
            h = (v - base) * dirn  # measured move of the base just under the 52-week high (above the low)
            out.append(_sig(i, "HL52", dirn, v, _recent_extreme(H, L, i, i - 10, dirn, 10), v + dirn * h if h > 0 else None, 6.0,
                            lines=[(max(0, i - 60), v, i, v)]))
    return out


DETECTORS = [detect_hs, detect_double, detect_geometric, detect_sr, detect_box, detect_trendline, detect_52w]


# --------------------------------------------------------------------------
# levels and scoring
# --------------------------------------------------------------------------
FLAGS = ("BULL_FLAG", "BEAR_FLAG", "PENNANT")


def make_levels(direction, close, level, a, struct_stop, measured, cfg, pattern=""):
    """Stop-loss and targets.

    Stop  : just beyond the recent swing, but never deeper than `stop_pattern_frac` (half) of the pattern
            back inside the pattern, then kept between min_stop_atr and max_stop_atr ATR from the close.
    Target: pattern-based (classic measured move) when the pattern has a height:
            T1 = broken level + 1.0 x height, T2 = broken level + 1.618 x height.
            Flags/pennants use the pole: T1 = half the pole, T2 = the full pole.
            Patterns without a height (52-week high/low) fall back to 2R / 3.5R.
    Returns None when T1 offers less than `min_rr` x risk (not worth taking)."""
    d = direction
    height = abs(measured - level) if measured is not None else None
    sl = struct_stop - d * cfg.stop_buffer_atr * a
    if height and cfg.target_mode == "pattern":
        mid = level - d * cfg.stop_pattern_frac * height
        sl = max(sl, mid) if d == LONG else min(sl, mid)  # the tighter of swing and pattern middle
    if d == LONG:
        sl = min(max(sl, close - cfg.max_stop_atr * a), close - cfg.min_stop_atr * a)
    else:
        sl = max(min(sl, close + cfg.max_stop_atr * a), close + cfg.min_stop_atr * a)
    risk = abs(close - sl)
    if height and cfg.target_mode == "pattern":
        if pattern in FLAGS:
            t1 = level + d * height * cfg.flag_t1_frac
            t2 = level + d * height
        else:
            t1 = level + d * height * cfg.t1_mult
            t2 = level + d * height * cfg.t2_mult
    else:
        t1 = close + d * cfg.target_r * risk
        t2 = close + d * (cfg.target_r + 1.5) * risk
    if d == SHORT:
        t1, t2 = max(t1, close * 0.05), max(t2, close * 0.03)
    if (t1 - close) * d < cfg.min_rr * risk:
        return None
    if (t2 - t1) * d <= 0:
        t2 = t1 + d * 0.5 * abs(t1 - close)
    return sl, t1, t2


SCORE_PARTS = {
    "volume": (20, "Breakout-bar volume vs its average: 0 pts at 1×, full 20 at 3× or more."),
    "trend": (20, "Price vs EMA50 (8), EMA50 vs EMA200 (8), price vs EMA200 (4), in the trade's direction."),
    "regime": (15, "The market index (Nifty 50 / S&P 500) above its EMA200 for longs, below for shorts."),
    "rel_strength": (15, "63-bar return minus the index's return; full points at +15 % outperformance (longs) "
                         "or underperformance (shorts)."),
    "candle": (10, "Where the bar closed in its range: near the high for breakouts, near the low for breakdowns."),
    "momentum": (10, "RSI 55–75 for longs / 25–45 for shorts gets full points; overbought/oversold gets none."),
    "structure": (10, "Quality of the pattern itself: more line touches, longer patterns, tighter bases."),
    "bias": (5, "The break goes in the direction the pattern normally resolves (e.g. falling wedge up)."),
    "confluence": (10, "5 pts for each extra pattern breaking on the same bar (e.g. triangle + 52-week high)."),
}


def score_signal(row, direction, s):
    f = {}
    vr = row["vol_ratio"]
    f["volume"] = 10.0 if np.isnan(vr) else min(max(vr - 1.0, 0) / 2.0, 1.0) * 20
    c, e50, e200 = row["Close"], row["ema50"], row["ema200"]
    if np.isnan(e200):
        f["trend"] = 10.0
    elif direction == LONG:
        f["trend"] = float(8 * (c > e50) + 8 * (e50 > e200) + 4 * (c > e200))
    else:
        f["trend"] = float(8 * (c < e50) + 8 * (e50 < e200) + 4 * (c < e200))
    bu = row["bench_up"]
    f["regime"] = 7.0 if np.isnan(bu) else (15.0 if (bu == 1) == (direction == LONG) else 0.0)
    rs = row["rs63"]
    f["rel_strength"] = 7.0 if np.isnan(rs) else float(np.clip(rs * direction / 0.15, 0, 1) * 15)
    clv = row["clv"] if direction == LONG else 1 - row["clv"]
    f["candle"] = float(np.clip((clv - 0.5) / 0.5, 0, 1) * 10)
    r = row["rsi"]
    if np.isnan(r):
        f["momentum"] = 5.0
    elif direction == LONG:
        f["momentum"] = 10.0 if 55 <= r <= 75 else (5.0 if 50 <= r < 55 or 75 < r <= 80 else 0.0)
    else:
        f["momentum"] = 10.0 if 25 <= r <= 45 else (5.0 if 20 <= r < 25 or 45 < r <= 50 else 0.0)
    f["structure"] = float(s.get("structure", 5.0))
    b = s.get("bias", 0)
    f["bias"] = 2.5 if b == 0 else (5.0 if b == direction else 0.0)
    f["confluence"] = 0.0
    return f


def detect_all(d: pd.DataFrame, cfg) -> list[dict]:
    raw = []
    for det in DETECTORS:
        raw += det(d, cfg)
    by_key: dict[tuple, list[dict]] = {}
    for s in raw:
        by_key.setdefault((s["idx"], s["direction"]), []).append(s)

    signals = []
    for (i, direction), group in sorted(by_key.items()):
        group.sort(key=lambda s: PRIORITY.index(s["pattern"]))
        s = dict(group[0])
        row = d.iloc[i]
        close, a = float(row["Close"]), float(row["atr"])
        lv = make_levels(direction, close, s["level"], a, s["struct_stop"], s["measured"], cfg, s["pattern"])
        if lv is None:  # target too close to be worth the risk
            continue
        sl, t1, t2 = lv
        feats = score_signal(row, direction, s)
        also = list(dict.fromkeys(g["pattern"] for g in group[1:] if g["pattern"] != s["pattern"]))
        feats["confluence"] = min(5.0 * len(also), 10.0)
        score = sum(feats.values())
        s.update(date=d.index[i], close=close, atr=a, sl=float(sl), t1=float(t1), t2=float(t2),
                 rr1=round(abs(t1 - close) / abs(close - sl), 2),
                 target_basis="pattern height" if s["measured"] is not None and cfg.target_mode == "pattern" else "R-multiple",
                 score=round(min(score, 100.0), 1), features=feats, also=also,
                 with_bias=s["bias"] == 0 or s["bias"] == direction,
                 trend_ok=None if np.isnan(row["ema200"]) else bool((row["Close"] > row["ema200"]) == (direction == LONG)),
                 regime_ok=None if np.isnan(row["bench_up"]) else bool((row["bench_up"] == 1) == (direction == LONG)),
                 vol_ratio=None if np.isnan(row["vol_ratio"]) else float(row["vol_ratio"]),
                 rsi=None if np.isnan(row["rsi"]) else float(row["rsi"]))
        signals.append(s)
    return signals
