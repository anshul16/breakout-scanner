"""Build an @UnhypedCharts approval pack from the scanner's state/latest.json.

    python tools/build_pack.py --pack main                      # writes pack/ (charts + pack.json)
    python tools/build_pack.py --pack main --names names.json   # proper company names on the charts
    python tools/build_pack.py --pack main --telegram           # also sends each chart to your Telegram chat

Packs:  midday  = India 4-hour setups        main    = India daily + 4-hour + follow-ups
        us      = US / commodities / global  weekend = weekly setups, all markets
Charts are educational pattern drawings, not advice. Nothing here posts to X.
"""
import argparse, json, os, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.patches import Rectangle, FancyBboxPatch

for f in fm.findSystemFonts():
    if "Inter" in os.path.basename(f):
        fm.fontManager.addfont(f)
plt.rcParams["font.family"] = ["Inter", "DejaVu Sans"]

UP, DN, INK, MUT, GRID, BRAND = "#089981", "#F23645", "#131722", "#787B86", "#F0F3FA", "#0A8A4A"
HANDLE = "@UnhypedCharts"
TFW = {"4h": "4H", "1d": "Daily", "1wk": "Weekly", "1h": "Hourly"}
STYLE = {"4h": "Short term · 4H", "1d": "Swing · daily chart", "1wk": "Positional · weekly chart"}
INDIA = ("india_fno", "india_cash")
PACKS = {
    "midday": dict(tfs=("4h",), india=True),
    "main": dict(tfs=("4h", "1d"), india=True),
    "us": dict(tfs=("4h", "1d"), india=False),
    "weekend": dict(tfs=("1wk",), india=None),
}


def f2(x):
    return f"{x:,.2f}" if abs(x) < 1000 else f"{x:,.1f}"


def is_india(s):
    return s["segment"] in INDIA or s["sym"].endswith((".NS", ".BO")) or s["sym"].startswith(("^NSE", "^CNX", "^BSE"))


def history(s, stats):
    b = stats.get((s["tf"], s["pattern"], s["dir"]))
    if not b or (b.get("oos_trades") or 0) < 30:
        return "thin history (few past cases)", "neutral"
    e = b.get("oos_expectancy_r") or 0
    tag = "strong" if e >= 0.15 else ("neutral" if e >= -0.05 else "weak")
    return f"{tag}: {b['oos_win_rate']:.0f}% ended in profit, {e:+.2f}R avg over {b['oos_trades']} out-of-sample trades", tag


def shortlist(d, pack, n=8):
    cfg = PACKS[pack]
    stats = {(x["tf"], x["pattern"], x["direction"]): x for x in d.get("stats", [])}
    out, per_sector = [], {}
    for s in d["signals"]:
        if s["tf"] not in cfg["tfs"] or s["status"] not in ("New", "Active"):
            continue
        if cfg["india"] is True and not is_india(s):
            continue
        if cfg["india"] is False and is_india(s):
            continue
        if s["age"] > (1 if s["tf"] == "4h" else 3) or not s.get("with_bias"):
            continue
        ext = (s["last"] / s["level"] - 1) * (1 if s["dir"] == "LONG" else -1) * 100
        if not -1.5 <= ext <= 5:
            continue
        out.append(s)
    out.sort(key=lambda s: (-(s["dir"] == "LONG"), -s["conf"]))
    picked = []
    for s in out:
        k = s.get("sector") or "Other"
        if per_sector.get(k, 0) >= 2:
            continue
        per_sector[k] = per_sector.get(k, 0) + 1
        note, tag = history(s, stats)
        picked.append(dict(sig=s, note=note, tag=tag))
        if len(picked) >= n:
            break
    return picked


def _run(fig, x, y, parts, size):
    r = fig.canvas.get_renderer()
    for txt, col, wt in parts:
        t = fig.text(x, y, txt, fontsize=size, color=col, weight=wt, va="center")
        x += t.get_window_extent(renderer=r).width / fig.bbox.width
    return x


def _pill(ax, x, y, text, fc):
    ax.text(x, y, text, ha="right", va="center", fontsize=12.5, weight="bold", color="white", zorder=9,
            bbox=dict(boxstyle="round,pad=0.35,rounding_size=0.6", fc=fc, ec="none"))


