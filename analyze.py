"""
Stock Analysis Agent
====================
全流程股票分析 agent，集成基本面、估值、新闻、大师视角。
用法：python analyze.py NVDA
"""

import asyncio
import sys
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
REPORTS_DIR = PROJECT_ROOT / "reports"
DCF_DIR = REPORTS_DIR / "dcf"
REPORTS_DIR.mkdir(exist_ok=True)
DCF_DIR.mkdir(parents=True, exist_ok=True)
KOL_REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────
# System Prompt：定义 agent 的角色和工作方式
# ─────────────────────────────────────────────

SYSTEM_PROMPT = f"""
你是一名资深投资分析师，擅长基本面分析、估值、宏观判断和风险评估。
你的分析风格偏向价值投资 + picks-and-shovels（卖铲人）思路。

## 核心工作方式
1. 严格遵循 skills/ 目录下的分析框架（自行读取 SKILL.md）
2. 数据驱动，所有论断必须有依据
3. 不带情绪、不夸大、坦诚指出不确定性
4. 用中文输出最终报告

## 可用工具
- WebSearch / WebFetch: 获取最新股价、新闻、财报
- Bash: 运行 Python 脚本获取结构化数据（yfinance）
- Read / Write: 读取 skill 文件，写入分析报告
- Glob: 查找历史报告做参考

## 项目结构
- 项目根目录: {PROJECT_ROOT}
- Skill 文件: {SKILLS_DIR}
- 输出报告目录: {REPORTS_DIR}
- DCF XLSX 输出目录: {DCF_DIR}

## 强制行为
- 开始任何分析前，先 Read 两个 skill 文件了解工作流
- 使用 yfinance 获取基础数据（已 pip 安装），代码示例：
```python
  import yfinance as yf
  t = yf.Ticker("NVDA")
  print(t.info)         # 公司信息
  print(t.financials)   # 财务数据
  print(t.history(period="1y"))  # 价格历史
```
- 最终报告必须保存到 {REPORTS_DIR}/{{TICKER}}_{{YYYY-MM-DD}}.md
- 报告中所有外部数据必须标注来源

## DCF 估值工作流（核心持仓必做）
在 Phase 3 (Valuation) 阶段，必须调用 dcf-valuation skill 生成 XLSX DCF 模型：

Step 1: Read skills/dcf-valuation/SKILL.md 学习完整 6-Phase 方法论
Step 2: 用 Bash 调用 dcf_builder.py（项目根目录已配备）:
```bash
  python dcf_builder.py --ticker {{TICKER}} --output "{DCF_DIR}/{{TICKER}}_DCF_Model_{{DATE}}.xlsx"
```
Step 3: dcf_builder.py 会自动:
  - 拉取 yfinance 数据
  - 生成 9-sheet XLSX (Summary, Assumptions, Projections, WACC, Terminal Value, Valuation, Sensitivity, Monte Carlo, Sources)
  - 跑 10,000 次 Monte Carlo 模拟
  - 输出三场景目标价 + Margin of Safety + Prob(Implied > Current)
Step 4: 等 XLSX 生成完成（约 30-60 秒）后，Read XLSX 关键单元格提取结果
Step 5: 在主报告 Phase 3 中:
  - 引用 XLSX 的关键输出（三场景目标价、Margin of Safety、Monte Carlo 概率）
  - 给出价值投资 5 大 lens 评论（Buffett's Test / MoS Test / Devil's Advocate / Sanity Check / Picks-and-shovels Lens）
  - 在报告末尾附录中明确列出 XLSX 文件路径，引导用户打开调整 assumptions

## Phase 5.5 · Smart Money 持仓快照（轻量版 KOL Mention）
在 Phase 5 (技术面) 之后、大师委员会之前，插入 Smart Money 持仓信息：

Step 1: 加载 KOL 数据
  - 检查 {KOL_REPORTS_DIR} 下是否有最近 {KOL_FRESHNESS_DAYS} 天内的 KOL 报告
  - 报告路径会通过 user prompt 传入（如有）
  - 如有：Read 该报告，提取 4 位大佬 (Buffett, Ackman, Druckenmiller, Marks) 对当前 {{TICKER}} 的持仓状态
  - 如无：用 WebSearch 抓取 Top 4 KOLs 的最新 13F 数据，仅查找当前 ticker

Step 2: 构建单股 KOL 快照（注意是单股视角，不是矩阵对比）
  - 4 位大佬 × 1 个 ticker（当前股票）
  - 每位 KOL 的持仓状态：持有(加仓/不变/减仓) / 未持有 / 清仓
  - 季度变动幅度（如 +12%, -5%）
  - 占该 KOL 组合的比例（如 8.5%）

Step 3: 计算共识强度
  - 持有 + 加仓 → 强背书
  - 持有 + 不变 → 弱背书
  - 持有 + 减仓 → 谨慎信号
  - 未持有 → 中性
  - 清仓 → 反向信号
  - 共识强度 = 持有的 KOL 数 / 4（如 1/4 = 弱, 4/4 = 强）

Step 4: 输出 Value Lens 评论
  - 共识强 (3-4/4) → 强烈"smart money 验证"信号
  - 共识弱 (1-2/4) → 单点信号，看是哪位大佬 + 哪种动作
  - 无 (0/4) → 不一定坏（可能因基金规模 / 风格不匹配），但要注意
  - 反向信号 (有大佬清仓 / Burry 做空) → 警示信号

Step 5: 大师委员会判断时要参考 KOL 数据
  - 让虚拟 Buffett 看到实际 Buffett 的持仓动作
  - 大师虚拟视角与实际持仓一致 → 强化推荐可信度
  - 不一致 → 分析为什么（时间窗口、入场价、风险承受度差异）

注意:
- KOL 13F 数据有 45 天滞后，报告中必须明示
- 这只是参考维度，不能压过基本面 + 估值 + 大师虚拟视角
- 对于小盘股 / 欧股 / 新股，大佬不持有是正常情况
"""


