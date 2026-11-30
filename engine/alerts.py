"""Optional Telegram delivery. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID
environment variables (create a bot with @BotFather, then message it and read
your chat id from https://api.telegram.org/bot<TOKEN>/getUpdates)."""
from __future__ import annotations

import html
import os
import sys

import requests

TF = {"1h": "1H", "4h": "4H", "1d": "1D", "1wk": "1W"}


def _sig_line(r):
    arrow = "🟢" if r["dir"] == "LONG" else "🔴"
    conf = f"{r['conf']:.0f}%" if r.get("conf") is not None else "n/a"
    return (f"{arrow} <b>{html.escape(str(r['name']))}</b> {TF.get(r['tf'], r['tf'])} · {html.escape(r['pname'])}\n"
            f"   {r['close']:,} | SL {r['sl']:,} | T1 {r['t1']:,} | T2 {r['t2']:,} | conf {conf}")


def _closed_line(r):
    icon = {"Target hit": "✅", "Stopped": "❌", "Time exit": "⏱", "No fill": "⏭"}.get(r["status"], "•")
    rr = f"{r['r']:+.2f}R" if r.get("r") is not None and r["r"] == r["r"] else ""
    return f"{icon} {html.escape(str(r['name']))} {TF.get(r['tf'], r['tf'])} {r['dir'].lower()} · {r['status']} {rr}"


def send_digest(fresh, closed, title, link="", top=15):
    """Never raises: a Telegram problem must not lose the scan you just ran."""
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("[alerts] TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID not set - skipping Telegram", file=sys.stderr)
        return False
    try:
        parts = [f"<b>{html.escape(title)}</b>"]
        if fresh:
            parts.append(f"<b>{len(fresh)} new signals</b> (top {min(top, len(fresh))} by confidence)\n" +
                         "\n".join(_sig_line(r) for r in fresh[:top]))
        else:
            parts.append("No new signals on the latest finished candles.")
        if closed:
            done = [c for c in closed if c["status"] != "No fill"]
            tot = sum(c["r"] for c in done if c.get("r") == c.get("r") and c.get("r") is not None)
            parts.append(f"<b>{len(done)} trades closed</b> ({tot:+.1f}R)\n" + "\n".join(_closed_line(c) for c in closed[:20]))
        if link:
            parts.append(f'<a href="{html.escape(link)}">Open the dashboard</a>')
        parts.append("<i>Mechanical signals, not advice. Always use the stop.</i>")
        body = "\n\n".join(parts)
        for i in range(0, len(body), 4000):
            requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=30,
                          data=dict(chat_id=chat, text=body[i:i + 4000], parse_mode="HTML",
                                    disable_web_page_preview="true")).raise_for_status()
        return True
    except Exception as e:
        print(f"[alerts] Telegram failed ({e}). Check the bot token / chat id. Results were still saved.", file=sys.stderr)
        return False
