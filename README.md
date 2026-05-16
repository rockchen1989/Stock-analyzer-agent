# Stock Analyzer · A Claude Agent SDK Stock Analysis System

> English · [中文](README.zh-CN.md)

A multi-agent stock analysis system built on the [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview), tilted toward value investing and the picks-and-shovels playbook: single-stock deep dives, head-to-head comparisons, batch screening, product-to-value-chain research, theme rotation scans, portfolio diagnostics, and KOL (13F) holdings tracking.

**6 agents · 13 skills · 1 nine-sheet DCF builder · KOL holdings feedback loop**

| Agent | Role | Use case |
|---|---|---|
| `analyze.py` | Microscope | Single-stock 6-phase deep dive (DCF XLSX + KOL snapshot) |
| `batch.py` | Pipeline | Sequentially run `analyze.py` over a list of tickers |
| `compare.py` | Referee | 2–5 stock head-to-head + master committee + KOL consensus matrix |
| `screener.py` | Telescope | Four screening modes: theme / peer / multi-factor / product reverse-engineering |
| `portfolio.py` | Health-check | Whole-portfolio diagnostic + rebalancing + KOL cross-reference |
| `kol_tracker.py` | Telescope II | Weekly / quarterly KOL holdings tracking (13F + social media) |

---

## Installation

### 1. Prerequisites

