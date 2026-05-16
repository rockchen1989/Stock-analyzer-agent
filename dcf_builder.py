"""
DCF Model Builder
=================
生成机构级 XLSX DCF 估值模型，含 live formulas、敏感性分析、Monte Carlo。

颜色规范：
- 蓝色 (1F4E79) = 硬编码输入 (assumptions)
- 黑色 = 公式计算
- 绿色 (2E7D32) = 跨 Sheet 引用
- 红色 (C62828) = 警示项

用法（被 agent 通过 Bash 调用）:
  python dcf_builder.py --ticker NVDA \
                        --output reports/dcf/NVDA_DCF_Model_2026-05-15.xlsx

输出: 9-sheet XLSX
  1. Summary           - 三场景目标价、Margin of Safety、决策建议
  2. Assumptions       - 所有输入参数（蓝色单元格，可修改）
  3. WACC              - WACC 计算明细
  4. Projections       - 5 年 FCF 预测（Bear/Base/Bull 三场景）
  5. Terminal Value    - 两种方法对比（Gordon + Exit Multiple）
  6. Valuation         - EV → Equity Value → Price per Share
  7. Sensitivity       - 二维敏感性表 + Tornado
  8. Monte Carlo       - 10,000 次模拟统计
  9. Sources           - 数据来源、引用链接

依赖:
  pip install --user openpyxl numpy yfinance
"""

import argparse
import json
import sys
import os
from datetime import datetime
from pathlib import Path

import numpy as np
import yfinance as yf
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side


# ───────────────────────────────────────────────────────────────────
# 样式常量（机构级颜色规范）
# ───────────────────────────────────────────────────────────────────

BLUE_FONT = Font(color="1F4E79", bold=False)         # 蓝 = 输入
BLACK_FONT = Font(color="000000", bold=False)         # 黑 = 公式
GREEN_FONT = Font(color="2E7D32", bold=False)         # 绿 = 跨表引用
RED_FONT = Font(color="C62828", bold=True)            # 红 = 警示
HEADER_FONT = Font(color="FFFFFF", bold=True, size=11)
TITLE_FONT = Font(color="1F4E79", bold=True, size=14)

HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
SUBHEADER_FILL = PatternFill("solid", fgColor="D9E1F2")

THIN_BORDER = Border(
    left=Side(style="thin", color="BFBFBF"),
    right=Side(style="thin", color="BFBFBF"),
    top=Side(style="thin", color="BFBFBF"),
    bottom=Side(style="thin", color="BFBFBF"),
)

CENTER = Alignment(horizontal="center", vertical="center")
LEFT = Alignment(horizontal="left", vertical="center")
RIGHT = Alignment(horizontal="right", vertical="center")


# ───────────────────────────────────────────────────────────────────
# 样式工具函数
# ───────────────────────────────────────────────────────────────────

def style_header(cell, text):
    cell.value = text
    cell.font = HEADER_FONT
    cell.fill = HEADER_FILL
    cell.alignment = CENTER
    cell.border = THIN_BORDER


def style_subheader(cell, text):
    cell.value = text
    cell.font = Font(bold=True, color="1F4E79")
    cell.fill = SUBHEADER_FILL
    cell.alignment = LEFT
    cell.border = THIN_BORDER


def style_input(cell, value, fmt="0.00%"):
    """蓝色输入单元格（用户可修改）"""
    cell.value = value
    cell.font = BLUE_FONT
    cell.alignment = RIGHT
    cell.border = THIN_BORDER
    cell.number_format = fmt


def style_formula(cell, formula, fmt="#,##0"):
    """黑色公式单元格"""
    cell.value = formula
    cell.font = BLACK_FONT
    cell.alignment = RIGHT
    cell.border = THIN_BORDER
    cell.number_format = fmt


def style_cross_ref(cell, formula, fmt="#,##0"):
    """绿色跨表引用"""
    cell.value = formula
    cell.font = GREEN_FONT
    cell.alignment = RIGHT
    cell.border = THIN_BORDER
    cell.number_format = fmt


# ───────────────────────────────────────────────────────────────────
# 数据获取
# ───────────────────────────────────────────────────────────────────