def render(sig, out, company):
    c = sig["chart"]
    n, s = len(c["c"]), c["sig"]
    long = sig["dir"] == "LONG"
    right = n + 34
    lvl, t1, t2, inv = sig["level"], sig["t1"], sig["t2"], sig["sl"]
    fig = plt.figure(figsize=(16, 9), dpi=100, facecolor="white")
    ax = fig.add_axes([0.012, 0.06, 0.905, 0.78], facecolor="white")
    hi = max(max(c["h"]), t2 if long else inv)
    lo = min(min(c["l"]), inv if long else t2)
    span = hi - lo
    ymin, ymax = lo - span * 0.30, hi + span * 0.06
    vmax = max(c.get("v") or [1]) or 1
    for i, v in enumerate(c.get("v") or []):
        col = BRAND if i == s else ("#D9DCE3" if c["c"][i] >= c["o"][i] else "#EAD6D9")
        ax.add_patch(Rectangle((i - 0.36, ymin), 0.72, (v or 0) / vmax * span * 0.20, fc=col, ec="none", zorder=1))
    ax.add_patch(Rectangle((s, min(lvl, t1)), right - s, abs(t1 - lvl), fc=UP if long else DN, alpha=0.10, ec="none", zorder=0))
    ax.add_patch(Rectangle((s, min(t1, t2)), right - s, abs(t2 - t1), fc=UP if long else DN, alpha=0.05, ec="none", zorder=0))
    ax.add_patch(Rectangle((s, min(lvl, inv)), right - s, abs(lvl - inv), fc=DN if long else UP, alpha=0.07, ec="none", zorder=0))
    for i in range(n):
        o, h, l, cl = c["o"][i], c["h"][i], c["l"][i], c["c"][i]
        col = UP if cl >= o else DN
        ax.plot([i, i], [l, h], color=col, lw=1.0, zorder=3)
        ax.add_patch(Rectangle((i - 0.33, min(o, cl)), 0.66, max(abs(cl - o), (h - l) * 0.012), fc=col, ec=col, lw=0.5, zorder=4))
    if c.get("e50"):
        ax.plot(range(n), c["e50"], color="#2962FF", lw=1.2, alpha=0.7, zorder=2)
    for x1, y1, x2, y2 in c.get("lines", []):
        if abs(y1 - y2) > 1e-9:
            ax.plot([x1, x2], [y1, y2], color=INK, lw=2.0, zorder=5)
    if c.get("zone"):
        x1, x2, zlo, zhi = c["zone"]
        ax.add_patch(Rectangle((x1, zlo), x2 - x1, zhi - zlo, fc=INK, alpha=0.07, ec=INK, lw=1.8, ls=(0, (4, 3)), zorder=5))
    tcol, icol = (UP, DN) if long else (DN, UP)
    ax.plot([s - 18, right], [lvl, lvl], color=INK, lw=1.8, zorder=6)
    for t in (t1, t2):
        ax.plot([s, right], [t, t], color=tcol, lw=1.4, ls=(0, (6, 4)), zorder=6)
    ax.plot([s, right], [inv, inv], color=icol, lw=1.4, ls=(0, (6, 4)), zorder=6)
    _pill(ax, right - 1, t2, f"Target 2  {f2(t2)}", tcol)
    _pill(ax, right - 1, t1, f"Target 1  {f2(t1)}", tcol)
    _pill(ax, right - 1, lvl, f"{'Breakout' if long else 'Breakdown'}  {f2(lvl)}", INK)
    _pill(ax, right - 1, inv, f"Invalid {'below' if long else 'above'}  {f2(inv)}", icol)
    last = sig["last"]
    lc = UP if last >= c["c"][-2] else DN
    ax.axhline(last, color=lc, lw=0.9, ls=(0, (1, 3)), zorder=2)
    ax.text(right + 0.6, last, f2(last), ha="left", va="center", fontsize=12, color="white", weight="bold", clip_on=False,
            bbox=dict(boxstyle="square,pad=0.3", fc=lc, ec="none"), zorder=10)
    ax.set_ylim(ymin, ymax)
    ax.set_xlim(-1, right)
    ax.yaxis.tick_right()
    ax.tick_params(axis="y", labelsize=12.5, colors=MUT, length=0, pad=8)
    tk = [t for t in c.get("ticks", []) if t[0] >= 6]
    ax.set_xticks([t[0] for t in tk])
    ax.set_xticklabels([t[1] for t in tk], fontsize=12.5, color=MUT)
    ax.tick_params(axis="x", length=0, pad=6)
    ax.grid(color=GRID, lw=1)
    ax.set_yticks([y for y in ax.get_yticks() if lo - span * 0.05 <= y <= ymax])
    for sp in ax.spines.values():
        sp.set_visible(False)
    x = _run(fig, 0.020, 0.935, [(company, INK, "bold")], 34)
    _run(fig, x, 0.931, [(f"  ·  {TFW[sig['tf']]} {'breakout' if long else 'breakdown'}", MUT, "normal")], 24)
    fig.patches.append(FancyBboxPatch((0.021, 0.857), 0.019, 0.034, boxstyle="round,pad=0,rounding_size=0.004",
                                      transform=fig.transFigure, fc=INK, ec="none"))
    fig.text(0.0305, 0.874, "UC", fontsize=10, weight="bold", color="white", ha="center", va="center")
    fig.text(0.045, 0.874, HANDLE, fontsize=15, weight="bold", color=INK, va="center")
    fig.savefig(out, dpi=100, facecolor="white")
    plt.close(fig)