You need Python 3.10+ and the [Claude Code CLI](https://docs.claude.com/en/docs/claude-code/quickstart) (the Claude Agent SDK runtime).

```bash
# Install Claude Code (the SDK's runtime dependency)
npm install -g @anthropic-ai/claude-code

# Sign in
claude
```

### 2. Install Python dependencies

```bash
pip install -r requirements.txt
```

### 3. Set your API key

```bash
# Linux / macOS
export ANTHROPIC_API_KEY="sk-ant-..."

# Windows PowerShell
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

---

## Quick start

### Single-stock deep dive

```bash
python analyze.py NVDA               # Full pipeline (DCF + KOL)
python analyze.py NVDA --no-dcf      # Skip 9-sheet DCF, use relative valuation
python analyze.py NVDA --no-kol      # Skip Phase 5.5 KOL snapshot
python analyze.py ASML.AS            # European listing
python analyze.py 0700.HK            # Hong Kong listing
```

Output: `reports/NVDA_YYYY-MM-DD.md` + `reports/dcf/NVDA_DCF_Model_YYYY-MM-DD.xlsx`.

### Head-to-head comparison

```bash
python compare.py NVDA AMD                              # Two-way
python compare.py NVDA AMD AVGO                         # Three-way
python compare.py NVDA AMD --angle "AI accelerator"     # Custom angle
python compare.py NVDA ASML --depth quick               # Quick mode
```

### Batch analysis

```bash
python batch.py NVDA AMD AVGO ASML.AS 0700.HK
```

### Screening

```bash
python screener.py theme                       # Mode A: theme rotation scan
python screener.py peer NVDA                   # Mode B: reverse-engineer from a peer
python screener.py auto --focus energy         # Mode C: multi-factor with a focus
python screener.py product "Tesla Optimus"     # Mode D: product → value chain (15-25 pp)
```

### Portfolio diagnostic

```bash
# 1. Generate an Excel template
python create_template.py

# 2. Edit portfolio_template.xlsx with your real holdings

# 3. Run
python portfolio.py portfolio_template.xlsx                     # Full diagnostic
python portfolio.py portfolio_template.xlsx --mode quick        # Health snapshot
python portfolio.py portfolio_template.xlsx --mode rebalance    # Rebalance only
```

### KOL tracking

```bash
python kol_tracker.py                                  # Full weekly report
python kol_tracker.py --mode quick                     # This week's signals only
python kol_tracker.py --mode 13f                       # Quarterly 13F refresh
python kol_tracker.py --kol "Warren Buffett"           # Deep-track a single KOL
```

On first run, `kol_watchlist.json` is generated. Edit it to enable / disable specific KOLs.

---

## Project layout

```
stock-analyzer/
├── analyze.py             # Single-stock deep dive
├── batch.py               # Sequential batch
├── compare.py             # Head-to-head comparison
├── screener.py            # 4-mode screener
├── portfolio.py           # Portfolio diagnostic
├── kol_tracker.py         # KOL tracker
├── dcf_builder.py         # 9-sheet DCF XLSX builder
├── create_template.py     # Portfolio template generator
├── common.py              # Shared utilities (KOL cache lookup)
├── kol_watchlist.json     # 3-tier KOL config
├── requirements.txt
├── skills/                # 13 SKILL.md knowledge files
│   ├── investment-framework/      # Main analysis framework
│   ├── investment-masters/        # Master committee (Buffett / Marks / Druckenmiller / Taleb)
│   ├── sector-comparison/         # Peer comparison
│   ├── earnings-analysis/         # Earnings deep dive
│   ├── macro-context/             # Macro scenarios
│   ├── dcf-valuation/             # 6-phase DCF methodology
│   ├── value-chain-mapping/       # Value chain mapping
│   ├── stock-screener/            # Screening methodology
│   ├── comparative-analysis/      # Comparative analysis
│   ├── product-to-value-chain/    # Product reverse-engineering
│   ├── portfolio-analysis/        # Portfolio analysis
│   ├── rebalancing-strategy/      # Rebalancing strategy
│   └── kol-tracking/              # KOL tracking methodology
├── reports/               # Output directory for all agents
│   ├── dcf/               # DCF XLSX models
│   ├── compare/           # Comparison reports
│   ├── portfolio/         # Portfolio reports
│   ├── screener/          # Screener reports
│   ├── product-research/  # Product research (Mode D)
│   └── kol-tracker/       # KOL weekly reports
└── MANUAL.en.html         # Full operations manual (HTML)
```

---

## Key design notes

### KOL data reuse loop

A weekly report from `kol_tracker.py` lands in `reports/kol-tracker/` and is auto-reused by every other agent within 10 days:

- `analyze.py` Phase 5.5 → single-stock KOL holdings snapshot
- `compare.py` Phase 4.5 → KOL consensus matrix across tickers
- `portfolio.py` Phase 4.5 → 4 signal types (Validated / Contested / Missed / Risk)
- `screener.py product` Phase 5 → KOL consensus as the 7th scoring dimension (5% weight)

This avoids re-scraping 13F data on every run.

### 9-sheet DCF XLSX

`dcf_builder.py` generates an institutional-grade DCF model:
- 9 sheets (Summary / Assumptions / Projections / WACC / Terminal Value / Valuation / Sensitivity / Monte Carlo / Sources)
- 10,000-iteration Monte Carlo
- Bear / Base / Bull implied prices
- Color convention: blue = input, black = formula, green = cross-sheet, red = warning

Run standalone:

```bash
python dcf_builder.py --ticker NVDA --output reports/dcf/NVDA_DCF.xlsx
```

### Skill-driven design

Each agent reads the relevant `skills/*/SKILL.md` on startup and follows the N-phase methodology defined there. Edit a SKILL.md to tweak the analytical framework — no Python changes required.

---

## Notes & disclaimers

- **Not investment advice.** All output is research material only. Do your own diligence.
- **Data latency.** 13F holdings lag ~45 days. Financials follow the issuer's reporting calendar.
- **API cost.** A typical `analyze.py` run consumes roughly $0.5–2 in Anthropic API credits. `screener.py product` is more expensive ($3–8) due to its 15–25-page report.
- **Data sources.** yfinance (financials), WebSearch (news / 13F), WhaleWisdom and Dataroma (KOL 13F).
- **Markets supported.** Anything yfinance covers: US, European (`.AS`, `.ST`, `.HE`, `.PA`, …), Hong Kong (`.HK`), mainland China (`.SS` / `.SZ`), etc.

---

## License

MIT License — see [LICENSE](LICENSE).

---

## Acknowledgements

- [Anthropic Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview)
- [yfinance](https://github.com/ranaroussi/yfinance)
- Data sources: WhaleWisdom, Dataroma, SEC EDGAR
