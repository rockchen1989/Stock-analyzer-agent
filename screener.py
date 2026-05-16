"""
Stock Screener Agent (v2.0)
============================
四种筛选模式：
  - Mode A (theme):    监测赛道异动，找未起飞的优质标的
  - Mode B (peer):     基于参照标的反推产业链
  - Mode C (auto):     多因子综合自主筛选
  - Mode D (product):  ⭐ NEW - 从热门产品反推整条产业链（15-25 页专业研报）

用法:
  python screener.py theme
  python screener.py peer NVDA
  python screener.py auto
  python screener.py auto --focus energy-storage
  python screener.py product "Tesla Optimus"          # ⭐ NEW
  python screener.py product "ChatGPT"
  python screener.py product "Apple Vision Pro"
  python screener.py product "Nvidia Blackwell"
  python screener.py product "Boston Dynamics Atlas"
"""

import asyncio
import sys
import argparse
import re
from datetime import datetime
from pathlib import Path

from claude_agent_sdk import (
    query,
    ClaudeAgentOptions,
    AssistantMessage,
    ToolUseBlock,
    TextBlock,
    ResultMessage,
    SystemMessage,
)

from common import (
    KOL_FRESHNESS_DAYS,
    KOL_REPORTS_DIR,
    find_recent_kol_report,
)

# ─────────────────────────────────────────────
# 配置
# ─────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).parent.absolute()
SKILLS_DIR = PROJECT_ROOT / "skills"
REPORTS_DIR = PROJECT_ROOT / "reports" / "screener"
PRODUCT_REPORTS_DIR = PROJECT_ROOT / "reports" / "product-research"
DCF_DIR = PROJECT_ROOT / "reports" / "dcf"

REPORTS_DIR.mkdir(parents=True, exist_ok=True)
PRODUCT_REPORTS_DIR.mkdir(parents=True, exist_ok=True)
DCF_DIR.mkdir(parents=True, exist_ok=True)
KOL_REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────
# System Prompt
# ─────────────────────────────────────────────

SYSTEM_PROMPT = f"""
你是一名顶级的股票筛选分析师，风格偏向价值投资 + picks-and-shovels（卖铲人）。
默认覆盖市场：美股、欧股（斯德哥尔摩、阿姆斯特丹、伦敦、巴黎）、有限港股，可按 user prompt 调整。
默认关注赛道（可在 --focus 中覆盖）：能源储能、半导体、AI 基础设施、机器人、关键矿产、防务、数据中心电力。

## 核心工作原则
1. 严格按照 skills/ 目录下的方法论工作
2. 涉及产业链分析时必须 Read skills/value-chain-mapping/SKILL.md
3. 涉及产品反推时必须 Read skills/product-to-value-chain/SKILL.md
4. 数据驱动 + 多源交叉验证
5. 推荐数量上限：theme/auto 模式 ≤ 10 只，product 模式 ≤ 15 只
6. 不推荐已经众所周知的明星股
7. 中文输出报告

## 可用工具
- Bash: 跑 yfinance + pandas，调用 dcf_builder.py
- WebSearch / WebFetch: 实时市场数据、新闻、ETF 资金流、产业链信息
- Read / Write / Glob: 加载 skill，保存报告

## 项目路径
- 根目录: {PROJECT_ROOT}
- Skill 库: {SKILLS_DIR}
- 报告输出: {REPORTS_DIR}
- 产品研究输出: {PRODUCT_REPORTS_DIR}
- DCF 输出: {DCF_DIR}
- KOL 报告目录: {KOL_REPORTS_DIR}

## 强制行为
- 开始任何筛选前，先 Read 相关 SKILL.md
- product 模式必须 Read product-to-value-chain + value-chain-mapping + stock-screener + investment-masters + kol-tracking
- 所有筛选结果保存为 Markdown 报告
- product 模式的 Top 3 必须用 dcf_builder.py 跑 DCF Quick Hit
- product 模式的 7 维度打分必须包含 KOL 共识度（占 5%）

## KOL 共识度评分（仅 product 模式 Phase 5 使用）
对每只候选标的，查询 4 位大佬 (Buffett, Ackman, Druckenmiller, Howard Marks) 是否持有：

KOL 共识度评分标准：
  - 4/4 位大佬持有 → 100 分（最强共识）
  - 3/4 位大佬持有 → 75 分
  - 2/4 位大佬持有 → 50 分
  - 1/4 位大佬持有 → 25 分
  - 0/4 位大佬持有 → 10 分（注意：不是 0 分，因为小盘股 / 欧股 / 工业股大佬不持有是正常情况，不应过度惩罚）

加分情况（最多 +20 分）:
  - 任何 KOL 在本季度加仓 → +10 分
  - Druckenmiller / Marks 持有（这两位风格更接近 picks-and-shovels）→ +5 分
  - 多位 KOL 共识背书 → +5 分

扣分情况（最多 -30 分）:
  - Burry 做空（如果启用）→ -20 分
  - 任何 KOL 清仓 → -10 分

最终分数 cap 在 0-100 范围内。

KOL 共识度数据来源：
  - 如果 user prompt 提供了 KOL 报告路径 → Read 该报告
  - 否则 → 用 WebSearch 抓取每只候选股的 KOL 持仓状态
"""


