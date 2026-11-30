# Breakout / Breakdown Scanner

Scans **India F&O stocks, other Nifty 500 stocks (India cash), US stocks (S&P 500 + Nasdaq 100), the main
commodity futures, the main Indian, US and global indices, and 15 large cryptocurrencies** on **4-hour,
daily and weekly** candles, using 20 chart patterns. The results go to a website that updates itself
several times a day:

* **Signals**: every fresh breakout and breakdown with entry, stop-loss, Target 1, Target 2, a score and a
  backtest-calibrated confidence %. Filters cover segment, direction, timeframe, pattern, freshness, quality,
  trend, RSI, risk, sector and more. Each signal has a chart with the pattern drawn on it, a trade plan and
  a position-size calculator.
* **Trade log**: every signal ever published, followed until it hits the stop, Target 1 or the time limit.
  It records entry, exit, result in R and %, bars held, best and worst move (MFE / MAE), whether Target 2
  was reached, and open P&L.
* **Performance**: what's working and what isn't, from the live trade log or from years of backtest, with
  filters, an equity curve, drawdown, and breakdowns by pattern, timeframe, segment, direction, score,
  confidence, trend, volume, month and more.
* **How it works**: every rule in plain English.

| Group | Patterns |
|---|---|
| Reversal | inverse head & shoulders, head & shoulders, double bottom, double top |
| Continuation | bull flag, bear flag, pennant |
| Triangles & wedges | falling wedge, rising wedge, ascending / descending / symmetrical triangle |
| Channels & ranges | rectangle, ascending channel, descending channel, broadening formation |
| Levels & lines | horizontal S/R (3+ touches), tight base, trendline break, 52-week high/low |

---

## Put it on GitHub (fully automatic, about 15 minutes, once)

You need a free GitHub account. You don't need to install anything.

### 1. Create the repository
1. Go to **github.com → + (top right) → New repository**.
2. Name it, e.g. `breakout-scanner`.
3. Choose **Public**. Free GitHub Pages and unlimited free run time both need a public repo. Anyone with the
   link could see the page, but your Telegram token stays secret either way. Choose *Private* only if you
   have GitHub Pro (see "Private repo" below).
4. Tick **Add a README file** and click **Create repository**.

### 2. Upload the files
1. Unzip `breakout_engine.zip` on your computer.
2. In the new repo, click **Add file → Upload files**.
3. Open the unzipped `breakout_engine` folder, select **everything inside it** (including the `.github`
   folder), and drag it onto the page.
   *The `.github` folder is hidden on Mac (press Cmd+Shift+.) and on Windows (View → Show → Hidden items). If
   drag-and-drop skips it, create the file by hand: **Add file → Create new file**, type the name
   `.github/workflows/scanner.yml`, and paste in the contents of that file from the zip.*
4. Click **Commit changes**.

Check that the repo shows `engine/`, `run_scan.py`, `requirements.txt`, `state/` and
`.github/workflows/scanner.yml` at the top level, not inside an extra `breakout_engine/` folder.

### 3. Allow it to save results and publish the site
1. **Settings → Actions → General → Workflow permissions** → choose **Read and write permissions** → **Save**.
2. **Settings → Pages → Build and deployment → Source** → choose **GitHub Actions**.

### 4. Optional: Telegram alerts
1. In Telegram, open **@BotFather**, send `/newbot`, follow the prompts, and copy the **token**.
2. Send any message to your new bot. Then open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a
   browser and copy the number after `"chat":{"id":`.
3. In the repo, go to **Settings → Secrets and variables → Actions → New repository secret**. Add
   `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`.

Each run then sends you the new signals (top 15 by confidence) and the trades that closed, with their results.

### 5. First run
1. Go to **Actions → scanner → Run workflow**, choose **backtest**, and click **Run workflow**.
2. The first run backtests everything on three timeframes, which takes about **40–90 minutes**. After that,
   each scan takes about 10–15 minutes.
3. When it shows a green tick, open **Settings → Pages**. Your link is shown there:
   `https://<your-username>.github.io/breakout-scanner/`. Bookmark it.

### 6. That's it
The schedule (times in IST, all automatic):

| When | What |
|---|---|
| 06:50 daily | after the US close and the crypto daily close |
| 13:35 Mon–Fri | India morning 4-hour candle (09:15–13:15) |
| 16:20 Mon–Fri | after the NSE close |
| 00:15 Tue–Sat | US morning 4-hour candle (09:30–13:30 ET) |
| 03:10 Tue–Sat | after the NYSE close |
| 18:50 Sat & Sun | crypto |
| Sunday 08:30 | backtest refresh and confidence recalibration |

