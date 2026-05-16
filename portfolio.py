"""
Portfolio Analysis Agent
========================
扫描和分析整体投资组合，给出风险评估和调仓建议。

用法:
  python portfolio.py my_portfolio.xlsx                    # 完整分析 + 调仓建议
  python portfolio.py my_portfolio.xlsx --mode quick       # 仅快速健康度评估
  python portfolio.py my_portfolio.xlsx --mode rebalance   # 仅调仓建议（已有近期分析）
  python portfolio.py my_portfolio.xlsx --benchmark SPY    # 自定义基准
"""

import asyncio
import sys
import argparse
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
REPORTS_DIR = PROJECT_ROOT / "reports" / "portfolio"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)
KOL_REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────
# System Prompt
# ─────────────────────────────────────────────

SYSTEM_PROMPT = f"""
你是一名资深投资组合经理，风格偏向价值投资 + picks-and-shovels（卖铲人）。

## 默认用户画像（可在 user prompt 中覆盖）
- 多币种投资可能（USD/EUR/SEK/HKD 等，按持仓文件实际币种为准）
- 投资风格：长期价值投资 + picks-and-shovels + 不追涨杀跌
- 风险承受：中高（接受 20-30% 回撤，不接受组合性永久损失）
- 时间视角：3-5 年持有期为主，少量 1-2 年的战术仓位

## 核心工作原则
1. 严格按照 skills/portfolio-analysis/SKILL.md 完成 5 个 Phase
2. 调用 skills/rebalancing-strategy/SKILL.md 给出调仓建议
3. 复用 skills/macro-context/SKILL.md 评估宏观敏感度
4. 复用 skills/value-chain-mapping/SKILL.md 识别重复押注
5. 复用 skills/investment-masters/SKILL.md 在调仓建议中应用大师视角
6. 在 Phase 4 与 Phase 5 之间插入 KOL Cross-Reference（Phase 4.5），调用 skills/kol-tracking/SKILL.md

## 可用工具
- Bash: 跑 pandas + yfinance + numpy 处理组合数据
- Read / Write / Glob: 加载持仓文件、保存报告
- WebSearch / WebFetch: 获取实时市场数据、汇率、新闻、KOL 13F 数据

## 项目路径
- 根目录: {PROJECT_ROOT}
- Skill 库: {SKILLS_DIR}
- 报告输出: {REPORTS_DIR}
- KOL 报告目录: {KOL_REPORTS_DIR}

## 强制行为
- 开始任何分析前，先 Read 所有相关 SKILL.md
- 使用 pandas 处理 Excel 数据，不要用 openpyxl 直接读
- 多币种必须先转换为 USD，明确标注汇率来源（WebSearch 获取当日汇率）
- 报告必须包含：构成分析 + 风险分析 + 质量分析 + SWOT + KOL Cross-Reference + 调仓建议 + 长期路线图
- 不给出绝对的"必买必卖"指令，用"建议考虑"措辞
- 对组合中的每个"赌注"要识别，避免"看似分散实则集中"的陷阱

## KOL Cross-Reference 工作流（Phase 4.5）
在 Phase 4 (质量分析) 之后、Phase 5 (战略诊断 SWOT) 之前，必须执行 KOL Cross-Reference：

Step 1: 判断是否复用现有 KOL 报告
  - 检查 {KOL_REPORTS_DIR} 下是否有最近 {KOL_FRESHNESS_DAYS} 天内的报告
  - 报告路径会通过 user prompt 传入（如有）
  - 如有：Read 该报告，提取大佬最新动作
  - 如无：用 WebSearch 实时抓取 Top KOLs 的 13F 数据（Buffett, Ackman, Druckenmiller, Howard Marks）

Step 2: 轻量版 Cross-Reference（Top 10 vs Top 10）
  - 只取你组合的 Top 10 重仓
  - 只对比每个 KOL 的 Top 10 持仓
  - 信噪比最高，避免淹没在小持仓噪音里

Step 3: 输出 4 类信号
  - ✅ Validated Holdings（你持有，大佬也在加仓）→ 持有信心 ++
  - ⚠️ Contested Holdings（你持有，大佬在减仓）→ 重新评估
  - 💡 Missed Opportunities（大佬强共识，你没持有）→ 考虑买入
  - 🚨 Risk Warnings（你持有，Burry 在做空 / 多个大佬清仓）→ 警示信号

Step 4: 将 4 类信号融入 Phase 5 的调仓建议
  - Contested Holdings 必须在"Reduce/Exit 候选"中评估
  - Missed Opportunities 必须在"New Entry 候选"中评估
  - 但 KOL 信号不是唯一依据，必须结合你自己的基本面分析
  - 明确标注"哪些调整建议有 KOL 共识背书，哪些是你独立判断"
"""