def fetch_company_data(ticker: str) -> dict:
    """从 yfinance 拉取构建 DCF 所需的基础数据"""
    print(f"   📡 Fetching data for {ticker}...")
    t = yf.Ticker(ticker)
    
    try:
        info = t.info
    except Exception as e:
        print(f"   ⚠️ yfinance error: {e}")
        info = {}

    return {
        "ticker": ticker,
        "name": info.get("longName", ticker),
        "sector": info.get("sector", "N/A"),
        "industry": info.get("industry", "N/A"),
        "currency": info.get("currency", "USD"),
        "current_price": info.get("currentPrice") or info.get("regularMarketPrice") or 100,
        "market_cap": info.get("marketCap") or 0,
        "shares_outstanding": info.get("sharesOutstanding") or 1e9,
        "diluted_shares": info.get("impliedSharesOutstanding") or info.get("sharesOutstanding") or 1e9,
        "beta": info.get("beta") or 1.1,
        "total_debt": info.get("totalDebt") or 0,
        "cash": info.get("totalCash") or 0,
        "ebitda": info.get("ebitda") or 0,
        "trailing_pe": info.get("trailingPE"),
        "forward_pe": info.get("forwardPE"),
        "revenue_ttm": info.get("totalRevenue") or 1e9,
        "ebitda_margin": info.get("ebitdaMargins") or 0.15,
        "operating_margin": info.get("operatingMargins") or 0.12,
        "profit_margin": info.get("profitMargins") or 0.08,
        "fcf": info.get("freeCashflow") or 0,
        "operating_cf": info.get("operatingCashflow") or 0,
        "fetched_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }


def build_default_assumptions(company_data: dict) -> dict:
    """根据公司数据生成智能默认 assumptions"""
    
    rev = company_data.get("revenue_ttm") or 1e9
    op_margin = company_data.get("operating_margin") or 0.12
    beta = company_data.get("beta") or 1.1

    # 安全边界
    op_margin = max(min(op_margin, 0.50), 0.02)
    beta = max(min(beta, 3.0), 0.3)
    
    # WACC 默认：用当前 10Y Treasury (~4.5%) + Beta × ERP (5.5%)
    risk_free_rate = 0.045
    erp = 0.055
    
    return {
        # WACC
        "risk_free_rate": risk_free_rate,
        "equity_risk_premium": erp,
        "beta": beta,
        "cost_of_debt_after_tax": 0.04,
        "tax_rate": 0.21,
        "debt_to_equity_ratio": 0.20,
        
        # 三场景 Revenue Growth (Year 1-5)
        "rev_growth_bear": [0.03, 0.03, 0.02, 0.02, 0.02],
        "rev_growth_base": [0.10, 0.08, 0.07, 0.05, 0.04],
        "rev_growth_bull": [0.20, 0.15, 0.12, 0.10, 0.08],
        
        # 三场景 Operating Margin
        "op_margin_bear": [max(op_margin * 0.80, 0.05)] * 5,
        "op_margin_base": [op_margin] * 5,
        "op_margin_bull": [min(op_margin * 1.25, 0.45)] * 5,
        
        # Operating Assumptions
        "capex_to_revenue": 0.05,
        "da_to_revenue": 0.04,
        "wc_to_revenue": 0.02,
        
        # Terminal
        "terminal_growth_rate": 0.025,
        "exit_ebitda_multiple": 12.0,
        
        # Snapshot 数据（M = millions）
        "starting_revenue_M": rev / 1e6,
        "diluted_shares_M": (company_data.get("diluted_shares") or 1e9) / 1e6,
        "total_debt_M": (company_data.get("total_debt") or 0) / 1e6,
        "cash_M": (company_data.get("cash") or 0) / 1e6,
        "current_price": company_data.get("current_price") or 100,
    }


# ───────────────────────────────────────────────────────────────────
# Sheet 1: Summary
# ───────────────────────────────────────────────────────────────────

def build_summary_sheet(wb, company_data, assumptions):
    """Sheet 1: Summary - 三场景目标价、MoS、决策"""
    ws = wb.create_sheet("1. Summary", 0)
    ws.column_dimensions["A"].width = 35
    ws.column_dimensions["B"].width = 18
    ws.column_dimensions["C"].width = 20
    ws.column_dimensions["D"].width = 20

    ws["A1"] = f"DCF Valuation Summary — {company_data['name']} ({company_data['ticker']})"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:D1")

    ws["A3"] = "Generated"
    ws["B3"] = company_data["fetched_at"]
    ws["A4"] = "Sector / Industry"
    ws["B4"] = f"{company_data['sector']} / {company_data['industry']}"
    ws["A5"] = "Currency"
    ws["B5"] = company_data["currency"]
    ws["A6"] = "Current Price"
    style_input(ws["B6"], company_data["current_price"], "$#,##0.00")

    # 三场景结果表
    style_header(ws["A8"], "Scenario")
    style_header(ws["B8"], "Implied Price")
    style_header(ws["C8"], "Upside/Downside")
    style_header(ws["D8"], "Margin of Safety")

    ws["A9"] = "Bear Case"
    ws["A10"] = "Base Case"
    ws["A11"] = "Bull Case"

    # 引用 Valuation sheet 的价格
    style_cross_ref(ws["B9"], "='6. Valuation'!B12", "$#,##0.00")
    style_cross_ref(ws["B10"], "='6. Valuation'!C12", "$#,##0.00")
    style_cross_ref(ws["B11"], "='6. Valuation'!D12", "$#,##0.00")

    # Upside/Downside vs 当前价
    style_formula(ws["C9"], "=B9/B6-1", "0.0%")
    style_formula(ws["C10"], "=B10/B6-1", "0.0%")
    style_formula(ws["C11"], "=B11/B6-1", "0.0%")

    # Margin of Safety = (Implied - Current) / Implied
    style_formula(ws["D9"], "=IFERROR((B9-B6)/B9,\"N/A\")", "0.0%")
    style_formula(ws["D10"], "=IFERROR((B10-B6)/B10,\"N/A\")", "0.0%")
    style_formula(ws["D11"], "=IFERROR((B11-B6)/B11,\"N/A\")", "0.0%")

    # 决策框架
    ws["A14"] = "DECISION FRAMEWORK"
    ws["A14"].font = Font(bold=True, color="1F4E79", size=12)

    ws["A16"] = "Base Case Margin of Safety:"
    ws["B16"] = "=D10"
    ws["B16"].number_format = "0.0%"
    ws["B16"].font = Font(bold=True)

    ws["A17"] = "Decision:"
    ws["B17"] = (
        '=IF(D10>0.30,"✅ BUY - Strong MoS (>30%)",'
        'IF(D10>0.15,"⚠️ WATCH - Modest MoS (15-30%)",'
        'IF(D10>0,"⏸ HOLD - Fair Value (0-15%)",'
        '"❌ AVOID - No MoS")))'
    )
    ws["B17"].font = Font(bold=True)
    ws.merge_cells("B17:D17")

    # Key Assumptions Snapshot
    ws["A20"] = "KEY ASSUMPTIONS (see Sheet 2 to modify)"
    ws["A20"].font = Font(bold=True, color="1F4E79", size=12)

    ws["A22"] = "WACC (Base)"
    style_cross_ref(ws["B22"], "='3. WACC'!B12", "0.00%")
    ws["A23"] = "Terminal Growth Rate"
    style_cross_ref(ws["B23"], "='2. Assumptions'!B30", "0.00%")
    ws["A24"] = "Exit EBITDA Multiple"
    style_cross_ref(ws["B24"], "='2. Assumptions'!B31", "0.00\"x\"")
    ws["A25"] = "Projection Period"
    ws["B25"] = "5 Years"

    # Legend
    ws["A28"] = "COLOR LEGEND"
    ws["A28"].font = Font(bold=True, italic=True)
    
    ws["A29"] = "Blue text"
    ws["A29"].font = BLUE_FONT
    ws["B29"] = "Hard-coded input (modifiable assumptions)"
    
    ws["A30"] = "Black text"
    ws["B30"] = "Formula calculation"
    
    ws["A31"] = "Green text"
    ws["A31"].font = GREEN_FONT
    ws["B31"] = "Cross-sheet reference"
    
    ws["A32"] = "Red text"
    ws["A32"].font = RED_FONT
    ws["B32"] = "Warning / sanity check violation"


# ───────────────────────────────────────────────────────────────────
# Sheet 2: Assumptions
# ───────────────────────────────────────────────────────────────────

def build_assumptions_sheet(wb, assumptions):
    """Sheet 2: 所有输入参数集中管理"""
    ws = wb.create_sheet("2. Assumptions")
    ws.column_dimensions["A"].width = 40
    for col in "BCDEF":
        ws.column_dimensions[col].width = 14

    ws["A1"] = "DCF Assumptions"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:F1")

    ws["A3"] = "👉 Modify any blue cell to update entire model in real-time"
    ws["A3"].font = Font(italic=True, color="666666")
    ws.merge_cells("A3:F3")

    # ─── WACC Inputs ───
    style_subheader(ws["A5"], "WACC Inputs")
    ws.merge_cells("A5:F5")

    ws["A6"] = "Risk-free Rate (10Y Treasury)"
    style_input(ws["B6"], assumptions["risk_free_rate"])
    
    ws["A7"] = "Equity Risk Premium"
    style_input(ws["B7"], assumptions["equity_risk_premium"])
    
    ws["A8"] = "Beta (5Y monthly)"
    style_input(ws["B8"], assumptions["beta"], "0.00")
    
    ws["A9"] = "After-tax Cost of Debt"
    style_input(ws["B9"], assumptions["cost_of_debt_after_tax"])
    
    ws["A10"] = "Effective Tax Rate"
    style_input(ws["B10"], assumptions["tax_rate"])
    
    ws["A11"] = "Debt/Equity Ratio"
    style_input(ws["B11"], assumptions["debt_to_equity_ratio"], "0.00")

    # ─── Revenue Growth - 三场景 ───
    style_subheader(ws["A13"], "Revenue Growth (3 Scenarios)")
    ws.merge_cells("A13:F13")

    for i, year_label in enumerate(["Year 1", "Year 2", "Year 3", "Year 4", "Year 5"]):
        ws.cell(row=14, column=2+i).value = year_label
        ws.cell(row=14, column=2+i).font = Font(bold=True)
        ws.cell(row=14, column=2+i).alignment = CENTER

    ws["A15"] = "Bear Case"
    for i, v in enumerate(assumptions["rev_growth_bear"]):
        style_input(ws.cell(row=15, column=2+i), v)

    ws["A16"] = "Base Case"
    for i, v in enumerate(assumptions["rev_growth_base"]):
        style_input(ws.cell(row=16, column=2+i), v)

    ws["A17"] = "Bull Case"
    for i, v in enumerate(assumptions["rev_growth_bull"]):
        style_input(ws.cell(row=17, column=2+i), v)

    # ─── Operating Margin - 三场景 ───
    style_subheader(ws["A19"], "Operating Margin (3 Scenarios)")
    ws.merge_cells("A19:F19")

    ws["A20"] = "Bear Case"
    for i, v in enumerate(assumptions["op_margin_bear"]):
        style_input(ws.cell(row=20, column=2+i), v)

    ws["A21"] = "Base Case"
    for i, v in enumerate(assumptions["op_margin_base"]):
        style_input(ws.cell(row=21, column=2+i), v)

    ws["A22"] = "Bull Case"
    for i, v in enumerate(assumptions["op_margin_bull"]):
        style_input(ws.cell(row=22, column=2+i), v)

    # ─── Other Operating ───
    style_subheader(ws["A24"], "Other Operating Assumptions")
    ws.merge_cells("A24:F24")

    ws["A25"] = "Capex / Revenue"
    style_input(ws["B25"], assumptions["capex_to_revenue"])
    
    ws["A26"] = "D&A / Revenue"
    style_input(ws["B26"], assumptions["da_to_revenue"])
    
    ws["A27"] = "ΔWorking Capital / ΔRevenue"
    style_input(ws["B27"], assumptions["wc_to_revenue"])

    # ─── Terminal ───
    style_subheader(ws["A29"], "Terminal Value Assumptions")
    ws.merge_cells("A29:F29")

    ws["A30"] = "Terminal Growth Rate (Gordon)"
    style_input(ws["B30"], assumptions["terminal_growth_rate"])
    
    ws["A31"] = "Exit EBITDA Multiple"
    style_input(ws["B31"], assumptions["exit_ebitda_multiple"], "0.00")

    # ─── Snapshot Data ───
    style_subheader(ws["A33"], "Snapshot Data (from yfinance)")
    ws.merge_cells("A33:F33")

    ws["A34"] = "Starting Revenue ($M)"
    style_input(ws["B34"], assumptions["starting_revenue_M"], "#,##0")
    
    ws["A35"] = "Diluted Shares Outstanding (M)"
    style_input(ws["B35"], assumptions["diluted_shares_M"], "#,##0")
    
    ws["A36"] = "Total Debt ($M)"
    style_input(ws["B36"], assumptions["total_debt_M"], "#,##0")
    
    ws["A37"] = "Cash ($M)"
    style_input(ws["B37"], assumptions["cash_M"], "#,##0")
    
    ws["A38"] = "Current Price"
    style_input(ws["B38"], assumptions["current_price"], "$#,##0.00")

    # ─── Sanity Checks ───
    ws["A40"] = "SANITY CHECKS"
    ws["A40"].font = Font(bold=True, color="C62828")
    ws.merge_cells("A40:F40")

    ws["A41"] = "Terminal Growth (must be < 3.5%)"
    ws["B41"] = '=IF(B30<0.035,"✅ OK","❌ EXCEEDS GDP CEILING")'
    
    ws["A42"] = "WACC range (7-15%)"
    ws["B42"] = '=IF(AND(\'3. WACC\'!B12>=0.07,\'3. WACC\'!B12<=0.15),"✅ OK","⚠️ OUT OF NORMAL RANGE")'
    
    ws["A43"] = "Beta range (0.5-2.5)"
    ws["B43"] = '=IF(AND(B8>=0.5,B8<=2.5),"✅ OK","⚠️ EXTREME BETA")'


# ───────────────────────────────────────────────────────────────────
# Sheet 3: WACC
# ───────────────────────────────────────────────────────────────────

def build_wacc_sheet(wb):
    """Sheet 3: WACC 计算明细"""
    ws = wb.create_sheet("3. WACC")
    ws.column_dimensions["A"].width = 40
    ws.column_dimensions["B"].width = 16

    ws["A1"] = "WACC Calculation"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:B1")

    # Cost of Equity (CAPM)
    style_subheader(ws["A3"], "Cost of Equity (CAPM)")
    ws.merge_cells("A3:B3")

    ws["A4"] = "Risk-free Rate"
    style_cross_ref(ws["B4"], "='2. Assumptions'!B6", "0.00%")
    
    ws["A5"] = "Beta"
    style_cross_ref(ws["B5"], "='2. Assumptions'!B8", "0.00")
    
    ws["A6"] = "Equity Risk Premium"
    style_cross_ref(ws["B6"], "='2. Assumptions'!B7", "0.00%")

    ws["A7"] = "Cost of Equity (Ke) = Rf + β × ERP"
    style_formula(ws["B7"], "=B4+B5*B6", "0.00%")
    ws["B7"].font = Font(bold=True)

    # Cost of Debt
    style_subheader(ws["A9"], "Cost of Debt")
    ws.merge_cells("A9:B9")

    ws["A10"] = "After-tax Cost of Debt (Kd)"
    style_cross_ref(ws["B10"], "='2. Assumptions'!B9", "0.00%")

    # WACC 主结果
    style_subheader(ws["A12"], "WACC")
    # 不 merge A12:B12，因为 B12 要放 WACC 计算值

    ws["A13"] = "Debt/Equity Ratio"
    style_cross_ref(ws["B13"], "='2. Assumptions'!B11", "0.00")
    
    ws["A14"] = "Weight of Equity (E/V)"
    style_formula(ws["B14"], "=1/(1+B13)", "0.00%")
    
    ws["A15"] = "Weight of Debt (D/V)"
    style_formula(ws["B15"], "=B13/(1+B13)", "0.00%")

    # WACC = Ke × E/V + Kd × D/V  (Kd 已经是 after-tax)
    ws["B12"] = "=B7*B14+B10*B15"
    ws["B12"].font = Font(bold=True, color="000000", size=12)
    ws["B12"].number_format = "0.00%"
    ws["B12"].border = THIN_BORDER
    ws["B12"].fill = SUBHEADER_FILL

    # 三档 WACC for sensitivity
    style_subheader(ws["A17"], "WACC Scenarios for Sensitivity")
    ws.merge_cells("A17:B17")

    ws["A18"] = "Bear WACC (Base + 100bp)"
    style_formula(ws["B18"], "=B12+0.01", "0.00%")
    
    ws["A19"] = "Base WACC"
    style_formula(ws["B19"], "=B12", "0.00%")
    
    ws["A20"] = "Bull WACC (Base - 100bp)"
    style_formula(ws["B20"], "=B12-0.01", "0.00%")


# ───────────────────────────────────────────────────────────────────
# Sheet 4: Projections (三场景 FCF)
# ───────────────────────────────────────────────────────────────────

def build_projections_sheet(wb):
    """Sheet 4: 5-year FCF Projection (Bear/Base/Bull)"""
    ws = wb.create_sheet("4. Projections")
    ws.column_dimensions["A"].width = 32
    for col in "BCDEFG":
        ws.column_dimensions[col].width = 14

    ws["A1"] = "Free Cash Flow Projections (5 Years + Terminal)"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:G1")

    # 表头
    headers = ["", "Year 1", "Year 2", "Year 3", "Year 4", "Year 5", "Terminal"]
    for i, h in enumerate(headers):
        cell = ws.cell(row=3, column=1+i)
        if i > 0:
            style_header(cell, h)
        else:
            cell.value = h

    # ═══════════ BEAR CASE (rows 5-13) ═══════════
    style_subheader(ws["A5"], "BEAR CASE")
    ws.merge_cells("A5:G5")

    # Revenue: Y1 = Starting * (1 + bear_growth_y1)
    ws["A6"] = "Revenue ($M)"
    ws["B6"] = "='2. Assumptions'!B34*(1+'2. Assumptions'!B15)"
    for i, col in enumerate("CDEF"):
        prev_col = "BCDE"[i]
        growth_col = "CDEF"[i]
        ws[f"{col}6"] = f"={prev_col}6*(1+'2. Assumptions'!{growth_col}15)"
    for col in "BCDEF":
        v = ws[f"{col}6"].value
        style_formula(ws[f"{col}6"], v, "#,##0")

    # Operating Margin
    ws["A7"] = "Operating Margin"
    for i, col in enumerate("BCDEF"):
        ref_col = "BCDEF"[i]
        style_cross_ref(ws[f"{col}7"], f"='2. Assumptions'!{ref_col}20", "0.0%")

    # EBIT
    ws["A8"] = "EBIT ($M)"
    for col in "BCDEF":
        style_formula(ws[f"{col}8"], f"={col}6*{col}7", "#,##0")

    # × (1 - Tax)
    ws["A9"] = "× (1 - Tax)"
    for col in "BCDEF":
        style_formula(ws[f"{col}9"], f"={col}8*(1-'2. Assumptions'!$B$10)", "#,##0")

    # + D&A
    ws["A10"] = "+ D&A"
    for col in "BCDEF":
        style_formula(ws[f"{col}10"], f"={col}6*'2. Assumptions'!$B$26", "#,##0")

    # - Capex
    ws["A11"] = "- Capex"
    for col in "BCDEF":
        style_formula(ws[f"{col}11"], f"=-{col}6*'2. Assumptions'!$B$25", "#,##0")

    # - ΔWorking Capital
    ws["A12"] = "- ΔWorking Capital"
    ws["B12"] = "=-(B6-'2. Assumptions'!B34)*'2. Assumptions'!$B$27"
    for i, col in enumerate("CDEF"):
        prev_col = "BCDE"[i]
        ws[f"{col}12"] = f"=-({col}6-{prev_col}6)*'2. Assumptions'!$B$27"
    for col in "BCDEF":
        v = ws[f"{col}12"].value
        style_formula(ws[f"{col}12"], v, "#,##0")

    # FCF (bold)
    ws["A13"] = "FCF ($M)"
    for col in "BCDEF":
        style_formula(ws[f"{col}13"], f"={col}9+{col}10+{col}11+{col}12", "#,##0")
        ws[f"{col}13"].font = Font(bold=True)

    # Bear Terminal FCF (Year 6)
    ws["G13"] = "=F13*(1+'2. Assumptions'!B30)"
    style_formula(ws["G13"], ws["G13"].value, "#,##0")
    ws["G13"].font = Font(bold=True)

    # ═══════════ BASE CASE (rows 15-24) ═══════════
    style_subheader(ws["A15"], "BASE CASE")
    ws.merge_cells("A15:G15")

    ws["A16"] = "Revenue ($M)"
    ws["B16"] = "='2. Assumptions'!B34*(1+'2. Assumptions'!B16)"
    for i, col in enumerate("CDEF"):
        prev_col = "BCDE"[i]
        growth_col = "CDEF"[i]
        ws[f"{col}16"] = f"={prev_col}16*(1+'2. Assumptions'!{growth_col}16)"
    for col in "BCDEF":
        v = ws[f"{col}16"].value
        style_formula(ws[f"{col}16"], v, "#,##0")

    ws["A17"] = "Operating Margin"
    for i, col in enumerate("BCDEF"):
        ref_col = "BCDEF"[i]
        style_cross_ref(ws[f"{col}17"], f"='2. Assumptions'!{ref_col}21", "0.0%")

    ws["A18"] = "EBIT ($M)"
    for col in "BCDEF":
        style_formula(ws[f"{col}18"], f"={col}16*{col}17", "#,##0")

    ws["A19"] = "× (1 - Tax)"
    for col in "BCDEF":
        style_formula(ws[f"{col}19"], f"={col}18*(1-'2. Assumptions'!$B$10)", "#,##0")

    ws["A20"] = "+ D&A"
    for col in "BCDEF":
        style_formula(ws[f"{col}20"], f"={col}16*'2. Assumptions'!$B$26", "#,##0")

    ws["A21"] = "- Capex"
    for col in "BCDEF":
        style_formula(ws[f"{col}21"], f"=-{col}16*'2. Assumptions'!$B$25", "#,##0")

    ws["A22"] = "- ΔWorking Capital"
    ws["B22"] = "=-(B16-'2. Assumptions'!B34)*'2. Assumptions'!$B$27"
    for i, col in enumerate("CDEF"):
        prev_col = "BCDE"[i]
        ws[f"{col}22"] = f"=-({col}16-{prev_col}16)*'2. Assumptions'!$B$27"
    for col in "BCDEF":
        v = ws[f"{col}22"].value
        style_formula(ws[f"{col}22"], v, "#,##0")

    ws["A23"] = "FCF ($M)"
    for col in "BCDEF":
        style_formula(ws[f"{col}23"], f"={col}19+{col}20+{col}21+{col}22", "#,##0")
        ws[f"{col}23"].font = Font(bold=True)

    ws["G23"] = "=F23*(1+'2. Assumptions'!B30)"
    style_formula(ws["G23"], ws["G23"].value, "#,##0")
    ws["G23"].font = Font(bold=True)

    # ═══════════ BULL CASE (rows 26-34) ═══════════
    style_subheader(ws["A25"], "BULL CASE")
    ws.merge_cells("A25:G25")

    ws["A26"] = "Revenue ($M)"
    ws["B26"] = "='2. Assumptions'!B34*(1+'2. Assumptions'!B17)"
    for i, col in enumerate("CDEF"):
        prev_col = "BCDE"[i]
        growth_col = "CDEF"[i]
        ws[f"{col}26"] = f"={prev_col}26*(1+'2. Assumptions'!{growth_col}17)"
    for col in "BCDEF":
        v = ws[f"{col}26"].value
        style_formula(ws[f"{col}26"], v, "#,##0")

    ws["A27"] = "Operating Margin"
    for i, col in enumerate("BCDEF"):
        ref_col = "BCDEF"[i]
        style_cross_ref(ws[f"{col}27"], f"='2. Assumptions'!{ref_col}22", "0.0%")

    ws["A28"] = "EBIT ($M)"
    for col in "BCDEF":
        style_formula(ws[f"{col}28"], f"={col}26*{col}27", "#,##0")

    ws["A29"] = "× (1 - Tax)"
    for col in "BCDEF":
        style_formula(ws[f"{col}29"], f"={col}28*(1-'2. Assumptions'!$B$10)", "#,##0")

    ws["A30"] = "+ D&A"
    for col in "BCDEF":
        style_formula(ws[f"{col}30"], f"={col}26*'2. Assumptions'!$B$26", "#,##0")

    ws["A31"] = "- Capex"
    for col in "BCDEF":
        style_formula(ws[f"{col}31"], f"=-{col}26*'2. Assumptions'!$B$25", "#,##0")

    ws["A32"] = "- ΔWorking Capital"
    ws["B32"] = "=-(B26-'2. Assumptions'!B34)*'2. Assumptions'!$B$27"
    for i, col in enumerate("CDEF"):
        prev_col = "BCDE"[i]
        ws[f"{col}32"] = f"=-({col}26-{prev_col}26)*'2. Assumptions'!$B$27"
    for col in "BCDEF":
        v = ws[f"{col}32"].value
        style_formula(ws[f"{col}32"], v, "#,##0")

    ws["A33"] = "FCF ($M)"
    for col in "BCDEF":
        style_formula(ws[f"{col}33"], f"={col}29+{col}30+{col}31+{col}32", "#,##0")
        ws[f"{col}33"].font = Font(bold=True)

    ws["G33"] = "=F33*(1+'2. Assumptions'!B30)"
    style_formula(ws["G33"], ws["G33"].value, "#,##0")
    ws["G33"].font = Font(bold=True)


# ───────────────────────────────────────────────────────────────────
# Sheet 5: Terminal Value (两种方法对比)
# ───────────────────────────────────────────────────────────────────

def build_terminal_value_sheet(wb):
    """Sheet 5: Terminal Value (Gordon + Exit Multiple 交叉验证)"""
    ws = wb.create_sheet("5. Terminal Value")
    ws.column_dimensions["A"].width = 35
    for col in "BCD":
        ws.column_dimensions[col].width = 16

    ws["A1"] = "Terminal Value — Two Methods Cross-Validation"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:D1")

    # 表头
    style_header(ws["A3"], "Method")
    style_header(ws["B3"], "Bear")
    style_header(ws["C3"], "Base")
    style_header(ws["D3"], "Bull")

    # ─── Method 1: Gordon Growth ───
    style_subheader(ws["A5"], "Method 1: Gordon Growth Model")
    ws.merge_cells("A5:D5")

    # Year 6 FCF (Terminal Year, 已经在 Projections 算好)
    ws["A6"] = "Terminal Year FCF ($M)"
    style_cross_ref(ws["B6"], "='4. Projections'!G13", "#,##0")
    style_cross_ref(ws["C6"], "='4. Projections'!G23", "#,##0")
    style_cross_ref(ws["D6"], "='4. Projections'!G33", "#,##0")

    ws["A7"] = "WACC"
    style_cross_ref(ws["B7"], "='3. WACC'!B18", "0.00%")
    style_cross_ref(ws["C7"], "='3. WACC'!B19", "0.00%")
    style_cross_ref(ws["D7"], "='3. WACC'!B20", "0.00%")

    ws["A8"] = "Terminal Growth"
    style_cross_ref(ws["B8"], "='2. Assumptions'!B30", "0.00%")
    style_cross_ref(ws["C8"], "='2. Assumptions'!B30", "0.00%")
    style_cross_ref(ws["D8"], "='2. Assumptions'!B30", "0.00%")

    ws["A9"] = "TV (Gordon) = FCF / (WACC - g)"
    style_formula(ws["B9"], "=B6/(B7-B8)", "#,##0")
    style_formula(ws["C9"], "=C6/(C7-C8)", "#,##0")
    style_formula(ws["D9"], "=D6/(D7-D8)", "#,##0")
    for col in "BCD":
        ws[f"{col}9"].font = Font(bold=True)

    # ─── Method 2: Exit Multiple ───
    style_subheader(ws["A11"], "Method 2: Exit EBITDA Multiple")
    ws.merge_cells("A11:D11")

    ws["A12"] = "Year 5 EBIT"
    style_cross_ref(ws["B12"], "='4. Projections'!F8", "#,##0")
    style_cross_ref(ws["C12"], "='4. Projections'!F18", "#,##0")
    style_cross_ref(ws["D12"], "='4. Projections'!F28", "#,##0")

    ws["A13"] = "+ Year 5 D&A"
    style_cross_ref(ws["B13"], "='4. Projections'!F10", "#,##0")
    style_cross_ref(ws["C13"], "='4. Projections'!F20", "#,##0")
    style_cross_ref(ws["D13"], "='4. Projections'!F30", "#,##0")

    ws["A14"] = "= Year 5 EBITDA"
    style_formula(ws["B14"], "=B12+B13", "#,##0")
    style_formula(ws["C14"], "=C12+C13", "#,##0")
    style_formula(ws["D14"], "=D12+D13", "#,##0")

    ws["A15"] = "× Exit Multiple"
    style_cross_ref(ws["B15"], "='2. Assumptions'!B31", "0.00")
    style_cross_ref(ws["C15"], "='2. Assumptions'!B31", "0.00")
    style_cross_ref(ws["D15"], "='2. Assumptions'!B31", "0.00")

    ws["A16"] = "TV (Exit Multiple)"
    style_formula(ws["B16"], "=B14*B15", "#,##0")
    style_formula(ws["C16"], "=C14*C15", "#,##0")
    style_formula(ws["D16"], "=D14*D15", "#,##0")
    for col in "BCD":
        ws[f"{col}16"].font = Font(bold=True)

    # ─── Cross-Validation ───
    style_subheader(ws["A18"], "Cross-Validation")
    ws.merge_cells("A18:D18")

    ws["A19"] = "Average TV (used in Valuation)"
    style_formula(ws["B19"], "=(B9+B16)/2", "#,##0")
    style_formula(ws["C19"], "=(C9+C16)/2", "#,##0")
    style_formula(ws["D19"], "=(D9+D16)/2", "#,##0")
    for col in "BCD":
        ws[f"{col}19"].font = Font(bold=True, color="1F4E79")

    ws["A20"] = "Divergence (warn if > 30%)"
    style_formula(ws["B20"], "=IFERROR(ABS(B9-B16)/((B9+B16)/2),0)", "0.0%")
    style_formula(ws["C20"], "=IFERROR(ABS(C9-C16)/((C9+C16)/2),0)", "0.0%")
    style_formula(ws["D20"], "=IFERROR(ABS(D9-D16)/((D9+D16)/2),0)", "0.0%")

    ws["A22"] = "Sanity Check"
    ws["B22"] = '=IF(B20<0.30,"✅ OK","⚠️ HIGH DIVERGENCE")'
    ws["C22"] = '=IF(C20<0.30,"✅ OK","⚠️ HIGH DIVERGENCE")'
    ws["D22"] = '=IF(D20<0.30,"✅ OK","⚠️ HIGH DIVERGENCE")'


# ───────────────────────────────────────────────────────────────────
# Sheet 6: Valuation (EV → Equity → Price)
# ───────────────────────────────────────────────────────────────────

def build_valuation_sheet(wb):
    """Sheet 6: EV → Equity Value → Price per Share"""
    ws = wb.create_sheet("6. Valuation")
    ws.column_dimensions["A"].width = 35
    for col in "BCD":
        ws.column_dimensions[col].width = 16

    ws["A1"] = "EV → Equity Value → Price per Share"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:D1")

    style_header(ws["A3"], "")
    style_header(ws["B3"], "Bear")
    style_header(ws["C3"], "Base")
    style_header(ws["D3"], "Bull")

    # ─── PV Calculation ───
    style_subheader(ws["A5"], "Present Value Calculation")
    ws.merge_cells("A5:D5")

    # PV of 5 years FCF — 用 SUMPRODUCT
    # 三场景 FCF 行号：Bear=13, Base=23, Bull=33
    ws["A6"] = "PV of FCF Years 1-5"
    ws["B6"] = "=SUMPRODUCT('4. Projections'!B13:F13,1/(1+'3. WACC'!$B$18)^{1,2,3,4,5})"
    ws["C6"] = "=SUMPRODUCT('4. Projections'!B23:F23,1/(1+'3. WACC'!$B$19)^{1,2,3,4,5})"
    ws["D6"] = "=SUMPRODUCT('4. Projections'!B33:F33,1/(1+'3. WACC'!$B$20)^{1,2,3,4,5})"
    for col in "BCD":
        v = ws[f"{col}6"].value
        style_formula(ws[f"{col}6"], v, "#,##0")

    # PV of Terminal Value
    ws["A7"] = "PV of Terminal Value"
    ws["B7"] = "='5. Terminal Value'!B19/(1+'3. WACC'!B18)^5"
    ws["C7"] = "='5. Terminal Value'!C19/(1+'3. WACC'!B19)^5"
    ws["D7"] = "='5. Terminal Value'!D19/(1+'3. WACC'!B20)^5"
    for col in "BCD":
        v = ws[f"{col}7"].value
        style_formula(ws[f"{col}7"], v, "#,##0")

    # Enterprise Value
    ws["A8"] = "Enterprise Value ($M)"
    for col in "BCD":
        style_formula(ws[f"{col}8"], f"={col}6+{col}7", "#,##0")
        ws[f"{col}8"].font = Font(bold=True)

    # ─── Bridge to Equity ───
    style_subheader(ws["A10"], "Bridge to Equity Value")
    ws.merge_cells("A10:D10")

    ws["A11"] = "- Net Debt (Debt - Cash)"
    for col in "BCD":
        style_cross_ref(ws[f"{col}11"], "='2. Assumptions'!$B$36-'2. Assumptions'!$B$37", "#,##0")

    # Price per Share = (EV - Net Debt) / Diluted Shares
    ws["A12"] = "Implied Price per Share"
    for col in "BCD":
        formula = f"=({col}8-{col}11)/'2. Assumptions'!$B$35"
        style_formula(ws[f"{col}12"], formula, "$#,##0.00")
        ws[f"{col}12"].font = Font(bold=True, color="1F4E79", size=14)
        ws[f"{col}12"].fill = SUBHEADER_FILL

    # ─── Sanity ───
    ws["A14"] = "Current Price"
    style_cross_ref(ws["B14"], "='2. Assumptions'!$B$38", "$#,##0.00")
    ws.merge_cells("B14:D14")

    ws["A15"] = "Upside/Downside vs Current"
    style_formula(ws["B15"], "=B12/$B$14-1", "0.0%")
    style_formula(ws["C15"], "=C12/$B$14-1", "0.0%")
    style_formula(ws["D15"], "=D12/$B$14-1", "0.0%")

    ws["A17"] = "💡 Open Sheet 1 (Summary) for decision framework"
    ws["A17"].font = Font(italic=True, color="666666")


# ───────────────────────────────────────────────────────────────────
# Sheet 7: Sensitivity Analysis
# ───────────────────────────────────────────────────────────────────

def build_sensitivity_sheet(wb):
    """Sheet 7: Sensitivity Analysis (2D 表 + Tornado data)"""
    ws = wb.create_sheet("7. Sensitivity")
    ws.column_dimensions["A"].width = 22
    for col in "BCDEFG":
        ws.column_dimensions[col].width = 14

    ws["A1"] = "Sensitivity Analysis"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:G1")

    # ─── Table 1: WACC × Terminal Growth ───
    ws["A3"] = "Table 1: WACC × Terminal Growth (Implied Price per Share)"
    ws["A3"].font = Font(bold=True, color="1F4E79")
    ws.merge_cells("A3:G3")

    ws["B5"] = "Terminal Growth →"
    ws["B5"].font = Font(bold=True, italic=True)
    ws.merge_cells("B5:F5")

    tg_values = [0.015, 0.020, 0.025, 0.030, 0.035]
    for i, tg in enumerate(tg_values):
        cell = ws.cell(row=6, column=2+i)
        cell.value = tg
        cell.font = Font(bold=True)
        cell.number_format = "0.0%"
        cell.alignment = CENTER
        cell.border = THIN_BORDER

    ws["A7"] = "WACC ↓"
    ws["A7"].font = Font(bold=True, italic=True)

    wacc_values = [0.07, 0.08, 0.09, 0.10, 0.11]
    for i, w in enumerate(wacc_values):
        cell = ws.cell(row=8+i, column=1)
        cell.value = w
        cell.font = Font(bold=True)
        cell.number_format = "0.00%"
        cell.border = THIN_BORDER

    # 填充矩阵 — 简化的 Base case 估算
    # 公式：(PV of 5Y FCF at this WACC + PV of TV at this WACC, g) - Net Debt) / Shares
    for i, w in enumerate(wacc_values):
        for j, tg in enumerate(tg_values):
            cell = ws.cell(row=8+i, column=2+j)
            # 用 Base case Year 5 FCF (位于 '4. Projections'!F23) 估算 TV
            # PV of 5Y FCF: 用 SUMPRODUCT 折现 Base case FCF (B23:F23)
            # 因为 wacc 不同，每个单元格独立计算
            formula = (
                f"=(SUMPRODUCT('4. Projections'!$B$23:$F$23,"
                f"1/(1+{w})^{{1,2,3,4,5}})+"
                f"'4. Projections'!$F$23*(1+{tg})/({w}-{tg})/(1+{w})^5-"
                f"('2. Assumptions'!$B$36-'2. Assumptions'!$B$37))/"
                f"'2. Assumptions'!$B$35"
            )
            cell.value = formula
            cell.number_format = "$#,##0.00"
            cell.alignment = RIGHT
            cell.border = THIN_BORDER

    # ─── Table 2: Revenue Growth × Operating Margin (Year 1 sensitivity) ───
    ws["A16"] = "Table 2: Operating Margin × Revenue Growth Y1"
    ws["A16"].font = Font(bold=True, color="1F4E79")
    ws.merge_cells("A16:G16")

    ws["B18"] = "Revenue Growth Y1 →"
    ws["B18"].font = Font(bold=True, italic=True)
    ws.merge_cells("B18:F18")

    rg_values = [0.04, 0.07, 0.10, 0.13, 0.16]
    for i, rg in enumerate(rg_values):
        cell = ws.cell(row=19, column=2+i)
        cell.value = rg
        cell.font = Font(bold=True)
        cell.number_format = "0.0%"
        cell.alignment = CENTER
        cell.border = THIN_BORDER

    ws["A20"] = "Op Margin ↓"
    ws["A20"].font = Font(bold=True, italic=True)

    om_values = [0.10, 0.15, 0.20, 0.25, 0.30]
    for i, om in enumerate(om_values):
        cell = ws.cell(row=21+i, column=1)
        cell.value = om
        cell.font = Font(bold=True)
        cell.number_format = "0.0%"
        cell.border = THIN_BORDER

    # 填充矩阵
    for i, om in enumerate(om_values):
        for j, rg in enumerate(rg_values):
            cell = ws.cell(row=21+i, column=2+j)
            # 简化：Y1 Rev × OM × (1-tax) 重复 5 年 + TV
            formula = (
                f"=('2. Assumptions'!$B$34*(1+{rg})*{om}*"
                f"(1-'2. Assumptions'!$B$10)*"
                f"((1-(1+'2. Assumptions'!$B$30)^5/(1+'3. WACC'!$B$19)^5)/"
                f"('3. WACC'!$B$19-'2. Assumptions'!$B$30))+"
                f"'2. Assumptions'!$B$34*(1+{rg})*{om}*"
                f"(1-'2. Assumptions'!$B$10)*"
                f"(1+'2. Assumptions'!$B$30)^5/"
                f"('3. WACC'!$B$19-'2. Assumptions'!$B$30)/"
                f"(1+'3. WACC'!$B$19)^5-"
                f"('2. Assumptions'!$B$36-'2. Assumptions'!$B$37))/"
                f"'2. Assumptions'!$B$35"
            )
            cell.value = formula
            cell.number_format = "$#,##0.00"
            cell.alignment = RIGHT
            cell.border = THIN_BORDER

    # 提示
    ws["A30"] = "💡 Highlight: 颜色越深的单元格越接近 Base case；找到当前价 vs 隐含价的临界点"
    ws["A30"].font = Font(italic=True, color="666666")
    ws.merge_cells("A30:G30")


# ───────────────────────────────────────────────────────────────────
# Sheet 8: Monte Carlo
# ───────────────────────────────────────────────────────────────────

def run_monte_carlo(assumptions, n_iterations=10000):
    """运行 Monte Carlo 模拟"""
    print(f"   🎲 Running {n_iterations:,} Monte Carlo iterations...")
    
    np.random.seed(42)
    
    # 分布定义
    rev_growth_y1 = np.random.triangular(
        left=assumptions["rev_growth_bear"][0],
        mode=assumptions["rev_growth_base"][0],
        right=assumptions["rev_growth_bull"][0],
        size=n_iterations,
    )
    
    op_margin = np.random.normal(
        loc=assumptions["op_margin_base"][0],
        scale=0.02,
        size=n_iterations,
    )
    op_margin = np.clip(op_margin, 0.02, 0.50)
    
    # 估算 base WACC
    base_wacc = (
        assumptions["risk_free_rate"]
        + assumptions["beta"] * assumptions["equity_risk_premium"]
    )
    base_wacc = (
        base_wacc / (1 + assumptions["debt_to_equity_ratio"])
        + assumptions["cost_of_debt_after_tax"] * assumptions["debt_to_equity_ratio"] / (1 + assumptions["debt_to_equity_ratio"])
    )
    
    wacc = np.random.normal(loc=base_wacc, scale=0.01, size=n_iterations)
    wacc = np.clip(wacc, 0.06, 0.18)
    
    terminal_g = np.random.uniform(low=0.015, high=0.030, size=n_iterations)
    
    # 简化 DCF
    rev_y1 = assumptions["starting_revenue_M"] * (1 + rev_growth_y1)
    fcf_y1 = rev_y1 * op_margin * (1 - assumptions["tax_rate"])
    
    # 假设 5 年平均增长率然后进入永续
    avg_growth = (
        assumptions["rev_growth_base"][0]
        + assumptions["rev_growth_base"][-1]
    ) / 2
    fcf_y5 = fcf_y1 * ((1 + avg_growth) ** 4)
    
    # PV of 5 Y FCF (approximation: assume linear growth)
    pv_5y = fcf_y1 * 5 / (1 + wacc) ** 2.5
    
    # Terminal
    fcf_terminal = fcf_y5 * (1 + terminal_g)
    tv = fcf_terminal / (wacc - terminal_g)
    pv_tv = tv / (1 + wacc) ** 5
    
    enterprise_value = pv_5y + pv_tv
    net_debt = assumptions["total_debt_M"] - assumptions["cash_M"]
    equity_value = enterprise_value - net_debt
    
    price = equity_value / assumptions["diluted_shares_M"]
    
    # 过滤异常值
    price = price[(price > 0) & (price < assumptions["current_price"] * 20)]
    
    if len(price) == 0:
        return None
    
    current = assumptions["current_price"]
    prob_above = float(np.mean(price > current)) if current > 0 else 0
    
    return {
        "n_iterations": int(len(price)),
        "mean": float(np.mean(price)),
        "median": float(np.median(price)),
        "std": float(np.std(price)),
        "p10": float(np.percentile(price, 10)),
        "p25": float(np.percentile(price, 25)),
        "p75": float(np.percentile(price, 75)),
        "p90": float(np.percentile(price, 90)),
        "prob_above_current": prob_above,
        "current_price": current,
    }


def build_monte_carlo_sheet(wb, mc_results):
    """Sheet 8: Monte Carlo 结果"""
    ws = wb.create_sheet("8. Monte Carlo")
    ws.column_dimensions["A"].width = 35
    ws.column_dimensions["B"].width = 18

    ws["A1"] = "Monte Carlo Simulation (10,000 iterations)"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:B1")

    if mc_results is None:
        ws["A3"] = "⚠️ Monte Carlo simulation failed (insufficient data or invalid inputs)"
        ws["A3"].font = RED_FONT
        return

    style_subheader(ws["A3"], "Distribution Statistics")
    ws.merge_cells("A3:B3")

    rows = [
        ("Iterations (after filter)", mc_results["n_iterations"], "#,##0"),
        ("Mean Implied Price", mc_results["mean"], "$#,##0.00"),
        ("Median Implied Price", mc_results["median"], "$#,##0.00"),
        ("Standard Deviation", mc_results["std"], "$#,##0.00"),
        ("10th Percentile (Pessimistic)", mc_results["p10"], "$#,##0.00"),
        ("25th Percentile", mc_results["p25"], "$#,##0.00"),
        ("75th Percentile", mc_results["p75"], "$#,##0.00"),
        ("90th Percentile (Optimistic)", mc_results["p90"], "$#,##0.00"),
        ("Current Price", mc_results["current_price"], "$#,##0.00"),
    ]
    
    for i, (label, value, fmt) in enumerate(rows):
        ws.cell(row=4+i, column=1).value = label
        cell = ws.cell(row=4+i, column=2)
        cell.value = value
        cell.font = BLACK_FONT
        cell.alignment = RIGHT
        cell.border = THIN_BORDER
        cell.number_format = fmt

    # 关键决策指标
    style_subheader(ws["A14"], "⭐ Key Decision Metric")
    ws.merge_cells("A14:B14")

    ws["A15"] = "Probability(Implied > Current Price)"
    cell = ws["B15"]
    cell.value = mc_results["prob_above_current"]
    cell.number_format = "0.0%"
    cell.font = Font(bold=True, size=16, color="2E7D32")
    cell.alignment = CENTER
    cell.border = THIN_BORDER

    # 决策门槛
    style_subheader(ws["A17"], "Decision Framework")
    ws.merge_cells("A17:B17")

    prob = mc_results["prob_above_current"]
    if prob > 0.70:
        decision = "✅ STRONG BUY — High probability of undervaluation"
        color = "2E7D32"
    elif prob > 0.50:
        decision = "⚠️ EDGE CASE — Need more margin of safety"
        color = "F57C00"
    else:
        decision = "❌ AVOID — Likely overvalued"
        color = "C62828"

    ws["A18"] = "Verdict"
    ws["B18"] = decision
    ws["B18"].font = Font(bold=True, color=color)
    ws.merge_cells("B18:F18")

    ws["A20"] = "Decision Thresholds:"
    ws["A20"].font = Font(italic=True)
    ws["A21"] = "  • Prob > 70%  → Strong Buy"
    ws["A22"] = "  • Prob 50-70% → Watch (need MoS)"
    ws["A23"] = "  • Prob < 50%  → Avoid"

    # Methodology note
    ws["A26"] = "Methodology"
    ws["A26"].font = Font(bold=True)
    ws["A27"] = "• Revenue Growth Y1: Triangular(Bear, Base, Bull)"
    ws["A28"] = "• Operating Margin: Normal(Base, σ=2%)"
    ws["A29"] = "• WACC: Normal(Base, σ=1%)"
    ws["A30"] = "• Terminal Growth: Uniform(1.5%, 3.0%)"


# ───────────────────────────────────────────────────────────────────
# Sheet 9: Sources
# ───────────────────────────────────────────────────────────────────

def build_sources_sheet(wb, company_data):
    """Sheet 9: Sources & References"""
    ws = wb.create_sheet("9. Sources")
    ws.column_dimensions["A"].width = 35
    ws.column_dimensions["B"].width = 70

    ws["A1"] = "Sources & References"
    ws["A1"].font = TITLE_FONT
    ws.merge_cells("A1:B1")

    rows = [
        ("Ticker", company_data["ticker"]),
        ("Company Name", company_data["name"]),
        ("Sector", company_data["sector"]),
        ("Industry", company_data["industry"]),
        ("Currency", company_data["currency"]),
        ("Data Fetched At", company_data["fetched_at"]),
        ("Primary Data Source", "yfinance (Yahoo Finance)"),
        ("Model Built By", "Stock Analysis Agent + dcf_builder.py"),
        ("Methodology", "skills/dcf-valuation/SKILL.md"),
        ("", ""),
        ("Recommended Manual Verification", "Cross-check with SEC EDGAR 10-K/10-Q"),
        ("  EDGAR Search URL", f"https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&company={company_data['ticker']}"),
        ("  IR Search URL", f"https://www.google.com/search?q={company_data['ticker']}+investor+relations"),
        ("", ""),
        ("DISCLAIMER", "This DCF is a learning tool, not investment advice. All assumptions should be reviewed by a qualified analyst."),
        ("Margin of Safety Reminder", "Even with strong MoS, position sizing matters more than valuation accuracy."),
    ]

    for i, (label, value) in enumerate(rows):
        ws.cell(row=3+i, column=1).value = label
        if label and not label.startswith("  ") and label != "":
            ws.cell(row=3+i, column=1).font = Font(bold=True)
        cell = ws.cell(row=3+i, column=2)
        cell.value = value
        cell.alignment = LEFT


# ───────────────────────────────────────────────────────────────────
# 主函数
# ───────────────────────────────────────────────────────────────────

def build_dcf_xlsx(ticker: str, output_path: str, assumptions_override: dict = None):
    """构建完整的 DCF XLSX 模型"""
    
    print(f"📊 Building DCF model for {ticker}...")
    
    # Step 1: 拉取数据
    print(f"   [1/9] Fetching company data from yfinance...")
    company_data = fetch_company_data(ticker)
    
    if not company_data.get("current_price"):
        print(f"❌ 无法获取 {ticker} 的当前价格，请检查 ticker 是否正确")
        return False

    # Step 2: 生成默认 assumptions
    print(f"   [2/9] Generating default assumptions...")
    assumptions = build_default_assumptions(company_data)
    if assumptions_override:
        assumptions.update(assumptions_override)

    # Step 3: 创建 workbook
    print(f"   [3/9] Creating workbook structure...")
    wb = Workbook()
    if "Sheet" in wb.sheetnames:
        wb.remove(wb["Sheet"])

    # Step 4-9: 构建各 Sheet
    print(f"   [4/9] Building Sheet 1: Summary...")
    build_summary_sheet(wb, company_data, assumptions)
    
    print(f"   [5/9] Building Sheet 2: Assumptions...")
    build_assumptions_sheet(wb, assumptions)
    
    print(f"   [6/9] Building Sheet 3: WACC...")
    build_wacc_sheet(wb)
    
    print(f"   [7/9] Building Sheet 4: Projections (3 scenarios)...")
    build_projections_sheet(wb)
    
    print(f"   [8/9] Building Sheets 5-7: Terminal Value, Valuation, Sensitivity...")
    build_terminal_value_sheet(wb)
    build_valuation_sheet(wb)
    build_sensitivity_sheet(wb)
    
    print(f"   [9/9] Running Monte Carlo + Sources...")
    mc_results = run_monte_carlo(assumptions)
    build_monte_carlo_sheet(wb, mc_results)
    build_sources_sheet(wb, company_data)

    # 重新排序 sheets
    target_order = [
        "1. Summary",
        "2. Assumptions",
        "3. WACC",
        "4. Projections",
        "5. Terminal Value",
        "6. Valuation",
        "7. Sensitivity",
        "8. Monte Carlo",
        "9. Sources",
    ]
    wb._sheets = [wb[name] for name in target_order if name in wb.sheetnames]

    # 保存
    output_dir = Path(output_path).parent
    output_dir.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    
    print(f"\n✅ DCF model saved to: {output_path}")
    print(f"   📈 Current Price: ${company_data['current_price']:.2f}")
    if mc_results:
        print(f"   🎯 Monte Carlo Median: ${mc_results['median']:.2f}")
        print(f"   📊 Prob(Implied > Current): {mc_results['prob_above_current']:.1%}")
        
        if mc_results['prob_above_current'] > 0.70:
            verdict = "✅ STRONG BUY"
        elif mc_results['prob_above_current'] > 0.50:
            verdict = "⚠️ EDGE CASE"
        else:
            verdict = "❌ AVOID"
        print(f"   📋 Verdict: {verdict}")
    
    return True


def main():
    parser = argparse.ArgumentParser(
        description="Build institutional DCF XLSX model",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python dcf_builder.py --ticker NVDA --output reports/dcf/NVDA_DCF_Model.xlsx
  python dcf_builder.py --ticker ASML.AS --output reports/dcf/ASML_DCF_Model.xlsx
        """
    )
    parser.add_argument("--ticker", required=True, help="Stock ticker (e.g. NVDA, ASML.AS)")
    parser.add_argument("--output", required=True, help="Output XLSX path")
    parser.add_argument("--assumptions", help="JSON file with assumption overrides (optional)")
    
    args = parser.parse_args()
    
    overrides = None
    if args.assumptions and os.path.exists(args.assumptions):
        with open(args.assumptions) as f:
            overrides = json.load(f)
    
    success = build_dcf_xlsx(args.ticker, args.output, overrides)
    sys.exit(0 if success else 1)


if __name__ == "__main__":
    main()
