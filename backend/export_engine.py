"""
EquityLens AI V2 — Institutional PDF & CSV Export Engine (Company & Portfolio).
"""

import csv
import io
import os
from datetime import datetime
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import HRFlowable, Image as RLImage, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO_PATH = os.path.join(ROOT_DIR, "assets", "equitylens_logo.jpg")


def _safe_rs(val: Any) -> str:
    return str(val if val is not None else "N/A").replace("₹", "Rs. ")


def _base_styles():
    styles = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("DocTitle", parent=styles["Heading1"], fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=colors.HexColor("#0d233a"), spaceAfter=3),
        "sub": ParagraphStyle("DocSub", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=13, textColor=colors.HexColor("#555555"), spaceAfter=8),
        "sec": ParagraphStyle("SecHead", parent=styles["Heading2"], fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=colors.HexColor("#0A84FF"), spaceBefore=10, spaceAfter=5),
        "body": ParagraphStyle("Body", parent=styles["Normal"], fontName="Helvetica", fontSize=9, leading=13, textColor=colors.HexColor("#222222"), spaceAfter=5),
        "disc": ParagraphStyle("Disc", parent=styles["Normal"], fontName="Helvetica-Oblique", fontSize=7.5, leading=10.5, textColor=colors.HexColor("#777777"), spaceBefore=10),
    }


def _append_header(story: list, st: dict, title: str, subtitle_html: str):
    if os.path.exists(LOGO_PATH):
        try:
            logo = RLImage(LOGO_PATH, width=42, height=42)
            cell = [Paragraph(title, st["title"]), Paragraph(subtitle_html, st["sub"])]
            ht = Table([[logo, cell]], colWidths=[52, 470])
            ht.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0)]))
            story.append(ht)
        except Exception:
            story.append(Paragraph(title, st["title"]))
            story.append(Paragraph(subtitle_html, st["sub"]))
    else:
        story.append(Paragraph(title, st["title"]))
        story.append(Paragraph(subtitle_html, st["sub"]))
    story.append(HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#0d233a"), spaceBefore=4, spaceAfter=8))


def generate_company_pdf(bundle: Dict[str, Any], memo: Dict[str, Any]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42)
    st = _base_styles()
    story: list = []

    ts = datetime.now().strftime("%d %b %Y %H:%M IST")
    kpis = bundle.get("hero_kpis", {})
    sub_html = (
        f"<b>Company:</b> {bundle.get('name')} ({bundle.get('symbol')}) &nbsp;|&nbsp; "
        f"<b>Sector:</b> {bundle.get('sector')} &nbsp;|&nbsp; <b>Generated:</b> {ts}"
    )
    _append_header(story, st, "EquityLens AI — Institutional Equity Research Report", sub_html)

    story.append(Paragraph("1. Fundamental & Valuation Snapshot", st["sec"]))
    rows = [
        [Paragraph("<b>Current Price</b>", st["body"]), Paragraph(f"Rs. {bundle.get('price')} ({bundle.get('change_pct', 0):+.2f}%)", st["body"]),
         Paragraph("<b>Market Cap</b>", st["body"]), Paragraph(_safe_rs(kpis.get("market_cap")), st["body"])],
        [Paragraph("<b>Trailing P/E</b>", st["body"]), Paragraph(f"{kpis.get('pe') or 'N/A'}x", st["body"]),
         Paragraph("<b>Forward P/E</b>", st["body"]), Paragraph(f"{kpis.get('forward_pe') or 'N/A'}x", st["body"])],
        [Paragraph("<b>ROE</b>", st["body"]), Paragraph(f"{kpis.get('roe_pct') or 'N/A'}%", st["body"]),
         Paragraph("<b>Price / Book</b>", st["body"]), Paragraph(f"{kpis.get('pb') or 'N/A'}x", st["body"])],
        [Paragraph("<b>Trailing EPS</b>", st["body"]), Paragraph(f"Rs. {kpis.get('eps') or 'N/A'}", st["body"]),
         Paragraph("<b>52-Week Range</b>", st["body"]), Paragraph(f"Rs. {kpis.get('low_52w') or 'N/A'} - Rs. {kpis.get('high_52w') or 'N/A'}", st["body"])],
    ]
    tbl = Table(rows, colWidths=[105, 155, 105, 155])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8f9fa")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d0d7de")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 8))

    sections = [
        ("2. Business Overview", memo.get("business_overview", "")),
        ("3. Financial Performance", memo.get("financial_performance", "")),
        ("4. Valuation Analysis", memo.get("valuation_analysis", "")),
        ("5. Risks & Opportunities", memo.get("risks_opportunities", "")),
        ("6. Analyst Conclusion", memo.get("analyst_conclusion", "")),
    ]
    for heading, text in sections:
        story.append(Paragraph(heading, st["sec"]))
        story.append(Paragraph(_safe_rs(text), st["body"]))

    story.append(Paragraph(f"<b>Overall View:</b> {_safe_rs(memo.get('overall_view', ''))}", st["body"]))
    story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#cccccc"), spaceBefore=10, spaceAfter=5))
    story.append(Paragraph("<b>Disclaimer:</b> Financial figures retrieved from public exchange filings. AI research synthesis powered by EquityLens AI using verified figures. For informational research purposes only; not investment advice.", st["disc"]))

    doc.build(story)
    return buf.getvalue()