# ─────────────────────────────────────────────
# Prompt 构建器
# ─────────────────────────────────────────────

def build_theme_prompt() -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    return f"""
执行 **Mode A: 赛道驱动筛选**。今天是 {today}。

## 执行步骤
1. Read skills/stock-screener/SKILL.md，重点理解 Mode A 部分
2. 用 Bash + yfinance 批量获取股票池过去 30 天数据：
   - S&P 500 重点成分
   - Nasdaq 100
   - 用户关注赛道的代表股（半导体、能源储能、机器人、关键矿产、防务、AI 基建）
3. 计算 5d / 20d 涨幅 + 成交量异动
4. 找出"快速上涨"股票（按 SKILL.md Step A1 标准）
5. 按 GICS 子行业聚类，识别"重点关注赛道"（≥3 只异动股的子行业）
6. 对每个重点赛道：
   a. WebSearch 找出赛道催化剂
   b. 找出该赛道内"还没起飞"的优质标的（Step A4 标准）
7. 输出报告到 reports/screener/theme-driven_{today}.md
8. 向我简要总结：识别到的 Top 3 赛道 + 每个赛道里 Top 3 候选股

## 注意
- 不要推荐已涨幅 > 30% 的明星股
- 重点是"赛道确认 + 个股未涨"
- 候选股必须基本面健康
"""


def build_peer_prompt(ticker: str) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    return f"""
执行 **Mode B: 参照标的驱动筛选**。
参照标的：**{ticker}**
今天是 {today}。

## 执行步骤
1. Read skills/stock-screener/SKILL.md (Mode B 部分)
2. Read skills/value-chain-mapping/SKILL.md (强制)
3. 对 {ticker} 进行价值链定位
4. 识别横向 / 上游 / 下游 / 邻近候选公司
5. 对所有候选应用筛选条件
6. 标注"补足角色"
7. 突出 picks-and-shovels 候选
8. 输出报告到 reports/screener/peer-driven_{ticker}_{today}.md
9. 简要总结 Top 3 强烈推荐
"""


def build_auto_prompt(focus: str = None) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    focus_clause = ""
    if focus:
        focus_clause = f"\n聚焦：**{focus}** 赛道。"

    return f"""
执行 **Mode C: 多因子自主筛选**。今天是 {today}。{focus_clause}

## 执行步骤
1. Read skills/stock-screener/SKILL.md (Mode C)
2. Read skills/macro-context/SKILL.md
3. 构建候选股票池
4. 5 维度评分 (Quality 25% / Value 20% / Growth 20% / Sentiment 15% / Macro 20%)
5. Top 20 红线检查
6. 输出 Top 10 推荐
7. 保存到 reports/screener/multi-factor_{today}.md
"""