Only finished candles are ever used. A candle that's still forming is ignored, so a signal can't appear and
then disappear, and the trade log is never based on half-formed bars.

### Changing what it scans (optional)
In **Settings → Secrets and variables → Actions → Variables**, add:
* `UNIVERSE`, e.g. `india_fno,indices,commodities,crypto` (default `all`). Names: `india_fno`, `india_cash`,
  `india`, `us`, `sp500`, `nasdaq100`, `commodities`, `indices`, `crypto`, `all`.
* `TIMEFRAMES`, e.g. `1d,1wk` (default `4h,1d,1wk`; `1h` is also available).

### Private repo
GitHub Pages from a private repo needs GitHub Pro (about $4 a month). Private repos also get only 2,000 free
run-minutes a month, and this schedule uses roughly 1,500–2,000. To fit, delete the `5 8 * * 1-5` and `45 18 * * 1-5` lines
in `.github/workflows/scanner.yml` (the 13:35 and 00:15 runs), or set `TIMEFRAMES` to `1d,1wk`.

### If something goes wrong
* **Actions → the failed run → the red step** shows the error.
* "Permission denied to github-actions[bot]": redo step 3.1.
* The Pages step fails with "Not Found": redo step 3.2.
* Lots of "no data for N symbols": Yahoo was busy. The next run fills the gap.

---

## TradingView
* Every signal has an **Open in TradingView** button (your own login, same symbol and timeframe) and a
  **Copy levels & drawing points** button.
* `pine/breakout_scanner.pine` is a Pine Script indicator that draws the same kind of pattern lines (triangles,
  wedges, rectangles, channels, flags, pennants), marks breakouts and breakdowns, and plots entry, stop-loss and
  pattern-height targets, with alerts. It is saved in your TradingView account as **Breakout Scanner – Pattern
  Lines**: in TradingView, choose **Indicators → My scripts** and add it once, and it stays on your layout for
  every symbol. It runs independently inside TradingView, so its lines can occasionally differ from the website's.

## Other ways to run it
* **Google Colab**: upload `Breakout_Scanner.ipynb` and click *Run all*. It produces the same page as a single
  file, and keeps the trade log on your Google Drive. Colab doesn't run on a timer, so you run it yourself.
* **Your own computer**: `pip install -r requirements.txt`, then
  `python run_backtest.py --trades-json state/backtest_trades.json` (once), then
  `python run_scan.py --site site`. Serve the folder with `python -m http.server -d site`, or use
  `--html scan.html` for one file.

## How a trade is measured (same rules in the backtest and the trade log)
* Entry is the **open of the candle after the signal**. If it gaps past the stop or target, the trade is skipped ("No fill").
* The stop-loss and Target 1 are fixed when the signal fires. If one candle touches both, the **stop counts first**.
* The trade exits at the stop or at Target 1. Otherwise it exits at the close after the time limit: 20 candles
  daily, 30 four-hour, 12 weekly. Costs of 10 bps per side are deducted.
* **R** = profit divided by the initial risk (entry to stop). +2R means you made twice what you risked.
* "Seen late" (4-hour only) marks a signal that formed between two scheduled runs. Filter on "caught on their
  latest bar" for the fairest live numbers.

Honest breakout systems usually win 35–55 % of trades. They make money because winners (about 2R) are bigger
than losers (about 1R). Judge everything on **expectancy (average R)** and the **out-of-sample** table, not on win rate.

## Notes per segment
* **India cash** stocks can't be shorted overnight, so their breakdowns are marked "intraday-only short".
  Use the "Only trades I can hold overnight" filter to hide them.
* **Commodities** are COMEX/NYMEX/CBOT futures in USD. MCX gold, silver and crude track them closely.
* **Crypto** trades 24/7, and its daily candle is the UTC day.
* **Indices** have no volume data, so the volume check is skipped for them.

## Files
```
run_scan.py              scan + trade log + website / single-file page + Telegram
run_backtest.py          backtest, calibration, backtest trade export
engine/patterns.py       the 20 patterns, stop/targets, score
engine/ledger.py         the trade log
engine/backtest.py       simulation, stats, calibration, out-of-sample check
engine/universe.py       segments, symbol lists, F&O list, sessions
engine/data.py           Yahoo / CSV / synthetic data, unfinished-candle removal
engine/dashboard.py      the website
engine/config.py         every parameter (re-run the backtest after changing any)
state/                   trade log + calibration (written by the scheduled runs)
.github/workflows/scanner.yml   the schedule
```

This is a research tool, not investment advice. Paper-trade it before risking money, and size every trade by its stop.
