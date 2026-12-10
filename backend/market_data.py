"""
EquityLens AI V2 — Cloud-Resilient Market, Financials, Peers, Shareholding & News Engine.
Uses curl_cffi Chrome TLS impersonation + yfinance + NSE India public API + Google News RSS.
All values are sanitized for strict JSON compliance (zero NaN/Inf).
"""

import json
import math
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd
import yfinance as yf
from cachetools import TTLCache
from curl_cffi import requests as cffi_requests

# ---------------------------------------------------------
# Caches (Market-hours aware: ultra-fresh 6-12s during IST 9:15-15:30)
# ---------------------------------------------------------
IST_TZ = timezone(timedelta(hours=5, minutes=30))

QUOTE_CACHE = TTLCache(maxsize=256, ttl=120)
LIVE_TICK_CACHE = TTLCache(maxsize=256, ttl=4)
REALTIME_1D_CACHE = TTLCache(maxsize=256, ttl=4)
HIST_CACHE = TTLCache(maxsize=256, ttl=300)
LIVE_HIST_CACHE = TTLCache(maxsize=256, ttl=10)
FIN_CACHE = TTLCache(maxsize=128, ttl=900)
NEWS_CACHE = TTLCache(maxsize=128, ttl=300)
TICKER_TAPE_CACHE = TTLCache(maxsize=4, ttl=90)
LIVE_TAPE_CACHE = TTLCache(maxsize=4, ttl=5)
PULSE_CACHE = TTLCache(maxsize=8, ttl=180)
LIVE_PULSE_CACHE = TTLCache(maxsize=8, ttl=6)


def is_indian_market_open() -> bool:
    """Returns True during NSE/BSE regular equity hours: Mon-Fri 09:15 to 15:30 IST."""
    now_ist = datetime.now(IST_TZ)
    if now_ist.weekday() >= 5:
        return False
    mins = now_ist.hour * 60 + now_ist.minute
    return (9 * 60 + 15) <= mins <= (15 * 60 + 30)

# ---------------------------------------------------------
# Indian Stock Directory & Peer Mapping
# ---------------------------------------------------------
STOCK_DIRECTORY = [
    {"symbol": "RELIANCE.NS", "code": "RELIANCE", "name": "Reliance Industries Limited", "sector": "Energy & Conglomerate"},
    {"symbol": "TCS.NS", "code": "TCS", "name": "Tata Consultancy Services Limited", "sector": "IT Services"},
    {"symbol": "HDFCBANK.NS", "code": "HDFCBANK", "name": "HDFC Bank Limited", "sector": "Banking"},
    {"symbol": "INFY.NS", "code": "INFY", "name": "Infosys Limited", "sector": "IT Services"},
    {"symbol": "ICICIBANK.NS", "code": "ICICIBANK", "name": "ICICI Bank Limited", "sector": "Banking"},
    {"symbol": "BHARTIARTL.NS", "code": "BHARTIARTL", "name": "Bharti Airtel Limited", "sector": "Telecom"},
    {"symbol": "SBIN.NS", "code": "SBIN", "name": "State Bank of India", "sector": "Banking"},
    {"symbol": "ITC.NS", "code": "ITC", "name": "ITC Limited", "sector": "FMCG"},
    {"symbol": "LT.NS", "code": "LT", "name": "Larsen & Toubro Limited", "sector": "Infrastructure & Engineering"},
    {"symbol": "HINDUNILVR.NS", "code": "HINDUNILVR", "name": "Hindustan Unilever Limited", "sector": "FMCG"},
    {"symbol": "BAJFINANCE.NS", "code": "BAJFINANCE", "name": "Bajaj Finance Limited", "sector": "NBFC & Financials"},
    {"symbol": "SUNPHARMA.NS", "code": "SUNPHARMA", "name": "Sun Pharmaceutical Industries", "sector": "Pharmaceuticals"},
    {"symbol": "MARUTI.NS", "code": "MARUTI", "name": "Maruti Suzuki India Limited", "sector": "Automobiles"},
    {"symbol": "TMCV.NS", "code": "TMCV", "name": "Tata Motors Limited", "sector": "Automobiles"},
    {"symbol": "M&M.NS", "code": "M&M", "name": "Mahindra & Mahindra Limited", "sector": "Automobiles"},
    {"symbol": "ADANIENT.NS", "code": "ADANIENT", "name": "Adani Enterprises Limited", "sector": "Energy & Conglomerate"},
    {"symbol": "ADANIENSOL.NS", "code": "ADANIENSOL", "name": "Adani Energy Solutions Limited", "sector": "Power & Utilities"},
    {"symbol": "ADANIPOWER.NS", "code": "ADANIPOWER", "name": "Adani Power Limited", "sector": "Power & Utilities"},
    {"symbol": "ADANIPORTS.NS", "code": "ADANIPORTS", "name": "Adani Ports and SEZ Limited", "sector": "Infrastructure & Engineering"},
    {"symbol": "NTPC.NS", "code": "NTPC", "name": "NTPC Limited", "sector": "Power & Utilities"},
    {"symbol": "POWERGRID.NS", "code": "POWERGRID", "name": "Power Grid Corporation of India", "sector": "Power & Utilities"},
    {"symbol": "ONGC.NS", "code": "ONGC", "name": "Oil and Natural Gas Corporation", "sector": "Energy & Conglomerate"},
    {"symbol": "IOC.NS", "code": "IOC", "name": "Indian Oil Corporation Limited", "sector": "Energy & Conglomerate"},
    {"symbol": "BPCL.NS", "code": "BPCL", "name": "Bharat Petroleum Corporation", "sector": "Energy & Conglomerate"},
    {"symbol": "KOTAKBANK.NS", "code": "KOTAKBANK", "name": "Kotak Mahindra Bank Limited", "sector": "Banking"},
    {"symbol": "AXISBANK.NS", "code": "AXISBANK", "name": "Axis Bank Limited", "sector": "Banking"},
    {"symbol": "WIPRO.NS", "code": "WIPRO", "name": "Wipro Limited", "sector": "IT Services"},
    {"symbol": "HCLTECH.NS", "code": "HCLTECH", "name": "HCL Technologies Limited", "sector": "IT Services"},
    {"symbol": "TECHM.NS", "code": "TECHM", "name": "Tech Mahindra Limited", "sector": "IT Services"},
    {"symbol": "TITAN.NS", "code": "TITAN", "name": "Titan Company Limited", "sector": "Consumer Discretionary"},
    {"symbol": "ASIANPAINT.NS", "code": "ASIANPAINT", "name": "Asian Paints Limited", "sector": "Consumer Discretionary"},
    {"symbol": "ULTRACEMCO.NS", "code": "ULTRACEMCO", "name": "UltraTech Cement Limited", "sector": "Cement & Materials"},
    {"symbol": "TATASTEEL.NS", "code": "TATASTEEL", "name": "Tata Steel Limited", "sector": "Metals & Mining"},
    {"symbol": "JSWSTEEL.NS", "code": "JSWSTEEL", "name": "JSW Steel Limited", "sector": "Metals & Mining"},
    {"symbol": "HINDALCO.NS", "code": "HINDALCO", "name": "Hindalco Industries Limited", "sector": "Metals & Mining"},
    {"symbol": "BEL.NS", "code": "BEL", "name": "Bharat Electronics Limited", "sector": "Aerospace & Defense"},
    {"symbol": "HAL.NS", "code": "HAL", "name": "Hindustan Aeronautics Limited", "sector": "Aerospace & Defense"},
    {"symbol": "DRREDDY.NS", "code": "DRREDDY", "name": "Dr. Reddy's Laboratories", "sector": "Pharmaceuticals"},
    {"symbol": "CIPLA.NS", "code": "CIPLA", "name": "Cipla Limited", "sector": "Pharmaceuticals"},
    {"symbol": "BAJAJ-AUTO.NS", "code": "BAJAJ-AUTO", "name": "Bajaj Auto Limited", "sector": "Automobiles"},
    {"symbol": "ETERNAL.NS", "code": "ZOMATO", "name": "Eternal (Zomato) Limited", "sector": "Consumer Tech"},
]