def pattern_name(sig):
    """Direction-aware pattern wording, e.g. '52-week high' for breakouts, '52-week low' for breakdowns."""
    if sig.get("pattern") == "HL52":
        return "Fresh 52-week high" if sig["dir"] == "LONG" else "Fresh 52-week low"
    return sig["pname"]


def caption(sig, company):
    long = sig["dir"] == "LONG"
    tick = sig.get("tv", sig["name"]).split(":")[-1]
    vol = f" on {sig['vol']:.1f}× normal volume" if sig.get("vol") else ""
    reason = f"{pattern_name(sig)}{vol}."
    return "\n".join([
        f"📊 {company} ({tick})",
        f"{'🟢 Breakout above' if long else '🔴 Breakdown below'}: {f2(sig['level'])}",
        f"🎯 Targets: {f2(sig['t1'])} / {f2(sig['t2'])}",
        f"⛔ Pattern invalid {'below' if long else 'above'}: {f2(sig['sl'])}",
        f"⏳ {STYLE[sig['tf']]}",
        f"📈 {reason}",
        f"#{tick} #{'Breakout' if long else 'Breakdown'}",
        "Educational chart pattern, not advice.",
    ])


def telegram_photo(path, text):
    import requests
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("[pack] Telegram secrets not set - skipping", file=sys.stderr)
        return
    try:
        with open(path, "rb") as fh:
            requests.post(f"https://api.telegram.org/bot{token}/sendPhoto", timeout=60,
                          data={"chat_id": chat, "caption": text[:1000]}, files={"photo": fh})
    except Exception as e:  # never break the scan over Telegram
        print(f"[pack] Telegram failed: {e}", file=sys.stderr)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="state/latest.json")
    ap.add_argument("--pack", choices=PACKS, default="main")
    ap.add_argument("--out", default="pack")
    ap.add_argument("--max", type=int, default=8)
    ap.add_argument("--names", help="JSON file mapping symbol (e.g. TORNTPHARM.NS) to company name")
    ap.add_argument("--telegram", action="store_true")
    a = ap.parse_args()
    d = json.load(open(a.data))
    names = json.load(open(a.names)) if a.names else {}
    os.makedirs(a.out, exist_ok=True)
    picks = shortlist(d, a.pack, a.max)
    items = []
    for i, p in enumerate(picks, 1):
        s = p["sig"]
        company = names.get(s["sym"]) or s["name"]
        img = os.path.join(a.out, f"{i:02d}_{s['name']}_{s['tf']}.png")
        render(s, img, company)
        cap = caption(s, company)
        items.append(dict(n=i, sym=s["sym"], company=company, tf=s["tf"], dir=s["dir"], pattern=pattern_name(s),
                          level=s["level"], t1=s["t1"], t2=s["t2"], invalid=s["sl"], last=s["last"], date=s["date"],
                          conf=s["conf"], vol=s.get("vol"), sector=s.get("sector"), history=p["note"], tag=p["tag"],
                          image=img, caption=cap))
        if a.telegram:
            telegram_photo(img, f"#{i} · {p['tag'].upper()} history\n\n{cap}")
    meta = dict(pack=a.pack, scanner_updated=d["meta"].get("updated"), count=len(items))
    json.dump(dict(meta=meta, items=items), open(os.path.join(a.out, "pack.json"), "w"), indent=1, ensure_ascii=False)
    if a.telegram and not items:
        import requests
        token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
        if token and chat:
            try:
                requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=30,
                              data={"chat_id": chat, "text": f"@UnhypedCharts {a.pack} pack: nothing worth posting this run."})
            except Exception:
                pass
    print(json.dumps(meta))


if __name__ == "__main__":
    main()
