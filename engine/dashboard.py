"""Interactive dashboard: Signals, Trade log, Performance and How it works.

build_page(None)      -> index.html that loads data/latest.json, data/ledger.json, data/backtest.json (website mode)
build_page(payloads)  -> one self-contained file with the data embedded (Colab / offline mode)
"""
from __future__ import annotations

import json

from .config import TIMEFRAMES
from .patterns import PATTERNS, SCORE_PARTS


def build_payload(records, regime, stats, cfg, meta):
    return dict(
        meta=meta, regime=regime, stats=stats or [], signals=records,
        patterns={k: dict(name=v["name"], group=v["group"], bias=v["bias"], rule=v["rule"]) for k, v in PATTERNS.items()},
        score_parts={k: dict(max=v[0], text=v[1]) for k, v in SCORE_PARTS.items()},
        tfs={k: v["label"] for k, v in TIMEFRAMES.items()},
        cfg=dict(target_r=cfg.target_r, target_mode=cfg.target_mode, t1_mult=cfg.t1_mult, t2_mult=cfg.t2_mult,
                 stop_frac=cfg.stop_pattern_frac, min_rr=cfg.min_rr, flag_t1=cfg.flag_t1_frac, max_stop_atr=cfg.max_stop_atr, min_stop_atr=cfg.min_stop_atr,
                 stop_buffer_atr=cfg.stop_buffer_atr, buffer=cfg.breakout_buffer * 100, pivot_k=cfg.pivot_k,
                 vol=cfg.pattern_vol_ratio, box_vol=cfg.box_vol_ratio, cost=cfg.cost_bps_per_side,
                 hold=cfg.max_hold_bars, oos=int(cfg.oos_fraction * 100), min_price=cfg.min_price,
                 turnover=cfg.min_avg_turnover, tol=cfg.tl_tolerance * 100),
    )


def build_page(embedded=None):
    data = "null" if embedded is None else json.dumps(embedded, separators=(",", ":"), default=str).replace("</", "<\\/")
    return TEMPLATE.replace("__DATA__", data)


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Breakout scanner</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,400..800&display=swap" rel="stylesheet">
<style>
/* VOICE  a trading desk's morning sheet: terse, numeric, nothing decorative
   IDEA   a printed market timetable - hanging numbers, hard rules, one colour per side
   PICTURE the candlestick chart of the selected signal with its pattern; the equity curve on Performance
   COLOUR white / near-black, green = breakout & targets, signal red = breakdown & stops, one amber for patterns
   TYPE   Archivo wide 800 for figures and titles, Archivo for text; LAYOUT filters left, sheet right */
:root{color-scheme:light dark;--bg:light-dark(#fff,#0e0e0e);--ink:light-dark(#111,#f2f2f2);--mut:light-dark(#666,#9a9a9a);
--rule:light-dark(#e6e6e6,#262626);--soft:light-dark(#f5f5f3,#171717);--up:light-dark(#0a8a4a,#2fc47a);--dn:light-dark(#e4002b,#ff4d63);
--pat:light-dark(#c47c00,#f0a92b);--hl:light-dark(#fff7e0,#2a2310)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 Archivo,system-ui,sans-serif;overflow-x:clip}
h1,h2,h3,.fig-n,.big,.conf{font-family:Archivo,system-ui,sans-serif;font-stretch:112%;font-weight:800;letter-spacing:-.01em}
h1{font-size:clamp(26px,4vw,42px);line-height:1.05;margin:0;text-wrap:balance}
h2{font-size:21px;margin:0 0 10px}h3{font-size:16px;margin:18px 0 6px}
.band{padding:20px max(3vw,14px)}
header.band{border-bottom:3px solid var(--ink);padding-bottom:14px}
.sub{color:var(--mut);font-size:13px;overflow-wrap:anywhere}
.kpis{display:flex;flex-wrap:wrap;gap:8px 30px;margin-top:14px;align-items:flex-end}
.kpi .fig-n{font-size:32px;line-height:1}.kpi .sub{display:block}
.up{color:var(--up)}.dn{color:var(--dn)}
.reg{display:flex;gap:8px;flex-wrap:wrap;margin-left:auto}
.chip{display:inline-flex;align-items:center;gap:6px;border:1px solid var(--rule);border-radius:999px;padding:4px 11px;font-size:13px;
background:var(--bg);color:var(--ink);cursor:pointer;min-height:32px;font-family:inherit}
.chip[aria-pressed=true]{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.chip .c{opacity:.6;font-size:12px}
nav.tabs{display:flex;gap:4px;border-bottom:1px solid var(--rule);padding:0 max(3vw,14px);overflow-x:auto}
nav.tabs button{white-space:nowrap;background:none;border:0;border-bottom:3px solid transparent;padding:12px 14px;font:600 15px Archivo,sans-serif;color:var(--mut);cursor:pointer;min-height:44px}
nav.tabs button[aria-selected=true]{color:var(--ink);border-color:var(--ink)}
.wrap{display:grid;grid-template-columns:290px minmax(0,1fr)}
aside{border-right:1px solid var(--rule);padding:16px 18px 40px;position:sticky;top:0;align-self:start;max-height:100vh;overflow:auto}
aside fieldset{border:0;border-top:1px solid var(--rule);margin:0;padding:12px 0}
aside legend{font-weight:700;font-size:13px;padding:0;margin-bottom:6px}
.row{display:flex;flex-wrap:wrap;gap:6px}
.grp{font-size:12px;color:var(--mut);margin:8px 0 4px}
label.ck{display:flex;gap:8px;align-items:center;font-size:14px;min-height:30px;cursor:pointer}
input[type=checkbox]{width:18px;height:18px;accent-color:var(--ink);flex:none}
input[type=range]{width:100%;accent-color:var(--ink)}
.rng{display:flex;justify-content:space-between;font-size:13px}
select,input[type=text],input[type=number],input[type=date]{font:16px Archivo,sans-serif;padding:7px 9px;border:1px solid var(--rule);border-radius:6px;background:var(--bg);color:var(--ink);width:100%;min-height:40px}
button:focus-visible,input:focus-visible,select:focus-visible,tr:focus-visible{outline:2px solid var(--pat);outline-offset:2px}
.btn{font:600 14px Archivo,sans-serif;border:1px solid var(--ink);background:var(--bg);color:var(--ink);border-radius:6px;padding:8px 12px;cursor:pointer;min-height:40px}
.presets{display:grid;grid-template-columns:1fr 1fr;gap:6px}.presets .btn{font-size:13px;padding:6px 8px}
main{padding:14px max(2vw,12px) 60px}
.bar{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;margin-bottom:10px}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th,td{padding:7px 8px;border-bottom:1px solid var(--rule);text-align:right;white-space:nowrap;vertical-align:middle}
th{font-size:12px;color:var(--mut);font-weight:600;cursor:pointer;user-select:none;position:sticky;top:0;background:var(--bg)}
th.l,td.l{text-align:left}
th[aria-sort=descending]::after{content:" ↓"}th[aria-sort=ascending]::after{content:" ↑"}
tbody tr.s{cursor:pointer}tbody tr.s:hover{background:var(--soft)}tbody tr.open{background:var(--hl)}
td.pat{white-space:normal;min-width:160px;max-width:240px}
td .nm{font-weight:700}td .sy{display:block;color:var(--mut);font-size:12px}
.tag{display:inline-block;font-size:12px;padding:1px 7px;border-radius:4px;border:1px solid var(--rule);white-space:nowrap}
.tag.up{border-color:var(--up)}.tag.dn{border-color:var(--dn)}
.st-Target{background:var(--up);color:var(--bg);border-color:var(--up)}.st-Stopped{background:var(--dn);color:var(--bg);border-color:var(--dn)}
.st-Open{border-color:var(--ink)}
.conf{font-size:15px}
.det td{padding:0;white-space:normal;text-align:left;background:var(--soft)}
.detail{position:sticky;left:0;display:grid;grid-template-columns:minmax(0,1.7fr) minmax(0,1fr);gap:18px;padding:16px}
.fig{position:relative;height:380px;background:var(--bg);border:1px solid var(--rule);border-radius:6px}
.fig>svg{position:absolute;inset:0;width:100%;height:100%}
.kv{display:grid;grid-template-columns:auto 1fr;gap:3px 14px;font-size:14px}.kv b{font-weight:600;text-align:right}
.sbar{display:grid;grid-template-columns:96px 1fr 44px;gap:8px;align-items:center;font-size:12.5px;margin:3px 0}
.sbar i{display:block;height:8px;background:var(--rule);border-radius:4px;overflow:hidden}.sbar i span{display:block;height:100%;background:var(--ink)}
.calc{display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0}.calc label{font-size:12px;color:var(--mut)}
.big{font-size:26px;line-height:1.1}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,420px),1fr));gap:14px}
.card{border:1px solid var(--rule);border-radius:8px;padding:10px;cursor:pointer}.card .fig{height:250px;border:0}
.empty{padding:40px 10px;color:var(--mut);text-align:center}
.prose{max-width:920px}.prose p,.prose li{max-width:74ch}
.cat td{white-space:normal;text-align:left;vertical-align:top}
.note{background:var(--soft);border-left:3px solid var(--ink);padding:10px 14px;margin:12px 0;font-size:14px}
.filters{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px 14px;margin:12px 0 4px;align-items:end}
.filters label.t{display:block;font-size:12px;color:var(--mut);margin-bottom:3px}
.kgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));margin:14px 0 14px 1px}
.kgrid>div{border:1px solid var(--rule);margin:-1px 0 0 -1px;padding:12px 14px}.kgrid .fig-n{font-size:26px;line-height:1.1;display:block}
.eq{height:300px;margin:6px 0 18px}
.hbar{display:inline-block;height:9px;border-radius:2px;vertical-align:middle}
.two{display:grid;grid-template-columns:1fr 1fr;gap:22px}
.ftoggle{display:none}
.loading{padding:60px 20px;text-align:center;color:var(--mut)}
[hidden]{display:none!important}
@media(max-width:900px){.wrap{grid-template-columns:1fr}aside{position:static;max-height:none;border-right:0;border-bottom:1px solid var(--rule)}
aside.closed .fbody{display:none}.ftoggle{display:inline-flex}.detail{grid-template-columns:1fr}.reg{margin-left:0}.two{grid-template-columns:1fr}}
@media(max-width:600px){table{font-size:13px}.fig{height:300px}.kpi .fig-n{font-size:26px}}
@media(prefers-reduced-motion:no-preference){tbody tr.open+tr .detail{animation:in .18s ease-out}@keyframes in{from{opacity:0;transform:translateY(-4px)}}}
</style></head><body>
<header class="band">
  <h1>Breakout &amp; breakdown scanner</h1>
  <div class="sub" id="meta">Loading data…</div>
  <div class="kpis" id="kpis"></div>