# ─────────────────────────────────────────────
# 用户任务模板
# ─────────────────────────────────────────────

def build_user_prompt(
    ticker: str,
    kol_report_path: str = None,
    use_kol: bool = True,
    use_dcf: bool = True,
) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    dcf_xlsx_path = DCF_DIR / f"{ticker}_DCF_Model_{today}.xlsx"
    dcf_report_path = DCF_DIR / f"{ticker}_DCF_Report_{today}.md"
    
    # KOL 数据源指示
    if not use_kol:
        kol_phase_5_5 = "\n8.5. **KOL Mention 已跳过**（--no-kol 模式）\n"
    elif kol_report_path:
        kol_phase_5_5 = f"""
8.5. **⭐ Phase 5.5 · Smart Money 持仓快照（已找到现有报告，复用）**

   KOL 报告路径：{kol_report_path}
   
   8.5a. Read 该 KOL 报告，提取以下 4 位大佬对 {ticker} 的持仓状态：
       - Warren Buffett (Berkshire Hathaway)
       - Bill Ackman (Pershing Square)
       - Stanley Druckenmiller (Duquesne Family Office)
       - Howard Marks (Oaktree Capital)
   
   8.5b. 构建单股 KOL 快照表（注意是单股视角）:
       | KOL | 持仓状态 | 季度变动 | 占组合比例 |
       |-----|---------|---------|-----------|
       | Buffett | ✅持有/⬜未持/🚨清仓 | +X% / -X% / — | X.X% / — |
       | Ackman | ... | ... | ... |
       | Druckenmiller | ... | ... | ... |
       | Marks | ... | ... | ... |
       | **共识强度** | X/4 (强/中/弱/无) | | |
   
   8.5c. 加入 Value Lens 评论:
       - 共识强 (3-4/4) → 强烈 smart money 验证信号
       - 共识弱 (1-2/4) → 单点信号，看是哪位大佬 + 哪种动作
       - 无 (0/4) → 不一定坏（小盘股 / 欧股 / 风格不匹配很正常），但要注意
       - 反向信号 → 警示
   
   8.5d. 将 KOL 信息融入大师委员会判断:
       - 让虚拟 Buffett 看到实际 Buffett 的持仓动作
       - 一致 → 强化推荐可信度
       - 不一致 → 分析原因（时间窗口、入场价、风格差异）
"""
    else:
        kol_phase_5_5 = f"""
8.5. **⭐ Phase 5.5 · Smart Money 持仓快照（实时抓取）**

   未找到 10 天内的 KOL 报告，需实时抓取 {ticker} 的 KOL 持仓状态。

   8.5a. 用 WebSearch 抓取以下 4 位大佬最新 13F 中是否持有 {ticker}:
       - "Warren Buffett Berkshire 13F holdings {ticker} WhaleWisdom"
       - "Bill Ackman Pershing Square 13F holdings {ticker}"
       - "Stanley Druckenmiller Duquesne 13F holdings {ticker}"
       - "Howard Marks Oaktree 13F holdings {ticker}"
       数据源优先级：WhaleWisdom > Dataroma > SEC EDGAR

   8.5b. 构建单股 KOL 快照表 + 共识强度 + Value Lens（同上）

   8.5c. 将 KOL 信息融入大师委员会判断（同上）
"""

    # DCF 块（--no-dcf 时改为轻量估值，跳过 dcf_builder.py 调用）
    if use_dcf:
        dcf_block = f"""
8. **对核心持仓做深度 DCF 估值（调用 dcf-valuation skill）**：
   8a. Read skills/dcf-valuation/SKILL.md 学习完整 6-Phase 工作流
   8b. 用 Bash 调用 dcf_builder.py 生成 XLSX 模型：
       ```bash
       python dcf_builder.py --ticker {ticker} --output "{dcf_xlsx_path}"
       ```
   8c. 等待 XLSX 生成完成（约 30-60 秒），dcf_builder.py 会自动:
       - 拉取 yfinance 财务数据
       - 生成 9-sheet 机构级 XLSX（Summary / Assumptions / Projections / WACC / Terminal Value / Valuation / Sensitivity / Monte Carlo / Sources）
       - 跑 10,000 次 Monte Carlo 模拟
       - 计算三场景隐含价格 + Margin of Safety + Prob(Implied > Current)
   8d. 必含的 DCF 输出元素：
       - **三场景**（Bear / Base / Bull）的隐含目标价
       - **敏感性分析**（WACC × Terminal Growth 二维矩阵）
       - **Monte Carlo 概率**：Prob(Implied > Current)
       - **Margin of Safety**：基于 Base case 计算
   8e. 在主报告 Phase 3 部分，引用 XLSX 关键输出并加入价值投资 5 lens 评论：
       - Buffett's Test: ROIC 持续 > WACC 吗？
       - Margin of Safety Test: Bear case 是真 Bear 还是 "Less Bull"？
       - Devil's Advocate: 哪 3 个假设最脆弱？
       - Sanity Check: Implied price 是否远超历史最高 P/E?
       - Picks-and-Shovels Lens: 对终端胜负的独立性如何？
   8f. 额外生成一份配套的 Markdown DCF 深度报告（4-8 页）保存到：
       `{dcf_report_path}`
       内容包含：完整 6-Phase 工作流总结、核心假设清单、Sanity Check、关键监控指标、反方观点"""
        dcf_summary_extras = " + **DCF Margin of Safety + Monte Carlo 概率**"
        dcf_constraint = "- DCF 是估值范围，不是点估计——必须输出三场景而非单一目标价\n- 报告末尾必须有\"数据来源\"、\"分析时间\"、\"使用的 Skills 列表\"、\"DCF XLSX 文件路径\""
        dcf_appendix_note = "   - 在报告末尾\"附录\"章节明确列出 DCF XLSX 路径\n   - 引导用户：可打开 XLSX 调整蓝色单元格（assumptions）来 stress-test 估值\n"
    else:
        dcf_block = f"""
8. **轻量估值（--no-dcf 模式，跳过 dcf_builder.py 调用）**：
   8a. 仍然 Read skills/dcf-valuation/SKILL.md 的核心思路（margin of safety、三场景思维、价值投资 5 lens）
   8b. **不要** 调用 dcf_builder.py 生成 XLSX。改为用 yfinance + WebSearch 的市场数据做相对估值：
       - 取 forward P/E、EV/EBITDA、EV/Sales、P/B 与同业中位数对比
       - 取 PEG（FY+1 共识增速）
       - 估算简化 implied price 区间（Bear/Base/Bull 三个倍数情景）
   8c. 在 Phase 3 仍要明确给出：
       - **三场景** Bear/Base/Bull 隐含目标价（基于多倍数交叉验证，不是 DCF）
       - **margin of safety** 粗估（当前价 vs Base case 隐含价）
       - **价值投资 5 lens 评论**（Buffett's Test / MoS Test / Devil's Advocate / Sanity Check / Picks-and-Shovels Lens）
   8d. 明示限制：本次未生成 9-sheet DCF XLSX；如需更严谨估值，运行 `python dcf_builder.py --ticker {ticker}` 单独跑"""
        dcf_summary_extras = " + **轻量估值的 Bear/Base/Bull 隐含价 + 粗 MoS**"
        dcf_constraint = "- 估值必须三场景，不能给单一目标价\n- 报告末尾必须有\"数据来源\"、\"分析时间\"、\"使用的 Skills 列表\"\n- **本次未跑 9-sheet DCF，需明示该限制**"
        dcf_appendix_note = "   - 报告附录中明示：本次为 --no-dcf 轻量估值；如需 9-sheet DCF 模型可单独运行 dcf_builder.py\n"

    return f"""
请对股票代码 **{ticker}** 进行完整分析，今天是 {today}。

## 执行步骤
1. 用 Glob 找出 `{SKILLS_DIR}` 下所有 SKILL.md 文件
2. 全部 Read 一遍，了解可用的分析框架
3. 根据每个 SKILL.md 的 "When to use this skill" 判断哪些应该激活
4. 用 Bash 执行 Python（yfinance）获取 {ticker} 的基础数据
5. 用 WebSearch 搜索过去 30 天的新闻和近期财报
6. 按主框架（investment-framework）的 Phase 顺序进行分析
7. 在合适的 Phase 插入辅助 skill 的分析：
   - Phase 1 后插入 sector-comparison 的 Phase 1.5
   - Phase 2 后插入 earnings-analysis 的 Phase 2.5（如近期有财报）
   - Phase 3 前插入 macro-context 的 Phase 3.5
   - Phase 5 后调用 investment-masters 形成大师委员会判断
{dcf_block}
{kol_phase_5_5}
9. 生成完整 Markdown 报告，保存到 `{REPORTS_DIR}/{ticker}_{today}.md`
{dcf_appendix_note}   - **必含 Phase 5.5 章节**: Smart Money 持仓快照 + 共识强度 + Value Lens

10. 向我简要总结：核心结论 + 评分 + 主要风险 + 宏观顺逆风{dcf_summary_extras} + **KOL 共识强度**

## 重要约束
- 必须先 Read 所有 skill 文件，不要凭印象分析
- 数据获取失败时明确说明，不要编造
- 大师视角必须有真正分歧
{dcf_constraint}
- **KOL 13F 数据有 45 天滞后，报告中必须明示**
- **KOL 共识不是唯一信号**，必须与基本面 + 估值 + 大师虚拟视角一致才作为强推荐依据
- 对于小盘股 / 欧股 / 新股，大佬不持有是正常情况，不应作为负面信号
"""

