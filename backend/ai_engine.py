"""
EquityLens AI V2 — Groq AI Analyst & 'Alpha' (α) Context-Aware Copilot Engine.
Uses verified live numbers & news headlines; cascades across active Groq models with deterministic fallback.
"""

import json
import os
import re
from typing import Any, Dict, List, Optional

import requests
from dotenv import load_dotenv

from backend.market_data import (
    STOCK_DIRECTORY,
    format_inr_cr,
    get_merged_news,
    get_quote_info,
    normalize_symbol,
    search_stocks,
)

load_dotenv(override=True)

GROQ_ENDPOINT = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS_CASCADE = [
    "qwen/qwen3.8-27b",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
]


def _get_groq_key() -> Optional[str]:
    key = os.getenv("GROQ_API_KEY")
    return key.strip() if key else None


def _strip_think_and_fences(raw: str) -> str:
    if not raw:
        return ""
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    # Guard against unclosed <think> tag if a reasoning model hit token ceiling
    if "<think>" in cleaned:
        cleaned = cleaned.split("<think>")[0].strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    return cleaned.strip()


def _call_groq(
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 1600,
    temperature: float = 0.2,
    extra_messages: Optional[List[Dict[str, str]]] = None,
) -> Optional[str]:
    api_key = _get_groq_key()
    if not api_key:
        return None

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    messages: List[Dict[str, str]] = [{"role": "system", "content": system_prompt}]
    if extra_messages:
        for m in extra_messages:
            role = m.get("role", "user")
            if role not in ("user", "assistant"):
                role = "user"
            content_txt = (m.get("content") or "").strip()
            if content_txt:
                messages.append({"role": role, "content": content_txt})
    messages.append({"role": "user", "content": user_prompt})

    for model in GROQ_MODELS_CASCADE:
        try:
            r = requests.post(
                GROQ_ENDPOINT,
                headers=headers,
                json={
                    "model": model,
                    "messages": messages,
                    "max_tokens": max_tokens,
                    "temperature": temperature,
                },
                timeout=22,
            )
            if r.status_code == 200:
                content = r.json().get("choices", [{}])[0].get("message", {}).get("content", "")
                text = _strip_think_and_fences(content)
                if text and len(text) > 15:
                    return text
        except Exception:
            continue
    return None


