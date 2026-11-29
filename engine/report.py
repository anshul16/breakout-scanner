"""HTML reports with annotated candlestick charts (self-contained, open in any browser)."""
from __future__ import annotations

import base64
import html
import io

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

UP, DN, INK, MUTED = "#1a9e6e", "#d4483b", "#1f2328", "#8a919a"

CSS = """
body{font-family:-apple-system,Segoe UI,Roboto,sans-serif;margin:0;background:#f6f7f9;color:#1f2328}
.wrap{max-width:1200px;margin:0 auto;padding:24px}
h1{font-size:22px;margin:0 0 4px} h2{font-size:17px;margin:28px 0 10px}
.sub{color:#6b7280;font-size:13px;margin-bottom:16px}
table{border-collapse:collapse;width:100%;background:#fff;font-size:13px;border-radius:8px;overflow:hidden}
th,td{padding:7px 9px;border-bottom:1px solid #eceef1;text-align:right;white-space:nowrap}
th{background:#fafbfc;color:#555;font-weight:600;position:sticky;top:0}
td:first-child,th:first-child,td.l{text-align:left}
.L{color:#1a9e6e;font-weight:600}.S{color:#d4483b;font-weight:600}
.pill{display:inline-block;padding:1px 7px;border-radius:10px;font-size:12px;background:#eef1f5}
.hi{background:#e3f6ee}.mid{background:#fff6dd}.lo{background:#fbe9e7}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(540px,1fr));gap:14px}
.card{background:#fff;border-radius:8px;padding:10px 12px;box-shadow:0 1px 2px rgba(0,0,0,.05)}
.card img{width:100%} .card .t{font-weight:600;font-size:14px}
.warn{background:#fff8e6;border:1px solid #f3dfa2;border-radius:8px;padding:10px 14px;font-size:13px;margin:14px 0}
"""


def _png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    plt.close(fig)
    return base64.b64encode(buf.getvalue()).decode()


def _fmt(v, nd=2):
    if v is None or (isinstance(v, float) and np.isnan(v)):
        return "–"
    return f"{v:,.{nd}f}" if isinstance(v, (int, float)) else html.escape(str(v))


DISCLAIMER = ("Signals are mechanical pattern detections, not advice. Confidence = historical win rate "
              "of similar past signals in the backtest (shrunk toward larger samples); it is not a "
              "guarantee and markets change. Size every trade so the stop-loss costs a small, fixed % "
              "of your capital.")


def equity_png(trades: pd.DataFrame) -> str:
    t = trades.sort_values("exit_date")
    fig, ax = plt.subplots(figsize=(9, 3.2))
    for tf, g in t.groupby("tf"):
        ax.plot(g.exit_date, g.r.cumsum(), lw=1.2, label=f"{tf}")
    ax.plot(t.exit_date, t.r.cumsum(), color=INK, lw=2, label="ALL")
    ax.axhline(0, color=MUTED, lw=0.8)
    ax.set_ylabel("Cumulative R"); ax.grid(alpha=0.15); ax.legend(fontsize=7, frameon=False, ncol=4)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    return _png(fig)


def _table(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "<p class=sub>Not enough trades.</p>"
    head = "".join(f"<th>{html.escape(str(c))}</th>" for c in df.columns)
    body = "".join("<tr>" + "".join(f"<td{' class=l' if j == 0 else ''}>{_fmt(v) if isinstance(v, float) else html.escape(str(v))}</td>"
                                    for j, v in enumerate(r)) + "</tr>" for r in df.itertuples(index=False))
    return f"<table><tr>{head}</tr>{body}</table>"


def backtest_report(trades: pd.DataFrame, summary: dict, by_group: pd.DataFrame, by_bucket: pd.DataFrame,
                    by_year: pd.DataFrame, oos: pd.DataFrame, cfg, title: str) -> str:
    s = summary
    kpis = " · ".join(f"<b>{k.replace('_', ' ')}</b>: {v}" for k, v in s.items())
    cut = oos.attrs.get("cut", "") if oos is not None else ""
    return f"""<!doctype html><html><head><meta charset=utf-8><title>{html.escape(title)}</title>
<style>{CSS}</style></head><body><div class=wrap><h1>{html.escape(title)}</h1>
<div class=sub>Entry next open · stop/target fixed · stop assumed first if both touched · {cfg.cost_bps_per_side} bps
cost per side · T1 = {cfg.target_r}R · time stop {cfg.max_hold_bars} bars · 1 trade per symbol at a time.
R = profit in units of initial risk (1R = what the stop would have cost).</div>
<div class=warn>{kpis}</div>
<img style="width:100%;background:#fff;border-radius:8px" src="data:image/png;base64,{equity_png(trades)}">
<h2>By pattern / direction / market</h2>{_table(by_group)}
<h2>By score bucket (does a higher score really mean better trades?)</h2>{_table(by_bucket)}
<h2>Out-of-sample check (calibrated on data before {cut}, tested after)</h2>
<p class=sub>If 'actual' tracks 'predicted', the confidence % in the daily scan is trustworthy. If actual expectancy
is negative for a row, consider switching that pattern off.</p>{_table(oos)}
<h2>By year</h2>{_table(by_year)}
<div class=warn>{DISCLAIMER}</div></div></body></html>"""