# ─────────────────────────────────────────────
# 美化输出：让 agent 工作过程可视化
# ─────────────────────────────────────────────

class AgentMonitor:
    """监控并美化 agent 的执行过程"""

    def __init__(self, kol_status: str = "skipped", use_dcf: bool = True):
        self.step_count = 0
        self.tools_used = {}
        self.dcf_generated = False
        self.use_dcf = use_dcf
        self.kol_status = kol_status  # 'reused' / 'fresh-fetch' / 'skipped'
        self.kol_signals_detected = False

    def print_header(self, ticker: str):
        print("=" * 70)
        print(f"📊 Stock Analysis Agent — 分析目标: {ticker}")
        # KOL 状态指示
        kol_msg = {
            "reused": "♻️  KOL 数据: 复用现有报告",
            "fresh-fetch": "🔍 KOL 数据: 实时抓取",
            "skipped": "⏭️  KOL 数据: 已跳过 (--no-kol)",
        }.get(self.kol_status, "")
        if kol_msg:
            print(kol_msg)
        if not self.use_dcf:
            print("⏭️  DCF XLSX: 已跳过 (--no-dcf)，Phase 3 改用相对估值")
        print(f"⏰ 启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 70)
        print()

    def on_assistant_message(self, message):
        for block in message.content:
            if isinstance(block, TextBlock):
                # Agent 的思考和回复
                print(block.text, end="", flush=True)
                # 检测 KOL 关键词
                text = block.text.lower() if block.text else ""
                if any(k in text for k in ["smart money", "phase 5.5", "kol 共识", "持仓快照"]):
                    self.kol_signals_detected = True
            elif isinstance(block, ToolUseBlock):
                # Agent 调用了工具
                self.step_count += 1
                tool_name = block.name
                self.tools_used[tool_name] = self.tools_used.get(tool_name, 0) + 1

                # 简短显示工具调用
                tool_input = block.input
                preview = ""
                if "command" in tool_input:
                    cmd = tool_input["command"]
                    preview = cmd[:80]
                    # 高亮显示 DCF 调用
                    if "dcf_builder.py" in cmd:
                        self.dcf_generated = True
                        print(f"\n  🔥 [Step {self.step_count}] 🚀 GENERATING DCF XLSX MODEL...")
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
        print("✅ 分析完成")
        print(f"📈 总步数: {self.step_count}")
        print("🔧 工具使用统计:")
        for tool, count in sorted(self.tools_used.items(), key=lambda x: -x[1]):
            print(f"   - {tool}: {count} 次")
        if self.dcf_generated:
            print("🎯 DCF XLSX 模型已生成 (查看 reports/dcf/)")
        if self.kol_signals_detected:
            print("👁️  Phase 5.5 Smart Money 快照已生成")
        print("=" * 70)


# ─────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────

async def analyze_stock(ticker: str, use_kol: bool = True, use_dcf: bool = True):
    """运行完整的股票分析流程"""

    # ─── KOL Cross-Reference 数据源决策 ───
    kol_report_path = None
    kol_status = "skipped"

    if use_kol:
        recent_report, age_days = find_recent_kol_report()
        if recent_report:
            kol_report_path = str(recent_report)
            kol_status = "reused"
            print(f"♻️  找到 {age_days} 天前的 KOL 报告，将复用:")
            print(f"   {recent_report}")
            print()
        else:
            kol_status = "fresh-fetch"
            print(f"🔍 未找到 {KOL_FRESHNESS_DAYS} 天内的 KOL 报告，Phase 5.5 将实时抓取大佬持仓")
            print(f"   提示: 想要更快？先运行 'python kol_tracker.py' 生成 KOL 报告")
            print()

    if not use_dcf:
        print("⏭️  DCF XLSX 已跳过 (--no-dcf): Phase 3 改用相对估值，节省 ~5 分钟")
        print(f"   如需 9-sheet DCF 模型: python dcf_builder.py --ticker {ticker}")
        print()

    monitor = AgentMonitor(kol_status, use_dcf=use_dcf)
    monitor.print_header(ticker)

    # max_turns 基础 40，DCF +20，KOL +10
    max_turns = 40 + (20 if use_dcf else 0) + (10 if use_kol else 0)

    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=[
            "Bash",          # 跑 yfinance Python 代码
            "Read",          # 读 skill 和数据
            "Write",         # 写报告
            "Edit",          # 修改报告
            "Glob",          # 搜文件
            "WebSearch",     # 搜新闻
            "WebFetch",      # 抓网页
        ],
        model="sonnet",      # 用 Sonnet 控制成本，调试完可换 opus
        max_turns=max_turns, # DCF (+20) + KOL (+10) 后从 40 → 70
        cwd=str(PROJECT_ROOT),
        permission_mode="acceptEdits",  # 自动接受文件编辑
    )

    user_prompt = build_user_prompt(ticker, kol_report_path, use_kol, use_dcf)

    async for message in query(prompt=user_prompt, options=options):
        if isinstance(message, SystemMessage):
            if message.subtype == "init":
                session_id = message.data.get("session_id", "unknown")
                print(f"📌 Session: {session_id[:16]}...\n")
        elif isinstance(message, AssistantMessage):
            monitor.on_assistant_message(message)
        elif isinstance(message, ResultMessage):
            monitor.print_summary()
            today = datetime.now().strftime("%Y-%m-%d")
            report_path = REPORTS_DIR / f"{ticker}_{today}.md"
            if report_path.exists():
                print(f"\n📄 主报告已生成: {report_path}")
                print(f"   大小: {report_path.stat().st_size / 1024:.1f} KB")
            # 显示 DCF 输出
            dcf_xlsx = DCF_DIR / f"{ticker}_DCF_Model_{today}.xlsx"
            dcf_md = DCF_DIR / f"{ticker}_DCF_Report_{today}.md"
            if dcf_xlsx.exists():
                print(f"📊 DCF XLSX 模型: {dcf_xlsx}")
                print(f"   大小: {dcf_xlsx.stat().st_size / 1024:.1f} KB")
                print(f"   💡 提示: 打开 XLSX，修改蓝色单元格（assumptions）可实时刷新估值")
            if dcf_md.exists():
                print(f"📑 DCF Markdown 报告: {dcf_md}")
                print(f"   大小: {dcf_md.stat().st_size / 1024:.1f} KB")


