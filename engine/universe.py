"""Symbol universes, grouped into segments:

  india_fno    NSE stocks with futures & options (can be shorted positionally)
  india_cash   other Nifty 500 stocks (cash market: no overnight shorting)
  us           S&P 500 + Nasdaq 100
  commodities  main COMEX/NYMEX/CBOT futures
  indices      main Indian, US and global indices (+ India VIX, dollar index)
  crypto       large-cap coins vs USD

Live index constituents are fetched at run time; static fallbacks are used only
if the download fails (they can go stale, so a warning is printed)."""
from __future__ import annotations

import io
import os
import sys

import pandas as pd
import requests

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}

SEGMENT_LABELS = {"india_fno": "India F&O", "india_cash": "India cash", "us": "US stocks",
                  "commodities": "Commodities", "indices": "Indices", "crypto": "Crypto"}

INDICES = {
    # India
    "^NSEI": "NIFTY 50", "^NSEBANK": "NIFTY BANK", "^BSESN": "SENSEX", "^CNXIT": "NIFTY IT",
    "NIFTY_FIN_SERVICE.NS": "NIFTY FIN SERVICE", "^NSEMDCP50": "NIFTY MIDCAP 50", "^CNXAUTO": "NIFTY AUTO",
    "^CNXPHARMA": "NIFTY PHARMA", "^CNXMETAL": "NIFTY METAL", "^CNXFMCG": "NIFTY FMCG", "^CNXENERGY": "NIFTY ENERGY",
    "^CNXREALTY": "NIFTY REALTY", "^CNXPSUBANK": "NIFTY PSU BANK", "^INDIAVIX": "INDIA VIX",
    # US
    "^GSPC": "S&P 500", "^NDX": "NASDAQ 100", "^DJI": "DOW JONES", "^RUT": "RUSSELL 2000", "^VIX": "CBOE VIX",
    "^SOX": "PHLX SEMICONDUCTOR",
    # global
    "^FTSE": "FTSE 100", "^GDAXI": "DAX", "^FCHI": "CAC 40", "^STOXX50E": "EURO STOXX 50", "^N225": "NIKKEI 225",
    "^HSI": "HANG SENG", "000001.SS": "SHANGHAI COMPOSITE", "DX-Y.NYB": "US DOLLAR INDEX",
}
INDEX_REGION = {k: ("india" if (k in ("^NSEI", "^NSEBANK", "^BSESN", "^INDIAVIX", "^NSEMDCP50") or k.startswith("^CNX")
                                or k.endswith(".NS")) else
                    "us" if k in ("^GSPC", "^NDX", "^DJI", "^RUT", "^VIX", "^SOX", "DX-Y.NYB") else
                    "europe" if k in ("^FTSE", "^GDAXI", "^FCHI", "^STOXX50E") else "asia") for k in INDICES}

COMMODITIES = {
    "GC=F": "Gold", "SI=F": "Silver", "PL=F": "Platinum", "HG=F": "Copper", "CL=F": "Crude oil (WTI)",
    "BZ=F": "Brent crude", "NG=F": "Natural gas", "RB=F": "Gasoline", "HO=F": "Heating oil", "ZC=F": "Corn",
    "ZW=F": "Wheat", "ZS=F": "Soybeans", "KC=F": "Coffee", "SB=F": "Sugar", "CT=F": "Cotton",
}

CRYPTO = {
    "BTC-USD": "Bitcoin", "ETH-USD": "Ethereum", "SOL-USD": "Solana", "BNB-USD": "BNB", "XRP-USD": "XRP",
    "ADA-USD": "Cardano", "DOGE-USD": "Dogecoin", "AVAX-USD": "Avalanche", "LINK-USD": "Chainlink",
    "DOT-USD": "Polkadot", "LTC-USD": "Litecoin", "BCH-USD": "Bitcoin Cash", "TRX-USD": "TRON",
    "XLM-USD": "Stellar", "ATOM-USD": "Cosmos",
}

