# Stock Analyzer · 基于 Claude Agent SDK 的股票分析系统

> [English](README.md) · 中文

一套基于 [Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview) 的多 agent 股票分析系统，价值投资 + picks-and-shovels（卖铲人）思路：单股深度分析、横向对比、批量调研、产品产业链反推、全市场赛道扫描、组合体检、KOL 大佬持仓追踪。

**6 个 agent · 13 个 skill · 1 个 9-sheet DCF 生成器 · KOL 大佬持仓闭环**

| Agent | 角色 | 用途 |
|---|---|---|
| `analyze.py` | 显微镜 | 单股 6 阶段深度分析（含 9-sheet DCF + KOL 快照） |
| `batch.py` | 流水线 | 批量顺序分析多只股票 |
| `compare.py` | 裁判 | 2-5 只股票横向对比 + 大师对比裁决 + KOL 共识矩阵 |
| `screener.py` | 望远镜 | 4 种筛选模式（赛道 / 参照标的 / 多因子 / 产品反推） |
| `portfolio.py` | 健康检查 | 整体组合诊断 + 调仓建议 + KOL Cross-Reference |
| `kol_tracker.py` | 望远镜 II | 周/季度 KOL 持仓追踪（13F + 社交媒体） |

---

## 安装

### 1. 准备环境