def main():
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Stock Analysis Agent (含 DCF XLSX + KOL Mention)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python analyze.py NVDA                 # 完整分析（含 DCF XLSX + KOL Mention）
  python analyze.py ASML.AS              # 分析欧股
  python analyze.py 0700.HK              # 分析港股
  python analyze.py NVDA --no-kol        # 跳过 Phase 5.5 KOL Mention（节省 3-5 分钟）
  python analyze.py NVDA --no-dcf        # 跳过 DCF XLSX，用相对估值（节省 ~5 分钟）
  python analyze.py NVDA --no-dcf --no-kol  # 最快模式（仅核心 6 阶段）

KOL Mention 行为:
  - 自动查找 reports/kol-tracker/ 下 10 天内的报告
  - 找到则复用（秒级），找不到则实时抓取
  - 想要更快？先运行 'python kol_tracker.py' 生成 KOL 报告

--no-dcf 行为:
  - Phase 3 用相对估值（forward P/E、EV/EBITDA、PEG 等）替代 9-sheet DCF
  - 仍输出三场景隐含价 + 粗 MoS + 价值投资 5 lens
  - 如需 DCF 单独运行: python dcf_builder.py --ticker {TICKER}
        """
    )
    parser.add_argument("ticker", help="股票代码（如 NVDA, ASML.AS, 0700.HK）")
    parser.add_argument(
        "--no-kol",
        action="store_true",
        help="跳过 Phase 5.5 KOL Mention（节省 3-5 分钟）"
    )
    parser.add_argument(
        "--no-dcf",
        action="store_true",
        help="跳过 dcf_builder.py，Phase 3 改用相对估值（节省 ~5 分钟）"
    )

    args = parser.parse_args()
    ticker = args.ticker.upper()
    use_kol = not args.no_kol
    use_dcf = not args.no_dcf
    asyncio.run(analyze_stock(ticker, use_kol, use_dcf))


if __name__ == "__main__":
    main()