# ---------------------------------------------------------
# 1. Company 5-Card Structured AI Analyst Report
# ---------------------------------------------------------
def generate_company_5card_memo(bundle: Dict[str, Any]) -> Dict[str, Any]:
    name = bundle.get("name", bundle.get("symbol"))
    sym = bundle.get("symbol")
    sector = bundle.get("sector", "Indian Equities")
    industry = bundle.get("industry", sector)
    price = bundle.get("price")
    chg = bundle.get("change_pct", 0.0)
    kpis = bundle.get("hero_kpis", {})
    sparks = {x["id"]: x["formatted"] for x in bundle.get("financials", {}).get("sparkline_kpis", [])}
    summary = (bundle.get("profile", {}).get("summary") or "")[:700]

    facts = f"""
Company: {name} ({sym}) | Sector: {sector} | Industry: {industry}
Current Price: ₹{price} ({chg:+.2f}% today) | Market Cap: {kpis.get('market_cap')}
Trailing P/E: {kpis.get('pe')}x | Forward P/E: {kpis.get('forward_pe')}x | P/B: {kpis.get('pb')}x
ROE: {kpis.get('roe_pct')}% | Operating Margin: {sparks.get('op_margin')} | Net Margin: {kpis.get('profit_margin_pct')}%
Revenue (TTM): {sparks.get('revenue')} | Net Profit: {sparks.get('net_profit')} | Free Cash Flow: {sparks.get('fcf')}
Debt to Equity: {sparks.get('debt_equity')} | EPS: ₹{kpis.get('eps')} | 52W Range: ₹{kpis.get('low_52w')} - ₹{kpis.get('high_52w')}
Business Description: {summary}
"""

    sys_prompt = (
        "You are an Indian equity research analyst explaining a listed company's current fundamentals in clear, simple plain English. "
        "Ground every number strictly on the verified facts provided—never invent figures. "
        "STRICT NON-ADVISORY RULE: NEVER give investment advice, trading calls, target prices, or ratings (never write Buy, Sell, Hold, Accumulate, Reduce, or 'you should'). "
        "Purely describe the current factual business and financial picture. "
        "Return ONLY valid raw JSON (no markdown fences) with exact keys: "
        "business_overview, financial_performance, valuation_analysis, risks_opportunities, analyst_conclusion, overall_view. "
        "Each of the 5 card values must be 2-3 clear, easy-to-understand sentences (around 35-55 words each). "
        "overall_view must be a neutral 10-16 word factual summary of current fundamentals (e.g., 'Established market leader trading at 24x earnings with steady cash flows and low debt.')."
    )

    raw_resp = _call_groq(sys_prompt, f"Analyze this Indian listed company:\n{facts}", max_tokens=1800, temperature=0.2)
    if raw_resp:
        try:
            start_i = raw_resp.find("{")
            end_i = raw_resp.rfind("}")
            if start_i != -1 and end_i != -1:
                parsed = json.loads(raw_resp[start_i : end_i + 1])
                required = [
                    "business_overview",
                    "financial_performance",
                    "valuation_analysis",
                    "risks_opportunities",
                    "analyst_conclusion",
                    "overall_view",
                ]
                if all(k in parsed and str(parsed[k]).strip() for k in required):
                    return parsed
        except Exception:
            pass

    # Deterministic Verified Fallback (Zero failure guarantee)
    pe_str = f"{kpis.get('pe')}x" if kpis.get("pe") else "not reported"
    roe_str = f"{kpis.get('roe_pct')}%" if kpis.get("roe_pct") is not None else "N/A"
    return {
        "business_overview": f"{name} ({sym}) operates as an established listed company in India's {industry} segment ({sector}), with a current market capitalization of {kpis.get('market_cap', 'N/A')}.",
        "financial_performance": f"Trailing revenue stands at {sparks.get('revenue', 'N/A')} with net profit of {sparks.get('net_profit', 'N/A')}, operating margin of {sparks.get('op_margin', 'N/A')}, ROE of {roe_str}, and Debt/Equity of {sparks.get('debt_equity', 'N/A')}.",
        "valuation_analysis": f"At ₹{price}, the stock currently trades at {pe_str} trailing P/E (Forward P/E: {kpis.get('forward_pe') or 'N/A'}x, P/B: {kpis.get('pb') or 'N/A'}x) within its 52-week range of ₹{kpis.get('low_52w')}–₹{kpis.get('high_52w')}.",
        "risks_opportunities": f"Key business drivers include demand trends and operating scale within {sector}, alongside sensitivity to input costs, competition, and broader valuation multiples.",
        "analyst_conclusion": f"Current free cash flow stands at {sparks.get('fcf', 'N/A')}, reflecting {name}'s ongoing operating scale and capital structure within the {sector} sector.",
        "overall_view": f"Currently trading at {pe_str} P/E with {roe_str} ROE and {sparks.get('debt_equity', 'N/A')} debt-to-equity.",
    }


# ---------------------------------------------------------
# 2. Compare Companies Single Head-to-Head AI Brief
# ---------------------------------------------------------
def generate_compare_brief(comp_a: Dict[str, Any], comp_b: Dict[str, Any]) -> str:
    ka = comp_a.get("hero_kpis", {})
    kb = comp_b.get("hero_kpis", {})
    prompt = f"""
Explain how Company A and Company B currently compare in ONE simple, plain-English paragraph (60-85 words, no bullet points, no headings):
Company A: {comp_a['name']} ({comp_a['symbol']}) | Price ₹{comp_a['price']} | MCap {ka.get('market_cap')} | P/E {ka.get('pe')}x | ROE {ka.get('roe_pct')}% | Op Margin {ka.get('op_margin_pct')}% | D/E {ka.get('debt_to_equity')}x
Company B: {comp_b['name']} ({comp_b['symbol']}) | Price ₹{comp_b['price']} | MCap {kb.get('market_cap')} | P/E {kb.get('pe')}x | ROE {kb.get('roe_pct')}% | Op Margin {kb.get('op_margin_pct')}% | D/E {kb.get('debt_to_equity')}x
Objectively state how they differ on size, profitability (ROE and margins), valuation (P/E), and debt levels using only these verified numbers. Do NOT recommend buying or selling either stock.
"""
    sys_prompt = (
        "You are an objective financial research analyst. Reply in ONE clear, plain-English paragraph only. "
        "Never invent numbers and NEVER give investment advice or recommend one stock over the other."
    )
    resp = _call_groq(sys_prompt, prompt, max_tokens=1200, temperature=0.2)
    if resp:
        return resp.replace("\n", " ").strip()

    return (
        f"{comp_a['name']} ({ka.get('market_cap')}, P/E {ka.get('pe') or 'N/A'}x, ROE {ka.get('roe_pct') or 'N/A'}%) "
        f"and {comp_b['name']} ({kb.get('market_cap')}, P/E {kb.get('pe') or 'N/A'}x, ROE {kb.get('roe_pct') or 'N/A'}%) "
        f"offer distinct risk-reward profiles across scale, operating margins ({ka.get('op_margin_pct') or 'N/A'}% vs {kb.get('op_margin_pct') or 'N/A'}%), "
        f"and leverage (Debt/Equity {ka.get('debt_to_equity') or 'N/A'}x vs {kb.get('debt_to_equity') or 'N/A'}x)."
    )