需要 Python 3.10+ 和 [Claude Code CLI](https://docs.claude.com/en/docs/claude-code/quickstart)。

```bash
# 安装 Claude Code（Claude Agent SDK 的 runtime 依赖）
npm install -g @anthropic-ai/claude-code

# 登录
claude
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 设置 API key

```bash
# Linux / macOS
export ANTHROPIC_API_KEY="sk-ant-..."

# Windows PowerShell
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

---

## 快速上手

### 单股深度分析

```bash
python analyze.py NVDA               # 完整流程（含 DCF + KOL）
python analyze.py NVDA --no-dcf      # 跳过 9-sheet DCF，用相对估值
python analyze.py NVDA --no-kol      # 跳过 KOL Phase 5.5
python analyze.py ASML.AS            # 欧股
python analyze.py 0700.HK            # 港股
```

输出：`reports/NVDA_YYYY-MM-DD.md` + `reports/dcf/NVDA_DCF_Model_YYYY-MM-DD.xlsx`

### 横向对比

```bash
python compare.py NVDA AMD                              # 2 只对比
python compare.py NVDA AMD AVGO                         # 3 只对比
python compare.py NVDA AMD --angle "AI accelerator"     # 指定对比角度
python compare.py NVDA ASML --depth quick               # 快速模式
```

### 批量分析

```bash
python batch.py NVDA AMD AVGO ASML.AS 0700.HK
```

### 全市场筛选

```bash
python screener.py theme                       # Mode A: 赛道异动
python screener.py peer NVDA                   # Mode B: 参照标的反推
python screener.py auto --focus energy         # Mode C: 多因子聚焦
python screener.py product "Tesla Optimus"     # Mode D: 产品反推（15-25 页研报）
```

### 组合分析

```bash
# 1. 生成模板
python create_template.py

# 2. 用 Excel 编辑 portfolio_template.xlsx，填入真实持仓

# 3. 分析
python portfolio.py portfolio_template.xlsx                     # 完整诊断
python portfolio.py portfolio_template.xlsx --mode quick        # 快速健康度
python portfolio.py portfolio_template.xlsx --mode rebalance    # 仅调仓建议
```

### KOL 持仓追踪

```bash
python kol_tracker.py                                  # 完整周报
python kol_tracker.py --mode quick                     # 仅本周动态
python kol_tracker.py --mode 13f                       # 季度 13F 更新
python kol_tracker.py --kol "Warren Buffett"           # 深度追踪单人
```

首次运行会生成 `kol_watchlist.json`，可编辑启用/禁用某个 KOL。

---

## 项目结构

```
stock-analyzer/
├── analyze.py             # 单股深度分析
├── batch.py               # 批量串行
├── compare.py             # 横向对比
├── screener.py            # 4 模式筛选
├── portfolio.py           # 组合体检
├── kol_tracker.py         # KOL 持仓追踪
├── dcf_builder.py         # 9-sheet DCF XLSX 生成器
├── create_template.py     # 组合模板生成器
├── common.py              # 共享工具（KOL 缓存抽象）
├── kol_watchlist.json     # KOL 配置（3 层）
├── requirements.txt
├── skills/                # 13 个 SKILL.md 知识库
│   ├── investment-framework/      # 主分析框架
│   ├── investment-masters/        # 大师委员会
│   ├── sector-comparison/         # 同业对比
│   ├── earnings-analysis/         # 财报深度
│   ├── macro-context/             # 宏观情景
│   ├── dcf-valuation/             # DCF 6-Phase 方法论
│   ├── value-chain-mapping/       # 产业链映射
│   ├── stock-screener/            # 筛选方法论
│   ├── comparative-analysis/      # 对比分析
│   ├── product-to-value-chain/    # 产品反推产业链
│   ├── portfolio-analysis/        # 组合分析
│   ├── rebalancing-strategy/      # 调仓策略
│   └── kol-tracking/              # KOL 追踪方法论
├── reports/               # 所有 agent 的输出目录
│   ├── dcf/               # DCF XLSX
│   ├── compare/           # 对比报告
│   ├── portfolio/         # 组合报告
│   ├── screener/          # 筛选报告
│   ├── product-research/  # 产品研报（Mode D）
│   └── kol-tracker/       # KOL 周报
└── MANUAL.zh-CN.html      # 完整操作手册（中文 HTML 版）
```

---

## 关键设计

### KOL 数据复用闭环

`kol_tracker.py` 跑出来的 KOL 周报写入 `reports/kol-tracker/`，10 天内会被其他 agent 自动复用：

- `analyze.py` 的 Phase 5.5 → 单股 KOL 持仓快照
- `compare.py` 的 Phase 4.5 → KOL 共识矩阵
- `portfolio.py` 的 Phase 4.5 → 4 类信号（Validated / Contested / Missed / Risk）
- `screener.py product` 的 Phase 5 → KOL 共识度作为 7 维度打分的第 7 维（占 5%）

避免重复抓取 13F 数据，每个 agent 优先复用现有报告。

### 9-sheet DCF XLSX

`dcf_builder.py` 自动生成机构级 DCF 模型：
- 9 个 sheet（Summary / Assumptions / Projections / WACC / Terminal Value / Valuation / Sensitivity / Monte Carlo / Sources）
- 10,000 次 Monte Carlo 模拟
- 三场景目标价（Bear / Base / Bull）
- 颜色规范：蓝 = input、黑 = formula、绿 = cross-sheet、红 = warning

可单独运行：
```bash
python dcf_builder.py --ticker NVDA --output reports/dcf/NVDA_DCF.xlsx
```

### Skill-driven 设计

每个 agent 启动时会 Read 相关 `skills/*/SKILL.md`，按其中的 N-Phase 方法论工作。你可以编辑 SKILL.md 调整分析框架，无需改 Python 代码。

---

## 注意事项

- **不构成投资建议**：本工具输出的所有分析仅供研究参考，不构成任何买卖建议。投资有风险，决策请自负。
- **数据滞后**：13F 数据有 45 天滞后，财务数据看公司财报日期。
- **API 成本**：单次 `analyze.py` 约消耗 $0.5-2 的 Anthropic API 额度；`screener.py product` 因为 15-25 页研报较贵（$3-8）。
- **数据源**：yfinance（财务）、WebSearch（新闻 / 13F）、WhaleWisdom / Dataroma（KOL 13F）。
- **跨市场支持**：美股、欧股（.AS / .ST / .HE / .PA 等）、港股（.HK）、A 股（.SS / .SZ）等 yfinance 支持的市场。

---

## License

MIT License — see [LICENSE](LICENSE).

---

## 致谢

- [Anthropic Claude Agent SDK](https://docs.claude.com/en/api/agent-sdk/overview)
- [yfinance](https://github.com/ranaroussi/yfinance)
- 数据源：WhaleWisdom, Dataroma, SEC EDGAR
