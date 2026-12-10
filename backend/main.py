"""
EquityLens AI V2 — FastAPI Main Application Entry Point.
Exposes clean REST endpoints for all 6 Apple Dark Glassmorphism Stitch screens + Alpha (α) Copilot.
"""

import os
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend.ai_engine import (
    chat_alpha,
    generate_company_5card_memo,
    generate_compare_brief,
    generate_portfolio_insights,
)
from backend.export_engine import (
    generate_company_pdf,
    generate_portfolio_csv,
    generate_portfolio_pdf,
)
from backend.market_data import (
    STOCK_DIRECTORY,
    detect_companies_in_text,
    format_inr_cr,
    get_company_bundle,
    get_live_tick,
    get_market_pulse,
    get_merged_news,
    get_ohlcv_history,
    get_quote_info,
    get_ticker_tape,
    is_indian_market_open,
    normalize_symbol,
    search_stocks,
    to_native,
)
from backend.portfolio_engine import (
    DEMO_PORTFOLIO,
    analyze_portfolio,
    generate_sample_excel_bytes,
    parse_uploaded_portfolio,
)

app = FastAPI(
    title="EquityLens AI V2 API",
    version="2.0.0",
    description="Institutional Indian Equity Research, Portfolio Risk Analytics & Alpha AI Copilot Backend",
)

# Prevent browser caching of live API JSON or JS assets during rapid updates
@app.middleware("http")
async def disable_api_cache(request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/") or request.url.path.endswith((".js", ".html")):
        response.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return response
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------
# Request Schemas
# ---------------------------------------------------------
class HoldingInput(BaseModel):
    ticker: str
    quantity: float
    buy_price: float
    buy_date: Optional[str] = None


class PortfolioRequest(BaseModel):
    holdings: List[HoldingInput]
    period: str = "1y"


class BatchQuotesRequest(BaseModel):
    symbols: List[str]


class NoteEntitiesRequest(BaseModel):
    title: str = ""
    body: str = ""
    tag: str = ""


class AlphaChatRequest(BaseModel):
    message: str
    history: Optional[List[Dict[str, str]]] = None
    screen_context: Optional[Dict[str, Any]] = None


# ---------------------------------------------------------
# 1. Health, Search, Ticker Tape & Homepage Market Pulse
# ---------------------------------------------------------
@app.get("/api/health")
def health_check():
    return {"status": "ok", "version": "2.0.0", "service": "EquityLens AI FastAPI Backend"}


@app.get("/api/directory")
def stock_directory():
    return {"stocks": STOCK_DIRECTORY}


@app.get("/api/search")
def api_search(q: str = Query("", description="Company name or NSE/BSE ticker"), limit: int = 10):
    return {"results": search_stocks(q, limit=limit)}


@app.get("/api/ticker-tape")
def api_ticker_tape():
    return to_native({"items": get_ticker_tape(), "market_open": is_indian_market_open()})


@app.get("/api/live-tick/{symbol}")
def api_live_tick(symbol: str):
    tick = get_live_tick(symbol)
    if not tick:
        raise HTTPException(status_code=404, detail=f"Live tick unavailable for '{symbol}'.")
    return to_native(tick)


@app.get("/api/market-pulse")
def api_market_pulse(period: str = "1y"):
    return to_native(get_market_pulse(period=period))


@app.get("/api/news")
def api_news(q: str = "NIFTY 50 India stock market", symbol: Optional[str] = None, limit: int = 8):
    sym = normalize_symbol(symbol) if symbol else None
    return to_native({"articles": get_merged_news(q, symbol=sym, limit=limit)})


# ---------------------------------------------------------
# 2. Company Research Terminal (Screen 2)
# ---------------------------------------------------------
@app.get("/api/company/{symbol}")
def api_company(symbol: str, period: str = "1y", include_ai: bool = True):
    bundle = get_company_bundle(symbol, period=period)
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Could not fetch live market data for '{symbol}'.")
    if include_ai:
        bundle["ai_report"] = generate_company_5card_memo(bundle)
    return to_native(bundle)


@app.get("/api/company/{symbol}/history")
def api_company_history(symbol: str, period: str = "1y"):
    sym = normalize_symbol(symbol)
    return to_native({"symbol": sym, "period": period, "history": get_ohlcv_history(sym, period=period)})


@app.post("/api/company/{symbol}/ai-memo")
def api_company_ai_memo(symbol: str):
    bundle = get_company_bundle(symbol, period="1y")
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Could not fetch data for '{symbol}'.")
    return {"symbol": bundle["symbol"], "ai_report": generate_company_5card_memo(bundle)}


@app.get("/api/company/{symbol}/export/pdf")
def api_company_pdf(symbol: str):
    bundle = get_company_bundle(symbol, period="1y")
    if not bundle:
        raise HTTPException(status_code=404, detail=f"Could not fetch data for '{symbol}'.")
    memo = generate_company_5card_memo(bundle)
    pdf_bytes = generate_company_pdf(bundle, memo)
    fname = f"EquityLens_{bundle['code']}_Report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{fname}"'},
    )