</header>
<nav class="tabs" role="tablist">
  <button role="tab" data-tab="signals" aria-selected="true">Signals</button>
  <button role="tab" data-tab="log" aria-selected="false">Trade log</button>
  <button role="tab" data-tab="perf" aria-selected="false">Performance</button>
  <button role="tab" data-tab="logic" aria-selected="false">How it works</button>
</nav>
<div id="boot" class="loading">Loading the latest scan…</div>

<section id="tab-signals" class="wrap" hidden>
  <aside id="side">
    <div class="row" style="justify-content:space-between;align-items:center">
      <b style="font-size:16px">Filters</b>
      <span class="row"><button class="btn ftoggle" id="ftog">Show filters</button><button class="btn" id="reset">Reset</button></span>
    </div>
    <div class="fbody">
      <fieldset><legend>Quick presets</legend><div class="presets" id="presets"></div></fieldset>
      <fieldset><legend>Market segment</legend><div class="row" id="f-seg"></div></fieldset>
      <fieldset><legend>Signal</legend><div class="row" id="f-dir"></div>
        <label class="ck"><input type="checkbox" id="f-short"> Only trades I can hold overnight (no India cash shorts)</label>
        <label class="ck"><input type="checkbox" id="f-bias"> Only in the pattern's usual direction</label>
        <label class="ck"><input type="checkbox" id="f-mtf"> Also signalling on another timeframe</label></fieldset>
      <fieldset><legend>Timeframe</legend><div class="row" id="f-tf"></div></fieldset>
      <fieldset><legend>Pattern <button class="chip" id="p-all" style="float:right;min-height:26px;padding:1px 8px">all / none</button></legend><div id="f-pat"></div></fieldset>
      <fieldset><legend>Freshness</legend>
        <label class="sub" for="f-age">Signal fired within the last</label>
        <select id="f-age"><option value="0">latest bar only</option><option value="1">2 bars</option><option value="2">3 bars</option><option value="4">5 bars</option><option value="9">10 bars</option></select>
        <label class="ck"><input type="checkbox" id="f-active"> Hide trades that already hit stop or T1</label>
        <div class="rng"><span>Max move since signal</span><b id="v-move"></b></div><input type="range" id="f-move" min="0" max="3" step="0.25"></fieldset>
      <fieldset><legend>Quality</legend>
        <div class="rng"><span>Min confidence</span><b id="v-conf"></b></div><input type="range" id="f-conf" min="0" max="80" step="5">
        <div class="rng"><span>Min score</span><b id="v-score"></b></div><input type="range" id="f-score" min="0" max="90" step="5">
        <div class="rng"><span>Min volume vs average</span><b id="v-vol"></b></div><input type="range" id="f-vol" min="0" max="4" step="0.25">
        <label class="ck"><input type="checkbox" id="f-proven"> Only patterns with a positive out-of-sample record</label></fieldset>
      <fieldset><legend>Trend &amp; momentum</legend>
        <select id="f-trend"><option value="any">Any trend</option><option value="with">With the 200-EMA trend</option><option value="against">Against the 200-EMA trend</option></select>
        <label class="ck"><input type="checkbox" id="f-regime"> With the benchmark's trend (Nifty / S&amp;P / Bitcoin)</label>
        <div class="calc"><div><label for="f-rsi1">RSI from</label><input type="number" id="f-rsi1" min="0" max="100"></div><div><label for="f-rsi2">RSI to</label><input type="number" id="f-rsi2" min="0" max="100"></div></div></fieldset>
      <fieldset><legend>Risk &amp; price</legend>
        <div class="rng"><span>Max stop distance</span><b id="v-risk"></b></div><input type="range" id="f-risk" min="1" max="20" step="0.5">
        <label class="sub" for="f-price">Min price</label><input type="number" id="f-price" min="0">
        <label class="sub" for="f-sector">Sector</label><select id="f-sector"></select></fieldset>
    </div>
  </aside>
  <main>
    <div class="bar">
      <input type="text" id="q" placeholder="Search symbol or name" style="max-width:280px">
      <div class="row">
        <button class="chip" id="v-table" aria-pressed="true">Table</button><button class="chip" id="v-cards" aria-pressed="false">Charts</button>
        <button class="btn" id="copy">Copy CSV</button><button class="btn" id="dl">Download CSV</button>
      </div>
    </div>
    <div class="sub" id="count" style="margin-bottom:8px"></div>
    <div class="scroll" id="tablewrap"><table id="tbl"><thead><tr id="thead"></tr></thead><tbody id="tbody"></tbody></table></div>
    <div class="grid" id="cards" hidden></div>
  </main>
</section>

<section id="tab-log" class="band" hidden>
  <h2>Every published signal and what happened next</h2>
  <p class="sub prose">A signal is logged once, when it first appears, and then followed on every scan. <b>Entry</b> is the open of the next candle. The trade closes at the stop-loss or Target 1, whichever comes first, or after the time limit. <b>T2 reached</b> shows whether price went on to Target 2 before the stop. <b>MFE / MAE</b> are the best and worst moves during the trade, in R (1R = the distance from entry to stop).</p>
  <div class="kgrid" id="log-k"></div>
  <div class="filters" id="log-f"></div>
  <div class="bar"><span class="sub" id="log-count"></span><span class="row"><button class="btn" id="log-dl">Download CSV</button></span></div>
  <div class="scroll"><table id="log-t"></table></div>
  <div style="text-align:center;margin:14px"><button class="btn" id="log-more" hidden>Show more</button></div>
</section>

<section id="tab-perf" class="band" hidden>
  <h2>What's working</h2>
  <div class="row" id="pf-src" style="margin:4px 0 2px"></div>
  <p class="sub prose" id="pf-note"></p>
  <div class="filters" id="pf-f"></div>
  <div class="kgrid" id="pf-k"></div>
  <h3>Equity curve <span class="sub">(cumulative R, trades in exit order; shaded = drawdown)</span></h3>
  <div class="fig eq"><svg id="pf-eq" role="img" aria-label="Equity curve"></svg></div>
  <div class="bar"><h3 style="margin:0">Breakdown</h3><span class="row" style="align-items:center"><label class="sub" for="pf-by">Group by</label><select id="pf-by" style="width:auto"></select></span></div>
  <div class="scroll"><table id="pf-t"></table></div>
  <div class="two">
    <div><h3>Best combinations <span class="sub">(pattern · timeframe · direction, ≥ 20 trades)</span></h3><div class="scroll"><table id="pf-best"></table></div></div>
    <div><h3>Worst combinations</h3><div class="scroll"><table id="pf-worst"></table></div></div>
  </div>
  <div id="pf-oos"></div>
</section>

<section id="tab-logic" class="band prose" hidden><div id="logic"></div></section>