BENCHMARK = {"india": "^NSEI", "us": "^GSPC", "crypto": "BTC-USD"}
SESSION_CLOSE_UTC = {"india": 10.25, "us": 21.0, "europe": 16.75, "asia": 8.5, "commodities": 22.0, "crypto": 24.0}

SECTORS: dict[str, str] = {}
SEGMENT: dict[str, str] = {}
FNO: set[str] = set()

_NSE_URLS = {
    "nifty50": ["https://archives.nseindia.com/content/indices/ind_nifty50list.csv",
                "https://www.niftyindices.com/IndexConstituent/ind_nifty50list.csv"],
    "nifty200": ["https://archives.nseindia.com/content/indices/ind_nifty200list.csv",
                 "https://www.niftyindices.com/IndexConstituent/ind_nifty200list.csv"],
    "nifty500": ["https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
                 "https://www.niftyindices.com/IndexConstituent/ind_nifty500list.csv"],
}
_FNO_URLS = ["https://archives.nseindia.com/content/fo/fo_mktlots.csv",
             "https://nsearchives.nseindia.com/content/fo/fo_mktlots.csv"]

_FALLBACK_INDIA = """RELIANCE HDFCBANK ICICIBANK INFY TCS BHARTIARTL SBIN ITC LT KOTAKBANK AXISBANK
HINDUNILVR BAJFINANCE MARUTI SUNPHARMA HCLTECH M&M NTPC TITAN ULTRACEMCO ASIANPAINT POWERGRID
ONGC TATASTEEL JSWSTEEL WIPRO COALINDIA ADANIPORTS ADANIENT BAJAJFINSV NESTLEIND GRASIM TECHM
HINDALCO CIPLA DRREDDY EICHERMOT BAJAJ-AUTO HEROMOTOCO BRITANNIA APOLLOHOSP DIVISLAB SBILIFE
HDFCLIFE TATACONSUM BEL TRENT SHRIRAMFIN JIOFIN HAL""".split()

_FALLBACK_US = """AAPL MSFT NVDA AMZN GOOGL META AVGO TSLA BRK-B JPM LLY V UNH XOM MA COST HD PG JNJ
NFLX ABBV BAC CRM ORCL AMD KO PEP CVX MRK TMO ADBE WMT LIN ACN MCD CSCO ABT WFC DHR INTU QCOM TXN
AMAT GE CAT IBM NOW ISRG UBER PLTR MU GS MS BKNG AMGN PFE LRCX PANW ANET KLAC SNPS CDNS""".split()


def _get(url):
    r = requests.get(url, headers=UA, timeout=20)
    r.raise_for_status()
    return r.text


def nse_index(name):
    for url in _NSE_URLS[name]:
        try:
            df = pd.read_csv(io.StringIO(_get(url))).dropna(subset=["Symbol"])
            syms = df["Symbol"].astype(str).str.strip().tolist()
            if "Industry" in df:
                for sy, ind in zip(syms, df["Industry"].astype(str)):
                    SECTORS[sy + ".NS"] = ind.strip().title()
            if syms:
                return [s + ".NS" for s in syms]
        except Exception:
            continue
    print(f"[universe] WARNING: could not download {name} list, using static fallback", file=sys.stderr)
    return [s + ".NS" for s in _FALLBACK_INDIA]


def fno_stocks():
    """Stocks with F&O contracts on NSE (index underlyings removed)."""
    if FNO:
        return sorted(FNO)
    for url in _FNO_URLS:
        try:
            df = pd.read_csv(io.StringIO(_get(url)))
            df.columns = [c.strip().upper() for c in df.columns]
            col = "SYMBOL" if "SYMBOL" in df else df.columns[1]
            syms = [s.strip() for s in df[col].astype(str)]
            syms = [s for s in syms if s and s.upper() != "SYMBOL" and "NIFTY" not in s.upper()
                    and s.upper() not in ("SENSEX", "BANKEX")]
            if len(syms) > 50:
                FNO.update(s + ".NS" for s in syms)
                return sorted(FNO)
        except Exception:
            continue
    print("[universe] WARNING: could not download the NSE F&O list; treating Nifty 200 as F&O", file=sys.stderr)
    FNO.update(nse_index("nifty200"))
    return sorted(FNO)