# ---------------------------------------------------------
# 3. Compare Companies (Screen 3)
# ---------------------------------------------------------
@app.get("/api/compare")
def api_compare(a: str = "RELIANCE.NS", b: str = "ADANIENSOL.NS", period: str = "1y"):
    sym_a = normalize_symbol(a)
    sym_b = normalize_symbol(b)

    info_a = get_quote_info(sym_a)
    info_b = get_quote_info(sym_b)
    if info_a.get("currentPrice") is None or info_b.get("currentPrice") is None:
        raise HTTPException(status_code=404, detail="One or both comparison tickers could not be loaded.")

    hist_a = get_ohlcv_history(sym_a, period=period)
    hist_b = get_ohlcv_history(sym_b, period=period)

    def _period_ret(h: list) -> float:
        if len(h) >= 2 and h[0]["close"] > 0:
            return round(((h[-1]["close"] - h[0]["close"]) / h[0]["close"]) * 100, 2)
        return 0.0

    def _pack(sym: str, inf: dict, h: list) -> dict:
        roe_pct = round((inf.get("returnOnEquity") or 0) * 100, 2) if inf.get("returnOnEquity") else None
        opm_pct = round((inf.get("operatingMargins") or 0) * 100, 2) if inf.get("operatingMargins") else None
        npm_pct = round((inf.get("profitMargins") or 0) * 100, 2) if inf.get("profitMargins") else None
        div_raw = inf.get("dividendYield")
        div_pct = round(div_raw * 100, 2) if div_raw is not None and div_raw < 1 else (round(div_raw, 2) if div_raw else None)
        de_raw = inf.get("debtToEquity")
        de_val = round(float(de_raw) / 100.0, 2) if de_raw is not None else None

        return {
            "symbol": sym,
            "code": sym.replace(".NS", "").replace(".BO", ""),
            "name": inf.get("longName") or inf.get("shortName") or sym,
            "sector": inf.get("sector") or "NSE / BSE",
            "price": inf.get("currentPrice"),
            "change_pct": inf.get("changePercent", 0.0),
            "period_return_pct": _period_ret(h),
            "history": h,
            "hero_kpis": {
                "market_cap": format_inr_cr(inf.get("marketCap")),
                "market_cap_raw": inf.get("marketCap"),
                "pe": round(inf["trailingPE"], 2) if inf.get("trailingPE") else None,
                "forward_pe": round(inf["forwardPE"], 2) if inf.get("forwardPE") else None,
                "pb": round(inf["priceToBook"], 2) if inf.get("priceToBook") else None,
                "roe_pct": roe_pct,
                "op_margin_pct": opm_pct,
                "profit_margin_pct": npm_pct,
                "debt_to_equity": de_val,
                "div_yield_pct": div_pct,
                "fcf": format_inr_cr(inf.get("freeCashflow")),
                "fcf_raw": inf.get("freeCashflow"),
                "eps": round(inf["trailingEps"], 2) if inf.get("trailingEps") else None,
            },
        }

    comp_a = _pack(sym_a, info_a, hist_a)
    comp_b = _pack(sym_b, info_b, hist_b)

    ka, kb = comp_a["hero_kpis"], comp_b["hero_kpis"]

    def _row(label: str, va_fmt: str, vb_fmt: str, va_num: Optional[float], vb_num: Optional[float], higher_better: bool = True):
        winner = None
        if va_num is not None and vb_num is not None and va_num != vb_num:
            if higher_better:
                winner = "A" if va_num > vb_num else "B"
            else:
                winner = "A" if va_num < vb_num else "B"
        return {"metric": label, "val_a": va_fmt, "val_b": vb_fmt, "winner": winner}

    comparison_table = [
        _row("Market Cap", ka["market_cap"], kb["market_cap"], ka["market_cap_raw"], kb["market_cap_raw"], True),
        _row("P/E Ratio (TTM)", f"{ka['pe']}x" if ka["pe"] else "N/A", f"{kb['pe']}x" if kb["pe"] else "N/A", ka["pe"], kb["pe"], False),
        _row("Forward P/E", f"{ka['forward_pe']}x" if ka["forward_pe"] else "N/A", f"{kb['forward_pe']}x" if kb["forward_pe"] else "N/A", ka["forward_pe"], kb["forward_pe"], False),
        _row("Operating Margin (OPM)", f"{ka['op_margin_pct']}%" if ka["op_margin_pct"] is not None else "N/A", f"{kb['op_margin_pct']}%" if kb["op_margin_pct"] is not None else "N/A", ka["op_margin_pct"], kb["op_margin_pct"], True),
        _row("Return on Equity (ROE)", f"{ka['roe_pct']}%" if ka["roe_pct"] is not None else "N/A", f"{kb['roe_pct']}%" if kb["roe_pct"] is not None else "N/A", ka["roe_pct"], kb["roe_pct"], True),
        _row("Net Profit Margin", f"{ka['profit_margin_pct']}%" if ka["profit_margin_pct"] is not None else "N/A", f"{kb['profit_margin_pct']}%" if kb["profit_margin_pct"] is not None else "N/A", ka["profit_margin_pct"], kb["profit_margin_pct"], True),
        _row("Debt to Equity", f"{ka['debt_to_equity']}x" if ka["debt_to_equity"] is not None else "N/A", f"{kb['debt_to_equity']}x" if kb["debt_to_equity"] is not None else "N/A", ka["debt_to_equity"], kb["debt_to_equity"], False),
        _row("Free Cash Flow", ka["fcf"], kb["fcf"], ka["fcf_raw"], kb["fcf_raw"], True),
        _row("Dividend Yield", f"{ka['div_yield_pct']}%" if ka["div_yield_pct"] is not None else "N/A", f"{kb['div_yield_pct']}%" if kb["div_yield_pct"] is not None else "N/A", ka["div_yield_pct"], kb["div_yield_pct"], True),
    ]

    ai_brief = generate_compare_brief(comp_a, comp_b)

    return to_native({
        "company_a": comp_a,
        "company_b": comp_b,
        "comparison_table": comparison_table,
        "ai_overview": ai_brief,
    })


