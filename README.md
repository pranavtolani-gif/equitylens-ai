---
title: EquityLens AI
emoji: 📈
colorFrom: blue
colorTo: indigo
sdk: docker
app_port: 7860
pinned: false
---

# EquityLens AI V2 — Institutional Equity Research & Portfolio Risk Terminal

EquityLens AI is a full-stack institutional equity research, portfolio risk analytics, and AI copilot platform for Indian listed equities (**NSE & BSE**). Designed with an **Apple Dark Liquid Glassmorphism** interface and powered by a **FastAPI Python quantitative engine**, it delivers live fundamentals, 5-year financial statements, interactive **Plotly** technical & valuation charts, **XIRR / Sharpe / Sortino / Jensen's Alpha** portfolio attribution, and the context-aware **Alpha (`α`)** research copilot.

---

## Key Capabilities

- **Continuous Global & Indian Market Ticker Tape:** 60fps live tape covering `NIFTY 50`, `SENSEX`, `BANK NIFTY`, `GIFT NIFTY`, `NIFTY IT`, `S&P 500`, `NASDAQ 100`, `NIKKEI 225`, and `HANG SENG`.
- **Homepage Market Pulse:** Interactive `NIFTY 50` benchmark chart (`1D`–`1Y`), Today's Top Gainers & Losers, Sector indicators, and live financial news headlines.
- **Company Research Terminal (4,500+ NSE & BSE Stocks):**
  - Search by **Company Name**, **NSE Ticker**, or **6-Digit BSE Scrip Code**.
  - **6 Sparkline KPI Cards** (`Revenue`, `Net Profit`, `Operating Margin`, `ROE`, `Debt/Equity`, `Free Cash Flow`) + **5-Pillar AI Analyst Report** with `Overall View`.
  - **Interactive Candlestick / Line + Volume Plotly Charts** (`1M` to `Max`).
  - **Institutional Financial Statements:** `Consolidated | Standalone` views for Quarterly Results, Annual Profit & Loss (+ `5Y / 3Y / 1Y` CAGR cards), Balance Sheet, **20-line Expanded Cash Flows**, Working Capital & ROCE Ratios, and Shareholding Pattern.
  - **Key Ratios & Sector Peers Tabs:** 4 dedicated marked ratio trend charts (`P/E`, `P/B`, `ROE %`, `Operating Margin %`), 1-Year Relative Peer Price Movement (`%`), Screener-style Peer Table with Median row, and **1-Click PDF Research Report Export**.
- **Head-to-Head Compare Companies:** Side-by-side dual Candlestick/Line Plotly charts, single-paragraph AI comparative synthesis, and leader-highlighted financial matrix.
- **Institutional Portfolio Tracker:**
  - Import holdings via **Excel / CSV drag-and-drop** (`.xlsx`, `.xls`, `.csv`), manual entry, or **₹1 Cr Institutional Demo Portfolio**.
  - Computes **Newton-Raphson XIRR**, **Sharpe Ratio**, **Sortino Ratio**, **Jensen's Alpha**, **Portfolio Beta**, **Annualized Volatility**, **Maximum Drawdown** vs `NIFTY 50`, Sector Allocation donut, Risk Gauge, and **CSV / PDF Exports**.
- **Investor Notebook with Smart Links:** Apple Notes-inspired workspace persisted in Browser Local Storage—automatically detects listed companies mentioned in your notes and surfaces their live price, direct terminal link, and latest company news.
- **Alpha (`α`) Floating AI Copilot:** Available across every screen with full workspace awareness and live stock/news lookup.

---

## Architecture

- **Frontend (`frontend/`):** Vanilla ES6 + Tailwind CSS (Apple Dark Liquid Glass design system) + Plotly.js — deployable on **Vercel** / **Cloudflare Pages** global CDN (`0ms` cold start, never sleeps).
- **Backend (`backend/`):** Python **FastAPI** + `yfinance` (`curl_cffi` TLS impersonation) + `pandas` / `numpy` + `ReportLab` PDF engine + LLM inference API — containerized via `Dockerfile` for **Hugging Face Spaces** (`port 7860`) or **Render**.

---

## Local Development

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000` in your browser.