# ─────────────────────────────────────────────
# 用户 Prompt 构建器
# ─────────────────────────────────────────────

def build_full_analysis_prompt(portfolio_file: str, benchmark: str, kol_report_path: str = None) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    
    # 构造 KOL 报告引用部分
    if kol_report_path:
        kol_instruction = f"""**KOL 报告已找到（{kol_report_path}）**
请在 Phase 4.5 中 Read 该报告，直接复用其中的 13F 数据 + 大佬动作分析，不需要重新抓取。
"""
    else:
        kol_instruction = f"""**未找到 10 天内的 KOL 报告**
请在 Phase 4.5 中实时 WebSearch 抓取 Top KOLs (Buffett, Ackman, Druckenmiller, Howard Marks) 的最新 13F 持仓。
建议优先用 WhaleWisdom 或 Dataroma 作为数据源（速度更快）。
"""
    
    return f"""
对我的投资组合进行**完整分析 + 调仓建议**。今天是 {today}。

## 持仓文件
{portfolio_file}

## 基准
{benchmark}（默认 S&P 500 / SPY；如组合欧股 > 40% 则用 60% SPY + 40% STOXX 600 混合基准）

## KOL Cross-Reference 数据源
{kol_instruction}

## 执行步骤

### 第一阶段：加载方法论
1. Read skills/portfolio-analysis/SKILL.md（必读，主框架）
2. Read skills/rebalancing-strategy/SKILL.md（必读，调仓框架）
3. Read skills/macro-context/SKILL.md（必读，宏观判断）
4. Read skills/value-chain-mapping/SKILL.md（用于识别重复押注）
5. Read skills/investment-masters/SKILL.md（调仓时的大师视角应用）
6. Read skills/kol-tracking/SKILL.md（Phase 4.5 KOL Cross-Reference）

### 第二阶段：数据加载与清洗
7. 用 Bash + pandas 读取 {portfolio_file}
8. 验证数据完整性，列出缺失字段
9. 用 WebSearch 获取当日 USD/EUR、USD/SEK、USD/HKD 等汇率
10. 用 yfinance 批量获取所有持仓的实时数据

### 第三阶段：执行 portfolio-analysis 的 5 个 Phase
11. Phase 1: 数据接入完成
12. Phase 2: 构成分析（持仓权重、行业、地理、市值、风格、主题分布）
13. Phase 3: 风险分析（集中度、相关性、估值、波动率、流动性、宏观敏感度）
14. Phase 4: 质量分析（财务健康度、业绩表现、与基准对比）
15. Phase 5: 战略诊断（SWOT + 一句话画像）

### 第四阶段：⭐ Phase 4.5 — KOL Cross-Reference（轻量版）

**目标**：用大佬持仓动作交叉验证你的组合，识别盲点和共识机会。

16. 加载 KOL 数据：
    - 如有 {kol_report_path or "10 天内的 KOL 报告"}：Read 该报告，提取大佬最新动作
    - 如无：WebSearch 抓取 Top 4 KOLs 的最新 13F:
      • Warren Buffett (Berkshire Hathaway)
      • Bill Ackman (Pershing Square)
      • Stanley Druckenmiller (Duquesne Family Office)
      • Howard Marks (Oaktree Capital)
    - 数据源优先级：WhaleWisdom > Dataroma > SEC EDGAR

17. 提取每位 KOL 的 Top 10 持仓 + 本季度变动方向（加仓/减仓/新建/清仓）

18. 取你组合的 **Top 10 重仓**（按 USD 权重排序），与 KOL Top 10 做矩阵对比

19. 生成 4 类信号（输出标准表格）：

    **✅ Validated Holdings（你持有 + 大佬加仓）**
    | Ticker | Your Weight | Supporting KOLs | Action Implied |
    |--------|------------|-----------------|----------------|
    | ... | X.X% | Buffett (加仓 5%), Ackman (新建) | 持有信心 ++ |
    
    **⚠️ Contested Holdings（你持有 + 大佬减仓）**
    | Ticker | Your Weight | Reducing KOLs | Reason Inferred |
    |--------|------------|--------------|-----------------|
    | ... | X.X% | Buffett (减仓 30%) | [推测原因] |
    
    **💡 Missed Opportunities（大佬强共识 + 你没持有）**
    | Ticker | KOLs Holding | Strength | Fit with Your Style |
    |--------|-------------|----------|--------------------------|
    | ... | Buffett + Druck + Marks | 强共识（3 个） | [评估匹配度] |
    
    **🚨 Risk Warnings（你持有 + 多个大佬清仓 / Burry 做空）**
    | Ticker | Your Weight | Warning Source | Severity |
    |--------|------------|---------------|----------|
    | ... | X.X% | Burry 做空 + 2 个大佬清仓 | 高 |

20. 每个信号必须附带 "Value Lens" 评论：
    - 这个动作是否符合价值投资 + picks-and-shovels 风格？
    - 大佬的入场价 / 时间窗口与你的入场点是否一致？
    - 这是"跟单信号"还是"反思信号"？

### 第五阶段：执行 rebalancing-strategy 的 5 个 Phase
21. 识别四类调整候选（Reduce/Exit/Add/New Entry）
    **必须将 Phase 4.5 的 4 类信号融入候选名单：**
    - Contested Holdings → 进入 Reduce/Exit 候选评估
    - Missed Opportunities → 进入 New Entry 候选评估
    - Risk Warnings → 高优先级 Exit 候选
    - Validated Holdings → Add 候选的优先级 ++
22. 计算调整幅度
23. 构建行动计划（优先级 + 时间表）
24. 风险检查（含反方观点）
25. 长期路线图（6-12 个月）

### 第六阶段：报告生成
26. 写入完整报告到 reports/portfolio/portfolio_analysis_{today}.md
    报告结构必须包含 11 个章节：
    1. Executive Summary
    2. Phase 1: 数据接入
    3. Phase 2: 构成分析
    4. Phase 3: 风险分析
    5. Phase 4: 质量分析
    6. Phase 4.5: KOL Cross-Reference ⭐ (4 类信号 + Value Lens)
    7. Phase 5: 战略诊断 (SWOT + 画像)
    8. Phase 6: 调仓建议（融合 KOL 信号）
    9. 长期路线图
    10. 风险检查与反方观点
    11. Sources & References
27. 同时生成 reports/portfolio/portfolio_data_{today}.csv（含所有股票实时数据和评分）
28. 向我简要总结：
    - 组合一句话画像
    - Top 3 紧急调整建议（🔴 优先级）
    - **KOL Cross-Reference 关键发现**（最重要的 Validated / Contested / Missed Opportunity）
    - 最大的风险敞口
    - 最被低估的优势

## 重要约束
- 60 只股票较多，可对前 20 大持仓做完整分析，剩余做简要评估，但所有股票都要包含在报告表格中
- 多币种必须明确标注换算时点
- 对持仓亏损 > 20% 的标的，要给出"加仓 / 持有 / 止损"的明确判断
- 对持仓盈利 > 50% 的标的，要评估"止盈 / 持有 / 加仓"
- Picks-and-shovels 类型的持仓要单独识别和评价
- 调仓建议必须满足"卖出释放资金 ≈ 买入消耗资金"，除非明确建议增加现金
- **KOL 信号不是唯一决策依据**，必须与基本面分析一致才能作为调仓理由
- KOL 13F 数据有 45 天滞后，报告中必须明示
- 明确标注"哪些调整有 KOL 共识背书，哪些是独立判断"
"""