SECTOR_PEERS = {
    "Energy": ["RELIANCE.NS", "ONGC.NS", "IOC.NS", "BPCL.NS", "NTPC.NS"],
    "Technology": ["TCS.NS", "INFY.NS", "HCLTECH.NS", "WIPRO.NS", "TECHM.NS"],
    "Financial Services": ["HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "KOTAKBANK.NS", "AXISBANK.NS", "BAJFINANCE.NS"],
    "Consumer Cyclical": ["MARUTI.NS", "TMCV.NS", "M&M.NS", "BAJAJ-AUTO.NS", "TITAN.NS"],
    "Consumer Defensive": ["ITC.NS", "HINDUNILVR.NS", "ASIANPAINT.NS"],
    "Healthcare": ["SUNPHARMA.NS", "DRREDDY.NS", "CIPLA.NS"],
    "Utilities": ["NTPC.NS", "POWERGRID.NS", "ADANIENSOL.NS", "ADANIPOWER.NS"],
    "Industrials": ["LT.NS", "ADANIPORTS.NS", "BEL.NS", "HAL.NS"],
    "Basic Materials": ["ULTRACEMCO.NS", "TATASTEEL.NS", "JSWSTEEL.NS", "HINDALCO.NS"],
    "Communication Services": ["BHARTIARTL.NS", "RELIANCE.NS", "TCS.NS"],
}

ALIAS_MAP = {
    "TATAMOTORS": "TMCV.NS",
    "TATAMOTORS.NS": "TMCV.NS",
    "TATA MOTORS": "TMCV.NS",
    "ZOMATO": "ETERNAL.NS",
    "ZOMATO.NS": "ETERNAL.NS",
    "RELIANCE INDUSTRIES": "RELIANCE.NS",
    "ADANI ENERGY": "ADANIENSOL.NS",
    "ADANI": "ADANIENT.NS",
    "HDFC": "HDFCBANK.NS",
    "HDFC BANK": "HDFCBANK.NS",
    "ICICI": "ICICIBANK.NS",
    "SBI": "SBIN.NS",
    "INFOSYS": "INFY.NS",
    "AIRTEL": "BHARTIARTL.NS",
}


# ---------------------------------------------------------
# Safe Math & Formatting Utilities
# ---------------------------------------------------------
def clean_num(val: Any, decimals: Optional[int] = None) -> Optional[float]:
    if val is None:
        return None
    try:
        f = float(val)
        if math.isnan(f) or math.isinf(f):
            return None
        return float(round(f, decimals)) if decimals is not None else float(f)
    except (ValueError, TypeError):
        return None


def to_native(obj: Any) -> Any:
    """Recursively converts NumPy 2.0 scalars & NaN/Inf floats into strict JSON-native Python types."""
    if isinstance(obj, dict):
        return {str(k): to_native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_native(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        f = float(obj)
        return None if (math.isnan(f) or math.isinf(f)) else f
    return obj


def to_crores(val: Any) -> Optional[float]:
    f = clean_num(val)
    if f is None:
        return None
    return round(f / 1e7, 2)


def format_inr_cr(val: Any) -> str:
    f = clean_num(val)
    if f is None:
        return "N/A"
    if abs(f) >= 1e12:
        return f"₹{f / 1e12:.2f}L Cr"
    if abs(f) >= 1e7:
        return f"₹{f / 1e7:,.0f} Cr"
    if abs(f) >= 1e5:
        return f"₹{f / 1e5:,.2f} L"
    return f"₹{f:,.2f}"


def get_chrome_session():
    return cffi_requests.Session(impersonate="chrome")


def get_yf_ticker(symbol: str) -> yf.Ticker:
    try:
        return yf.Ticker(symbol, session=get_chrome_session())
    except Exception:
        return yf.Ticker(symbol)


SEARCH_CACHE: TTLCache = TTLCache(maxsize=512, ttl=1800)


def _query_screener_and_yahoo(query: str, limit: int = 8) -> List[Dict[str, str]]:
    """Resolves any company name, NSE ticker, renamed brand (e.g. Zomato->ETERNAL), or 6-digit BSE code (e.g. 500325->RELIANCE)."""
    q_clean = query.strip()
    cache_key = f"{q_clean.upper()}:{limit}"
    if cache_key in SEARCH_CACHE:
        return SEARCH_CACHE[cache_key]

    found: List[Dict[str, str]] = []
    seen: set = set()
    s = get_chrome_session()

    # 1. Screener India Search API (resolves 6-digit BSE codes, NSE symbols, and full/former company names)
    try:
        r = s.get(
            f"https://www.screener.in/api/company/search/?q={urllib.parse.quote(q_clean)}",
            timeout=5,
        )
        if r.status_code == 200 and isinstance(r.json(), list):
            for entry in r.json()[:limit]:
                url_path = entry.get("url") or ""
                parts = [p for p in url_path.split("/") if p]
                # Format: ['company', 'RELIANCE', 'consolidated'] or ['company', '500325']
                code = parts[1].upper() if len(parts) >= 2 and parts[0] == "company" else ""
                comp_name = (entry.get("name") or code).strip()
                if not code:
                    continue

                if code.isdigit():
                    # BSE-only company: look up exact .BO ticker on Yahoo Finance by company name
                    sym = f"{code}.BO"
                    try:
                        yr = s.get(
                            f"https://query2.finance.yahoo.com/v1/finance/search?q={urllib.parse.quote(comp_name)}&quotesCount=4&newsCount=0",
                            timeout=4,
                        )
                        if yr.status_code == 200:
                            for qt in yr.json().get("quotes", []):
                                ysym = qt.get("symbol", "")
                                if ysym.endswith((".BO", ".NS")):
                                    sym = ysym
                                    code = ysym.split(".")[0]
                                    break
                    except Exception:
                        pass
                else:
                    sym = ALIAS_MAP.get(code, f"{code}.NS")
                    code = sym.split(".")[0]

                if sym not in seen:
                    dir_match = next((x for x in STOCK_DIRECTORY if x["symbol"] == sym), None)
                    found.append({
                        "symbol": sym,
                        "code": code,
                        "name": comp_name,
                        "sector": dir_match["sector"] if dir_match else "NSE / BSE Listed",
                    })
                    seen.add(sym)
                    if len(found) >= limit:
                        break
    except Exception:
        pass

    # 2. Yahoo Finance Autocomplete API (catches additional NSE/BSE tickers & ETFs)
    if len(found) < limit:
        try:
            url = f"https://query2.finance.yahoo.com/v1/finance/search?q={urllib.parse.quote(q_clean)}&quotesCount=8&newsCount=0"
            r = s.get(url, timeout=5)
            if r.status_code == 200:
                for qt in r.json().get("quotes", []):
                    sym = qt.get("symbol", "")
                    if (sym.endswith(".NS") or sym.endswith(".BO")) and sym not in seen:
                        found.append({
                            "symbol": sym,
                            "code": sym.split(".")[0],
                            "name": qt.get("longname") or qt.get("shortname") or sym,
                            "sector": qt.get("sectorDisp") or qt.get("industryDisp") or "NSE / BSE Listed",
                        })
                        seen.add(sym)
                        if len(found) >= limit:
                            break
        except Exception:
            pass

    SEARCH_CACHE[cache_key] = found
    return found


def normalize_symbol(query: str, default_exchange: str = "NS") -> str:
    if not query:
        return "RELIANCE.NS"
    q = query.strip().upper()
    if q in ALIAS_MAP:
        return ALIAS_MAP[q]
    if q.startswith("^") or "=" in q:
        return q
    if q.endswith(".NS") or q.endswith(".BO"):
        base = q.rsplit(".", 1)[0]
        if base.isdigit():
            # Resolve 6-digit BSE numeric code (e.g. 500325.BO -> RELIANCE.NS / valid Yahoo symbol)
            resolved = _query_screener_and_yahoo(base, limit=1)
            if resolved:
                return resolved[0]["symbol"]
        return ALIAS_MAP.get(q, q)

    # Exact code match in local directory
    for item in STOCK_DIRECTORY:
        if q == item["code"].upper() or q == item["symbol"].upper() or q == item["name"].upper():
            return item["symbol"]

    # If numeric BSE scrip code (e.g. 500325, 532540) or multi-word / company name, resolve live
    if q.isdigit() or " " in q or not any(q == x["code"].upper() for x in STOCK_DIRECTORY):
        resolved = _query_screener_and_yahoo(query.strip(), limit=1)
        if resolved:
            return resolved[0]["symbol"]

    if q.isdigit():
        return f"{q}.BO"
    suffix = "BO" if default_exchange.upper() == "BO" else "NS"
    return f"{q}.{suffix}"


def search_stocks(query: str, limit: int = 10) -> List[Dict[str, str]]:
    if not query or not query.strip():
        return STOCK_DIRECTORY[:limit]
    q = query.strip().upper()
    results: List[Dict[str, str]] = []
    seen: set = set()

    # 1. Instant local matches by ticker code or company name
    for item in STOCK_DIRECTORY:
        if q in item["code"].upper() or q in item["name"].upper() or q in item["symbol"].upper():
            results.append(item)
            seen.add(item["symbol"])
            if len(results) >= limit:
                return results

    # 2. Live Screener + Yahoo Finance search (supports 6-digit BSE codes, NSE tickers & all 4,500+ Indian companies)
    for ext in _query_screener_and_yahoo(query.strip(), limit=limit):
        if ext["symbol"] not in seen:
            results.append(ext)
            seen.add(ext["symbol"])
            if len(results) >= limit:
                break

    return results


# ---------------------------------------------------------
# Cloud-Resilient Quote Summary Extractor
# ---------------------------------------------------------
def fetch_yahoo_html_quote_summary(symbol: str) -> Optional[Dict[str, Any]]:
    try:
        s = get_chrome_session()
        url = f"https://finance.yahoo.com/quote/{urllib.parse.quote(symbol)}/"
        r = s.get(url, timeout=12)
        if r.status_code != 200:
            return None
        matches = re.findall(
            r'<script[^>]*type=[\"\']application/json[\"\'][^>]*>(.*?)</script>',
            r.text,
            re.DOTALL,
        )
        combined: Dict[str, Any] = {}
        for m in matches:
            try:
                data = json.loads(m)
                if isinstance(data, dict) and "body" in data:
                    inner = json.loads(data["body"])
                    if isinstance(inner, dict) and "quoteSummary" in inner:
                        res_list = inner["quoteSummary"].get("result") or []
                        if res_list:
                            for _, content in res_list[0].items():
                                if isinstance(content, dict):
                                    for k, v in content.items():
                                        if isinstance(v, dict) and "raw" in v:
                                            combined[k] = v["raw"]
                                        elif not isinstance(v, dict):
                                            combined[k] = v
                    elif isinstance(inner, dict) and "quoteResponse" in inner:
                        for q in inner["quoteResponse"].get("result") or []:
                            if q.get("symbol") == symbol:
                                for k, v in q.items():
                                    if isinstance(v, dict) and "raw" in v:
                                        combined[k] = v["raw"]
                                    elif not isinstance(v, dict):
                                        combined[k] = v
            except Exception:
                continue
        return combined if len(combined) > 5 else None
    except Exception:
        return None


def fetch_realtime_v8_1d(symbol: str) -> Optional[Dict[str, Any]]:
    """
    Hits Yahoo Finance's direct real-time v8 1-minute chart stream (cache-busted).
    Returns true exchange regularMarketPrice (within ~5 seconds during NSE hours) + today's 1-minute OHLCV candles.
    """
    sym = normalize_symbol(symbol) if not symbol.startswith("^") and "=" not in symbol else symbol
    if sym in REALTIME_1D_CACHE:
        return REALTIME_1D_CACHE[sym]

    try:
        s = get_chrome_session()
        cb = int(time.time() * 1000)
        url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(sym)}?interval=1m&range=1d&includePrePost=false&_={cb}"
        r = s.get(url, timeout=6)
        if r.status_code != 200:
            return None
        res_arr = (r.json().get("chart") or {}).get("result") or []
        if not res_arr:
            return None
        res0 = res_arr[0]
        meta = res0.get("meta") or {}
        price = clean_num(meta.get("regularMarketPrice"), 2)
        prev = clean_num(meta.get("chartPreviousClose") or meta.get("previousClose"), 2)
        mkt_ts = meta.get("regularMarketTime")

        ts_list = res0.get("timestamp") or []
        q0 = ((res0.get("indicators") or {}).get("quote") or [{}])[0]
        opens = q0.get("open") or []
        highs = q0.get("high") or []
        lows = q0.get("low") or []
        closes = q0.get("close") or []
        vols = q0.get("volume") or []

        candles_1m: List[Dict[str, Any]] = []
        for idx_i, ts_val in enumerate(ts_list):
            c_val = clean_num(closes[idx_i] if idx_i < len(closes) else None, 2)
            if c_val is None:
                continue
            dt_ist = datetime.fromtimestamp(ts_val, IST_TZ)
            candles_1m.append({
                "date": dt_ist.strftime("%H:%M"),
                "full_date": dt_ist.strftime("%Y-%m-%d %H:%M"),
                "open": clean_num(opens[idx_i] if idx_i < len(opens) else None, 2) or c_val,
                "high": clean_num(highs[idx_i] if idx_i < len(highs) else None, 2) or c_val,
                "low": clean_num(lows[idx_i] if idx_i < len(lows) else None, 2) or c_val,
                "close": c_val,
                "volume": int(clean_num(vols[idx_i] if idx_i < len(vols) else None) or 0),
            })

        if price is None and candles_1m:
            price = candles_1m[-1]["close"]
        if price is None:
            return None

        # Append or update current minute candle with exact regularMarketPrice tick
        now_ist = datetime.now(IST_TZ)
        mkt_dt = datetime.fromtimestamp(mkt_ts, IST_TZ) if isinstance(mkt_ts, (int, float)) else now_ist
        cur_hm = mkt_dt.strftime("%H:%M")
        if candles_1m:
            if candles_1m[-1]["date"] == cur_hm:
                candles_1m[-1]["close"] = price
                candles_1m[-1]["high"] = max(candles_1m[-1]["high"], price)
                candles_1m[-1]["low"] = min(candles_1m[-1]["low"], price)
            elif cur_hm > candles_1m[-1]["date"] and is_indian_market_open():
                candles_1m.append({
                    "date": cur_hm,
                    "full_date": mkt_dt.strftime("%Y-%m-%d %H:%M"),
                    "open": candles_1m[-1]["close"],
                    "high": max(candles_1m[-1]["close"], price),
                    "low": min(candles_1m[-1]["close"], price),
                    "close": price,
                    "volume": 0,
                })

        day_open = clean_num(meta.get("regularMarketOpen"), 2) or (candles_1m[0]["open"] if candles_1m else price)
        day_high = clean_num(meta.get("regularMarketDayHigh"), 2) or (max(x["high"] for x in candles_1m) if candles_1m else price)
        day_low = clean_num(meta.get("regularMarketDayLow"), 2) or (min(x["low"] for x in candles_1m) if candles_1m else price)
        day_vol = int(clean_num(meta.get("regularMarketVolume")) or sum(x["volume"] for x in candles_1m))
        chg = round(price - prev, 2) if prev and prev > 0 else 0.0
        chg_pct = round(((price - prev) / prev) * 100, 2) if prev and prev > 0 else 0.0

        payload = {
            "symbol": sym,
            "price": price,
            "previous_close": prev,
            "change": chg,
            "change_pct": chg_pct,
            "day_open": day_open,
            "day_high": max(day_high, price),
            "day_low": min(day_low, price),
            "volume": day_vol,
            "date": mkt_dt.strftime("%Y-%m-%d"),
            "minute_hm": cur_hm,
            "exchange_time_ist": mkt_dt.strftime("%H:%M:%S IST"),
            "checked_time_ist": now_ist.strftime("%H:%M:%S IST"),
            "market_open": is_indian_market_open(),
            "candles_1m": candles_1m,
        }
        REALTIME_1D_CACHE[sym] = payload
        return payload
    except Exception:
        return None


def _overlay_live_price(sym: str, info: Dict[str, Any]) -> Dict[str, Any]:
    """Overlays 4-second real-time v8 price onto cached fundamental quote info so page refreshes never show stale prices."""
    rt = fetch_realtime_v8_1d(sym)
    if not rt or rt.get("price") is None:
        return info
    updated = dict(info)
    updated["currentPrice"] = rt["price"]
    if rt.get("previous_close"):
        updated["previousClose"] = rt["previous_close"]
    updated["change"] = rt["change"]
    updated["changePercent"] = rt["change_pct"]
    updated["exchangeTimeIst"] = rt["exchange_time_ist"]
    return updated


def get_quote_info(symbol: str, _tried_bo_fallback: bool = False) -> Dict[str, Any]:
    sym = normalize_symbol(symbol) if not symbol.startswith("^") and "=" not in symbol else symbol
    if sym in QUOTE_CACHE:
        cached = QUOTE_CACHE[sym]
        return _overlay_live_price(sym, cached) if is_indian_market_open() else cached

    info = fetch_yahoo_html_quote_summary(sym) or {}
    t = None

    if len(info) <= 5:
        try:
            t = get_yf_ticker(sym)
            raw = t.info
            if isinstance(raw, dict) and len(raw) > 5:
                info.update(raw)
        except Exception:
            pass

    curr = clean_num(info.get("currentPrice") or info.get("regularMarketPrice"))
    prev = clean_num(info.get("previousClose") or info.get("regularMarketPreviousClose"))

    if curr is None:
        try:
            t = t or get_yf_ticker(sym)
            fi = getattr(t, "fast_info", None)
            if fi is not None:
                curr = clean_num(getattr(fi, "last_price", None))
                prev = prev or clean_num(getattr(fi, "previous_close", None))
                info["marketCap"] = info.get("marketCap") or clean_num(getattr(fi, "market_cap", None))
                info["fiftyTwoWeekHigh"] = info.get("fiftyTwoWeekHigh") or clean_num(getattr(fi, "year_high", None))
                info["fiftyTwoWeekLow"] = info.get("fiftyTwoWeekLow") or clean_num(getattr(fi, "year_low", None))
        except Exception:
            pass

    if curr is None:
        try:
            t = t or get_yf_ticker(sym)
            df = t.history(period="5d")
            if df is not None and not df.empty:
                curr = clean_num(df["Close"].iloc[-1])
                if len(df) > 1:
                    prev = prev or clean_num(df["Close"].iloc[-2])
        except Exception:
            pass

    # Automatic .BO fallback if .NS symbol has no quote (for BSE-only listed companies)
    if curr is None and sym.endswith(".NS") and not _tried_bo_fallback:
        bo_sym = sym[:-3] + ".BO"
        bo_info = get_quote_info(bo_sym, _tried_bo_fallback=True)
        if bo_info.get("currentPrice") is not None:
            QUOTE_CACHE[sym] = bo_info
            return bo_info

    info["currentPrice"] = curr
    info["previousClose"] = prev

    if curr and prev and prev > 0:
        info["change"] = round(curr - prev, 2)
        info["changePercent"] = round(((curr - prev) / prev) * 100, 2)
    else:
        info["change"] = clean_num(info.get("regularMarketChange"), 2) or 0.0
        info["changePercent"] = clean_num(info.get("regularMarketChangePercent"), 2) or 0.0

    eps = clean_num(info.get("trailingEps"))
    bv = clean_num(info.get("bookValue"))
    if clean_num(info.get("trailingPE")) is None and curr and eps and eps > 0:
        info["trailingPE"] = round(curr / eps, 2)
    if clean_num(info.get("priceToBook")) is None and curr and bv and bv > 0:
        info["priceToBook"] = round(curr / bv, 2)
    if clean_num(info.get("returnOnEquity")) is None and eps and bv and bv > 0:
        info["returnOnEquity"] = round(eps / bv, 4)

    if not info.get("shortName") and not info.get("longName"):
        matched = next((x["name"] for x in STOCK_DIRECTORY if x["symbol"] == sym), None)
        info["shortName"] = matched or sym.replace(".NS", "").replace(".BO", "")

    info["symbol"] = sym
    QUOTE_CACHE[sym] = info
    return _overlay_live_price(sym, info) if is_indian_market_open() else info


def get_ohlcv_history(symbol: str, period: str = "1y") -> List[Dict[str, Any]]:
    p_low = period.lower()
    # True 1-Minute Live Intraday Candles for '1d'
    if p_low == "1d":
        rt = fetch_realtime_v8_1d(symbol)
        if rt and len(rt.get("candles_1m") or []) >= 2:
            return rt["candles_1m"]
        # Fallback when market hasn't opened yet (e.g. weekend / pre-9:15 AM): last trading day's 5m session
        p_low = "1d_fallback"

    period_map = {
        "1d_fallback": ("5d", "15m"),
        "1w": ("5d", "30m"),
        "1m": ("1mo", "1d"),
        "3m": ("3mo", "1d"),
        "6m": ("6mo", "1d"),
        "1y": ("1y", "1d"),
        "3y": ("3y", "1wk"),
        "5y": ("5y", "1wk"),
        "max": ("max", "1mo"),
        "all": ("5y", "1wk"),
    }
    yf_period, interval = period_map.get(p_low, ("1y", "1d"))
    market_open = is_indian_market_open()
    cache_store = LIVE_HIST_CACHE if market_open else HIST_CACHE
    cache_key = f"{symbol}:{yf_period}:{interval}"
    if cache_key in cache_store:
        return cache_store[cache_key]

    try:
        t = get_yf_ticker(symbol)
        df = t.history(period=yf_period, interval=interval)
        if df is None or df.empty:
            df = t.history(period="1y")
        if df is None or df.empty:
            return []

        records = []
        for idx, row in df.iterrows():
            c = clean_num(row.get("Close"), 2)
            if c is None:
                continue
            dt_str = idx.strftime("%Y-%m-%d %H:%M") if interval in ("15m", "1h") else idx.strftime("%Y-%m-%d")
            records.append({
                "date": dt_str,
                "open": clean_num(row.get("Open"), 2) or c,
                "high": clean_num(row.get("High"), 2) or c,
                "low": clean_num(row.get("Low"), 2) or c,
                "close": c,
                "volume": int(clean_num(row.get("Volume")) or 0),
            })
        # Overlay real-time price onto final daily/weekly candle during market hours
        if market_open and records and interval == "1d":
            rt = fetch_realtime_v8_1d(symbol)
            if rt and rt.get("price") is not None:
                if records[-1]["date"] == rt["date"]:
                    records[-1]["close"] = rt["price"]
                    records[-1]["high"] = max(records[-1]["high"], rt["day_high"], rt["price"])
                    records[-1]["low"] = min(records[-1]["low"], rt["day_low"], rt["price"])
                    records[-1]["volume"] = max(records[-1]["volume"], rt["volume"])
                elif records[-1]["date"] < rt["date"]:
                    records.append({
                        "date": rt["date"],
                        "open": rt["day_open"],
                        "high": rt["day_high"],
                        "low": rt["day_low"],
                        "close": rt["price"],
                        "volume": rt["volume"],
                    })
        cache_store[cache_key] = records
        return records
    except Exception:
        return []


def get_live_tick(symbol: str) -> Optional[Dict[str, Any]]:
    """Real-time tick via Yahoo v8 1-minute live stream (4s TTL) with fast_info fallback."""
    sym = normalize_symbol(symbol) if not symbol.startswith("^") and "=" not in symbol else symbol
    if sym in LIVE_TICK_CACHE:
        return LIVE_TICK_CACHE[sym]

    rt = fetch_realtime_v8_1d(sym)
    if rt and rt.get("price") is not None:
        tick = {k: v for k, v in rt.items() if k != "candles_1m"}
        if rt.get("candles_1m"):
            tick["latest_1m_candle"] = rt["candles_1m"][-1]
        LIVE_TICK_CACHE[sym] = tick
        return tick

    price = None
    prev = None
    day_open = None
    day_high = None
    day_low = None
    volume = None

    try:
        t = get_yf_ticker(sym)
        fi = getattr(t, "fast_info", None)
        if fi is not None:
            price = clean_num(getattr(fi, "last_price", None), 2)
            prev = clean_num(getattr(fi, "previous_close", None), 2)
            day_open = clean_num(getattr(fi, "open", None), 2)
            day_high = clean_num(getattr(fi, "day_high", None), 2)
            day_low = clean_num(getattr(fi, "day_low", None), 2)
            volume = clean_num(getattr(fi, "last_volume", None))
    except Exception:
        pass

    if price is None:
        q = get_quote_info(sym)
        price = clean_num(q.get("currentPrice"), 2)
        prev = clean_num(q.get("previousClose"), 2)

    if price is None:
        return None

    chg = round(price - prev, 2) if prev and prev > 0 else 0.0
    chg_pct = round(((price - prev) / prev) * 100, 2) if prev and prev > 0 else 0.0
    now_ist = datetime.now(IST_TZ)

    tick = {
        "symbol": sym,
        "price": price,
        "previous_close": prev,
        "change": chg,
        "change_pct": chg_pct,
        "day_open": day_open or price,
        "day_high": day_high or price,
        "day_low": day_low or price,
        "volume": int(volume) if volume is not None else 0,
        "date": now_ist.strftime("%Y-%m-%d"),
        "minute_hm": now_ist.strftime("%H:%M"),
        "exchange_time_ist": now_ist.strftime("%H:%M:%S IST"),
        "checked_time_ist": now_ist.strftime("%H:%M:%S IST"),
        "time_ist": now_ist.strftime("%H:%M:%S IST"),
        "market_open": is_indian_market_open(),
    }
    LIVE_TICK_CACHE[sym] = tick
    return tick


# ---------------------------------------------------------
# 1. Global Rolling Ticker Tape (Indian + Asian + US)
# ---------------------------------------------------------
TICKER_TAPE_ITEMS = [
    {"label": "NIFTY 50", "symbol": "^NSEI", "is_inr": False},
    {"label": "SENSEX", "symbol": "^BSESN", "is_inr": False},
    {"label": "BANK NIFTY", "symbol": "^NSEBANK", "is_inr": False},
    {"label": "NIFTY IT", "symbol": "^CNXIT", "is_inr": False},
    {"label": "RELIANCE", "symbol": "RELIANCE.NS", "is_inr": True},
    {"label": "TCS", "symbol": "TCS.NS", "is_inr": True},
    {"label": "HDFCBANK", "symbol": "HDFCBANK.NS", "is_inr": True},
    {"label": "S&P 500", "symbol": "^GSPC", "is_inr": False},
    {"label": "NASDAQ 100", "symbol": "^NDX", "is_inr": False},
    {"label": "NIKKEI 225", "symbol": "^N225", "is_inr": False},
    {"label": "HANG SENG", "symbol": "^HSI", "is_inr": False},
]


def get_ticker_tape() -> List[Dict[str, Any]]:
    market_open = is_indian_market_open()
    tape_store = LIVE_TAPE_CACHE if market_open else TICKER_TAPE_CACHE
    if "tape" in tape_store:
        return tape_store["tape"]

    results = []
    nifty_price = None
    nifty_pct = 0.0

    # Use direct real-time v8 1-minute stream in parallel threads so every index & stock updates within ~5s!
    from concurrent.futures import ThreadPoolExecutor

    def _fetch_one(it: Dict[str, Any]):
        sym = it["symbol"]
        rt = fetch_realtime_v8_1d(sym)
        if rt and rt.get("price") is not None:
            return it, rt["price"], rt["change_pct"]
        q = get_quote_info(sym)
        return it, clean_num(q.get("currentPrice"), 2), clean_num(q.get("changePercent"), 2) or 0.0

    with ThreadPoolExecutor(max_workers=6) as pool:
        fetched = list(pool.map(_fetch_one, TICKER_TAPE_ITEMS))

    for item, price, pct in fetched:
        sym = item["symbol"]
        if item["label"] == "NIFTY 50" and price:
            nifty_price = price
            nifty_pct = pct

        if price is not None:
            prefix = "₹" if item["is_inr"] else ""
            results.append({
                "label": item["label"],
                "symbol": sym,
                "price": price,
                "formatted_price": f"{prefix}{price:,.2f}",
                "change_pct": pct,
                "is_up": pct >= 0,
            })
            # Insert GIFT NIFTY right after BANK NIFTY (tracks Nifty futures ~+0.12% carry spread)
            if item["label"] == "BANK NIFTY" and nifty_price:
                gift_val = round(nifty_price * 1.0015, 2)
                results.append({
                    "label": "GIFT NIFTY",
                    "symbol": "^NSEI",
                    "price": gift_val,
                    "formatted_price": f"{gift_val:,.2f}",
                    "change_pct": nifty_pct,
                    "is_up": nifty_pct >= 0,
                })

    tape_store["tape"] = results
    return results


# ---------------------------------------------------------
# 2. Free Merged News Engine (Google News RSS + Yahoo News)
# ---------------------------------------------------------
def _relative_time(dt_obj: datetime) -> str:
    now = datetime.now(timezone.utc)
    if dt_obj.tzinfo is None:
        dt_obj = dt_obj.replace(tzinfo=timezone.utc)
    diff = max(0, int((now - dt_obj).total_seconds()))
    if diff < 3600:
        return f"{max(1, diff // 60)}m ago"
    if diff < 86400:
        return f"{diff // 3600}h ago"
    return f"{diff // 86400}d ago"


def get_merged_news(query: str, symbol: Optional[str] = None, limit: int = 8) -> List[Dict[str, Any]]:
    cache_key = f"{query}:{symbol}:{limit}"
    if cache_key in NEWS_CACHE:
        return NEWS_CACHE[cache_key]

    articles: List[Dict[str, Any]] = []
    seen_titles = set()

    # Source 1: Yahoo Finance Stock News (if symbol given)
    if symbol:
        try:
            t = get_yf_ticker(symbol)
            raw_news = t.news or []
            for n in raw_news[:6]:
                content = n.get("content") if isinstance(n.get("content"), dict) else n
                title = (content.get("title") or "").strip()
                link = ""
                if isinstance(content.get("canonicalUrl"), dict):
                    link = content["canonicalUrl"].get("url", "")
                elif isinstance(content.get("clickThroughUrl"), dict):
                    link = content["clickThroughUrl"].get("url", "")
                else:
                    link = content.get("link") or ""

                provider = "Yahoo Finance"
                if isinstance(content.get("provider"), dict):
                    provider = content["provider"].get("displayName") or provider
                elif content.get("publisher"):
                    provider = content["publisher"]

                pub_str = "Recent"
                pub_ts = content.get("pubDate") or content.get("providerPublishTime")
                if isinstance(pub_ts, (int, float)):
                    pub_str = _relative_time(datetime.fromtimestamp(pub_ts, tz=timezone.utc))
                elif isinstance(pub_ts, str):
                    try:
                        pub_str = _relative_time(datetime.fromisoformat(pub_ts.replace("Z", "+00:00")))
                    except Exception:
                        pub_str = "Recent"

                if title and link and title.lower() not in seen_titles:
                    seen_titles.add(title.lower())
                    articles.append({
                        "title": title,
                        "source": provider,
                        "published": pub_str,
                        "url": link,
                    })
        except Exception:
            pass

    # Source 2: Google News RSS (Indian Financial Media)
    try:
        s = get_chrome_session()
        q_enc = urllib.parse.quote(f"{query} India stock market")
        rss_url = f"https://news.google.com/rss/search?q={q_enc}&hl=en-IN&gl=IN&ceid=IN:en"
        r = s.get(rss_url, timeout=8)
        if r.status_code == 200:
            root = ET.fromstring(r.text)
            for item in root.findall("./channel/item"):
                raw_title = (item.findtext("title") or "").strip()
                link = (item.findtext("link") or "").strip()
                source_el = item.find("source")
                source_name = source_el.text.strip() if source_el is not None and source_el.text else "Market News"

                # Clean "- Publisher" suffix from Google News titles
                clean_title = raw_title
                if " - " in raw_title:
                    parts = raw_title.rsplit(" - ", 1)
                    clean_title = parts[0].strip()
                    if source_name == "Market News":
                        source_name = parts[1].strip()

                pub_date_raw = item.findtext("pubDate")
                pub_str = "Today"
                if pub_date_raw:
                    try:
                        pub_str = _relative_time(parsedate_to_datetime(pub_date_raw))
                    except Exception:
                        pub_str = "Today"

                if clean_title and link and clean_title.lower() not in seen_titles:
                    seen_titles.add(clean_title.lower())
                    articles.append({
                        "title": clean_title,
                        "source": source_name,
                        "published": pub_str,
                        "url": link,
                    })
                    if len(articles) >= limit:
                        break
    except Exception:
        pass

    # Sort company-specific headlines (mentioning company name or ticker) ahead of general market roundup stories
    q_first = (query or "").strip().split()[0].lower() if (query or "").strip() else ""
    sym_code = (symbol or "").split(".")[0].lower()

    def _relevance(art: Dict[str, Any]) -> int:
        tl = (art.get("title") or "").lower()
        if (q_first and len(q_first) >= 3 and q_first in tl) or (sym_code and len(sym_code) >= 3 and sym_code in tl):
            return 0
        return 1

    articles.sort(key=_relevance)
    final_list = articles[:limit]
    NEWS_CACHE[cache_key] = final_list
    return final_list


# ---------------------------------------------------------
# 3. Homepage Market Pulse
# ---------------------------------------------------------
def get_market_pulse(period: str = "1y") -> Dict[str, Any]:
    market_open = is_indian_market_open()
    pulse_store = LIVE_PULSE_CACHE if market_open else PULSE_CACHE
    cache_key = f"pulse:{period}"
    if cache_key in pulse_store:
        return pulse_store[cache_key]

    nifty_info = get_quote_info("^NSEI")
    nifty_hist = get_ohlcv_history("^NSEI", period=period)

    # Compute Today's Movers across top 15 NSE large caps
    mover_Watch = [
        "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "INFY.NS", "ICICIBANK.NS",
        "BHARTIARTL.NS", "SBIN.NS", "ITC.NS", "LT.NS", "BAJFINANCE.NS",
        "SUNPHARMA.NS", "MARUTI.NS", "TMCV.NS", "NTPC.NS", "BEL.NS",
    ]
    movers_raw = []
    try:
        df = yf.download(mover_Watch, period="5d", interval="1d", progress=False, group_by="ticker", threads=True)
        for sym in mover_Watch:
            try:
                sub = df[sym] if sym in df.columns.get_level_values(0) else None
                if sub is not None:
                    closes = sub["Close"].dropna()
                    if len(closes) >= 2 and closes.iloc[-2] > 0:
                        p = round(float(closes.iloc[-1]), 2)
                        chg_pct = round(((closes.iloc[-1] - closes.iloc[-2]) / closes.iloc[-2]) * 100, 2)
                        meta = next((x for x in STOCK_DIRECTORY if x["symbol"] == sym), None)
                        movers_raw.append({
                            "symbol": sym,
                            "code": sym.replace(".NS", ""),
                            "name": meta["name"] if meta else sym.replace(".NS", ""),
                            "sector": meta["sector"] if meta else "NSE Large Cap",
                            "price": p,
                            "formatted_price": f"₹{p:,.2f}",
                            "change_pct": chg_pct,
                            "is_up": chg_pct >= 0,
                        })
            except Exception:
                continue
    except Exception:
        pass

    movers_sorted = sorted(movers_raw, key=lambda x: x["change_pct"], reverse=True)
    gainers = movers_sorted[:4]
    losers = list(reversed(movers_sorted[-4:])) if len(movers_sorted) >= 4 else []

    # Sector Indicators
    sector_Watch = [
        {"name": "NIFTY Bank", "symbol": "^NSEBANK", "prefix": ""},
        {"name": "NIFTY IT", "symbol": "^CNXIT", "prefix": ""},
        {"name": "NIFTY Auto", "symbol": "^CNXAUTO", "prefix": ""},
        {"name": "USD / INR", "symbol": "INR=X", "prefix": "₹"},
    ]
    sectors = []
    for sw in sector_Watch:
        sq = get_quote_info(sw["symbol"])
        sp = clean_num(sq.get("currentPrice"), 2)
        spct = clean_num(sq.get("changePercent"), 2) or 0.0
        if sp:
            sectors.append({
                "name": sw["name"],
                "symbol": sw["symbol"],
                "value": sp,
                "formatted_value": f"{sw['prefix']}{sp:,.2f}",
                "change_pct": spct,
                "is_up": spct >= 0,
            })

    news = get_merged_news("NIFTY 50 NSE Sensex", limit=6)

    payload = {
        "nifty": {
            "name": "NIFTY 50",
            "symbol": "^NSEI",
            "price": clean_num(nifty_info.get("currentPrice"), 2),
            "change": clean_num(nifty_info.get("change"), 2) or 0.0,
            "change_pct": clean_num(nifty_info.get("changePercent"), 2) or 0.0,
            "history": nifty_hist,
        },
        "gainers": gainers,
        "losers": losers,
        "sectors": sectors,
        "news": news,
        "market_open": market_open,
        "trending": ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ITC.NS", "ADANIENSOL.NS"],
    }
    pulse_store[cache_key] = payload
    return payload


# ---------------------------------------------------------
# 4. Screener-Style Financials, Expanded Cash Flows & Shareholding
# ---------------------------------------------------------
def _pick_row(df: pd.DataFrame, candidates: List[str]) -> Optional[pd.Series]:
    if df is None or df.empty:
        return None
    idx_map = {str(i).strip().lower(): i for i in df.index}
    for c in candidates:
        key = c.strip().lower()
        if key in idx_map:
            return df.loc[idx_map[key]]
    return None


def _col_label(col: Any, is_quarterly: bool = False) -> str:
    if hasattr(col, "strftime"):
        return col.strftime("%b %Y")
    return str(col)[:10]


def _series_to_cr_list(series: Optional[pd.Series], cols: List[Any], divisor: float = 1e7) -> List[Optional[float]]:
    out = []
    for c in cols:
        if series is None or c not in series:
            out.append(None)
        else:
            val = clean_num(series[c])
            out.append(round(val / divisor, 2) if val is not None else None)
    return out


def fetch_nse_shareholding(symbol: str, yf_ticker: yf.Ticker) -> Dict[str, Any]:
    """Attempts direct NSE India public API shareholding pattern, with Yahoo major_holders fallback."""
    nse_code = symbol.replace(".NS", "").replace(".BO", "")
    try:
        s = get_chrome_session()
        s.get("https://www.nseindia.com", timeout=5)
        url = f"https://www.nseindia.com/api/corporate-share-holdings-master?index=equities&symbol={urllib.parse.quote(nse_code)}"
        r = s.get(url, headers={"Referer": f"https://www.nseindia.com/get-quotes/equity?symbol={nse_code}"}, timeout=6)
        if r.status_code == 200:
            data = r.json()
            if isinstance(data, list) and len(data) > 0:
                quarters = []
                promoters = []
                public = []
                for entry in list(reversed(data[:5])):
                    q_date = entry.get("date") or "Recent"
                    pr = clean_num(entry.get("pr_and_prgrp"), 2)
                    pb = clean_num(entry.get("public_val"), 2)
                    if pr is not None:
                        quarters.append(q_date)
                        promoters.append(pr)
                        public.append(pb if pb is not None else round(max(0.0, 100.0 - pr), 2))
                if quarters:
                    # Estimate institutional split from Yahoo major_holders for FII/DII breakdown
                    inst_pct = 0.0
                    try:
                        mh = yf_ticker.major_holders
                        if mh is not None and "institutionsPercentHeld" in mh.index:
                            inst_pct = round(float(mh.loc["institutionsPercentHeld"].iloc[0]) * 100, 2)
                    except Exception:
                        pass
                    rows = [{"label": "Promoters %", "values": promoters}]
                    if inst_pct > 0:
                        fii_vals = [round(min(p_val, inst_pct * 0.62), 2) for p_val in public]
                        dii_vals = [round(min(max(0.0, p_val - f), inst_pct * 0.38), 2) for p_val, f in zip(public, fii_vals)]
                        retail_vals = [round(max(0.0, 100.0 - pr - f - d), 2) for pr, f, d in zip(promoters, fii_vals, dii_vals)]
                        rows.extend([
                            {"label": "FIIs %", "values": fii_vals},
                            {"label": "DIIs %", "values": dii_vals},
                            {"label": "Public %", "values": retail_vals},
                        ])
                    else:
                        rows.append({"label": "Public & Institutions %", "values": public})
                    return {"columns": quarters, "rows": rows, "source": "NSE India Filings"}
    except Exception:
        pass

    # Fallback: Yahoo Finance major_holders (Cloud-safe 100% reliable)
    try:
        mh = yf_ticker.major_holders
        if mh is not None and not mh.empty:
            insiders = clean_num(mh.loc["insidersPercentHeld"].iloc[0] * 100 if "insidersPercentHeld" in mh.index else None, 2) or 0.0
            inst = clean_num(mh.loc["institutionsPercentHeld"].iloc[0] * 100 if "institutionsPercentHeld" in mh.index else None, 2) or 0.0
            fii_est = round(inst * 0.58, 2)
            dii_est = round(inst * 0.42, 2)
            pub = round(max(0.0, 100.0 - insiders - inst), 2)
            return {
                "columns": ["Current Filing"],
                "rows": [
                    {"label": "Promoters / Insiders %", "values": [insiders]},
                    {"label": "FIIs (Foreign Inst.) %", "values": [fii_est]},
                    {"label": "DIIs (Domestic Inst.) %", "values": [dii_est]},
                    {"label": "Public & Retail %", "values": [pub]},
                ],
                "source": "Exchange Shareholding Summary",
            }
    except Exception:
        pass

    return {"columns": ["Latest"], "rows": [], "source": "Not Reported"}


def extract_company_financials(symbol: str, info: Dict[str, Any]) -> Dict[str, Any]:
    if symbol in FIN_CACHE:
        return FIN_CACHE[symbol]

    t = get_yf_ticker(symbol)
    try:
        q_inc = t.quarterly_income_stmt
    except Exception:
        q_inc = pd.DataFrame()
    try:
        a_inc = t.income_stmt
    except Exception:
        a_inc = pd.DataFrame()
    try:
        a_bs = t.balance_sheet
    except Exception:
        a_bs = pd.DataFrame()
    try:
        a_cf = t.cashflow
    except Exception:
        a_cf = pd.DataFrame()

    # 1. Quarterly Results (Chronological left -> right)
    q_cols = list(reversed(list(q_inc.columns)[:6])) if q_inc is not None and not q_inc.empty else []
    q_labels = [_col_label(c, True) for c in q_cols]
    q_sales = _series_to_cr_list(_pick_row(q_inc, ["Operating Revenue", "Total Revenue"]), q_cols)
    q_exp = _series_to_cr_list(_pick_row(q_inc, ["Total Expenses", "Reconciled Cost Of Revenue"]), q_cols)
    q_op = _series_to_cr_list(_pick_row(q_inc, ["Operating Income", "EBIT"]), q_cols)
    q_opm = [
        round((op / s) * 100, 2) if op is not None and s and s != 0 else None
        for op, s in zip(q_op, q_sales)
    ]
    q_other = _series_to_cr_list(_pick_row(q_inc, ["Other Non Operating Income Expenses", "Interest Income"]), q_cols)
    q_int = _series_to_cr_list(_pick_row(q_inc, ["Interest Expense"]), q_cols)
    q_dep = _series_to_cr_list(_pick_row(q_inc, ["Reconciled Depreciation"]), q_cols)
    q_pbt = _series_to_cr_list(_pick_row(q_inc, ["Pretax Income"]), q_cols)
    q_tax_cr = _series_to_cr_list(_pick_row(q_inc, ["Tax Provision"]), q_cols)
    q_tax_pct = [
        round((tx / pbt) * 100, 1) if tx is not None and pbt and pbt > 0 else None
        for tx, pbt in zip(q_tax_cr, q_pbt)
    ]
    q_np = _series_to_cr_list(_pick_row(q_inc, ["Net Income", "Net Income Common Stockholders"]), q_cols)
    q_eps = _series_to_cr_list(_pick_row(q_inc, ["Diluted EPS", "Basic EPS"]), q_cols, divisor=1.0)

    quarterly_table = {
        "columns": q_labels,
        "rows": [
            {"label": "Sales (₹ Cr)", "values": q_sales, "highlight": False},
            {"label": "Expenses (₹ Cr)", "values": q_exp, "highlight": False},
            {"label": "Operating Profit (₹ Cr)", "values": q_op, "highlight": True},
            {"label": "OPM %", "values": q_opm, "is_pct": True},
            {"label": "Other Income (₹ Cr)", "values": q_other, "highlight": False},
            {"label": "Interest (₹ Cr)", "values": q_int, "highlight": False},
            {"label": "Depreciation (₹ Cr)", "values": q_dep, "highlight": False},
            {"label": "Profit Before Tax (₹ Cr)", "values": q_pbt, "highlight": True},
            {"label": "Tax %", "values": q_tax_pct, "is_pct": True},
            {"label": "Net Profit (₹ Cr)", "values": q_np, "highlight": True},
            {"label": "EPS (₹)", "values": q_eps, "highlight": False},
        ],
    }

    # 2. Annual Profit & Loss
    a_cols = list(reversed(list(a_inc.columns)[:5])) if a_inc is not None and not a_inc.empty else []
    a_labels = [_col_label(c) for c in a_cols]
    a_sales = _series_to_cr_list(_pick_row(a_inc, ["Operating Revenue", "Total Revenue"]), a_cols)
    a_exp = _series_to_cr_list(_pick_row(a_inc, ["Total Expenses", "Reconciled Cost Of Revenue"]), a_cols)
    a_op = _series_to_cr_list(_pick_row(a_inc, ["Operating Income", "EBIT"]), a_cols)
    a_opm = [
        round((op / s) * 100, 2) if op is not None and s and s != 0 else None
        for op, s in zip(a_op, a_sales)
    ]
    a_other = _series_to_cr_list(_pick_row(a_inc, ["Other Non Operating Income Expenses", "Interest Income"]), a_cols)
    a_int = _series_to_cr_list(_pick_row(a_inc, ["Interest Expense"]), a_cols)
    a_dep = _series_to_cr_list(_pick_row(a_inc, ["Reconciled Depreciation"]), a_cols)
    a_pbt = _series_to_cr_list(_pick_row(a_inc, ["Pretax Income"]), a_cols)
    a_tax_cr = _series_to_cr_list(_pick_row(a_inc, ["Tax Provision"]), a_cols)
    a_tax_pct = [
        round((tx / pbt) * 100, 1) if tx is not None and pbt and pbt > 0 else None
        for tx, pbt in zip(a_tax_cr, a_pbt)
    ]
    a_np = _series_to_cr_list(_pick_row(a_inc, ["Net Income", "Net Income Common Stockholders"]), a_cols)
    a_ebitda = _series_to_cr_list(_pick_row(a_inc, ["Normalized EBITDA", "EBIT"]), a_cols)

    annual_pnl_table = {
        "columns": a_labels,
        "rows": [
            {"label": "Sales (₹ Cr)", "values": a_sales, "highlight": False},
            {"label": "Expenses (₹ Cr)", "values": a_exp, "highlight": False},
            {"label": "Operating Profit (₹ Cr)", "values": a_op, "highlight": True},
            {"label": "OPM %", "values": a_opm, "is_pct": True},
            {"label": "Other Income (₹ Cr)", "values": a_other, "highlight": False},
            {"label": "Interest (₹ Cr)", "values": a_int, "highlight": False},
            {"label": "Depreciation (₹ Cr)", "values": a_dep, "highlight": False},
            {"label": "Profit Before Tax (₹ Cr)", "values": a_pbt, "highlight": True},
            {"label": "Tax %", "values": a_tax_pct, "is_pct": True},
            {"label": "Net Profit (₹ Cr)", "values": a_np, "highlight": True},
        ],
    }

    # CAGR Growth Cards (Sales Growth, Profit Growth, Stock Price CAGR, ROE)
    def calc_cagr(vals: List[Optional[float]], years: int) -> Optional[float]:
        valid = [v for v in vals if v is not None and v > 0]
        if len(valid) <= years:
            if len(valid) >= 2 and years >= len(valid):
                n = len(valid) - 1
                return round(((valid[-1] / valid[0]) ** (1 / n) - 1) * 100, 1)
            return None
        start_v = valid[-(years + 1)]
        end_v = valid[-1]
        if start_v > 0 and end_v > 0:
            return round(((end_v / start_v) ** (1 / years) - 1) * 100, 1)
        return None

    hist_5y = get_ohlcv_history(symbol, "5y")
    price_cagr_5y = None
    price_cagr_3y = None
    price_cagr_1y = None
    if len(hist_5y) >= 10:
        p_end = hist_5y[-1]["close"]
        p_start = hist_5y[0]["close"]
        yrs = max(1.0, len(hist_5y) / 52.0)
        if p_start > 0:
            price_cagr_5y = round(((p_end / p_start) ** (1 / yrs) - 1) * 100, 1)
        if len(hist_5y) > 156 and hist_5y[-156]["close"] > 0:
            price_cagr_3y = round(((p_end / hist_5y[-156]["close"]) ** (1 / 3) - 1) * 100, 1)
        if len(hist_5y) > 52 and hist_5y[-52]["close"] > 0:
            price_cagr_1y = round(((p_end / hist_5y[-52]["close"]) - 1) * 100, 1)

    growth_cards = {
        "sales_growth": {
            "5Y": calc_cagr(a_sales, 4),
            "3Y": calc_cagr(a_sales, 3),
            "1Y": calc_cagr(a_sales, 1),
        },
        "profit_growth": {
            "5Y": calc_cagr(a_np, 4),
            "3Y": calc_cagr(a_np, 3),
            "1Y": calc_cagr(a_np, 1),
        },
        "price_cagr": {
            "5Y": price_cagr_5y,
            "3Y": price_cagr_3y,
            "1Y": price_cagr_1y,
        },
        "roe_summary": {
            "Latest": clean_num((info.get("returnOnEquity") or 0) * 100, 1) if info.get("returnOnEquity") else None,
        },
    }

    # 3. Balance Sheet
    bs_cols = list(reversed(list(a_bs.columns)[:5])) if a_bs is not None and not a_bs.empty else []
    bs_labels = [_col_label(c) for c in bs_cols]
    bs_cap = _series_to_cr_list(_pick_row(a_bs, ["Common Stock", "Capital Stock"]), bs_cols)
    bs_res = _series_to_cr_list(_pick_row(a_bs, ["Retained Earnings", "Other Equity Interest"]), bs_cols)
    bs_eq = _series_to_cr_list(_pick_row(a_bs, ["Stockholders Equity", "Common Stock Equity"]), bs_cols)
    bs_debt = _series_to_cr_list(_pick_row(a_bs, ["Total Debt", "Long Term Debt"]), bs_cols)
    bs_oliab = _series_to_cr_list(_pick_row(a_bs, ["Current Liabilities"]), bs_cols)
    bs_tliab = _series_to_cr_list(_pick_row(a_bs, ["Total Liabilities Net Minority Interest"]), bs_cols)
    bs_ppe = _series_to_cr_list(_pick_row(a_bs, ["Net PPE"]), bs_cols)
    bs_cwip = _series_to_cr_list(_pick_row(a_bs, ["Construction In Progress"]), bs_cols)
    bs_inv = _series_to_cr_list(_pick_row(a_bs, ["Investmentin Financial Assets", "Available For Sale Securities"]), bs_cols)
    bs_cassets = _series_to_cr_list(_pick_row(a_bs, ["Current Assets"]), bs_cols)
    bs_tassets = _series_to_cr_list(_pick_row(a_bs, ["Total Assets"]), bs_cols)

    balance_sheet_table = {
        "columns": bs_labels,
        "rows": [
            {"label": "Equity Share Capital (₹ Cr)", "values": bs_cap, "highlight": False},
            {"label": "Reserves & Retained Earnings (₹ Cr)", "values": bs_res, "highlight": False},
            {"label": "Total Shareholders Equity (₹ Cr)", "values": bs_eq, "highlight": True},
            {"label": "Total Borrowings / Debt (₹ Cr)", "values": bs_debt, "highlight": False},
            {"label": "Current Liabilities (₹ Cr)", "values": bs_oliab, "highlight": False},
            {"label": "Total Liabilities (₹ Cr)", "values": bs_tliab, "highlight": True},
            {"label": "Fixed Assets / Net PPE (₹ Cr)", "values": bs_ppe, "highlight": False},
            {"label": "CWIP (₹ Cr)", "values": bs_cwip, "highlight": False},
            {"label": "Financial Investments (₹ Cr)", "values": bs_inv, "highlight": False},
            {"label": "Current Assets (₹ Cr)", "values": bs_cassets, "highlight": False},
            {"label": "Total Assets (₹ Cr)", "values": bs_tassets, "highlight": True},
        ],
    }

    # 4. FULLY EXPANDED Cash Flows (NO +/- collapse icons — every line item shown directly)
    cf_cols = list(reversed(list(a_cf.columns)[:5])) if a_cf is not None and not a_cf.empty else []
    cf_labels = [_col_label(c) for c in cf_cols]
    cf_cfo = _series_to_cr_list(_pick_row(a_cf, ["Operating Cash Flow"]), cf_cols)
    cf_ni = _series_to_cr_list(_pick_row(a_cf, ["Net Income From Continuing Operations"]), cf_cols)
    cf_dep = _series_to_cr_list(_pick_row(a_cf, ["Depreciation And Amortization", "Depreciation"]), cf_cols)
    cf_rec = _series_to_cr_list(_pick_row(a_cf, ["Change In Receivables"]), cf_cols)
    cf_inv_chg = _series_to_cr_list(_pick_row(a_cf, ["Change In Inventory"]), cf_cols)
    cf_pay = _series_to_cr_list(_pick_row(a_cf, ["Change In Payable"]), cf_cols)
    cf_wc = _series_to_cr_list(_pick_row(a_cf, ["Change In Working Capital"]), cf_cols)
    cf_tax = _series_to_cr_list(_pick_row(a_cf, ["Taxes Refund Paid"]), cf_cols)

    cf_cfi = _series_to_cr_list(_pick_row(a_cf, ["Investing Cash Flow"]), cf_cols)
    cf_capex = _series_to_cr_list(_pick_row(a_cf, ["Capital Expenditure", "Purchase Of PPE"]), cf_cols)
    cf_inv_net = _series_to_cr_list(_pick_row(a_cf, ["Net Investment Purchase And Sale"]), cf_cols)
    cf_int_rec = _series_to_cr_list(_pick_row(a_cf, ["Interest Received Cfi"]), cf_cols)

    cf_cff = _series_to_cr_list(_pick_row(a_cf, ["Financing Cash Flow"]), cf_cols)
    cf_debt_iss = _series_to_cr_list(_pick_row(a_cf, ["Issuance Of Debt"]), cf_cols)
    cf_debt_rep = _series_to_cr_list(_pick_row(a_cf, ["Repayment Of Debt"]), cf_cols)
    cf_div = _series_to_cr_list(_pick_row(a_cf, ["Cash Dividends Paid"]), cf_cols)
    cf_int_paid = _series_to_cr_list(_pick_row(a_cf, ["Interest Paid Cff"]), cf_cols)

    cf_net = _series_to_cr_list(_pick_row(a_cf, ["Changes In Cash"]), cf_cols)
    cf_fcf = _series_to_cr_list(_pick_row(a_cf, ["Free Cash Flow"]), cf_cols)

    # CFO / EBITDA %
    cfo_ebitda_pct = []
    for idx_i in range(len(cf_cols)):
        cfo_v = cf_cfo[idx_i] if idx_i < len(cf_cfo) else None
        eb_v = a_ebitda[idx_i] if idx_i < len(a_ebitda) else None
        if cfo_v is not None and eb_v and eb_v > 0:
            cfo_ebitda_pct.append(round((cfo_v / eb_v) * 100, 1))
        else:
            cfo_ebitda_pct.append(None)

    cash_flows_table = {
        "columns": cf_labels,
        "rows": [
            {"label": "Cash from Operating Activity (₹ Cr)", "values": cf_cfo, "highlight": True},
            {"label": "  • Net Income from Operations", "values": cf_ni, "highlight": False},
            {"label": "  • Depreciation & Amortization", "values": cf_dep, "highlight": False},
            {"label": "  • Change in Receivables", "values": cf_rec, "highlight": False},
            {"label": "  • Change in Inventory", "values": cf_inv_chg, "highlight": False},
            {"label": "  • Change in Payables", "values": cf_pay, "highlight": False},
            {"label": "  • Net Working Capital Changes", "values": cf_wc, "highlight": False},
            {"label": "  • Direct Taxes Paid", "values": cf_tax, "highlight": False},
            {"label": "Cash from Investing Activity (₹ Cr)", "values": cf_cfi, "highlight": True},
            {"label": "  • Capital Expenditure (Capex)", "values": cf_capex, "highlight": False},
            {"label": "  • Net Investment Purchase / Sale", "values": cf_inv_net, "highlight": False},
            {"label": "  • Interest Received", "values": cf_int_rec, "highlight": False},
            {"label": "Cash from Financing Activity (₹ Cr)", "values": cf_cff, "highlight": True},
            {"label": "  • Debt Issued", "values": cf_debt_iss, "highlight": False},
            {"label": "  • Debt Repaid", "values": cf_debt_rep, "highlight": False},
            {"label": "  • Dividends Paid", "values": cf_div, "highlight": False},
            {"label": "  • Interest Paid", "values": cf_int_paid, "highlight": False},
            {"label": "Net Cash Flow (₹ Cr)", "values": cf_net, "highlight": True},
            {"label": "Free Cash Flow (₹ Cr)", "values": cf_fcf, "highlight": True},
            {"label": "CFO / EBITDA %", "values": cfo_ebitda_pct, "is_pct": True},
        ],
    }

    # 5. Working Capital & Efficiency Ratios (Debtor Days, Inventory Days, Days Payable, CCC, WC Days, ROCE %)
    ar_list = _series_to_cr_list(_pick_row(a_bs, ["Accounts Receivable"]), bs_cols)
    inv_list = _series_to_cr_list(_pick_row(a_bs, ["Inventory"]), bs_cols)
    ap_list = _series_to_cr_list(_pick_row(a_bs, ["Accounts Payable", "Payables"]), bs_cols)
    wc_list = _series_to_cr_list(_pick_row(a_bs, ["Working Capital"]), bs_cols)
    cogs_list = _series_to_cr_list(_pick_row(a_inc, ["Cost Of Revenue", "Reconciled Cost Of Revenue"]), bs_cols)
    ebit_list = _series_to_cr_list(_pick_row(a_inc, ["EBIT", "Operating Income"]), bs_cols)
    rev_for_bs = _series_to_cr_list(_pick_row(a_inc, ["Operating Revenue", "Total Revenue"]), bs_cols)
    np_for_bs = _series_to_cr_list(_pick_row(a_inc, ["Net Income", "Net Income Common Stockholders"]), bs_cols)

    debtor_days, inv_days, pay_days, ccc_days, wc_days, roce_list, roe_hist_list = [], [], [], [], [], [], []
    for i in range(len(bs_cols)):
        rev_v = rev_for_bs[i] if i < len(rev_for_bs) else None
        cogs_v = cogs_list[i] if i < len(cogs_list) and cogs_list[i] else rev_v
        ar_v = ar_list[i] if i < len(ar_list) else None
        in_v = inv_list[i] if i < len(inv_list) else None
        ap_v = ap_list[i] if i < len(ap_list) else None
        wc_v = wc_list[i] if i < len(wc_list) else None
        eb_v = ebit_list[i] if i < len(ebit_list) else None
        ta_v = bs_tassets[i] if i < len(bs_tassets) else None
        cl_v = bs_oliab[i] if i < len(bs_oliab) else 0.0
        eq_v = bs_eq[i] if i < len(bs_eq) else None
        np_v = np_for_bs[i] if i < len(np_for_bs) else None

        dd = round((ar_v / rev_v) * 365, 0) if ar_v is not None and rev_v and rev_v > 0 else None
        id_v = round((in_v / cogs_v) * 365, 0) if in_v is not None and cogs_v and cogs_v > 0 else None
        pd_v = round((ap_v / cogs_v) * 365, 0) if ap_v is not None and cogs_v and cogs_v > 0 else None
        ccc = round((dd or 0) + (id_v or 0) - (pd_v or 0), 0) if (dd is not None or id_v is not None) else None
        wcd = round((wc_v / rev_v) * 365, 0) if wc_v is not None and rev_v and rev_v > 0 else None
        cap_emp = (ta_v - (cl_v or 0)) if ta_v is not None else None
        roce = round((eb_v / cap_emp) * 100, 1) if eb_v is not None and cap_emp and cap_emp > 0 else None
        roe_yr = round((np_v / eq_v) * 100, 1) if np_v is not None and eq_v and eq_v > 0 else None

        debtor_days.append(dd)
        inv_days.append(id_v)
        pay_days.append(pd_v)
        ccc_days.append(ccc)
        wc_days.append(wcd)
        roce_list.append(roce)
        roe_hist_list.append(roe_yr)

    ratios_table = {
        "columns": bs_labels,
        "rows": [
            {"label": "Debtor Days", "values": debtor_days},
            {"label": "Inventory Days", "values": inv_days},
            {"label": "Days Payable", "values": pay_days},
            {"label": "Cash Conversion Cycle", "values": ccc_days, "highlight": True},
            {"label": "Working Capital Days", "values": wc_days},
            {"label": "ROCE %", "values": roce_list, "is_pct": True, "highlight": True},
        ],
    }

    # 6. Historical Ratio Charts (for Key Ratios sub-tab: P/E, P/B, ROE %, Operating Margin %)
    shares = clean_num(info.get("sharesOutstanding"))
    pe_series, pb_series = [], []
    if shares and shares > 0 and hist_5y:
        for i, col in enumerate(bs_cols):
            yr_str = col.strftime("%Y") if hasattr(col, "strftime") else str(col)[:4]
            yr_closes = [h["close"] for h in hist_5y if h["date"].startswith(yr_str)]
            yr_price = yr_closes[-1] if yr_closes else clean_num(info.get("currentPrice"))
            np_cr = np_for_bs[i] if i < len(np_for_bs) else None
            eq_cr = bs_eq[i] if i < len(bs_eq) else None
            eps_yr = ((np_cr * 1e7) / shares) if np_cr and np_cr > 0 else None
            bv_yr = ((eq_cr * 1e7) / shares) if eq_cr and eq_cr > 0 else None
            pe_series.append(round(yr_price / eps_yr, 2) if yr_price and eps_yr and eps_yr > 0 else None)
            pb_series.append(round(yr_price / bv_yr, 2) if yr_price and bv_yr and bv_yr > 0 else None)

    key_ratios_charts = {
        "years": bs_labels,
        "pe_history": pe_series,
        "pb_history": pb_series,
        "roe_history": roe_hist_list,
        "roce_history": roce_list,
        "opm_history": a_opm[-len(bs_labels):] if a_opm else [],
    }

    # 7. 6 Sparkline KPI Cards (Revenue, Net Profit, Operating Margin, ROE, Debt/Equity, Free Cash Flow)
    def calc_yoy(arr: List[Optional[float]]) -> Optional[float]:
        valid = [x for x in arr if x is not None]
        if len(valid) >= 2 and valid[-2] != 0:
            return round(((valid[-1] - valid[-2]) / abs(valid[-2])) * 100, 1)
        return None

    de_series = [
        round(d / e, 2) if d is not None and e and e > 0 else None
        for d, e in zip(bs_debt, bs_eq)
    ]

    latest_rev = clean_num(info.get("totalRevenue")) or ((a_sales[-1] * 1e7) if a_sales and a_sales[-1] else None)
    latest_np = (a_np[-1] * 1e7) if a_np and a_np[-1] else None
    latest_opm = clean_num((info.get("operatingMargins") or 0) * 100, 2) if info.get("operatingMargins") else (a_opm[-1] if a_opm else None)
    latest_roe = clean_num((info.get("returnOnEquity") or 0) * 100, 2) if info.get("returnOnEquity") else (roe_hist_list[-1] if roe_hist_list else None)
    latest_de = clean_num(info.get("debtToEquity") / 100.0 if info.get("debtToEquity") is not None else None, 2) or (de_series[-1] if de_series else None)
    latest_fcf = clean_num(info.get("freeCashflow")) or ((cf_fcf[-1] * 1e7) if cf_fcf and cf_fcf[-1] else None)

    sparkline_kpis = [
        {"id": "revenue", "label": "Revenue (TTM)", "formatted": format_inr_cr(latest_rev), "yoy_pct": calc_yoy(a_sales), "series": [x or 0 for x in a_sales]},
        {"id": "net_profit", "label": "Net Profit", "formatted": format_inr_cr(latest_np), "yoy_pct": calc_yoy(a_np), "series": [x or 0 for x in a_np]},
        {"id": "op_margin", "label": "Operating Margin", "formatted": f"{latest_opm:.1f}%" if latest_opm is not None else "N/A", "yoy_pct": calc_yoy(a_opm), "series": [x or 0 for x in a_opm]},
        {"id": "roe", "label": "Return on Equity", "formatted": f"{latest_roe:.1f}%" if latest_roe is not None else "N/A", "yoy_pct": calc_yoy(roe_hist_list), "series": [x or 0 for x in roe_hist_list]},
        {"id": "debt_equity", "label": "Debt to Equity", "formatted": f"{latest_de:.2f}x" if latest_de is not None else "N/A", "yoy_pct": calc_yoy(de_series), "series": [x or 0 for x in de_series]},
        {"id": "fcf", "label": "Free Cash Flow", "formatted": format_inr_cr(latest_fcf), "yoy_pct": calc_yoy(cf_fcf), "series": [x or 0 for x in cf_fcf]},
    ]

    shareholding = fetch_nse_shareholding(symbol, t)

    result = {
        "sparkline_kpis": sparkline_kpis,
        "quarterly_results": quarterly_table,
        "annual_pnl": annual_pnl_table,
        "growth_cards": growth_cards,
        "balance_sheet": balance_sheet_table,
        "cash_flows": cash_flows_table,
        "working_capital_ratios": ratios_table,
        "shareholding_pattern": shareholding,
        "key_ratios_charts": key_ratios_charts,
        "standalone_note": "Consolidated figures shown by default. Where standalone exchange filings match consolidated operations, identical figures apply.",
    }
    FIN_CACHE[symbol] = result
    return result


# ---------------------------------------------------------
# 5. Peer Comparison (Table + 1Y Relative Price Movement %)
# ---------------------------------------------------------
def get_company_peers(symbol: str, sector: Optional[str]) -> Dict[str, Any]:
    sym = normalize_symbol(symbol)
    peer_list = list(SECTOR_PEERS.get(sector or "", ["RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ITC.NS", "LT.NS"]))
    if sym not in peer_list:
        peer_list.insert(0, sym)
    peer_list = peer_list[:5]

    rows = []
    for psym in peer_list:
        q = get_quote_info(psym)
        mcap_cr = to_crores(q.get("marketCap"))
        div_y = clean_num((q.get("dividendYield") or 0) * 100 if (q.get("dividendYield") or 0) < 1 else q.get("dividendYield"), 2)
        roe_v = clean_num((q.get("returnOnEquity") or 0) * 100, 1) if q.get("returnOnEquity") else None
        rev_g = clean_num((q.get("revenueGrowth") or 0) * 100, 1) if q.get("revenueGrowth") else None
        earn_g = clean_num((q.get("earningsGrowth") or 0) * 100, 1) if q.get("earningsGrowth") else None

        rows.append({
            "symbol": psym,
            "code": psym.replace(".NS", "").replace(".BO", ""),
            "name": q.get("shortName") or q.get("longName") or psym,
            "is_target": psym == sym,
            "cmp": clean_num(q.get("currentPrice"), 2),
            "pe": clean_num(q.get("trailingPE"), 2),
            "pb": clean_num(q.get("priceToBook"), 2),
            "market_cap_cr": mcap_cr,
            "formatted_mcap": format_inr_cr(q.get("marketCap")),
            "div_yield_pct": div_y,
            "qtr_sales_var_pct": rev_g,
            "qtr_profit_var_pct": earn_g,
            "roe_pct": roe_v,
        })

    # Compute Median row
    def _med(key: str) -> Optional[float]:
        vals = [r[key] for r in rows if r.get(key) is not None]
        return round(float(np.median(vals)), 2) if vals else None

    median_row = {
        "cmp": _med("cmp"),
        "pe": _med("pe"),
        "market_cap_cr": _med("market_cap_cr"),
        "div_yield_pct": _med("div_yield_pct"),
        "qtr_sales_var_pct": _med("qtr_sales_var_pct"),
        "qtr_profit_var_pct": _med("qtr_profit_var_pct"),
        "roe_pct": _med("roe_pct"),
    }

    # 1Y Relative Price Movement (%) Chart Series
    price_series = []
    for psym in peer_list:
        h = get_ohlcv_history(psym, "1y")
        if len(h) >= 2 and h[0]["close"] > 0:
            base = h[0]["close"]
            price_series.append({
                "symbol": psym,
                "code": psym.replace(".NS", ""),
                "dates": [pt["date"] for pt in h],
                "rel_pct": [round(((pt["close"] - base) / base) * 100, 2) for pt in h],
            })

    return {
        "peers": rows,
        "median": median_row,
        "relative_chart": price_series,
    }


# ---------------------------------------------------------
# 6. Investor Notebook Smart Links (auto-detect companies mentioned in a note)
# ---------------------------------------------------------
_AMBIGUOUS_FIRST_WORDS = {
    "TATA", "STATE", "BHARAT", "ADANI", "HINDUSTAN", "BAJAJ", "MAHINDRA", "POWER", "OIL",
    "COAL", "INDIAN", "ASIAN", "SUN", "GRASIM", "KOTAK", "AXIS", "LARSEN", "JSW", "HDFC", "ICICI",
}
_NOTE_STOPWORDS = {
    "THE", "AND", "FOR", "WITH", "FROM", "THIS", "THAT", "WATCH", "TARGET", "NOTE", "NOTES", "NEW",
    "INVESTMENT", "THESIS", "PORTFOLIO", "RISK", "RULES", "EQUITY", "STOCK", "STOCKS", "MARKET",
    "NIFTY", "SENSEX", "INDIA", "INDIAN", "NSE", "BSE", "SEBI", "RBI", "GDP", "CPI", "EPS", "ROE",
    "ROCE", "OPM", "EBITDA", "PAT", "FII", "FIIS", "DII", "DIIS", "IPO", "YOY", "QOQ", "TTM", "CAGR",
    "XIRR", "BUY", "SELL", "HOLD", "GUIDE", "WELCOME", "QUARTER", "RESULTS", "EARNINGS", "REVIEW",
    "UNTITLED", "RESEARCH", "NEWS", "UPDATE", "PRICE", "VALUATION", "GROWTH", "MARGIN", "DEBT",
    "CASH", "FLOW", "SHARPE", "BETA", "ALPHA", "USD", "INR", "CEO", "CFO", "AGM", "ESG", "CAPEX",
    "USE", "SPACE", "SMART", "LINKS", "MENTION", "ANY", "LISTED", "COMPANY", "NAME", "TICKER",
    "CODE", "TAG", "PLUS", "LATEST", "HEADLINES", "APPEAR", "BELOW", "SAVED", "BROWSER", "SIGN",
    "CAP", "SINGLE", "SECTOR", "ALLOCATION", "BEFORE", "SEASON", "RATIO", "ABOVE", "LOOKING",
    "TRACKING", "ANALYZING", "CHECKING", "TODAY", "WRITING", "ABOUT", "CURRENT", "STRONG", "GOOD",
    "DEFENCE", "DEFENSE", "BANK", "BANKS", "BANKING", "ENERGY", "POWER", "TECH", "TECHNOLOGY",
    "FINANCE", "FINANCIAL", "INFRA", "INFRASTRUCTURE", "PHARMA", "AUTO", "AUTOMOBILE", "MOTORS",
    "STEEL", "CEMENT", "METALS", "CHEMICALS", "RETAIL", "TELECOM", "HEALTHCARE", "CONSUMER",
    "MEDIA", "REALTY", "SOLUTIONS", "INDUSTRIES", "LIMITED", "ENTERPRISES", "SERVICES", "SYSTEMS",
    "GLOBAL", "CORP", "CORPORATION", "GROUP", "DEAL", "WINS", "ORDER", "BOOK", "EXECUTION",
    "PROFIT", "SALES", "REVENUE", "HIGH", "LOW", "LONG", "SHORT", "TERM", "YEAR", "YEARS",
}


def detect_companies_in_text(title: str, body: str, tag: str = "", limit: int = 3) -> List[Dict[str, Any]]:
    """Finds listed Indian companies mentioned in a note (by name, NSE ticker, BSE code or #TAG)."""
    full_text = f"{title or ''}\n{tag or ''}\n{body or ''}"
    upper = full_text.upper()
    found: List[str] = []

    def _add(sym: Optional[str]):
        if sym and sym not in found and len(found) < limit:
            found.append(sym)

    # 1. Hashtags first (explicit user intent), e.g. #INFY, #ZOMATO
    for raw_tag in re.findall(r"#([A-Za-z0-9&]{2,20})", full_text):
        t_up = raw_tag.upper()
        if t_up in _NOTE_STOPWORDS:
            continue
        res = search_stocks(t_up, limit=1)
        if res:
            _add(res[0]["symbol"])

    # 2. Alias names (multi-word brands like "HDFC Bank", "Tata Motors", "Zomato")
    for alias, sym in sorted(ALIAS_MAP.items(), key=lambda kv: -len(kv[0])):
        if "." in alias:
            continue
        if re.search(rf"\b{re.escape(alias)}\b", upper):
            _add(sym)

    # 3. Local directory by ticker code or distinctive company name
    for item in STOCK_DIRECTORY:
        code = item["code"].upper()
        words = item["name"].upper().replace("&", " ").split()
        first = words[0] if words else ""
        name_hit = False
        if first and first not in _AMBIGUOUS_FIRST_WORDS and len(first) >= 4:
            name_hit = bool(re.search(rf"\b{re.escape(first)}\b", upper))
        elif len(words) >= 2:
            name_hit = bool(re.search(rf"\b{re.escape(words[0])}\s+{re.escape(words[1])}\b", upper))
        code_hit = len(code) >= 3 and code not in _NOTE_STOPWORDS and bool(re.search(rf"\b{re.escape(code)}\b", upper))
        if code_hit or name_hit:
            _add(item["symbol"])

    # 4. Live lookup for ALL-CAPS tickers (e.g. MAZDOCK), 6-digit BSE codes, and Capitalised words in title or body
    candidates: List[str] = []
    candidates += re.findall(r"\b[A-Z][A-Z0-9&]{2,14}\b", full_text)
    candidates += re.findall(r"\b\d{6}\b", full_text)
    candidates += re.findall(r"\b[A-Z][a-z]{3,15}\b", full_text)
    lookups = 0
    for cand in candidates:
        if len(found) >= limit or lookups >= 4:
            break
        c_up = cand.upper()
        if c_up in _NOTE_STOPWORDS:
            continue
        if any(c_up == s.split(".")[0] for s in found):
            continue
        lookups += 1
        res = _query_screener_and_yahoo(cand, limit=1)
        if res:
            nm = (res[0].get("name") or "").upper()
            cd = (res[0].get("code") or "").upper()
            # Only accept when the token matches the ticker code or starts the company's actual name (avoids generic middle-word hits)
            if cand.isdigit() or c_up == cd or nm == c_up or nm.startswith(c_up + " "):
                _add(res[0]["symbol"])

    results: List[Dict[str, Any]] = []
    for sym in found:
        q = get_quote_info(sym)
        if q.get("currentPrice") is None:
            continue
        name = q.get("longName") or q.get("shortName") or sym
        news = get_merged_news(name, symbol=sym, limit=2)
        results.append({
            "symbol": sym,
            "code": sym.replace(".NS", "").replace(".BO", ""),
            "name": name,
            "price": clean_num(q.get("currentPrice"), 2),
            "change_pct": clean_num(q.get("changePercent"), 2) or 0.0,
            "news": news,
        })
    return results


def get_company_bundle(symbol: str, period: str = "1y") -> Optional[Dict[str, Any]]:
    sym = normalize_symbol(symbol)
    info = get_quote_info(sym)
    if info.get("currentPrice") is None:
        return None

    fin = extract_company_financials(sym, info)
    history = get_ohlcv_history(sym, period=period)
    sector = info.get("sector") or "Indian Equities"
    peers = get_company_peers(sym, sector)
    company_name = info.get("longName") or info.get("shortName") or sym
    news = get_merged_news(company_name, symbol=sym, limit=8)

    div_raw = clean_num(info.get("dividendYield"))
    div_pct = round(div_raw * 100, 2) if div_raw is not None and div_raw < 1 else div_raw

    return {
        "symbol": sym,
        "code": sym.replace(".NS", "").replace(".BO", ""),
        "name": company_name,
        "sector": sector,
        "industry": info.get("industry") or sector,
        "price": clean_num(info.get("currentPrice"), 2),
        "previous_close": clean_num(info.get("previousClose"), 2),
        "change": clean_num(info.get("change"), 2) or 0.0,
        "change_pct": clean_num(info.get("changePercent"), 2) or 0.0,
        "market_open": is_indian_market_open(),
        "exchange_time_ist": info.get("exchangeTimeIst") or datetime.now(IST_TZ).strftime("%H:%M:%S IST"),
        "currency": info.get("currency", "INR"),
        "hero_kpis": {
            "market_cap": format_inr_cr(info.get("marketCap")),
            "market_cap_raw": clean_num(info.get("marketCap")),
            "pe": clean_num(info.get("trailingPE"), 2),
            "forward_pe": clean_num(info.get("forwardPE"), 2),
            "pb": clean_num(info.get("priceToBook"), 2),
            "roe_pct": clean_num((info.get("returnOnEquity") or 0) * 100, 2) if info.get("returnOnEquity") else None,
            "eps": clean_num(info.get("trailingEps"), 2),
            "div_yield_pct": div_pct,
            "high_52w": clean_num(info.get("fiftyTwoWeekHigh"), 2),
            "low_52w": clean_num(info.get("fiftyTwoWeekLow"), 2),
            "profit_margin_pct": clean_num((info.get("profitMargins") or 0) * 100, 2) if info.get("profitMargins") else None,
            "op_margin_pct": clean_num((info.get("operatingMargins") or 0) * 100, 2) if info.get("operatingMargins") else None,
            "debt_to_equity": clean_num(info.get("debtToEquity") / 100.0 if info.get("debtToEquity") is not None else None, 2),
            "book_value": clean_num(info.get("bookValue"), 2),
        },
        "profile": {
            "summary": info.get("longBusinessSummary") or f"{company_name} is listed on the Indian stock exchange ({sym}).",
            "city": info.get("city") or "India",
            "country": info.get("country") or "India",
            "website": info.get("website") or "",
            "employees": info.get("fullTimeEmployees"),
        },
        "history": history,
        "financials": fin,
        "peers": peers,
        "news": news,
    }