# ---------------------------------------------------------
# 4. Watchlist Batch Quotes (Screen 4)
# ---------------------------------------------------------
@app.post("/api/quotes")
def api_batch_quotes(req: BatchQuotesRequest):
    items = []
    for raw_sym in req.symbols[:25]:
        sym = normalize_symbol(raw_sym)
        q = get_quote_info(sym)
        if q.get("currentPrice") is not None:
            roe_pct = round((q.get("returnOnEquity") or 0) * 100, 1) if q.get("returnOnEquity") else None
            items.append({
                "symbol": sym,
                "code": sym.replace(".NS", "").replace(".BO", ""),
                "name": q.get("shortName") or q.get("longName") or sym,
                "sector": q.get("sector") or "NSE / BSE",
                "price": q.get("currentPrice"),
                "change": q.get("change", 0.0),
                "change_pct": q.get("changePercent", 0.0),
                "market_cap": format_inr_cr(q.get("marketCap")),
                "pe": round(q["trailingPE"], 2) if q.get("trailingPE") else None,
                "roe_pct": roe_pct,
            })
    return to_native({"quotes": items})


# ---------------------------------------------------------
# 5. Portfolio Tracker & Exports (Screen 5)
# ---------------------------------------------------------
@app.get("/api/portfolio/sample-template")
def api_portfolio_sample_template():
    xlsx_bytes = generate_sample_excel_bytes()
    return Response(
        content=xlsx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="EquityLens_Sample_Portfolio.xlsx"'},
    )