def generate_portfolio_pdf(analysis: Dict[str, Any], insights: List[str]) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, rightMargin=42, leftMargin=42, topMargin=42, bottomMargin=42)
    st = _base_styles()
    story: list = []

    ts = datetime.now().strftime("%d %b %Y %H:%M IST")
    s = analysis["summary"]
    m = analysis["advanced_metrics"]
    _append_header(story, st, "EquityLens AI — Institutional Portfolio Risk & Performance Report", f"<b>Holdings:</b> {s['holdings_count']} NSE/BSE Equities &nbsp;|&nbsp; <b>Generated:</b> {ts}")

    story.append(Paragraph("1. Portfolio Performance & Institutional Risk Metrics", st["sec"]))
    rows = [
        [Paragraph("<b>Total Investment</b>", st["body"]), Paragraph(f"Rs. {s['total_investment']:,.2f}", st["body"]),
         Paragraph("<b>Current Value</b>", st["body"]), Paragraph(f"Rs. {s['current_value']:,.2f}", st["body"])],
        [Paragraph("<b>Total Return</b>", st["body"]), Paragraph(f"{s['total_return_pct']:+.2f}% (Rs. {s['total_return_inr']:+,.2f})", st["body"]),
         Paragraph("<b>XIRR (Annualized)</b>", st["body"]), Paragraph(f"{s['xirr_pct']}%", st["body"])],
        [Paragraph("<b>Sharpe Ratio</b>", st["body"]), Paragraph(str(m["sharpe_ratio"]), st["body"]),
         Paragraph("<b>Sortino Ratio</b>", st["body"]), Paragraph(str(m["sortino_ratio"]), st["body"])],
        [Paragraph("<b>Portfolio Beta</b>", st["body"]), Paragraph(str(m["beta"]), st["body"]),
         Paragraph("<b>Alpha vs NIFTY 50</b>", st["body"]), Paragraph(f"{m['alpha_pct']:+.2f}%", st["body"])],
        [Paragraph("<b>Std. Deviation (Vol)</b>", st["body"]), Paragraph(f"{m['std_dev_pct']}%", st["body"]),
         Paragraph("<b>Max Drawdown</b>", st["body"]), Paragraph(f"{m['max_drawdown_pct']}%", st["body"])],
    ]
    tbl = Table(rows, colWidths=[115, 145, 115, 145])
    tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8f9fa")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#d0d7de")),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (-1, -1), 7),
    ]))
    story.append(tbl)
    story.append(Spacer(1, 10))

    story.append(Paragraph("2. Holdings Breakdown", st["sec"]))
    h_rows = [["Stock", "Sector", "Qty", "Buy Price", "CMP", "Current Value", "P&L %", "Weight"]]
    for h in analysis["holdings"]:
        h_rows.append([
            h["code"],
            str(h["sector"])[:18],
            f"{h['quantity']:g}",
            f"Rs. {h['buy_price']:,.1f}",
            f"Rs. {h['current_price']:,.1f}",
            f"Rs. {h['current_value']:,.0f}",
            f"{h['pnl_pct']:+.1f}%",
            f"{h['weight_pct']:.1f}%",
        ])
    htbl = Table(h_rows, colWidths=[65, 95, 42, 65, 65, 85, 53, 50])
    htbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d233a")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d0d7de")),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(htbl)
    story.append(Spacer(1, 10))

    story.append(Paragraph("3. Key AI Portfolio Insights", st["sec"]))
    for item in insights:
        story.append(Paragraph(f"&bull; {_safe_rs(item)}", st["body"]))

    story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#cccccc"), spaceBefore=10, spaceAfter=5))
    story.append(Paragraph("<b>Disclaimer:</b> Risk metrics computed against NIFTY 50 daily historical returns assuming a 6.8% risk-free benchmark. Educational & research purposes only.", st["disc"]))

    doc.build(story)
    return buf.getvalue()


def generate_portfolio_csv(analysis: Dict[str, Any]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    s = analysis["summary"]
    m = analysis["advanced_metrics"]

    writer.writerow(["EquityLens AI — Portfolio Analytics Export"])
    writer.writerow(["Total Investment (INR)", s["total_investment"], "Current Value (INR)", s["current_value"]])
    writer.writerow(["Total Return (%)", s["total_return_pct"], "XIRR (%)", s["xirr_pct"]])
    writer.writerow(["Sharpe Ratio", m["sharpe_ratio"], "Sortino Ratio", m["sortino_ratio"]])
    writer.writerow(["Portfolio Beta", m["beta"], "Alpha (%)", m["alpha_pct"]])
    writer.writerow(["Volatility (%)", m["std_dev_pct"], "Max Drawdown (%)", m["max_drawdown_pct"]])
    writer.writerow([])
    writer.writerow(["Symbol", "Company Name", "Sector", "Quantity", "Buy Price", "Buy Date", "Current Price", "Invested Value", "Current Value", "P&L (INR)", "P&L (%)", "Weight (%)"])
    for h in analysis["holdings"]:
        writer.writerow([
            h["symbol"], h["name"], h["sector"], h["quantity"], h["buy_price"], h["buy_date"],
            h["current_price"], h["invested"], h["current_value"], h["pnl"], h["pnl_pct"], h["weight_pct"],
        ])
    return out.getvalue()