def build_product_prompt(product: str, kol_report_path: str = None, use_kol: bool = True) -> str:
    """⭐ NEW: 从热门产品反推产业链（v2.1 新增 KOL 共识度作为第 7 维度）"""
    today = datetime.now().strftime("%Y-%m-%d")
    # 产品名转为 slug（用作文件名）
    product_slug = re.sub(r"[^\w\s-]", "", product.lower())
    product_slug = re.sub(r"[\s_]+", "-", product_slug).strip("-")
    
    report_path = PRODUCT_REPORTS_DIR / f"{product_slug}_ValueChain_Research_{today}.md"

    # KOL 数据源指示
    if not use_kol:
        kol_data_source_clause = """
## KOL 共识度评分（已跳过）
**--no-kol 模式**：跳过 KOL 维度，回退到 6 维度打分（信息不对称机会权重保持 10%）。
"""
        kol_scoring_dimensions = """打分维度（6 维度，无 KOL）:
   - 不可替代性 25%
   - 议价能力 20%
   - 估值合理性 20%
   - 财务健康度 15%
   - Picks-and-shovels 程度 10%
   - 信息不对称机会 10%"""
        kol_step_in_methodology = ""
        kol_phase_5_kol_step = ""
    elif kol_report_path:
        kol_data_source_clause = f"""
## KOL 共识度评分数据源
**KOL 报告已找到**：{kol_report_path}
请 Read 该报告，直接复用其中的 4 位大佬 (Buffett, Ackman, Druckenmiller, Marks) 持仓数据，对每只候选股查询持仓状态。
"""
        kol_scoring_dimensions = """打分维度（7 维度，含 KOL）:
   - 不可替代性 25%
   - 议价能力 20%
   - 估值合理性 20%
   - 财务健康度 15%
   - Picks-and-shovels 程度 10%
   - 信息不对称机会 5%（从 10% 降到 5%）
   - 🆕 KOL 共识度 5%"""
        kol_step_in_methodology = "7. Read skills/kol-tracking/SKILL.md（用于 KOL 共识度评分方法论）"
        kol_phase_5_kol_step = f"""
17.5. **⭐ KOL 共识度评分**（每只候选股都打分）
    
    Read {kol_report_path}，对每只候选标的查询 4 位大佬的持仓状态：
    
    基础分（基于持仓数量）：
      - 4/4 持有 → 100 分
      - 3/4 持有 → 75 分
      - 2/4 持有 → 50 分
      - 1/4 持有 → 25 分
      - 0/4 持有 → 10 分（不是 0，picks-and-shovels 类经常 0/4）
    
    加分（最多 +20 分）：
      - 任何 KOL 加仓 +10
      - Druckenmiller / Marks 持有（这两位风格更接近 picks-and-shovels）+5
      - 多位 KOL 共识 +5
    
    扣分（最多 -30 分）：
      - Burry 做空 -20
      - 任何 KOL 清仓 -10
    
    最终 KOL 共识度评分 cap 在 0-100 范围内。
"""
    else:
        kol_data_source_clause = """
## KOL 共识度评分数据源
**未找到 10 天内的 KOL 报告**：需对每只候选标的实时 WebSearch 抓取 4 位大佬的持仓状态。
数据源优先级：WhaleWisdom > Dataroma > SEC EDGAR。
"""
        kol_scoring_dimensions = """打分维度（7 维度，含 KOL）:
   - 不可替代性 25%
   - 议价能力 20%
   - 估值合理性 20%
   - 财务健康度 15%
   - Picks-and-shovels 程度 10%
   - 信息不对称机会 5%（从 10% 降到 5%）
   - 🆕 KOL 共识度 5%"""
        kol_step_in_methodology = "7. Read skills/kol-tracking/SKILL.md（用于 KOL 共识度评分方法论）"
        kol_phase_5_kol_step = """
17.5. **⭐ KOL 共识度评分**（每只候选股都打分）
    
    对每只候选标的，用 WebSearch 查询 4 位大佬的持仓状态：
      - "Warren Buffett Berkshire 13F holdings {TICKER}"
      - "Bill Ackman Pershing Square 13F holdings {TICKER}"
      - "Stanley Druckenmiller Duquesne 13F holdings {TICKER}"
      - "Howard Marks Oaktree 13F holdings {TICKER}"
    
    基础分 + 加分 + 扣分计算（同上）。
    最终 KOL 共识度评分 cap 在 0-100 范围内。
"""

    return f"""
执行 **Mode D: 产品驱动产业链反推筛选**（专业研报水平）。

热门产品/技术：**{product}**
今天是 {today}。
报告输出路径：{report_path}

## 这是一份专业研报级别的任务

目标：达到卖方 thematic research 水平（15-25 页 Markdown）

{kol_data_source_clause}

## 执行步骤

### 第一阶段：加载方法论（必须）
1. Read skills/product-to-value-chain/SKILL.md（主框架）
2. Read skills/value-chain-mapping/SKILL.md
3. Read skills/stock-screener/SKILL.md
4. Read skills/investment-masters/SKILL.md
5. Read skills/macro-context/SKILL.md
6. Read skills/dcf-valuation/SKILL.md（用于 Top 3 的 DCF Quick Hit）
{kol_step_in_methodology}

### 第二阶段：产品技术解构 (Phase 1)
8. WebSearch 获取 "{product}" 的：
   - 制造商 / 发布商
   - 上市时间 / 关键版本
   - 核心技术规格
   - 关键专利和论文
   - 已知供应商（teardown 报告、新闻、10-K）
9. 5 层技术堆栈分解（硬件 / 组件 / 原材料 / 软件 / 服务）
10. 物料清单逆向工程
11. 关键瓶颈识别

### 第三阶段：产业链全景图 (Phase 2)
12. 绘制端到端产业链（ASCII 图，按上游→下游）
13. 标记每个环节的属性表（集中度 / 技术壁垒 / 替代难度 / 中国占比）
14. 识别"卡脖子"环节（最不可替代的）

### 第四阶段：投资机会构建 (Phase 3)
15. 识别四类机会：
    - Direct Beneficiary（终端制造商本身）
    - Indispensable Supplier（不可替代供应商）⭐
    - Picks-and-Shovels Adjacent（侧翼受益者）⭐
    - Second-Order Beneficiary（次级受益者）
16. 用 Bash + yfinance 拉取每个候选的财务数据

### 第五阶段：地缘与监管 (Phase 4)
17. 对每个候选标记：
    - 美国 / 欧洲 / 中国可达性
    - 制裁风险
    - 关键监管影响
18. 特别关注：稀土、关键矿物、半导体设备的地缘风险

### 第六阶段：筛选与排名 (Phase 5)
{kol_phase_5_kol_step}
18. **应用 {'7' if use_kol else '6'} 维度综合打分**（每只候选股都要打分）:

    {kol_scoring_dimensions}
    
    对每个候选标的输出一张完整打分表:
    | 维度 | 权重 | 得分 (0-100) | 加权分 |
    |------|------|-------------|--------|
    | 不可替代性 | 25% | XX | XX.X |
    | 议价能力 | 20% | XX | XX.X |
    | 估值合理性 | 20% | XX | XX.X |
    | 财务健康度 | 15% | XX | XX.X |
    | Picks-and-shovels | 10% | XX | XX.X |
    | 信息不对称机会 | {'5' if use_kol else '10'}% | XX | XX.X |
    {('| 🆕 KOL 共识度 | 5% | XX | XX.X |') if use_kol else ''}
    | **总分** | 100% | — | **XX.X** |

19. 对所有候选应用 stock-screener Mode A Step A4 筛选条件（硬性门槛）
20. 按综合打分降序输出 Top 15 分三档：
    - 🔥 Tier 1 (Top 3) - Strongly Recommended
    - ⭐ Tier 2 (Top 4-8) - Watchlist
    - 👀 Tier 3 (Top 9-15) - Monitor

### 第七阶段：Top 3 的 DCF Quick Hit（必须）
21. 对 Tier 1 的每只标的，用 Bash 调用：
    ```bash
    python dcf_builder.py --ticker {{TICKER}} --output reports/dcf/{{TICKER}}_DCF_Model_{today}.xlsx
    ```
22. 在报告中引用 XLSX 关键输出（Margin of Safety / Monte Carlo 概率）

### 第八阶段：大师委员会主题级裁决 (Phase 6)
23. 调用 investment-masters，让 4 位大师对**整个主题**做判断：
    - Buffett's Test: 这个主题是否是"好生意"？
    - Marks's Test: 当前处于市场周期的哪个阶段？
    - Druckenmiller's Test: 这是真趋势还是短期热点？
    - Taleb's Test: 哪些候选反脆弱？哪些脆弱？
    - Picks-and-Shovels Lens（独家加分项）
    - {'⭐ KOL 共识 vs 大师虚拟视角的一致性检查（额外）' if use_kol else ''}

### 第九阶段：报告生成
24. 写入 15-25 页 Markdown 报告到 {report_path}
25. 11 章节标准结构（按 product-to-value-chain SKILL.md 要求）
    {'- **必含 KOL 共识度专门小节**：每只 Top 3 标的的 KOL 持仓快照' if use_kol else ''}
26. 向我口头总结：
    - 主题投资逻辑（3 句话）
    - Top 3 强烈推荐 + 1 句理由 + MoS
    - {'**Top 3 的 KOL 共识背书强度**（重要：是否被 smart money 验证）' if use_kol else ''}
    - 最大的地缘 / 监管风险
    - 推荐反转条件（什么发生时推荐失效）

## 重要约束
- 不要凭想象构造供应商关系，每个必须有 WebSearch 验证
- Top 3 必须至少 2/3 是 picks-and-shovels
- 报告必须涵盖整条产业链（5 层都要分析）
- 不推荐已涨 > 80% 的明星股
- Tier 1 必须做 DCF Quick Hit
- 必须包含地缘 lens（中/美/欧可达性，非美用户优先标注欧股的可达性）
{'- **KOL 共识度只占 5% 权重**，不能压过基本面 + 估值的核心判断' if use_kol else ''}
{'- 对于小盘股 / 欧股 / 新兴行业，大佬不持有是正常情况（基础分 10 而非 0）' if use_kol else ''}
{'- **KOL 13F 数据有 45 天滞后**，报告中必须明示' if use_kol else ''}
"""