<script type="application/json" id="data">__DATA__</script>
<script>
{
const $ = id => document.getElementById(id);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const num = (v, d = 2) => v == null || v === '' || !isFinite(v) ? '–' : Number(v).toLocaleString(undefined, {minimumFractionDigits: d, maximumFractionDigits: d});
const sgn = (v, d = 2) => v == null || !isFinite(v) ? '–' : (v > 0 ? '+' : '') + num(v, d);
const store = {get(k, d) { try { const v = localStorage.getItem('bscan:' + k); return v ? JSON.parse(v) : d } catch (e) { return d } },
               set(k, v) { try { localStorage.setItem('bscan:' + k, JSON.stringify(v)) } catch (e) {} }};
const uniq = a => [...new Set(a)];
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim() || '#888';
let D, S, P, LED, BT, SEGL, TFL;

async function boot() {
  const emb = JSON.parse(document.getElementById('data').textContent);
  if (emb) { D = emb.latest; LED = emb.ledger; BT = emb.backtest; }
  else {
    const get = async u => { try { const r = await fetch(u, {cache: 'no-cache'}); return r.ok ? await r.json() : null } catch (e) { return null } };
    [D, LED, BT] = await Promise.all([get('data/latest.json'), get('data/ledger.json'), get('data/backtest.json')]);
  }
  if (!D) { $('boot').textContent = 'Could not load data/latest.json. If you opened this file directly from disk, use the page published by the scanner instead.'; return; }
  S = D.signals; P = D.patterns; SEGL = D.meta.segments || {}; TFL = D.tfs;
  $('boot').hidden = true;
  initHeader(); initSignals(); initLog(); initPerf(); renderLogic();
  tab((location.hash || '#signals').slice(1));
}

// ======================= header ==========================================
function initHeader() {
  $('meta').textContent = D.meta.line;
  const fresh = S.filter(s => s.age === 0);
  const openT = LED ? LED.status.filter(s => s === 'Open').length : 0;
  $('kpis').innerHTML = `<div class="kpi"><span class="fig-n up">${fresh.filter(s => s.dir === 'LONG').length}</span><span class="sub">breakouts, latest bar</span></div>
   <div class="kpi"><span class="fig-n dn">${fresh.filter(s => s.dir === 'SHORT').length}</span><span class="sub">breakdowns, latest bar</span></div>
   <div class="kpi"><span class="fig-n">${openT}</span><span class="sub">open tracked trades</span></div>
   <div class="reg">${(D.regime || []).map(r => `<span class="chip" style="cursor:default" title="vs EMA50 ${r.vs_ema50}%"><b>${esc(r.name)}</b> ${esc(r.state)} <span class="${r.state === 'Uptrend' ? 'up' : r.state === 'Downtrend' ? 'dn' : ''}">${r.vs_ema200 > 0 ? '+' : ''}${esc(r.vs_ema200)}% vs 200-EMA</span></span>`).join('')}</div>`;
}

// ======================= signals tab =====================================
let F, sortKey, sortDir, view = 'table', openId = null, rows = [], STATS = {}, TFS, SEGS, SECTORS, DEFAULTS;
const statKey = (tf, p, d) => tf + '|' + p + '|' + d;
const PRESETS = {
  'Everything': {},
  'High conviction': {bias: true, trend: 'with', regime: true, vol: 1.5, score: 60, proven: true, active: true, move: 0.5, age: 2, short: true},
  'Proven patterns': {proven: true, conf: 45, active: true, age: 2, short: true},
  'Fresh breakouts': {dir: ['LONG'], age: 0, vol: 1.5, trend: 'with'},
  'F&O breakdowns': {dir: ['SHORT'], seg: ['india_fno'], trend: 'with', active: true, age: 2},
  'Weekly + daily agree': {mtf: true, age: 4, active: true},
};
function initSignals() {
  for (const r of D.stats) STATS[statKey(r.tf, r.pattern, r.direction)] = r;
  for (const s of S) {
    const risk = Math.abs(s.close - s.sl);
    s.move_r = risk ? (s.last - s.close) * (s.dir === 'LONG' ? 1 : -1) / risk : 0;
    const st = STATS[statKey(s.tf, s.pattern, s.dir)];
    s.proven = !!(st && st.oos_trades >= 20 && st.oos_expectancy_r > 0 && st.expectancy_r > 0);
    s.mtf = S.some(o => o !== s && o.sym === s.sym && o.dir === s.dir && o.tf !== s.tf);
    s.tradable = s.dir === 'LONG' || s.shortable;
  }
  TFS = uniq(S.map(s => s.tf)).sort((a, b) => Object.keys(TFL).indexOf(a) - Object.keys(TFL).indexOf(b));
  if (!TFS.length) TFS = D.meta.timeframes || ['1d'];
  SEGS = Object.keys(SEGL).filter(k => S.some(s => s.segment === k));
  SECTORS = uniq(S.map(s => s.sector)).sort();
  DEFAULTS = () => ({dir: ['LONG', 'SHORT'], tf: [...TFS], seg: [...SEGS], pat: Object.keys(P), bias: false, mtf: false, short: false,
    age: 0, active: false, move: 3, conf: 0, score: 0, vol: 0, proven: false, trend: 'any', regime: false, rsi1: '', rsi2: '',
    risk: 20, price: '', sector: 'All', q: ''});
  F = Object.assign(DEFAULTS(), store.get('filters2', {}));
  for (const k of ['tf', 'seg']) if (!F[k].length || F[k].some(v => !(k === 'tf' ? TFS : SEGS).includes(v))) F[k] = DEFAULTS()[k];
  sortKey = store.get('sort', 'conf'); sortDir = store.get('sortdir', -1);

  $('presets').innerHTML = Object.keys(PRESETS).map(k => `<button class="btn" data-p="${esc(k)}">${esc(k)}</button>`).join('');
  $('presets').addEventListener('click', e => { const b = e.target.closest('[data-p]'); if (!b) return; F = Object.assign(DEFAULTS(), PRESETS[b.dataset.p]); update(true); });
  $('side').addEventListener('click', e => { const b = e.target.closest('.chip[data-k]'); if (!b) return;
    const k = b.dataset.k, v = b.dataset.v; F[k] = F[k].includes(v) ? F[k].filter(x => x !== v) : [...F[k], v]; update(true); });
  $('p-all').addEventListener('click', e => { e.stopPropagation(); F.pat = F.pat.length ? [] : Object.keys(P); update(true); });
  for (const [id, k] of [['f-bias', 'bias'], ['f-mtf', 'mtf'], ['f-short', 'short'], ['f-active', 'active'], ['f-proven', 'proven'], ['f-regime', 'regime']])
    $(id).addEventListener('change', e => { F[k] = e.target.checked; update(true); });
  for (const [id, k, n] of [['f-age', 'age', 1], ['f-move', 'move', 1], ['f-conf', 'conf', 1], ['f-score', 'score', 1], ['f-vol', 'vol', 1], ['f-trend', 'trend', 0],
      ['f-rsi1', 'rsi1', 0], ['f-rsi2', 'rsi2', 0], ['f-risk', 'risk', 1], ['f-price', 'price', 0], ['f-sector', 'sector', 0], ['q', 'q', 0]])
    $(id).addEventListener('input', e => { F[k] = n ? +e.target.value : e.target.value; update(id !== 'q'); });
  $('reset').addEventListener('click', () => { F = DEFAULTS(); update(true); });
  $('ftog').addEventListener('click', () => { const a = $('side'); a.classList.toggle('closed'); $('ftog').textContent = a.classList.contains('closed') ? 'Show filters' : 'Hide filters'; });
  if (matchMedia('(max-width:900px)').matches) $('side').classList.add('closed');
  $('thead').innerHTML = COLS.map(([k, t, c]) => `<th class="${c || ''}" data-s="${k}">${t}</th>`).join('');
  $('thead').addEventListener('click', e => { const th = e.target.closest('th'); if (!th) return; const k = th.dataset.s;
    sortDir = sortKey === k ? -sortDir : (['name', 'tf', 'pname', 'dir', 'age', 'risk_pct'].includes(k) ? 1 : -1); sortKey = k;
    store.set('sort', sortKey); store.set('sortdir', sortDir); update(false); });
  $('tbody').addEventListener('click', e => { const tr = e.target.closest('tr.s'); if (!tr) return;
    openId = openId === tr.dataset.id ? null : tr.dataset.id; update(false); updQty();
    const o = document.querySelector('tr.open'); if (o) o.scrollIntoView({block: 'nearest'}); });
  $('tbody').addEventListener('click', async e => { const b = e.target.closest('[data-copylv]'); if (!b) return; e.stopPropagation();
    const s = S.find(x => x.id === b.dataset.copylv); const t0 = b.textContent;
    try { await navigator.clipboard.writeText(levelsText(s)); b.textContent = 'Copied'; } catch (err) { b.textContent = 'Copy blocked'; }
    setTimeout(() => b.textContent = t0, 1500); }, true);
  $('tbody').addEventListener('click', e => { if (e.target.id !== 'tvl-save') return; e.stopPropagation();
    const raw = $('tvl').value.trim(), id = layoutId(raw);
    if (raw && !id) { $('tvl-msg').textContent = 'That doesn\'t look like a layout link. Open the layout in TradingView and copy the address, e.g. https://www.tradingview.com/chart/AbCd1234/'; return; }
    TVL = id; store.set('tvlayout', TVL); update(false); updQty(); }, true);
  $('tbody').addEventListener('keydown', e => { if (e.key === 'Enter' && e.target.matches('tr.s')) e.target.click(); });
  $('tbody').addEventListener('input', e => { if (e.target.id === 'cap') { CAP = +e.target.value; store.set('capital', CAP) }
    if (e.target.id === 'rp') { RISKP = +e.target.value; store.set('riskpct', RISKP) } updQty(); });
  $('cards').addEventListener('click', e => { const c = e.target.closest('.card'); if (!c) return; openId = c.dataset.id; setView('table');
    const tr = document.querySelector(`tr[data-id="${CSS.escape(openId)}"]`); if (tr) tr.scrollIntoView({block: 'start'}); updQty(); });
  $('v-table').addEventListener('click', () => setView('table')); $('v-cards').addEventListener('click', () => setView('cards'));
  $('copy').addEventListener('click', async () => { try { await navigator.clipboard.writeText(sigCSV()); $('copy').textContent = 'Copied'; } catch (e) { $('copy').textContent = 'Copy blocked'; } setTimeout(() => $('copy').textContent = 'Copy CSV', 1500); });
  $('dl').addEventListener('click', () => download('signals.csv', sigCSV()));
  const wrapRO = new ResizeObserver(() => { const dv = document.querySelector('.det .detail'); if (dv) dv.style.width = $('tablewrap').clientWidth + 'px'; });
  wrapRO.observe($('tablewrap'));
  update(false);
}
function pass(s) {
  if (!F.dir.includes(s.dir) || !F.tf.includes(s.tf) || !F.seg.includes(s.segment) || !F.pat.includes(s.pattern)) return false;
  if (F.bias && !s.with_bias) return false;
  if (F.mtf && !s.mtf) return false;
  if (F.short && !s.tradable) return false;
  if (s.age > F.age) return false;
  if (F.active && (s.status === 'Stopped' || s.status === 'T1 hit')) return false;
  if (F.move < 3 && s.move_r > F.move) return false;
  if (F.conf > 0 && !(s.conf >= F.conf)) return false;
  if (s.score < F.score) return false;
  if (F.vol > 0 && s.vol != null && s.vol < F.vol) return false;
  if (F.proven && !s.proven) return false;
  if (F.trend !== 'any' && s.above200 != null) { const w = (s.dir === 'LONG') === s.above200; if ((F.trend === 'with') !== w) return false; }
  if (F.regime && s.regime_ok === false) return false;
  if (F.rsi1 !== '' && s.rsi != null && s.rsi < +F.rsi1) return false;
  if (F.rsi2 !== '' && s.rsi != null && s.rsi > +F.rsi2) return false;
  if (s.risk_pct > F.risk) return false;
  if (F.price !== '' && s.close < +F.price) return false;
  if (F.sector !== 'All' && s.sector !== F.sector) return false;
  if (F.q) { const q = F.q.toLowerCase(); if (!(s.sym.toLowerCase().includes(q) || s.name.toLowerCase().includes(q))) return false; }
  return true;
}
const chips = (el, items, key, label, counts) => {
  el.innerHTML = items.map(v => `<button class="chip" data-k="${key}" data-v="${esc(v)}" aria-pressed="${F[key].includes(v)}">${esc(label(v))}${counts ? ` <span class="c">${counts[v] || 0}</span>` : ''}</button>`).join('');
};
function renderControls() {
  const segCnt = {}; for (const s of S) segCnt[s.segment] = (segCnt[s.segment] || 0) + 1;
  chips($('f-seg'), SEGS, 'seg', v => SEGL[v] || v, segCnt);
  chips($('f-dir'), ['LONG', 'SHORT'], 'dir', v => v === 'LONG' ? '▲ Breakout' : '▼ Breakdown');
  chips($('f-tf'), TFS, 'tf', v => TFL[v] || v);
  const cnt = {}; for (const s of S) cnt[s.pattern] = (cnt[s.pattern] || 0) + 1;
  const groups = uniq(Object.values(P).map(p => p.group));
  $('f-pat').innerHTML = groups.map(g => `<div class="grp">${esc(g)}</div><div class="row">` +
    Object.entries(P).filter(([, p]) => p.group === g).map(([k, p]) =>
      `<button class="chip" data-k="pat" data-v="${k}" aria-pressed="${F.pat.includes(k)}" title="${esc(p.rule)}">${esc(p.name)} <span class="c">${cnt[k] || 0}</span></button>`).join('') + '</div>').join('');
  $('f-sector').innerHTML = ['All', ...SECTORS].map(v => `<option${v === F.sector ? ' selected' : ''}>${esc(v)}</option>`).join('');
  for (const [id, k] of [['f-bias', 'bias'], ['f-mtf', 'mtf'], ['f-short', 'short'], ['f-active', 'active'], ['f-proven', 'proven'], ['f-regime', 'regime']]) $(id).checked = F[k];
  for (const [id, k] of [['f-age', 'age'], ['f-move', 'move'], ['f-conf', 'conf'], ['f-score', 'score'], ['f-vol', 'vol'], ['f-trend', 'trend'],
                         ['f-rsi1', 'rsi1'], ['f-rsi2', 'rsi2'], ['f-risk', 'risk'], ['f-price', 'price'], ['q', 'q']]) if (document.activeElement !== $(id)) $(id).value = F[k];
  $('v-move').textContent = F.move >= 3 ? 'any' : '≤ ' + F.move + 'R';
  $('v-conf').textContent = F.conf ? F.conf + '%' : 'any';
  $('v-score').textContent = F.score || 'any';
  $('v-vol').textContent = F.vol ? F.vol + '×' : 'any';
  $('v-risk').textContent = F.risk >= 20 ? 'any' : '≤ ' + F.risk + '%';
}
const COLS = [
  ['name', 'Instrument', 'l'], ['date', 'Signal date', 'l'], ['tf', 'TF', 'l'], ['pname', 'Pattern', 'l'], ['dir', 'Signal', 'l'], ['age', 'Age / status', 'l'],
  ['close', 'Close'], ['sl', 'Stop-loss'], ['t1', 'Target 1'], ['t2', 'Target 2'], ['rr1', 'R:R T1'], ['risk_pct', 'Risk %'],
  ['vol', 'Vol ×'], ['score', 'Score'], ['conf', 'Confidence'], ['exp', 'Exp. R']];
const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const fmtDate = v => { const m = /^(\d{4})-(\d{2})-(\d{2})(?: (\d{2}):(\d{2}))?/.exec(String(v || '')); if (!m) return String(v || '');
  if (!m[4]) return `${+m[3]} ${MON[+m[2] - 1]} ${m[1]}`;
  const t = new Date(Date.UTC(+m[1], +m[2] - 1, +m[3], +m[4], +m[5]));  // intraday candles: shown in your own time zone
  return t.toLocaleString('en-GB', {day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit', timeZoneName: 'short'}); };
const dirTag = d => d === 'LONG' ? '<span class="tag up up">▲ Breakout</span>' : '<span class="tag dn dn">▼ Breakdown</span>';
const ageTxt = s => (s.age === 0 ? 'Latest bar' : s.age + ' bar' + (s.age > 1 ? 's' : '') + ' ago') + (s.status !== 'New' ? ' · ' + s.status : '');
function rowHtml(s) {
  return `<tr class="s${s.id === openId ? ' open' : ''}" data-id="${esc(s.id)}" tabindex="0">
  <td class="l"><span class="nm">${esc(s.name)}</span><span class="sy">${esc(s.sym)} · ${esc(SEGL[s.segment] || s.segment)}${s.sector && !Object.values(SEGL).includes(s.sector) ? ' · ' + esc(s.sector) : ''}</span></td>
  <td class="l">${esc(fmtDate(s.date))}</td>
  <td class="l">${esc(TFL[s.tf] || s.tf)}</td>
  <td class="l pat">${esc(s.pname)}${s.also.length ? `<span class="sy">+ ${esc(s.also.map(a => P[a] ? P[a].name : a).join(', '))}</span>` : ''}</td>
  <td class="l">${dirTag(s.dir)}${s.with_bias ? '' : '<span class="sy">against pattern bias</span>'}${s.tradable ? '' : '<span class="sy">intraday-only short</span>'}</td>
  <td class="l">${esc(ageTxt(s))}</td>
  <td>${num(s.close)}</td><td class="dn">${num(s.sl)}</td><td class="up">${num(s.t1)}</td><td class="up">${num(s.t2)}</td>
  <td>${num(s.rr1, 1)}</td><td>${num(s.risk_pct, 1)}</td><td>${num(s.vol, 1)}</td><td>${num(s.score, 0)}</td>
  <td class="conf">${s.conf == null ? '–' : num(s.conf, 0) + '%'}</td><td class="${s.exp > 0 ? 'up' : s.exp < 0 ? 'dn' : ''}">${num(s.exp)}</td></tr>`;
}
function sortedRows() {
  const k = sortKey, d = sortDir;
  return S.filter(pass).sort((a, b) => { const x = a[k], y = b[k];
    if (x == null && y == null) return b.score - a.score; if (x == null) return 1; if (y == null) return -1;
    return (x > y ? 1 : x < y ? -1 : b.score - a.score) * d; });
}
function update(save) {
  if (save) store.set('filters2', F);
  renderControls();
  rows = sortedRows();
  for (const th of document.querySelectorAll('#thead th')) th.setAttribute('aria-sort', th.dataset.s === sortKey ? (sortDir < 0 ? 'descending' : 'ascending') : 'none');
  const up = rows.filter(s => s.dir === 'LONG').length;
  $('count').textContent = `${rows.length} of ${S.length} signals shown · ${up} breakouts · ${rows.length - up} breakdowns. Click a row for its chart and trade plan.`;
  if (view === 'table') {
    $('tbody').innerHTML = rows.length ? rows.map(s => rowHtml(s) + (s.id === openId ? detailRow(s) : '')).join('')
      : `<tr><td colspan="${COLS.length}" class="empty">No signals match these filters. Try a preset, a longer freshness window or Reset.</td></tr>`;
    const dv = document.querySelector('.det .detail'); if (dv) dv.style.width = $('tablewrap').clientWidth + 'px';
    const o = document.querySelector('.det .fig svg'); if (o) drawChart(o, S.find(s => s.id === openId));
  } else renderCards();
}
let CAP = store.get('capital', 500000), RISKP = store.get('riskpct', 1);
function detailRow(s) {
  const parts = Object.entries(D.score_parts).map(([k, p]) => { const v = s.features[k] ?? 0;
    return `<div class="sbar" title="${esc(p.text)}"><span>${esc(k.replace('_', ' '))}</span><i><span style="width:${Math.min(100, v / p.max * 100)}%"></span></i><b>${num(v, 0)}/${p.max}</b></div>`; }).join('');
  const st = STATS[statKey(s.tf, s.pattern, s.dir)];
  return `<tr class="det"><td colspan="${COLS.length}"><div class="detail">
  <div><div class="fig"><svg role="img" aria-label="Chart of ${esc(s.name)}"></svg></div>
    <p class="sub" style="margin:8px 2px 0"><b>${esc(s.pname)}:</b> ${esc(P[s.pattern].rule)}</p></div>
  <div>
    <div class="big ${s.dir === 'LONG' ? 'up' : 'dn'}">${s.dir === 'LONG' ? '▲ Breakout' : '▼ Breakdown'} · ${s.conf == null ? 'no calibration' : num(s.conf, 0) + '% confidence'}</div>
    <div class="sub" style="margin-bottom:10px">Signal date ${esc(fmtDate(s.date))} · ${esc(TFL[s.tf])} · ${esc(ageTxt(s))}${s.age ? ` · last ${num(s.last)} (${sgn(s.move_r)}R since signal)` : ''}</div>
    ${s.tradable ? '' : '<div class="note">India cash-segment stock: short selling is intraday only. Use this breakdown as an exit/avoid signal, or trade it only if the stock has F&amp;O.</div>'}
    <div class="kv"><span>Entry (signal close)</span><b>${num(s.close)}</b><span>Broken level</span><b>${num(s.level)}</b>
      <span class="dn">Stop-loss</span><b class="dn">${num(s.sl)} (${num(s.risk_pct, 1)}%)</b><span class="up">Target 1</span><b class="up">${num(s.t1)} (${num(s.rr1, 1)}R)</b>
      <span class="up">Target 2</span><b class="up">${num(s.t2)} (${num(s.rr2, 1)}R)</b>
      <span>Targets based on</span><b>${esc(s.target_basis || '')}</b></div>
    <div class="row" style="margin:12px 0 4px"><a class="btn" href="${esc(tvLink(s.tv_url))}" target="_blank" rel="noopener" style="text-decoration:none">Open in TradingView ↗</a>
      <button class="btn" data-copylv="${esc(s.id)}">Copy levels &amp; drawing points</button></div>
    <div class="sub">${esc(s.tv)} · opens in your own TradingView login, on the same timeframe. Add the indicator <b>Breakout Scanner – Pattern Lines</b> (Indicators → My scripts) once and it draws the pattern lines and levels for you, or draw them yourself from the copied points.</div>
    <div class="calc" style="grid-template-columns:1fr auto;align-items:end"><div><label for="tvl">TradingView layout to open (paste its link)</label>
      <input type="text" id="tvl" placeholder="https://www.tradingview.com/chart/AbCd1234/" value="${esc(tvLayout() ? 'https://www.tradingview.com/chart/' + tvLayout() + '/' : '')}"></div>
      <button class="btn" id="tvl-save">Save</button></div>
    <div class="sub" id="tvl-msg">${tvLayout() ? 'Links open your layout ' + esc(tvLayout()) + (TVL === null && D.meta.tv_layout ? ' (set for everyone in GitHub).' : ' (saved in this browser).') : 'No layout set: TradingView opens whichever layout you used last.'}</div>
    <h3>Position size</h3>
    <div class="calc"><div><label for="cap">Capital</label><input type="number" id="cap" value="${CAP}"></div>
      <div><label for="rp">Risk per trade %</label><input type="number" id="rp" step="0.25" value="${RISKP}"></div></div>
    <div id="qty" class="sub"></div>
    <h3>Why it scored ${num(s.score, 0)}</h3>${parts}
    <h3>Context</h3>
    <div class="kv"><span>Volume vs average</span><b>${s.vol == null ? 'n/a' : num(s.vol, 2) + '×'}</b><span>RSI</span><b>${num(s.rsi, 0)}</b>
      <span>vs benchmark, 63 bars</span><b>${s.rs63 == null ? '–' : sgn(s.rs63, 1) + '%'}</b>
      <span>200-EMA trend</span><b>${s.above200 == null ? '–' : (s.dir === 'LONG') === s.above200 ? 'with' : 'against'}</b>
      <span>Benchmark trend</span><b>${s.regime_ok == null ? '–' : s.regime_ok ? 'with' : 'against'}</b>
      <span>Other timeframe</span><b>${s.mtf ? 'also signalling' : '–'}</b>
      <span>Similar past trades</span><b>${s.n ?? '–'} (exp. ${num(s.exp)}R)</b>
      <span>Pattern out-of-sample</span><b>${st && st.oos_trades ? st.oos_trades + ' trades, ' + sgn(st.oos_expectancy_r) + 'R' : '–'}</b></div>
  </div></div></td></tr>`;
}
// ---- TradingView layout: every link opens this saved layout instead of the last one used ----
const layoutId = v => { const m = /\/chart\/([A-Za-z0-9]{6,12})/.exec(String(v || '')) || /^\s*([A-Za-z0-9]{6,12})\s*$/.exec(String(v || '')); return m ? m[1] : ''; };
let TVL = store.get('tvlayout', null);
const tvLayout = () => TVL !== null ? TVL : layoutId(D.meta.tv_layout);
const tvLink = url => { const id = tvLayout(); return id ? String(url).replace('/chart/?', `/chart/${id}/?`) : url; };
function levelsText(s) {
  const f = v => num(v, v > 1000 ? 1 : 2);
  return [`${s.name} (${s.tv}) · ${TFL[s.tf]} · ${s.pname} ${s.dir === 'LONG' ? 'breakout' : 'breakdown'} · ${fmtDate(s.date)}`,
    `Entry ${f(s.close)} · Stop-loss ${f(s.sl)} · Target 1 ${f(s.t1)} · Target 2 ${f(s.t2)} · R:R ${num(s.rr1, 1)}`,
    `Broken level ${f(s.level)}`, ...(s.drawing || [])].join('\n');
}
function updQty() {
  const s = S.find(x => x.id === openId); if (!s || !$('qty')) return;
  const per = Math.abs(s.close - s.sl), money = CAP * RISKP / 100, q = Math.floor(money / per);
  $('qty').innerHTML = `Risking <b>${num(money, 0)}</b> → <b class="big" style="font-size:20px">${q.toLocaleString()}</b> units · position ${num(q * s.close, 0)} (${num(q * s.close / CAP * 100, 0)}% of capital)`;
}
function renderCards() {
  const list = rows.slice(0, 30);
  $('cards').innerHTML = list.length ? list.map(s => `<div class="card" data-id="${esc(s.id)}"><b class="${s.dir === 'LONG' ? 'up' : 'dn'}">${s.dir === 'LONG' ? '▲' : '▼'}</b> <b>${esc(s.name)}</b> <span class="sub">${esc(TFL[s.tf])} · ${esc(s.pname)} · ${s.conf == null ? '' : num(s.conf, 0) + '% · '}score ${num(s.score, 0)}</span>
    <div class="fig"><svg></svg></div></div>`).join('') + (rows.length > 30 ? `<p class="sub">Showing the first 30 of ${rows.length}. Narrow the filters to see others.</p>` : '')
    : '<p class="empty">No signals match these filters.</p>';
  document.querySelectorAll('#cards .card').forEach(c => drawChart(c.querySelector('svg'), S.find(s => s.id === c.dataset.id), true));
}
function setView(v) { view = v; $('v-table').setAttribute('aria-pressed', v === 'table'); $('v-cards').setAttribute('aria-pressed', v === 'cards');
  $('tablewrap').hidden = v !== 'table'; $('cards').hidden = v !== 'cards'; update(false); }
const csvCell = v => { const t = String(v ?? ''); return /[",\n]/.test(t) ? '"' + t.replace(/"/g, '""') + '"' : t; };
function sigCSV() {
  const k = ['date', 'sym', 'name', 'tv', 'segment', 'tf', 'pname', 'dir', 'age', 'status', 'close', 'level', 'sl', 't1', 't2', 'risk_pct', 'vol', 'rsi', 'score', 'conf', 'exp'];
  return [k.join(','), ...rows.map(s => k.map(x => csvCell(s[x])).join(','))].join('\n');
}
function download(name, text) {
  try { const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([text], {type: 'text/csv'})); a.download = name; document.body.appendChild(a); a.click(); a.remove(); }
  catch (e) { alertBox('Download blocked here. Use Copy CSV instead.'); }
}
function alertBox(t) { $('count').textContent = t; }

// ---- chart -----------------------------------------------------------------
function drawChart(svg, s, mini) {
  if (!svg || !s) return;
  const draw = () => {
    const W = svg.clientWidth, H = svg.clientHeight; if (!W || !H) return;
    const c = s.chart, n = c.c.length, R = mini ? 8 : 78, top = 14, volH = mini ? 0 : 54, PH = H - top - volH - 24;
    const up = css('--up'), dn = css('--dn'), ink = css('--ink'), mut = css('--mut'), pat = css('--pat'), rule = css('--rule');
    let lo = Math.min(...c.l, s.sl), hi = Math.max(...c.h, s.sl);
    const tIn = [s.t1, s.t2].filter(v => v >= lo - (hi - lo) * 0.6 && v <= hi + (hi - lo) * 0.6); lo = Math.min(lo, ...tIn); hi = Math.max(hi, ...tIn);
    const pad = (hi - lo) * 0.04; lo -= pad; hi += pad;
    const bw = (W - R - 6) / n, X = i => 6 + (i + 0.5) * bw, Y = v => top + (hi - v) / (hi - lo) * PH;
    let o = '';
    for (let i = 0; i < 5; i++) { const v = lo + (hi - lo) * i / 4; o += `<line x1="0" x2="${W - R}" y1="${Y(v)}" y2="${Y(v)}" stroke="${rule}"/>`;
      if (!mini && W > 520) o += `<text x="2" y="${Y(v) - 3}" font-size="10" fill="${mut}">${num(v, v > 100 ? 0 : 2)}</text>`; }
    if (c.zone) { const [a, b, zl, zh] = c.zone; o += `<rect x="${X(a) - bw / 2}" y="${Y(zh)}" width="${X(b) - X(a) + bw}" height="${Y(zl) - Y(zh)}" fill="${pat}" opacity=".14" stroke="${pat}"/>`; }
    const vmax = Math.max(...c.v.map(v => v || 0)) || 1, cw = Math.max(1, bw * 0.62);
    for (let i = 0; i < n; i++) {
      const col = c.c[i] >= c.o[i] ? up : dn, x = X(i);
      o += `<line x1="${x}" x2="${x}" y1="${Y(c.h[i])}" y2="${Y(c.l[i])}" stroke="${col}"/>`;
      const y1 = Y(Math.max(c.o[i], c.c[i])), y2 = Y(Math.min(c.o[i], c.c[i]));
      o += `<rect x="${x - cw / 2}" y="${y1}" width="${cw}" height="${Math.max(1, y2 - y1)}" fill="${col}"/>`;
      if (volH && c.v[i]) { const vh = (c.v[i] / vmax) * (volH - 8); o += `<rect x="${x - cw / 2}" y="${H - 24 - vh}" width="${cw}" height="${vh}" fill="${col}" opacity=".45"/>`; }
    }
    for (const [k, colr] of [['e50', '#3b6fd8'], ['e200', '#8e44ad']]) {
      const pts = c[k].map((v, i) => v == null ? null : `${X(i).toFixed(1)},${Y(v).toFixed(1)}`).filter(Boolean).join(' ');
      if (pts) o += `<polyline points="${pts}" fill="none" stroke="${colr}" stroke-width="1.2" opacity=".75"/>`;
    }
    for (const [a, y1, b, y2] of c.lines) o += `<line x1="${X(a)}" y1="${Y(y1)}" x2="${X(b)}" y2="${Y(y2)}" stroke="${pat}" stroke-width="2.2" stroke-linecap="round"/>`;
    for (const [a, y] of c.points) o += `<circle cx="${X(a)}" cy="${Y(y)}" r="4" fill="none" stroke="${pat}" stroke-width="2"/>`;
    const sx = X(c.sig);
    o += `<line x1="${sx}" x2="${sx}" y1="${top}" y2="${top + PH}" stroke="${ink}" stroke-dasharray="2 3" opacity=".5"/>`;
    const lab = [[s.close, ink, 'Entry'], [s.sl, dn, 'SL'], [s.t1, up, 'T1'], [s.t2, up, 'T2']]
      .map(([v, col, t]) => ({v, col, t, y: Math.min(Math.max(Y(v), top + 6), top + PH - 2), out: Y(v) < top || Y(v) > top + PH})).sort((a, b) => a.y - b.y);
    for (let i = 1; i < lab.length; i++) if (lab[i].y - lab[i - 1].y < 13) lab[i].y = lab[i - 1].y + 13;
    for (const L of lab) {
      if (!L.out) o += `<line x1="${sx}" x2="${W - R}" y1="${Y(L.v)}" y2="${Y(L.v)}" stroke="${L.col}" stroke-width="1.3" ${L.t === 'Entry' ? '' : 'stroke-dasharray="5 3"'}/>`;
      if (!mini) o += `<text x="${W - R + 4}" y="${L.y + 4}" font-size="11" font-weight="600" fill="${L.col}">${L.t}${L.out ? (L.v > hi ? ' ↑' : ' ↓') : ''} ${num(L.v, L.v > 1000 ? 0 : 2)}</text>`;
    }
    if (!mini) for (const [i, t] of c.ticks) if (W > 420 || i % 2 === 0) o += `<text x="${X(i)}" y="${H - 6}" font-size="10" fill="${mut}" text-anchor="middle">${esc(t)}</text>`;
    if (!mini) o += `<text x="${W - R - 4}" y="${top + 2}" font-size="10" fill="${mut}" text-anchor="end"><tspan fill="#3b6fd8">EMA50</tspan> <tspan fill="#8e44ad">EMA200</tspan> <tspan fill="${pat}">pattern</tspan></text>`;
    svg.innerHTML = o;
  };
  draw(); const chartRO = new ResizeObserver(draw); chartRO.observe(svg);
}

// ======================= trade log tab ===================================
let LROWS = [], LF = {status: 'All', seg: 'All', tf: 'All', dir: 'All', pat: 'All', q: '', from: '', to: ''}, LSHOW = 200, LSORT = ['signal_time', -1];
const STATUSES = ['Open', 'Waiting entry', 'Target hit', 'Stopped', 'Time exit', 'No fill'];
function ledgerRows() {
  if (!LED || !LED.id) return [];
  const n = LED.id.length, keys = Object.keys(LED), out = [];
  for (let i = 0; i < n; i++) { const r = {}; for (const k of keys) r[k] = LED[k][i]; out.push(r); }
  return out;
}
const sel = (id, label, opts, val) => `<div><label class="t" for="${id}">${label}</label><select id="${id}">${opts.map(([v, t]) => `<option value="${esc(v)}"${v === val ? ' selected' : ''}>${esc(t)}</option>`).join('')}</select></div>`;
function initLog() {
  LROWS = ledgerRows();
  const pats = uniq(LROWS.map(r => r.pattern)).filter(Boolean).sort();
  $('log-f').innerHTML = sel('lf-status', 'Status', [['All', 'All'], ['Closed', 'Closed (target / stop / time)'], ...STATUSES.map(s => [s, s])], LF.status)
    + sel('lf-seg', 'Segment', [['All', 'All'], ...Object.entries(SEGL)], LF.seg)
    + sel('lf-tf', 'Timeframe', [['All', 'All'], ...Object.entries(TFL)], LF.tf)
    + sel('lf-dir', 'Signal', [['All', 'All'], ['LONG', 'Breakout'], ['SHORT', 'Breakdown']], LF.dir)
    + sel('lf-pat', 'Pattern', [['All', 'All'], ...pats.map(p => [p, P[p] ? P[p].name : p])], LF.pat)
    + `<div><label class="t" for="lf-from">Signal from</label><input type="date" id="lf-from"></div><div><label class="t" for="lf-to">Signal to</label><input type="date" id="lf-to"></div>
       <div><label class="t" for="lf-q">Search</label><input type="text" id="lf-q" placeholder="Symbol or name"></div>`;
  for (const [id, k] of [['lf-status', 'status'], ['lf-seg', 'seg'], ['lf-tf', 'tf'], ['lf-dir', 'dir'], ['lf-pat', 'pat'], ['lf-from', 'from'], ['lf-to', 'to'], ['lf-q', 'q']])
    $(id).addEventListener('input', e => { LF[k] = e.target.value; LSHOW = 200; renderLog(); });
  $('log-more').addEventListener('click', () => { LSHOW += 300; renderLog(); });
  $('log-dl').addEventListener('click', () => { const k = Object.keys(LED || {}); download('trade_log.csv', [k.join(','), ...logFiltered().map(r => k.map(x => csvCell(r[x])).join(','))].join('\n')); });
  $('log-t').addEventListener('click', e => { const th = e.target.closest('th[data-s]'); if (!th) return; const k = th.dataset.s;
    LSORT = [k, LSORT[0] === k ? -LSORT[1] : -1]; renderLog(); });
  renderLog();
}
const CLOSED = new Set(['Target hit', 'Stopped', 'Time exit']);
function logFiltered() {
  const q = LF.q.toLowerCase();
  return LROWS.filter(r => (LF.status === 'All' || (LF.status === 'Closed' ? CLOSED.has(r.status) : r.status === LF.status))
    && (LF.seg === 'All' || r.segment === LF.seg) && (LF.tf === 'All' || r.tf === LF.tf) && (LF.dir === 'All' || r.dir === LF.dir)
    && (LF.pat === 'All' || r.pattern === LF.pat) && (!LF.from || String(r.signal_time) >= LF.from) && (!LF.to || String(r.signal_time).slice(0, 10) <= LF.to)
    && (!q || String(r.sym).toLowerCase().includes(q) || String(r.name).toLowerCase().includes(q)));
}
function renderLog() {
  const all = LROWS, open = all.filter(r => r.status === 'Open'), closed = all.filter(r => CLOSED.has(r.status));
  const wins = closed.filter(r => r.r > 0).length, totR = closed.reduce((a, r) => a + (+r.r || 0), 0), openR = open.reduce((a, r) => a + (+r.open_r || 0), 0);
  $('log-k').innerHTML = [[all.length, 'signals logged'], [open.length, 'open now'], [sgn(openR, 1) + 'R', 'open P&L'], [closed.length, 'closed'],
    [closed.length ? num(wins / closed.length * 100, 0) + '%' : '–', 'win rate'], [sgn(totR, 1) + 'R', 'realised'],
    [closed.length ? sgn(totR / closed.length) + 'R' : '–', 'average per trade']].map(([v, t]) => `<div><span class="fig-n">${v}</span><span class="sub">${t}</span></div>`).join('');
  if (!all.length) { $('log-t').innerHTML = '<tr><td class="empty">The log starts with the first scheduled scan. Every signal published from then on appears here and is followed until it hits its stop or target.</td></tr>'; $('log-count').textContent = ''; return; }
  const [sk, sd] = LSORT, list = logFiltered().sort((a, b) => { const x = a[sk], y = b[sk]; if (x == null || x === '') return 1; if (y == null || y === '') return -1; return (x > y ? 1 : x < y ? -1 : 0) * sd; });
  $('log-count').textContent = `${list.length} trades match · showing ${Math.min(LSHOW, list.length)}`;
  const H = [['signal_time', 'Signal time', 'l'], ['name', 'Instrument', 'l'], ['tf', 'TF', 'l'], ['pname', 'Pattern', 'l'], ['dir', 'Signal', 'l'],
    ['entry', 'Entry'], ['sl', 'Stop-loss'], ['t1', 'Target 1'], ['t2', 'Target 2'], ['status', 'Status', 'l'], ['exit_time', 'Exit time', 'l'], ['exit', 'Exit'],
    ['r', 'Result R'], ['ret_pct', 'Return %'], ['open_r', 'Open R'], ['bars', 'Bars'], ['mfe_r', 'MFE R'], ['mae_r', 'MAE R'], ['t2_hit', 'T2 reached', 'l'], ['score', 'Score'], ['conf', 'Conf.']];
  $('log-t').innerHTML = `<thead><tr>${H.map(([k, t, c]) => `<th class="${c || ''}" data-s="${k}" aria-sort="${k === sk ? (sd < 0 ? 'descending' : 'ascending') : 'none'}">${t}</th>`).join('')}</tr></thead><tbody>` +
    list.slice(0, LSHOW).map(r => `<tr><td class="l">${esc(fmtDate(r.signal_time))}${r.seen_age > 0 ? `<span class="sy">seen ${r.seen_age} bar${r.seen_age > 1 ? 's' : ''} late</span>` : ''}</td>
      <td class="l"><span class="nm">${esc(r.name)}</span><span class="sy">${esc(SEGL[r.segment] || r.segment)}${r.tv_url ? ` · <a href="${esc(tvLink(r.tv_url))}" target="_blank" rel="noopener">TradingView ↗</a>` : ''}</span></td><td class="l">${esc(TFL[r.tf] || r.tf)}</td>
      <td class="l pat">${esc(r.pname)}</td><td class="l">${dirTag(r.dir)}</td>
      <td>${num(r.entry)}</td><td class="dn">${num(r.sl)}</td><td class="up">${num(r.t1)}</td><td class="up">${num(r.t2)}</td>
      <td class="l"><span class="tag st-${esc(String(r.status).split(' ')[0])}">${esc(r.status)}</span></td><td class="l">${esc(r.exit_time || '')}</td><td>${num(r.exit)}</td>
      <td class="${r.r > 0 ? 'up' : r.r < 0 ? 'dn' : ''}"><b>${sgn(r.r)}</b></td><td class="${r.ret_pct > 0 ? 'up' : r.ret_pct < 0 ? 'dn' : ''}">${sgn(r.ret_pct)}</td>
      <td class="${r.open_r > 0 ? 'up' : r.open_r < 0 ? 'dn' : ''}">${sgn(r.open_r)}</td><td>${num(r.bars, 0)}</td><td>${num(r.mfe_r)}</td><td>${num(r.mae_r)}</td>
      <td class="l">${r.t2_hit === true || r.t2_hit === 'True' ? '✓ yes' : CLOSED.has(r.status) ? 'no' : ''}</td><td>${num(r.score, 0)}</td><td>${r.conf == null || r.conf === '' ? '–' : num(r.conf, 0) + '%'}</td></tr>`).join('') + '</tbody>';
  $('log-more').hidden = list.length <= LSHOW;
}

// ======================= performance tab =================================
let PSRC = 'live', PF = {seg: 'All', tf: 'All', dir: 'All', pat: 'All', score: 0, conf: 0, bias: 'any', trend: 'any', reg: 'any', vol: 0, fresh: false, from: '', to: ''}, PBY = 'pattern';
function tradesFor(src) {
  if (src === 'live') return LROWS.filter(r => CLOSED.has(r.status)).map(r => ({seg: r.segment, tf: r.tf, pat: r.pattern, dir: r.dir, sym: r.sym, et: String(r.entry_time || ''), xt: String(r.exit_time || ''),
    r: +r.r, ret: +r.ret_pct, why: r.status === 'Target hit' ? 'T' : r.status === 'Stopped' ? 'S' : 'X', sc: +r.score, conf: r.conf === '' || r.conf == null ? null : +r.conf,
    bias: r.with_bias === true || r.with_bias === 'True' ? 1 : 0, trend: r.trend_ok == null || r.trend_ok === '' ? null : (r.trend_ok === true || r.trend_ok === 'True' ? 1 : 0),
    reg: r.regime_ok == null || r.regime_ok === '' ? null : (r.regime_ok === true || r.regime_ok === 'True' ? 1 : 0), vol: r.vol == null || r.vol === '' ? null : +r.vol,
    bars: +r.bars, fresh: +r.seen_age === 0, mfe: +r.mfe_r, t2: r.t2_hit === true || r.t2_hit === 'True'}));
  if (!BT || !BT.cols) return [];
  const c = BT.cols, n = c.r.length, out = new Array(n);
  for (let i = 0; i < n; i++) out[i] = {seg: c.seg[i], tf: c.tf[i], pat: c.pat[i], dir: c.dir[i], sym: c.sym[i], et: c.et[i], xt: c.xt[i], r: c.r[i], ret: c.ret[i], why: c.why[i],
    sc: c.sc[i], conf: null, bias: c.bias[i], trend: c.trend[i], reg: c.reg[i], vol: c.vol[i], bars: c.bars[i], fresh: true};
  return out;
}
const band = (v, edges, fmt) => { if (v == null || !isFinite(v)) return 'n/a'; for (let i = edges.length - 1; i >= 0; i--) if (v >= edges[i]) return fmt(i); return fmt(-1); };
const GROUPS = {
  pattern: ['Pattern', t => P[t.pat] ? P[t.pat].name : t.pat],
  tf: ['Timeframe', t => TFL[t.tf] || t.tf],
  seg: ['Segment', t => SEGL[t.seg] || t.seg],
  dir: ['Direction', t => t.dir === 'LONG' ? 'Breakout (long)' : 'Breakdown (short)'],
  pdt: ['Pattern · timeframe · direction', t => (P[t.pat] ? P[t.pat].name : t.pat) + ' · ' + (TFL[t.tf] || t.tf) + ' · ' + (t.dir === 'LONG' ? '▲' : '▼')],
  score: ['Score band', t => band(t.sc, [0, 40, 55, 70], i => ['< 40', '40–54', '55–69', '70+'][Math.max(i, 0)])],
  conf: ['Confidence band', t => t.conf == null ? 'n/a' : band(t.conf, [0, 40, 50, 60], i => ['< 40 %', '40–49 %', '50–59 %', '60 %+'][Math.max(i, 0)])],
  trend: ['200-EMA trend', t => t.trend == null ? 'n/a' : t.trend ? 'With trend' : 'Against trend'],
  reg: ['Benchmark trend', t => t.reg == null ? 'n/a' : t.reg ? 'With benchmark' : 'Against benchmark'],
  bias: ['Pattern bias', t => t.bias ? 'With pattern bias' : 'Against pattern bias'],
  vol: ['Volume', t => t.vol == null ? 'n/a (no volume)' : band(t.vol, [0, 1.5, 2, 3], i => ['< 1.5×', '1.5–2×', '2–3×', '3×+'][Math.max(i, 0)])],
  exit: ['Exit reason', t => ({T: 'Target hit', S: 'Stopped', X: 'Time exit'})[t.why] || t.why],
  month: ['Month (exit)', t => String(t.xt).slice(0, 7)],
  sym: ['Instrument', t => t.sym],
};
function initPerf() {
  if (!LROWS.some(r => CLOSED.has(r.status)) && BT && BT.cols) PSRC = 'backtest';
  $('pf-src').innerHTML = [['live', 'Live trade log'], ['backtest', 'Backtest (history)']].map(([k, t]) => `<button class="chip" data-src="${k}" aria-pressed="${k === PSRC}">${t}</button>`).join('');
  $('pf-src').addEventListener('click', e => { const b = e.target.closest('[data-src]'); if (!b) return; PSRC = b.dataset.src;
    for (const x of $('pf-src').children) x.setAttribute('aria-pressed', x.dataset.src === PSRC); renderPerfFilters(); renderPerf(); });
  $('pf-by').innerHTML = Object.entries(GROUPS).map(([k, [t]]) => `<option value="${k}"${k === PBY ? ' selected' : ''}>${t}</option>`).join('');
  $('pf-by').addEventListener('input', e => { PBY = e.target.value; renderPerf(); });
  renderPerfFilters(); renderPerf();
}
function renderPerfFilters() {
  const T = tradesFor(PSRC), pats = uniq(T.map(t => t.pat)).sort();
  $('pf-note').innerHTML = PSRC === 'live'
    ? 'Closed trades from the trade log: signals the scanner actually published, followed forward under the backtest rules. This is the honest scorecard, but it needs a few weeks of data before the numbers settle.'
    : `Every historical signal replayed with the same rules${BT && BT.meta ? ` (${esc(BT.meta.first_trade).slice(0, 10)} to ${esc(BT.meta.last_trade).slice(0, 10)}, ${esc(BT.meta.universe)})` : ''}. Use it to see which patterns, timeframes and conditions have worked. The out-of-sample table at the bottom shows what held up on unseen recent data.`;
  $('pf-f').innerHTML = sel('pf-seg', 'Segment', [['All', 'All'], ...Object.entries(SEGL)], PF.seg) + sel('pf-tf', 'Timeframe', [['All', 'All'], ...Object.entries(TFL)], PF.tf)
    + sel('pf-dir', 'Direction', [['All', 'All'], ['LONG', 'Breakouts'], ['SHORT', 'Breakdowns']], PF.dir)
    + sel('pf-pat', 'Pattern', [['All', 'All'], ...pats.map(p => [p, P[p] ? P[p].name : p])], PF.pat)
    + sel('pf-trend', '200-EMA trend', [['any', 'Any'], ['1', 'With trend'], ['0', 'Against trend']], PF.trend)
    + sel('pf-reg', 'Benchmark trend', [['any', 'Any'], ['1', 'With benchmark'], ['0', 'Against']], PF.reg)
    + sel('pf-bias', 'Pattern bias', [['any', 'Any'], ['1', 'With bias'], ['0', 'Against bias']], PF.bias)
    + sel('pf-score', 'Min score', [0, 40, 50, 55, 60, 65, 70, 80].map(v => [String(v), v ? v + '+' : 'Any']), String(PF.score))
    + sel('pf-vol', 'Min volume', [0, 1.5, 2, 3].map(v => [String(v), v ? v + '×' : 'Any']), String(PF.vol))
    + (PSRC === 'live' ? sel('pf-conf', 'Min confidence', [0, 40, 45, 50, 55, 60].map(v => [String(v), v ? v + '%' : 'Any']), String(PF.conf))
      + `<div><label class="ck"><input type="checkbox" id="pf-fresh"${PF.fresh ? ' checked' : ''}> Only signals caught on their latest bar</label></div>` : '')
    + `<div><label class="t" for="pf-from">Entry from</label><input type="date" id="pf-from" value="${esc(PF.from)}"></div><div><label class="t" for="pf-to">Entry to</label><input type="date" id="pf-to" value="${esc(PF.to)}"></div>`;
  for (const k of ['seg', 'tf', 'dir', 'pat', 'trend', 'reg', 'bias', 'score', 'vol', 'conf', 'from', 'to']) { const el = $('pf-' + k); if (el) el.addEventListener('input', e => { PF[k] = ['score', 'vol', 'conf'].includes(k) ? +e.target.value : e.target.value; renderPerf(); }); }
  if ($('pf-fresh')) $('pf-fresh').addEventListener('change', e => { PF.fresh = e.target.checked; renderPerf(); });
}
function pstats(T) {
  const n = T.length; if (!n) return {n: 0};
  let w = 0, gw = 0, gl = 0, sum = 0, ret = 0, bars = 0, tgt = 0, eq = 0, peak = 0, dd = 0, t2 = 0;
  for (const t of T) { sum += t.r; ret += t.ret || 0; bars += t.bars || 0; if (t.r > 0) { w++; gw += t.r } else gl -= t.r; if (t.why === 'T') tgt++; if (t.t2) t2++; }
  const byX = [...T].sort((a, b) => a.xt < b.xt ? -1 : a.xt > b.xt ? 1 : 0);
  for (const t of byX) { eq += t.r; peak = Math.max(peak, eq); dd = Math.min(dd, eq - peak); }
  return {n, win: w / n * 100, exp: sum / n, tot: sum, pf: gl ? gw / gl : null, ret: ret / n, avgw: w ? gw / w : 0, avgl: n - w ? -gl / (n - w) : 0, bars: bars / n, tgt: tgt / n * 100, dd, t2: t2 / n * 100};
}
function renderPerf() {
  const T = tradesFor(PSRC).filter(t => (PF.seg === 'All' || t.seg === PF.seg) && (PF.tf === 'All' || t.tf === PF.tf) && (PF.dir === 'All' || t.dir === PF.dir)
    && (PF.pat === 'All' || t.pat === PF.pat) && (PF.trend === 'any' || String(t.trend) === PF.trend) && (PF.reg === 'any' || String(t.reg) === PF.reg)
    && (PF.bias === 'any' || String(t.bias) === PF.bias) && t.sc >= PF.score && (!PF.vol || t.vol == null || t.vol >= PF.vol)
    && (PSRC !== 'live' || !PF.conf || (t.conf != null && t.conf >= PF.conf)) && (PSRC !== 'live' || !PF.fresh || t.fresh)
    && (!PF.from || t.et >= PF.from) && (!PF.to || t.et.slice(0, 10) <= PF.to));
  const s = pstats(T);
  if (!s.n) {
    $('pf-k').innerHTML = `<div style="grid-column:1/-1"><span class="sub">${PSRC === 'live' ? 'No closed trades yet. They appear as tracked signals hit their stop, target or time limit. Meanwhile, switch to Backtest.' : 'No backtest trades match. Run the weekly backtest job, or loosen the filters.'}</span></div>`;
    $('pf-eq').innerHTML = ''; $('pf-t').innerHTML = ''; $('pf-best').innerHTML = ''; $('pf-worst').innerHTML = ''; renderOOS(); return;
  }
  const K = [[s.n.toLocaleString(), 'closed trades'], [num(s.win, 1) + '%', 'win rate'], [sgn(s.exp) + 'R', 'expectancy per trade', s.exp], [sgn(s.tot, 1) + 'R', 'total', s.tot],
    [s.pf == null ? '∞' : num(s.pf), 'profit factor'], [sgn(s.ret) + '%', 'average return per trade', s.ret], [sgn(s.avgw) + ' / ' + num(s.avgl) + 'R', 'avg win / avg loss'],
    [num(s.dd, 1) + 'R', 'max drawdown'], [num(s.tgt, 0) + '%', 'reached Target 1'], [num(s.bars, 1), 'bars held on average']];
  if (PSRC === 'live') K.push([num(s.t2, 0) + '%', 'went on to Target 2']);
  $('pf-k').innerHTML = K.map(([v, t, c]) => `<div><span class="fig-n ${c > 0 ? 'up' : c < 0 ? 'dn' : ''}">${v}</span><span class="sub">${t}</span></div>`).join('');
  drawEquity(T);
  const groups = {}; const g = GROUPS[PBY][1];
  for (const t of T) (groups[g(t)] ||= []).push(t);
  const rowsG = Object.entries(groups).map(([k, L]) => [k, pstats(L)]).sort((a, b) => PBY === 'month' ? (a[0] < b[0] ? 1 : -1) : b[1].tot - a[1].tot);
  $('pf-t').innerHTML = gtable(GROUPS[PBY][0], rowsG);
  const combos = {}; for (const t of T) (combos[GROUPS.pdt[1](t)] ||= []).push(t);
  const cs = Object.entries(combos).map(([k, L]) => [k, pstats(L)]).filter(([, x]) => x.n >= 20).sort((a, b) => b[1].exp - a[1].exp);
  $('pf-best').innerHTML = gtable('Combination', cs.slice(0, 8), true); $('pf-worst').innerHTML = gtable('Combination', cs.slice(-8).reverse(), true);
  renderOOS();
}
function gtable(title, list, compact) {
  if (!list.length) return '<tr><td class="sub">Not enough trades yet.</td></tr>';
  const mx = Math.max(...list.map(([, s]) => Math.abs(s.exp))) || 1, up = css('--up'), dn = css('--dn');
  return `<thead><tr><th class="l">${esc(title)}</th><th>Trades</th><th>Win %</th><th class="l">Expectancy R</th>${compact ? '' : '<th>Total R</th><th>Profit factor</th><th>Avg return %</th><th>Avg bars</th>'}</tr></thead><tbody>` +
    list.map(([k, s]) => `<tr><td class="l">${esc(k)}</td><td>${s.n}</td><td>${num(s.win, 1)}</td>
      <td class="l"><span class="hbar" style="width:${Math.abs(s.exp) / mx * 70}px;background:${s.exp >= 0 ? up : dn}"></span> <b class="${s.exp > 0 ? 'up' : 'dn'}">${sgn(s.exp)}</b></td>
      ${compact ? '' : `<td class="${s.tot > 0 ? 'up' : 'dn'}">${sgn(s.tot, 1)}</td><td>${s.pf == null ? '∞' : num(s.pf)}</td><td>${sgn(s.ret)}</td><td>${num(s.bars, 1)}</td>`}</tr>`).join('') + '</tbody>';
}
function drawEquity(T) {
  const svg = $('pf-eq'), byX = [...T].sort((a, b) => a.xt < b.xt ? -1 : a.xt > b.xt ? 1 : 0);
  const draw = () => {
    const W = svg.clientWidth, H = svg.clientHeight; if (!W || !H) return;
    let eq = 0, peak = 0; const pts = [[0, 0, 0]];
    for (const t of byX) { eq += t.r; peak = Math.max(peak, eq); pts.push([pts.length, eq, peak]); }
    const lo = Math.min(0, ...pts.map(p => p[1])), hi = Math.max(1, ...pts.map(p => p[2])), L = 46, B = 22, n = pts.length - 1 || 1;
    const X = i => L + i / n * (W - L - 10), Y = v => 8 + (hi - v) / (hi - lo || 1) * (H - 8 - B);
    const ink = css('--ink'), mut = css('--mut'), rule = css('--rule'), dn = css('--dn');
    let o = '';
    const raw = (hi - lo) / 4, mag = 10 ** Math.floor(Math.log10(raw || 1)), step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(x => x >= raw) || raw;
    for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) o += `<line x1="${L}" x2="${W - 10}" y1="${Y(v)}" y2="${Y(v)}" stroke="${rule}"/><text x="${L - 6}" y="${Y(v) + 4}" font-size="11" fill="${mut}" text-anchor="end">${num(v, step < 1 ? 1 : 0)}R</text>`;
    o += `<path d="M${pts.map(p => `${X(p[0])},${Y(p[2])}`).join('L')}L${pts.slice().reverse().map(p => `${X(p[0])},${Y(p[1])}`).join('L')}Z" fill="${dn}" opacity=".15"/>`;
    o += `<polyline points="${pts.map(p => `${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join(' ')}" fill="none" stroke="${ink}" stroke-width="2"/>`;
    o += `<line x1="${L}" x2="${W - 10}" y1="${Y(0)}" y2="${Y(0)}" stroke="${mut}"/>`;
    if (byX.length) { o += `<text x="${L}" y="${H - 5}" font-size="11" fill="${mut}">${esc(byX[0].xt.slice(0, 10))}</text><text x="${W - 10}" y="${H - 5}" font-size="11" fill="${mut}" text-anchor="end">${esc(byX[byX.length - 1].xt.slice(0, 10))}</text>`; }
    svg.innerHTML = o;
  };
  draw(); if (!svg._ro) { svg._ro = new ResizeObserver(() => svg._draw && svg._draw()); svg._ro.observe(svg); } svg._draw = draw;
}
function renderOOS() {
  if (PSRC !== 'backtest' || !D.stats.length) { $('pf-oos').innerHTML = ''; return; }
  const verdict = r => r.oos_trades < 20 ? ['Too few trades', ''] : r.oos_expectancy_r > 0.1 && r.expectancy_r > 0 ? ['Edge held out-of-sample', 'up'] : r.oos_expectancy_r > 0 ? ['Slight edge', 'up'] : ['No edge', 'dn'];
  const list = D.stats.filter(r => (PF.tf === 'All' || r.tf === PF.tf) && (PF.dir === 'All' || r.direction === PF.dir)).sort((a, b) => (b.oos_expectancy_r ?? -9) - (a.oos_expectancy_r ?? -9));
  $('pf-oos').innerHTML = `<h3>Out-of-sample check <span class="sub">(the last ${D.cfg.oos}% of history, never used for calibration)</span></h3><div class="scroll"><table><thead><tr><th class="l">Pattern</th><th class="l">TF</th><th class="l">Signal</th><th>Trades</th><th>Win %</th><th>Exp. R</th><th>OOS trades</th><th>OOS win %</th><th>OOS exp. R</th><th class="l">Verdict</th></tr></thead><tbody>` +
    list.map(r => { const [v, c] = verdict(r); return `<tr><td class="l">${esc(P[r.pattern] ? P[r.pattern].name : r.pattern)}</td><td class="l">${esc(TFL[r.tf] || r.tf)}</td><td class="l">${r.direction === 'LONG' ? '▲ Breakout' : '▼ Breakdown'}</td>
      <td>${r.trades}</td><td>${num(r.win_rate, 1)}</td><td class="${r.expectancy_r > 0 ? 'up' : 'dn'}">${sgn(r.expectancy_r)}</td><td>${r.oos_trades}</td><td>${r.oos_win_rate == null ? '–' : num(r.oos_win_rate, 1)}</td>
      <td class="${r.oos_expectancy_r > 0 ? 'up' : 'dn'}">${sgn(r.oos_expectancy_r)}</td><td class="l ${c}">${v}</td></tr>`; }).join('') + '</tbody></table></div>';
}

// ======================= tabs ==============================================
const TABS = ['signals', 'log', 'perf', 'logic'];
function tab(t) { if (!TABS.includes(t)) t = 'signals';
  for (const b of document.querySelectorAll('nav.tabs button')) b.setAttribute('aria-selected', b.dataset.tab === t);
  for (const x of TABS) $('tab-' + x).hidden = x !== t;
  if (t === 'perf' && $('pf-eq')._draw) $('pf-eq')._draw();
  try { if (location.hash !== '#' + t) history.replaceState(null, '', '#' + t) } catch (e) {} }
document.querySelector('nav.tabs').addEventListener('click', e => { const b = e.target.closest('button'); if (b && D) tab(b.dataset.tab); });
addEventListener('hashchange', () => D && tab((location.hash || '#signals').slice(1)));

// ======================= logic tab =========================================
function renderLogic() {
  const c = D.cfg, groups = uniq(Object.values(P).map(p => p.group));
  $('logic').innerHTML = `
  <h2>How a signal is produced</h2>
  <ol><li><b>Universe.</b> India F&amp;O stocks, other Nifty 500 stocks (India cash), S&amp;P 500 + Nasdaq 100, the main commodity futures, the main Indian, US and global indices, and 15 large cryptocurrencies, on 4-hour, daily and weekly candles from Yahoo Finance. 4-hour candles split each exchange session into a morning and an afternoon candle (NSE 09:15–13:15 and 13:15–15:30 IST; NYSE 09:30–13:30 and 13:30–16:00 ET), and run on the clock (00:00, 04:00 … UTC) for crypto and commodities. Their volume is compared with the same half of the day on earlier days.</li>
  <li><b>Only finished candles.</b> A candle that's still forming (today's daily bar during market hours, the current hour, this week's bar before Friday's close) is ignored. That way a signal can't appear and then vanish.</li>
  <li><b>Liquidity filter (stocks).</b> Price ≥ ${c.min_price} and an average traded value of about ₹2 Cr or $20M a day.</li>
  <li><b>Swing points.</b> A swing high is the highest high of ${c.pivot_k} bars on each side, and a swing low is the mirror. A swing point only counts once those ${c.pivot_k} later bars exist, so nothing peeks at the future.</li>
  <li><b>Pattern lines.</b> Lines are drawn through the last two swing highs and the last two swing lows. Their slopes, and whether they converge, run parallel or widen, decide the pattern (see the catalogue). Every close since the pattern started must have stayed inside the lines, within ${num(c.tol, 1)}%.</li>
  <li><b>The break.</b> It must be the first close beyond the line, by at least ${num(c.buffer, 1)}%, on at least ${c.vol}× average volume (${c.box_vol}× for tight bases). Instruments without volume data skip that check.</li>
  <li><b>One label per bar.</b> If several patterns break on the same bar, the most specific one is used. The others appear as “+ also” and add confluence points.</li></ol>
  <h2>Pattern catalogue</h2>
  ${groups.map(g => `<h3>${esc(g)}</h3><div class="scroll"><table class="cat"><tbody>${Object.entries(P).filter(([, p]) => p.group === g).map(([, p]) =>
    `<tr><td style="width:190px"><b>${esc(p.name)}</b><br><span class="sub">${p.bias > 0 ? 'usually bullish' : p.bias < 0 ? 'usually bearish' : 'either way'}</span></td><td>${esc(p.rule)}</td></tr>`).join('')}</tbody></table></div>`).join('')}
  <h2>Stop-loss and targets</h2>
  <p>Targets come from the pattern's own size (its <b>height</b>), the classic “measured move”:</p>
  <ul><li><b>Height</b> = the channel or rectangle width; the widest part of a triangle or wedge; the depth of a double top or bottom; head to neckline for head &amp; shoulders; the box for a tight base; the range under a horizontal level; the widest line-to-price gap for a trendline; and the pole for flags and pennants.</li>
  <li><b>Target 1</b> = the broken line + ${c.t1_mult} × height. For flags and pennants it's ${c.flag_t1} × the pole. The backtest, the confidence % and the trade log all measure this target.</li>
  <li><b>Target 2</b> = the broken line + ${c.t2_mult} × height. For flags and pennants it's the full pole.</li>
  <li><b>52-week high/low</b> uses the base of the last 20 bars under the high (or above the low) as its height. A trendline break uses the widest gap between the line and price while the line held.</li>
  <li><b>Stop-loss</b> is just beyond the most recent swing (plus ${c.stop_buffer_atr} ATR), but never more than ${c.stop_frac * 100}% of the height back inside the pattern. If price falls back to the middle of the pattern, the breakout has failed. It's always kept between ${c.min_stop_atr} and ${c.max_stop_atr} ATR from entry. ATR is the average bar range.</li>
  <li>Signals whose Target 1 is less than ${c.min_rr}× the risk are skipped. The pattern is too small relative to a sensible stop to be worth the trade. The <b>R:R T1</b> column shows each signal's reward-to-risk.</li></ul>
  <h2>Score (0–100)</h2>
  <div class="scroll"><table class="cat"><tbody>${Object.entries(D.score_parts).map(([k, p]) => `<tr><td style="width:140px"><b>${esc(k.replace('_', ' '))}</b> · ${p.max}</td><td>${esc(p.text)}</td></tr>`).join('')}</tbody></table></div>
  <h2>Confidence % and the trade log</h2>
  <p>Every pattern is replayed over history. Entry is the next bar's open. If a bar touches both the stop and the target, the stop counts first. Costs are ${c.cost} bps per side, and trades close after ${c.hold} bars at most (daily). Confidence is the share of similar past signals (same timeframe, segment, pattern, direction and score band) that ended in profit. Small groups are pulled toward their broader average.</p>
  <p>The <b>Trade log</b> applies exactly the same rules to every signal published from the day you set this up, so the <b>Performance</b> tab can show whether live results match history. “Seen late” marks 4-hour signals that formed between two scheduled runs. The entry assumed is still the next candle's open, so filter on “caught on their latest bar” for the fairest live numbers.</p>
  <div class="note">Honest breakout systems win roughly 35–55% of the time. They make money because winners are bigger than losers (1R). Positive expectancy matters more than a high win rate.</div>
  <h2>Segments and shorting</h2>
  <ul><li><b>India F&amp;O</b>: breakdowns can be traded with stock futures or puts.</li><li><b>India cash</b>: no overnight short selling, so breakdowns are marked “intraday-only short”. Treat them as warnings to exit or avoid.</li>
  <li><b>Commodities</b> are COMEX/NYMEX/CBOT futures in USD. MCX contracts track them closely but trade in INR, at different hours. <b>Crypto</b> trades around the clock, and its “daily” candle is the UTC day.</li></ul>
  <h2>Suggested selection criteria</h2>
  <ol><li><b>Proven patterns only.</b> Trade only those whose out-of-sample expectancy is positive on that timeframe (Performance → Backtest).</li>
  <li><b>Trade with the tide.</b> Breakouts above the 200-EMA with the benchmark rising, and breakdowns below it with the benchmark falling.</li>
  <li><b>Volume confirms</b>: 1.5× or more. <b>Pattern bias agrees.</b> <b>Score 60+.</b></li>
  <li><b>Don't chase.</b> Skip signals more than about 0.5R past entry, or that already hit T1 or the stop.</li>
  <li><b>Timeframes agree.</b> A daily break in the same direction as a weekly one is stronger.</li>
  <li><b>Size by the stop.</b> Risk 0.5–1% of capital per trade. The calculator in each signal does the maths.</li>
  <li><b>Review monthly.</b> In Performance → Live, group by pattern and by timeframe. Drop whatever is losing over 50+ trades.</li></ol>
  <p class="sub">${esc(D.meta.disclaimer)}</p>`;
}

boot();
}
</script></body></html>
"""