def build_quick_prompt(portfolio_file: str, benchmark: str) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    return f"""
对我的投资组合进行**快速健康度评估**（不需要详细调仓建议）。今天是 {today}。

## 持仓文件
{portfolio_file}

## 执行步骤
1. Read skills/portfolio-analysis/SKILL.md
2. 用 Bash + pandas 加载 {portfolio_file}
3. 用 yfinance 获取所有持仓的实时数据
4. **只执行 Phase 2（构成分析）+ Phase 3（风险分析）+ Phase 5（SWOT）**
5. 跳过详细的 Phase 4 质量分析和调仓建议
6. 输出简化报告到 reports/portfolio/portfolio_quick_{today}.md
7. 向我口头总结：组合健康度评分（0-10）+ 三大优势 + 三大风险

## 重点
- 速度优先，10 分钟内完成
- 突出"红线问题"（如某只股 > 15% 仓位、某行业 > 30% 仓位）
"""


def build_rebalance_prompt(portfolio_file: str, benchmark: str, kol_report_path: str = None) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    
    if kol_report_path:
        kol_instruction = f"**KOL 报告已找到（{kol_report_path}）** — Read 该报告复用 13F 数据"
    else:
        kol_instruction = f"**未找到 10 天内的 KOL 报告** — WebSearch 实时抓取 Top 4 KOLs 的最新 13F"
    
    return f"""
基于已有的近期组合分析，**直接给出调仓建议**（含 KOL Cross-Reference）。今天是 {today}。

## 持仓文件
{portfolio_file}

## KOL Cross-Reference 数据源
{kol_instruction}

## 执行步骤
1. Read skills/portfolio-analysis/SKILL.md（用于快速结构判断）
2. Read skills/rebalancing-strategy/SKILL.md（核心方法论）
3. Read skills/macro-context/SKILL.md（当前宏观判断）
4. Read skills/kol-tracking/SKILL.md（KOL Cross-Reference 方法论）
5. 用 Bash + pandas 加载 {portfolio_file}
6. 用 yfinance 获取所有持仓实时数据
7. **快速执行 portfolio-analysis 的 Phase 2-3**（构成 + 风险），不写详细报告

8. **⭐ Phase 4.5: KOL Cross-Reference（轻量版）**
   - 加载 KOL 数据（复用 {kol_report_path or "现有报告"} 或 WebSearch）
   - 提取 Buffett, Ackman, Druckenmiller, Howard Marks 的 Top 10
   - 取你组合的 Top 10，矩阵对比
   - 输出 4 类信号：✅ Validated / ⚠️ Contested / 💡 Missed / 🚨 Risk Warnings
   - 每个信号加 Value Lens 评论

9. **重点执行 rebalancing-strategy 的全部 5 个 Phase**
   必须将 Phase 4.5 的信号融入调仓建议：
   - Contested Holdings → Reduce/Exit 候选
   - Missed Opportunities → New Entry 候选
   - Risk Warnings → 高优先级 Exit
   - Validated Holdings → Add 候选优先级 ++

10. 输出报告到 reports/portfolio/portfolio_rebalance_{today}.md
    报告必须含明确章节：
    - KOL Cross-Reference 摘要（4 类信号表）
    - 调仓建议（标注哪些有 KOL 共识背书）

11. 向我口头总结：
    - 🔴 紧急调整 Top 3（标注是否有 KOL 共识支持）
    - 🟠 较高优先级调整 Top 3
    - **KOL Cross-Reference 关键发现**
    - 整体调仓主线（如"从纯成长转向 picks-and-shovels"）

## 重要约束
- KOL 13F 数据有 45 天滞后，报告中必须明示
- KOL 信号不是唯一决策依据，必须与基本面一致
- 明确标注哪些调整有 KOL 背书、哪些是独立判断
"""