# ---------------------------------------------------------
# 3. Portfolio Tracker AI Key Insights (Strictly Descriptive, Non-Advisory, Plain English)
# ---------------------------------------------------------
_ADVISORY_IMPERATIVE_RE = re.compile(
    r"\b(reduce|rebalance|rebalancing|trim|sell|buy|accumulate|implement|stop-loss|stop\s+loss|you\s+should|consider\s+adding|consider\s+reducing|consider\s+buying|consider\s+selling|address\s+negative|shift\s+capital|allocate\s+more)\b",
    re.IGNORECASE,
)


def generate_portfolio_insights(analysis: Dict[str, Any]) -> List[str]:
    s = analysis["summary"]
    m = analysis["advanced_metrics"]
    top_sec = analysis["sector_allocation"][0] if analysis["sector_allocation"] else {"sector": "Equities", "weight_pct": 100}
    holdings_str = ", ".join(f"{h['code']} ({h['weight_pct']}%)" for h in analysis["holdings_allocation"][:5])

    def _fmt_indian_inr(v: float) -> str:
        if abs(v) >= 1e7:
            return f"₹{v / 1e7:.2f} Crore"
        if abs(v) >= 1e5:
            return f"₹{v / 1e5:.2f} Lakh"
        return f"₹{v:,.0f}"

    inv_fmt = _fmt_indian_inr(s["total_investment"])
    cur_fmt = _fmt_indian_inr(s["current_value"])

    prompt = f"""
Portfolio Current Snapshot:
Invested: {inv_fmt} (₹{s['total_investment']:,.0f}) | Current Value: {cur_fmt} (₹{s['current_value']:,.0f}) | Total Return: {s['total_return_pct']:+.2f}% | XIRR: {s['xirr_pct']}%
Performance vs NIFTY 50 over selected period: {s['outperformance_pct']:+.2f}%
Sharpe Ratio: {m['sharpe_ratio']} | Sortino: {m['sortino_ratio']} | Beta: {m['beta']} | Alpha: {m['alpha_pct']:+.2f}% | Volatility: {m['std_dev_pct']}% | Max Drawdown: {m['max_drawdown_pct']}%
Holdings Weights: {holdings_str} | Largest Sector: {top_sec['sector']} ({top_sec['weight_pct']}%)

Write a raw JSON array of 3 short, easy-to-understand plain-English observations (20-32 words each) explaining ONLY what these numbers currently show:
1. Overall portfolio value (use Indian Crore / Lakh units, NEVER 'million'), total return/XIRR, and how it performed relative to NIFTY 50.
2. What the current Sharpe, Sortino, Volatility, and Max Drawdown numbers indicate about how smooth or volatile the portfolio's returns have been.
3. How the portfolio's current weight is distributed across its largest holdings and sectors.

STRICT RULE: DO NOT give any advice, recommendations, or instructions! NEVER use words like Reduce, Rebalance, Buy, Sell, Trim, Implement, Stop-loss, Address, Consider, or Should. Only describe the current situation factually. No markdown fences.
"""
    sys_prompt = (
        "You are a factual portfolio analytics explainer. Describe ONLY what the portfolio's current numbers mean in simple plain English. "
        "NEVER give investment advice, rebalancing instructions, or stop-loss suggestions. Return ONLY a raw JSON array of 3 strings."
    )
    resp = _call_groq(sys_prompt, prompt, max_tokens=1400, temperature=0.15)
    if resp:
        try:
            si = resp.find("[")
            ei = resp.rfind("]")
            if si != -1 and ei != -1:
                arr = json.loads(resp[si : ei + 1])
                if isinstance(arr, list) and len(arr) >= 2:
                    cleaned = [str(x).strip() for x in arr[:3] if str(x).strip()]
                    if cleaned and not any(_ADVISORY_IMPERATIVE_RE.search(item) for item in cleaned):
                        return cleaned
        except Exception:
            pass

    rel_word = "ahead of" if s["outperformance_pct"] >= 0 else "trailing"
    sharpe_plain = (
        "returns have outpaced volatility above the 6.8% risk-free benchmark"
        if m["sharpe_ratio"] > 0
        else "price swings and drawdowns have outweighed risk-adjusted gains relative to the 6.8% risk-free rate"
    )
    return [
        f"Your portfolio is currently valued at ₹{s['current_value']:,.0f} against ₹{s['total_investment']:,.0f} invested ({s['total_return_pct']:+.2f}% total return, {s['xirr_pct']}% XIRR), {rel_word} NIFTY 50 by {abs(s['outperformance_pct']):.2f}%.",
        f"With a Sharpe Ratio of {m['sharpe_ratio']}, Volatility of {m['std_dev_pct']}%, and a {m['max_drawdown_pct']}% peak-to-trough drawdown, {sharpe_plain}.",
        f"Current capital is led by {top_sec['sector']} at {top_sec['weight_pct']}% of total value, with holdings distributed across {holdings_str}.",
    ]