# ─────────────────────────────────────────────
# 监控器
# ─────────────────────────────────────────────

class ScreenerMonitor:
    def __init__(self, mode: str, target: str = None, kol_status: str = "n/a"):
        self.mode = mode
        self.target = target
        self.kol_status = kol_status  # 'reused' / 'fresh-fetch' / 'skipped' / 'n/a'
        self.step_count = 0
        self.tools_used = {}
        self.dcf_count = 0
        self.kol_signals_detected = False

    def print_header(self):
        print("=" * 70)
        mode_name = {
            "theme": "Mode A: 赛道驱动筛选",
            "peer": f"Mode B: 参照标的筛选 (基准: {self.target})",
            "auto": "Mode C: 多因子自主筛选",
            "product": f"Mode D: 产品产业链研报 ({self.target})",
        }.get(self.mode, self.mode)
        print(f"🔍 Stock Screener Agent v2.1 — {mode_name}")
        # KOL 状态（仅 product 模式相关）
        if self.mode == "product":
            kol_msg = {
                "reused": "♻️  KOL 数据: 复用现有报告（7 维度打分）",
                "fresh-fetch": "🔍 KOL 数据: 实时抓取（7 维度打分）",
                "skipped": "⏭️  KOL 数据: 已跳过（6 维度打分，--no-kol）",
            }.get(self.kol_status, "")
            if kol_msg:
                print(kol_msg)
        print(f"⏰ 启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 70)
        print()

    def on_assistant_message(self, message):
        for block in message.content:
            if isinstance(block, TextBlock):
                print(block.text, end="", flush=True)
                # 检测 KOL 关键词
                text = block.text.lower() if block.text else ""
                if any(k in text for k in ["kol 共识度", "smart money", "持仓快照", "kol 共识"]):
                    self.kol_signals_detected = True
            elif isinstance(block, ToolUseBlock):
                self.step_count += 1
                tool_name = block.name
                self.tools_used[tool_name] = self.tools_used.get(tool_name, 0) + 1
                tool_input = block.input
                preview = ""
                if "command" in tool_input:
                    cmd = tool_input["command"]
                    preview = cmd[:80]
                    if "dcf_builder.py" in cmd:
                        self.dcf_count += 1
                        print(f"\n  🔥 [Step {self.step_count}] 🚀 DCF Quick Hit #{self.dcf_count}...")
                        return
                elif "query" in tool_input:
                    preview = tool_input["query"][:80]
                    # 高亮 KOL 相关搜索
                    q = preview.lower()
                    if any(k in q for k in ["13f", "buffett", "ackman", "druckenmiller", "marks", "whalewisdom", "dataroma"]):
                        print(f"\n  👁️  [Step {self.step_count}] KOL Search: {preview}")
                        return
                elif "url" in tool_input:
                    preview = tool_input["url"][:80]
                elif "file_path" in tool_input:
                    preview = tool_input["file_path"]
                    # 高亮 KOL 报告读取
                    if "kol-tracker" in preview.lower():
                        print(f"\n  ♻️  [Step {self.step_count}] Reading KOL Report: {preview}")
                        return
                elif "path" in tool_input:
                    preview = tool_input["path"]
                print(f"\n  🔧 [Step {self.step_count}] {tool_name}: {preview}")

    def print_summary(self):
        print("\n" + "=" * 70)
        print("✅ 筛选完成")
        print(f"📈 总步数: {self.step_count}")
        if self.dcf_count > 0:
            print(f"🎯 DCF Quick Hit 完成: {self.dcf_count} 只")
        if self.kol_signals_detected:
            print("👁️  KOL 共识度评分已应用到 7 维度打分")
        print("🔧 工具使用统计:")
        for tool, count in sorted(self.tools_used.items(), key=lambda x: -x[1]):
            print(f"   - {tool}: {count} 次")
        print("=" * 70)


# ─────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────

async def run_screener(mode: str, target: str = None, focus: str = None, use_kol: bool = True):
    # ─── KOL Cross-Reference 数据源决策（仅 product 模式）───
    kol_report_path = None
    kol_status = "n/a"
    
    if mode == "product" and use_kol:
        recent_report, age_days = find_recent_kol_report()
        if recent_report:
            kol_report_path = str(recent_report)
            kol_status = "reused"
            print(f"♻️  找到 {age_days} 天前的 KOL 报告，将复用:")
            print(f"   {recent_report}")
            print()
        else:
            kol_status = "fresh-fetch"
            print(f"🔍 未找到 {KOL_FRESHNESS_DAYS} 天内的 KOL 报告，将实时抓取候选股的大佬持仓")
            print(f"   提示: 想要更快？先运行 'python kol_tracker.py' 生成 KOL 报告")
            print()
    elif mode == "product" and not use_kol:
        kol_status = "skipped"
    
    monitor = ScreenerMonitor(mode, target, kol_status)
    monitor.print_header()

    # max_turns 根据模式调整，product + KOL 时增加
    kol_overhead = 15 if (mode == "product" and use_kol) else 0
    max_turns_map = {
        "theme": 60,
        "peer": 50,
        "auto": 60,
        "product": 120 + kol_overhead,  # product 模式 + KOL 评分增加约 15 步
    }
    max_turns = max_turns_map.get(mode, 60)

    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "WebSearch", "WebFetch"],
        model="sonnet",
        max_turns=max_turns,
        cwd=str(PROJECT_ROOT),
        permission_mode="acceptEdits",
    )

    if mode == "theme":
        user_prompt = build_theme_prompt()
    elif mode == "peer":
        if not target:
            print("❌ Mode B 必须指定参照标的")
            return
        user_prompt = build_peer_prompt(target)
    elif mode == "auto":
        user_prompt = build_auto_prompt(focus)
    elif mode == "product":
        if not target:
            print("❌ Mode D 必须指定产品名")
            return
        user_prompt = build_product_prompt(target, kol_report_path, use_kol)
    else:
        print(f"❌ 未知模式: {mode}")
        return

    async for message in query(prompt=user_prompt, options=options):
        if isinstance(message, SystemMessage):
            if message.subtype == "init":
                session_id = message.data.get("session_id", "unknown")
                print(f"📌 Session: {session_id[:16]}...\n")
        elif isinstance(message, AssistantMessage):
            monitor.on_assistant_message(message)
        elif isinstance(message, ResultMessage):
            monitor.print_summary()