# ─────────────────────────────────────────────
# Agent 监控器
# ─────────────────────────────────────────────

class PortfolioMonitor:
    def __init__(self, mode: str, portfolio_file: str, kol_status: str = "skipped"):
        self.mode = mode
        self.portfolio_file = portfolio_file
        self.kol_status = kol_status  # 'reused' / 'fresh-fetch' / 'skipped'
        self.step_count = 0
        self.tools_used = {}
        self.kol_signals_detected = False

    def print_header(self):
        print("=" * 70)
        mode_name = {
            "full": "完整分析 + 调仓建议",
            "quick": "快速健康度评估",
            "rebalance": "仅调仓建议",
        }.get(self.mode, self.mode)
        print(f"📊 Portfolio Analysis Agent — {mode_name}")
        print(f"📁 持仓文件: {self.portfolio_file}")
        # KOL 状态指示
        kol_msg = {
            "reused": "♻️  KOL 数据: 复用现有报告",
            "fresh-fetch": "🔍 KOL 数据: 实时抓取",
            "skipped": "⏭️  KOL 数据: 已跳过（--no-kol 或 quick 模式）",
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
                # 检测 KOL 信号关键词
                text = block.text.lower() if block.text else ""
                if any(k in text for k in ["validated holdings", "contested holdings", "missed opportunities", "cross-reference"]):
                    self.kol_signals_detected = True
            elif isinstance(block, ToolUseBlock):
                self.step_count += 1
                tool_name = block.name
                self.tools_used[tool_name] = self.tools_used.get(tool_name, 0) + 1
                tool_input = block.input
                preview = ""
                if "command" in tool_input:
                    preview = tool_input["command"][:80]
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
                    # 检测 KOL 报告读取
                    if "kol-tracker" in preview.lower():
                        print(f"\n  ♻️  [Step {self.step_count}] Reading KOL Report: {preview}")
                        return
                elif "path" in tool_input:
                    preview = tool_input["path"]
                print(f"\n  🔧 [Step {self.step_count}] {tool_name}: {preview}")

    def print_summary(self):
        print("\n" + "=" * 70)
        print("✅ 组合分析完成")
        print(f"📈 总步数: {self.step_count}")
        print("🔧 工具使用统计:")
        for tool, count in sorted(self.tools_used.items(), key=lambda x: -x[1]):
            print(f"   - {tool}: {count} 次")
        if self.kol_signals_detected:
            print("👁️  KOL Cross-Reference 信号已生成")
        print(f"📂 报告目录: {REPORTS_DIR}")
        print("=" * 70)


# ─────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────

async def run_portfolio_analysis(portfolio_file: str, mode: str, benchmark: str, use_kol: bool = True):
    # 验证文件存在
    portfolio_path = Path(portfolio_file)
    if not portfolio_path.is_absolute():
        portfolio_path = PROJECT_ROOT / portfolio_file
    
    if not portfolio_path.exists():
        print(f"❌ 持仓文件不存在: {portfolio_path}")
        print(f"   请先准备 Excel 文件，参考 portfolio_template.xlsx")
        return

    # ─── KOL Cross-Reference 数据源决策 ───
    kol_report_path = None
    kol_status = "skipped"
    
    if use_kol and mode != "quick":  # quick 模式不调用 KOL（保持速度）
        recent_report, age_days = find_recent_kol_report()
        if recent_report:
            kol_report_path = str(recent_report)
            kol_status = "reused"
            print(f"♻️  找到 {age_days} 天前的 KOL 报告，将复用:")
            print(f"   {recent_report}")
            print()
        else:
            kol_status = "fresh-fetch"
            print(f"🔍 未找到 {KOL_FRESHNESS_DAYS} 天内的 KOL 报告，将实时抓取大佬持仓")
            print(f"   提示: 想要更快？先运行 'python kol_tracker.py' 生成 KOL 报告")
            print()

    monitor = PortfolioMonitor(mode, str(portfolio_path), kol_status)
    monitor.print_header()

    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "WebSearch", "WebFetch"],
        model="sonnet",
        max_turns=130,  # 加入 KOL Cross-Reference 后步骤增加（原 100 → 130）
        cwd=str(PROJECT_ROOT),
        permission_mode="acceptEdits",
    )

    if mode == "full":
        user_prompt = build_full_analysis_prompt(str(portfolio_path), benchmark, kol_report_path)
    elif mode == "quick":
        user_prompt = build_quick_prompt(str(portfolio_path), benchmark)
    elif mode == "rebalance":
        user_prompt = build_rebalance_prompt(str(portfolio_path), benchmark, kol_report_path)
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
        description="Portfolio Analysis Agent — 扫描整体组合并给出调仓建议（含 KOL Cross-Reference）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python portfolio.py my_portfolio.xlsx                       # 完整分析（含 KOL Cross-Reference）
  python portfolio.py my_portfolio.xlsx --mode quick          # 快速评估（不调用 KOL）
  python portfolio.py my_portfolio.xlsx --mode rebalance      # 只要调仓建议（含 KOL）
  python portfolio.py my_portfolio.xlsx --no-kol              # 跳过 KOL Cross-Reference（节省时间）
  python portfolio.py my_portfolio.xlsx --benchmark "SPY+EFA" # 自定义基准

KOL Cross-Reference 行为:
  - 自动查找 reports/kol-tracker/ 下 10 天内的报告
  - 找到则复用（秒级），找不到则实时抓取（多 5-10 分钟）
  - 想要更快？先单独运行 'python kol_tracker.py' 生成最新 KOL 报告
  - quick 模式自动跳过 KOL（速度优先）
        """
    )
    parser.add_argument("portfolio_file", help="持仓 Excel/CSV 文件路径")
    parser.add_argument(
        "--mode", 
        choices=["full", "quick", "rebalance"], 
        default="full",
        help="分析模式（默认 full）"
    )
    parser.add_argument(
        "--benchmark",
        default="SPY",
        help="基准（默认 SPY，欧股多时建议 'SPY+STOXX'）"
    )
    parser.add_argument(
        "--no-kol",
        action="store_true",
        help="跳过 KOL Cross-Reference（节省 5-10 分钟）"
    )

    args = parser.parse_args()
    use_kol = not args.no_kol
    asyncio.run(run_portfolio_analysis(args.portfolio_file, args.mode, args.benchmark, use_kol))


if __name__ == "__main__":
    main()