# ---------------------------------------------------------
# 4. 'Alpha' (α) Context-Aware + Live-Lookup Copilot
# ---------------------------------------------------------
_QUERY_STOPWORDS = {
    "WHAT", "WHEN", "WHERE", "WHICH", "WHOSE", "WHY", "HOW", "DOES", "SHOW", "TELL", "GIVE",
    "EXPLAIN", "ANALYZE", "ANALYSIS", "COMPARE", "COMPARISON", "ABOUT", "WITH", "FROM", "INTO",
    "THIS", "THAT", "THESE", "THOSE", "THEIR", "THERE", "HERE", "HAVE", "HAS", "BEEN", "WILL",
    "WOULD", "SHOULD", "COULD", "CURRENT", "STATUS", "LATEST", "NEWS", "STOCK", "STOCKS",
    "SHARE", "SHARES", "COMPANY", "COMPANIES", "MARKET", "INDIA", "INDIAN", "NIFTY", "SENSEX",
    "PORTFOLIO", "HOLDING", "HOLDINGS", "RATIO", "RATIOS", "SHARPE", "SORTINO", "ALPHA", "BETA",
    "XIRR", "RETURN", "RETURNS", "RISK", "PRICE", "VALUATION", "GROWTH", "PROFIT", "REVENUE",
    "MARGIN", "DEBT", "EQUITY", "CASH", "FLOW", "SCREEN", "RIGHT", "SUMMARIZE", "SUMMARY",
    "GOOD", "BETTER", "BEST", "WORST", "HIGH", "LOW", "BUY", "SELL", "HOLD", "INVEST", "CRORE",
}


_ADVISORY_QUESTION_RE = re.compile(
    r"(\b(should\s+i|can\s+i|shall\s+i|do\s+you\s+recommend|would\s+you\s+recommend|is\s+it\s+(?:a\s+)?(?:good|right|best|safe)\s+(?:time\s+)?to|worth\s+(?:buying|selling|investing|holding))\b.*\b(buy|sell|hold|invest|exit|accumulate|enter|trim|add|rebalance|book\s+profit)\b)"
    r"|(\b(buy\s+or\s+sell|hold\s+or\s+sell|buy\s+now|sell\s+now|which\s+stock\s+(?:to|should\s+i)\s+buy|recommend\s+(?:a|any)\s+stock|what\s+should\s+i\s+do\s+with)\b)",
    re.IGNORECASE,
)


_SCREEN_SUMMARY_RE = re.compile(
    r"\b(on\s+my\s+screen|current\s+screen|this\s+screen|this\s+page|what\s+am\s+i\s+looking\s+at|what\s+is\s+showing|analyze\s+current\s+screen)\b",
    re.IGNORECASE,
)


def _is_advisory_question(msg: str) -> bool:
    return bool(_ADVISORY_QUESTION_RE.search(msg or ""))


def _is_screen_summary_question(msg: str) -> bool:
    return bool(_SCREEN_SUMMARY_RE.search(msg or ""))