@app.get("/api/portfolio/demo")
def api_portfolio_demo(period: str = "1y"):
    analysis = analyze_portfolio(DEMO_PORTFOLIO, period=period)
    analysis["ai_insights"] = generate_portfolio_insights(analysis)
    return to_native(analysis)


@app.post("/api/portfolio/upload")
async def api_portfolio_upload(file: UploadFile = File(...), period: str = Query("1y")):
    try:
        content = await file.read()
        holdings = parse_uploaded_portfolio(content, file.filename or "portfolio.xlsx")
        if not holdings:
            raise ValueError("No valid stock rows found in uploaded file.")
        analysis = analyze_portfolio(holdings, period=period)
        analysis["ai_insights"] = generate_portfolio_insights(analysis)
        return to_native(analysis)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to parse portfolio file: {e}")


@app.post("/api/portfolio/analyze")
def api_portfolio_analyze(req: PortfolioRequest):
    try:
        raw_list = [h.model_dump() for h in req.holdings]
        analysis = analyze_portfolio(raw_list, period=req.period)
        analysis["ai_insights"] = generate_portfolio_insights(analysis)
        return to_native(analysis)
    except ValueError as ve:
        raise HTTPException(status_code=400, detail=str(ve))


@app.post("/api/portfolio/export/csv")
def api_portfolio_export_csv(req: PortfolioRequest):
    raw_list = [h.model_dump() for h in req.holdings]
    analysis = analyze_portfolio(raw_list, period=req.period)
    csv_text = generate_portfolio_csv(analysis)
    return Response(
        content=csv_text.encode("utf-8"),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="EquityLens_Portfolio_Analytics.csv"'},
    )


@app.post("/api/portfolio/export/pdf")
def api_portfolio_export_pdf(req: PortfolioRequest):
    raw_list = [h.model_dump() for h in req.holdings]
    analysis = analyze_portfolio(raw_list, period=req.period)
    insights = generate_portfolio_insights(analysis)
    pdf_bytes = generate_portfolio_pdf(analysis, insights)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": 'attachment; filename="EquityLens_Portfolio_Report.pdf"'},
    )


# ---------------------------------------------------------
# 5b. Investor Notebook Smart Links
# ---------------------------------------------------------
@app.post("/api/notebook/smart-links")
def api_notebook_smart_links(req: NoteEntitiesRequest):
    text_len = len((req.title or "") + (req.body or "") + (req.tag or ""))
    if text_len < 2:
        return {"companies": []}
    return to_native({"companies": detect_companies_in_text(req.title, req.body[:6000], req.tag, limit=3)})


# ---------------------------------------------------------
# 6. 'Alpha' (α) Floating AI Copilot (All Screens)
# ---------------------------------------------------------
@app.post("/api/alpha/chat")
def api_alpha_chat(req: AlphaChatRequest):
    if not req.message or not req.message.strip():
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    return chat_alpha(
        message=req.message.strip(),
        history=req.history,
        screen_context=req.screen_context,
    )


# ---------------------------------------------------------
# 7. Browser Favicon & Static Stitch Frontend Mount
# ---------------------------------------------------------
FAVICON_SVG = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 32 32">'
    '<rect width="32" height="32" rx="8" fill="#07090D"/>'
    '<circle cx="14.5" cy="14.5" r="8.5" fill="none" stroke="#0A84FF" stroke-width="2.4"/>'
    '<path d="M25.5 25.5L21 21" stroke="#0A84FF" stroke-width="2.4" stroke-linecap="round"/>'
    '<path d="M11 16.5l2.5-2.5 2.2 1.8 3.3-3.8" fill="none" stroke="#30D158" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>'
    "</svg>"
)


@app.get("/favicon.ico", include_in_schema=False)
def favicon_ico():
    return Response(content=FAVICON_SVG, media_type="image/svg+xml")


FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))
if os.path.isdir(FRONTEND_DIR):
    app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