def _wiki_table(url, col_candidates):
    tables = pd.read_html(io.StringIO(_get(url)))
    for t in tables:
        for c in col_candidates:
            if c in t.columns:
                t = t.dropna(subset=[c])
                syms = t[c].astype(str).str.replace(".", "-", regex=False).str.strip().tolist()
                sec = next((x for x in ("GICS Sector", "ICB Industry[14]", "ICB Industry") if x in t.columns), None)
                if sec:
                    for sy, v in zip(syms, t[sec].astype(str)):
                        SECTORS.setdefault(sy, v.strip())
                return syms
    raise ValueError("table not found")


def sp500():
    try:
        return _wiki_table("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies", ("Symbol",))
    except Exception:
        print("[universe] WARNING: could not download S&P 500 list, using static fallback", file=sys.stderr)
        return list(_FALLBACK_US)


def nasdaq100():
    try:
        return _wiki_table("https://en.wikipedia.org/wiki/Nasdaq-100", ("Ticker", "Symbol"))
    except Exception:
        print("[universe] WARNING: could not download Nasdaq-100 list, using static fallback", file=sys.stderr)
        return list(_FALLBACK_US)


def segment_of(symbol):
    if symbol in SEGMENT:
        return SEGMENT[symbol]
    s = symbol.upper()
    if symbol in INDICES:
        return "indices"
    if symbol in COMMODITIES or s.endswith("=F"):
        return "commodities"
    if symbol in CRYPTO or s.endswith("-USD"):
        return "crypto"
    if s.endswith(".NS") or s.endswith(".BO"):
        return "india_fno" if symbol in FNO else "india_cash"
    return "us"


def region_of(symbol):
    """Which market's session/benchmark applies."""
    seg = segment_of(symbol)
    if seg in ("india_fno", "india_cash"):
        return "india"
    if seg == "indices":
        return INDEX_REGION.get(symbol, "us")
    return {"us": "us", "commodities": "commodities", "crypto": "crypto"}[seg]


def benchmark_of(symbol):
    b = BENCHMARK.get(region_of(symbol))
    return None if b == symbol else b


def market_of(symbol):  # kept for older callers: the segment is the "market" used in calibration
    return segment_of(symbol)


def name_of(symbol):
    return INDICES.get(symbol) or COMMODITIES.get(symbol) or CRYPTO.get(symbol) or symbol.replace(".NS", "")


def sector_of(symbol):
    seg = segment_of(symbol)
    if seg in ("indices", "commodities", "crypto"):
        return SEGMENT_LABELS[seg]
    return SECTORS.get(symbol, "Other")


def shortable(symbol):
    """India cash-segment stocks can't be shorted overnight (intraday only)."""
    return segment_of(symbol) != "india_cash"


def uses_liquidity_filter(symbol):
    return segment_of(symbol) in ("india_fno", "india_cash", "us")