def chat_alpha(
    message: str,
    history: Optional[List[Dict[str, str]]] = None,
    screen_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    q_upper = (message or "").upper()
    detected_symbols: List[str] = []

    # 1. Scan user query against known 41-stock directory (up to 4 symbols)
    for item in STOCK_DIRECTORY:
        code = item["code"].upper()
        name_first = item["name"].split()[0].upper()
        if re.search(rf"\b{re.escape(code)}\b", q_upper) or (
            len(name_first) >= 4 and re.search(rf"\b{re.escape(name_first)}\b", q_upper)
        ):
            if item["symbol"] not in detected_symbols:
                detected_symbols.append(item["symbol"])
        if len(detected_symbols) >= 4:
            break

    # 2. Dynamic Yahoo Finance Search fallback for ANY other stock mentioned by the user
    if not detected_symbols:
        tokens = re.findall(r"\b[A-Za-z]{3,15}(?:\.NS|\.BO)?\b", message or "")
        for tok in tokens:
            t_up = tok.upper()
            if t_up in _QUERY_STOPWORDS:
                continue
            # Check explicit NSE/BSE suffix or capitalized/potential ticker token
            if t_up.endswith((".NS", ".BO")) or tok[0].isupper() or len(tokens) <= 5:
                matches = search_stocks(tok, limit=1)
                if matches:
                    cand_sym = matches[0]["symbol"]
                    cand_name = (matches[0].get("name") or "").upper()
                    cand_code = (matches[0].get("code") or "").upper()
                    if t_up in cand_code or t_up in cand_name or len(t_up) >= 4:
                        if cand_sym not in detected_symbols:
                            detected_symbols.append(cand_sym)
            if len(detected_symbols) >= 2:
                break

    # 3. Pull active symbols ONLY from what is currently visible on the user's active screen
    ctx = screen_context or {}
    vis = ctx.get("currently_visible_on_screen") if isinstance(ctx.get("currently_visible_on_screen"), dict) else ctx
    is_screen_q = _is_screen_summary_question(message)

    active_sym = vis.get("active_symbol")
    if isinstance(active_sym, str) and active_sym.strip():
        ns = normalize_symbol(active_sym)
        if ns not in detected_symbols and len(detected_symbols) < 4:
            detected_symbols.append(ns)
    for cmp_key in ("company_a", "company_b"):
        c_obj = vis.get(cmp_key)
        c_sym = c_obj.get("symbol") if isinstance(c_obj, dict) else (c_obj if isinstance(c_obj, str) else None)
        if c_sym:
            ns = normalize_symbol(c_sym)
            if ns not in detected_symbols and len(detected_symbols) < 4:
                detected_symbols.append(ns)

    # 4. Build live market facts (skip generic NIFTY dump if user is asking specifically about an EMPTY screen!)
    live_facts: List[str] = []
    screen_is_empty = bool(vis.get("is_empty"))
    if not (is_screen_q and screen_is_empty):
        nq = get_quote_info("^NSEI")
        if nq.get("currentPrice"):
            live_facts.append(f"NIFTY 50 (^NSEI) Live Benchmark: {nq['currentPrice']:,.2f} ({nq.get('changePercent', 0):+.2f}%)")

        for sym in detected_symbols[:4]:
            sq = get_quote_info(sym)
            if sq.get("currentPrice"):
                roe_v = round((sq.get("returnOnEquity") or 0) * 100, 1) if sq.get("returnOnEquity") else "N/A"
                opm_v = round((sq.get("operatingMargins") or 0) * 100, 1) if sq.get("operatingMargins") else "N/A"
                de_raw = sq.get("debtToEquity")
                de_v = round(float(de_raw) / 100.0, 2) if de_raw is not None else "N/A"
                news_items = get_merged_news(sq.get("shortName") or sym, symbol=sym, limit=2)
                headlines = "; ".join(f"'{n['title']}' ({n['source']}, {n['published']})" for n in news_items)
                live_facts.append(
                    f"{sq.get('longName') or sq.get('shortName') or sym} ({sym}): Live Price ₹{sq['currentPrice']:,.2f} "
                    f"({sq.get('changePercent', 0):+.2f}% today), Market Cap {format_inr_cr(sq.get('marketCap'))}, "
                    f"Trailing P/E {sq.get('trailingPE') or 'N/A'}x, Forward P/E {sq.get('forwardPE') or 'N/A'}x, "
                    f"P/B {sq.get('priceToBook') or 'N/A'}x, ROE {roe_v}%, Operating Margin {opm_v}%, Debt/Equity {de_v}x, "
                    f"EPS ₹{sq.get('trailingEps') or 'N/A'}, 52W Range ₹{sq.get('fiftyTwoWeekLow') or 'N/A'}–₹{sq.get('fiftyTwoWeekHigh') or 'N/A'}. "
                    f"Latest News: {headlines or 'No major breaking headline'}"
                )

    # If user specifically asks "what is on my screen right now", pass ONLY currently_visible_on_screen (zero background tab leakage!)
    effective_ctx = {"currently_visible_on_screen": vis} if is_screen_q else ctx
    ctx_summary = json.dumps(effective_ctx, ensure_ascii=False)[:18000] if effective_ctx else "General EquityLens Workspace"
    prior_turns = [] if (is_screen_q and screen_is_empty) else (history or [])[-14:]

    is_advisory_q = _is_advisory_question(message)

    sys_prompt = (
        "You are Alpha (α), EquityLens AI's equity research and portfolio insights copilot. "
        "You have real-time NSE/BSE market data, the user's current screen state, and strong knowledge of finance, "
        "Indian markets (NSE, BSE, SEBI, RBI), valuation ratios, and portfolio metrics (XIRR, Sharpe, Sortino, Beta, Alpha, drawdown). "
        "CRITICAL RULES: "
        "1. STRICT SCREEN HONESTY: When summarizing or analyzing what is on the user's screen right now, look ONLY at `currently_visible_on_screen`. "
        "If `is_empty` is true (for example, an empty Watchlist with 0 stocks, the 'Add Your Portfolio' setup screen with no portfolio loaded yet, "
        "or a blank note), plainly and honestly say that there is no data on this screen yet and briefly mention how they can add a stock or portfolio here—NEVER pretend background market movers or other tabs are displayed on an empty screen! "
        "2. PLAIN LANGUAGE & NON-ADVISORY: Explain current insights and what the numbers mean in simple, clear, everyday English—NEVER give investment advice, "
        "never tell the user to buy, sell, hold, reduce, rebalance, or set stop-losses. "
        "3. BUY/SELL QUESTION DISCLAIMER: Whenever the user asks whether they should buy, sell, hold, exit, invest, or take action on a stock or portfolio, "
        "you MUST start your reply by clearly stating: 'I am not a financial advisor—please consult a qualified financial advisor for investment decisions. This is purely a factual insight:' "
        "and then share objective, plain-English insights on the stock's or portfolio's current numbers, valuation, risks, and news. "
        "4. NEVER say 'the current context window does not allow' or refuse valid financial questions. "
        "5. Reply in ONE clear, concise paragraph (40-95 words) with plain prose (no bullet lists or markdown headings)."
    )

    user_payload = f"""FULL WORKSPACE & ACTIVE SCREEN STATE:
{ctx_summary}

LIVE FETCHED NSE/BSE MARKET & NEWS FEED:
{chr(10).join(live_facts) if live_facts else "Use workspace state above and general financial principles."}

ADVISORY QUESTION DETECTED: {"YES — MUST start reply with: 'I am not a financial advisor—please consult a qualified financial advisor for investment decisions. This is purely a factual insight:' and provide only objective data insights (no buy/sell advice)." if is_advisory_q else "NO — provide objective plain-English insights with zero advice."}

INVESTOR QUESTION:
{message}"""

    reply = _call_groq(
        sys_prompt,
        user_payload,
        max_tokens=1800,
        temperature=0.2,
        extra_messages=prior_turns,
    )
    if reply:
        one_para = " ".join(line.strip() for line in reply.splitlines() if line.strip())
        if is_advisory_q and "not a financial advisor" not in one_para.lower() and "not an advisor" not in one_para.lower():
            one_para = (
                "I am not a financial advisor—please consult a qualified financial advisor for investment decisions. "
                "This is purely a factual insight: " + one_para
            )
        return {"reply": one_para, "grounded_symbols": detected_symbols}

    fallback_txt = (
        live_facts[-1]
        if live_facts
        else "Alpha is live—ask about any NSE/BSE company, your portfolio's Sharpe/XIRR/holdings, company comparisons, or financial concepts."
    )
    return {"reply": fallback_txt, "grounded_symbols": detected_symbols}