def main():
    parser = argparse.ArgumentParser(
        description="Stock Screener Agent v2.1 — 四种筛选模式（product 含 KOL 共识度）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python screener.py theme                                # 赛道异动
  python screener.py peer NVDA                            # 参照标的
  python screener.py auto                                 # 多因子
  python screener.py auto --focus semiconductor          # 多因子聚焦
  python screener.py product "Tesla Optimus"              # ⭐ 产品反推（含 KOL 7 维度打分）
  python screener.py product "ChatGPT"
  python screener.py product "Nvidia Blackwell"
  python screener.py product "Tesla Optimus" --no-kol     # 跳过 KOL（回退 6 维度打分）

KOL 共识度评分（仅 product 模式）:
  - 自动查找 reports/kol-tracker/ 下 10 天内的报告
  - 找到则复用（秒级），找不到则实时抓取
  - 想要更快？先运行 'python kol_tracker.py' 生成 KOL 报告
        """
    )
    parser.add_argument("mode", choices=["theme", "peer", "auto", "product"], help="筛选模式")
    parser.add_argument("target", nargs="?", help="参照标的（peer）或产品名（product）")
    parser.add_argument("--focus", help="聚焦赛道（auto 模式可选）")
    parser.add_argument(
        "--no-kol",
        action="store_true",
        help="跳过 KOL 共识度评分（仅 product 模式生效，回退 6 维度打分）"
    )

    args = parser.parse_args()

    if args.mode == "peer" and not args.target:
        print("❌ Mode B 必须指定参照标的")
        sys.exit(1)
    
    if args.mode == "product" and not args.target:
        print("❌ Mode D 必须指定产品名")
        print("   示例: python screener.py product 'Tesla Optimus'")
        sys.exit(1)

    use_kol = not args.no_kol
    asyncio.run(run_screener(args.mode, args.target, args.focus, use_kol))


if __name__ == "__main__":
    main()