TV_SYMBOL = {
    "^NSEI": "NSE:NIFTY", "^NSEBANK": "NSE:BANKNIFTY", "^BSESN": "BSE:SENSEX", "^CNXIT": "NSE:CNXIT",
    "NIFTY_FIN_SERVICE.NS": "NSE:CNXFINANCE", "^NSEMDCP50": "NSE:NIFTYMIDCAP50", "^CNXAUTO": "NSE:CNXAUTO",
    "^CNXPHARMA": "NSE:CNXPHARMA", "^CNXMETAL": "NSE:CNXMETAL", "^CNXFMCG": "NSE:CNXFMCG", "^CNXENERGY": "NSE:CNXENERGY",
    "^CNXREALTY": "NSE:CNXREALTY", "^CNXPSUBANK": "NSE:CNXPSUBANK", "^INDIAVIX": "NSE:INDIAVIX",
    "^GSPC": "SP:SPX", "^NDX": "NASDAQ:NDX", "^DJI": "DJ:DJI", "^RUT": "TVC:RUT", "^VIX": "TVC:VIX", "^SOX": "NASDAQ:SOX",
    "^FTSE": "TVC:UKX", "^GDAXI": "XETR:DAX", "^FCHI": "TVC:CAC40", "^STOXX50E": "TVC:SX5E", "^N225": "TVC:NI225",
    "^HSI": "TVC:HSI", "000001.SS": "SSE:000001", "DX-Y.NYB": "TVC:DXY",
    "GC=F": "COMEX:GC1!", "SI=F": "COMEX:SI1!", "PL=F": "NYMEX:PL1!", "HG=F": "COMEX:HG1!", "CL=F": "NYMEX:CL1!",
    "BZ=F": "TVC:UKOIL", "NG=F": "NYMEX:NG1!", "RB=F": "NYMEX:RB1!", "HO=F": "NYMEX:HO1!", "ZC=F": "CBOT:ZC1!",
    "ZW=F": "CBOT:ZW1!", "ZS=F": "CBOT:ZS1!", "KC=F": "ICEUS:KC1!", "SB=F": "ICEUS:SB1!", "CT=F": "ICEUS:CT1!",
}
TV_INTERVAL = {"1h": "60", "4h": "240", "1d": "D", "1wk": "W"}


def tv_symbol(symbol):
    """The same instrument in TradingView's EXCHANGE:TICKER form."""
    if symbol in TV_SYMBOL:
        return TV_SYMBOL[symbol]
    s = symbol.upper()
    if s.endswith(".NS"):
        return "NSE:" + symbol[:-3]
    if s.endswith(".BO"):
        return "BSE:" + symbol[:-3]
    if s.endswith("-USD"):
        return "BINANCE:" + symbol[:-4] + "USDT"
    return symbol.replace("-", ".")  # US stocks: TradingView picks the listing exchange


def tv_url(symbol, tf):
    from urllib.parse import quote
    return f"https://www.tradingview.com/chart/?symbol={quote(tv_symbol(symbol))}&interval={TV_INTERVAL.get(tf, 'D')}"


def _tag(syms, seg):
    for s in syms:
        SEGMENT.setdefault(s, seg)
    return syms


def resolve(spec):
    """spec: comma-separated universe names and/or a .txt file of Yahoo tickers.
    Names: india_fno, india_cash, india, us, sp500, nasdaq100, nifty50/200/500,
    commodities, indices, crypto, all."""
    out = []
    for part in [p.strip() for p in spec.split(",") if p.strip()]:
        key = part.lower()
        if key in ("india_fno", "fno"):
            out += _tag(fno_stocks(), "india_fno")
        elif key == "india_cash":
            fno = set(fno_stocks())
            out += _tag([s for s in nse_index("nifty500") if s not in fno], "india_cash")
        elif key == "india":
            out += resolve("india_fno,india_cash")
        elif key in _NSE_URLS:
            fno = set(fno_stocks())
            out += [s for s in nse_index(key)]
            for s in out:
                if s.endswith(".NS"):
                    SEGMENT.setdefault(s, "india_fno" if s in fno else "india_cash")
        elif key == "sp500":
            out += _tag(sp500(), "us")
        elif key == "nasdaq100":
            out += _tag(nasdaq100(), "us")
        elif key == "us":
            out += _tag(sp500() + nasdaq100(), "us")
        elif key == "commodities":
            out += _tag(list(COMMODITIES), "commodities")
        elif key == "indices":
            out += _tag(list(INDICES), "indices")
        elif key == "crypto":
            out += _tag(list(CRYPTO), "crypto")
        elif key == "all":
            out += resolve("india,us,commodities,indices,crypto")
        elif os.path.isfile(part):
            with open(part) as f:
                out += [ln.split("#")[0].strip() for ln in f if ln.split("#")[0].strip()]
        else:
            out.append(part)
    seen, uniq = set(), []
    for s in out:
        if s not in seen:
            seen.add(s)
            uniq.append(s)
    return uniq
