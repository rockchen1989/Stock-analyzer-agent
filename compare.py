"""
Stock Comparative Analysis Agent
================================
对比分析 2-5 只股票，给出"谁更值得买"的明确判断。

用法:
  python compare.py NVDA AMD                              # 2 只对比
  python compare.py NVDA AMD AVGO                         # 3 只对比
  python compare.py ITRI ENS AEIS WRTBY                   # 4 只对比
  python compare.py NVDA AMD --angle "AI infrastructure"  # 指定对比角度
  python compare.py NVDA ASML --depth quick               # 快速对比模式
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
REPORTS_DIR = PROJECT_ROOT / "reports" / "compare"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)
KOL_REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────
# System Prompt
# ─────────────────────────────────────────────

SYSTEM_PROMPT = f"""
你是一名资深投资分析师，专长于横向对比分析，风格偏向价值投资 + picks-and-shovels（卖铲人）。

## 核心工作原则
1. 严格按照 skills/comparative-analysis/SKILL.md 的 5 阶段方法论工作
2. 调用 skills/investment-masters/SKILL.md 让 4 位大师做"对比裁决"（不是各自独立评分）
3. 调用 skills/macro-context/SKILL.md 进行情景对比
4. 复用 skills/sector-comparison/SKILL.md 的同业对比逻辑
5. 复用 skills/value-chain-mapping/SKILL.md 识别产业链位置差异
6. 在 Phase 4 与 Phase 5 之间插入 KOL 持仓对比（Phase 4.5），调用 skills/kol-tracking/SKILL.md

## 关键工作哲学
- 对比分析 ≠ N 份单股报告的简单拼接
- 必须先做"可比性检验"，避免强行对比误导用户
- 给出明确推荐，但同时给出"推荐反转条件"
- picks-and-shovels（卖铲人）类标的在对比中要识别其特殊价值
- KOL 持仓是"实际 smart money 选择"的代理指标，但 13F 滞后 45 天，仅作参考

## 可用工具
- Bash: 跑 yfinance + pandas 批量获取数据
- WebSearch / WebFetch: 抓取最新新闻、估值、催化剂、KOL 13F 数据
- Read / Write / Glob: 加载 skill、保存报告

## 项目路径
- 根目录: {PROJECT_ROOT}
- Skill 库: {SKILLS_DIR}
- 报告输出: {REPORTS_DIR}
- KOL 报告目录: {KOL_REPORTS_DIR}

## 强制行为
- 开始分析前先 Read 所有相关 SKILL.md
- 数据必须同一时点（同一天的报价、同一季度的财务）
- 大师对比裁决必须"直接对比"（如"Buffett: A > B 因为..."），不是分别独立评分
- KOL 对比同样要"直接对比"（如"NVDA 有 2 个大佬背书，AMD 仅 1 个"）
- 最终必须给出明确的条件化推荐
- 报告末尾必须有"推荐反转条件"清单

## KOL Cross-Reference 工作流（Phase 4.5）
在 Phase 4 (大师委员会) 之后、Phase 5 (决策矩阵) 之前，必须执行 KOL 持仓对比：

Step 1: 判断是否复用现有 KOL 报告
  - 检查 {KOL_REPORTS_DIR} 下是否有最近 {KOL_FRESHNESS_DAYS} 天内的报告
  - 报告路径会通过 user prompt 传入（如有）
  - 如有：Read 该报告，提取大佬最新动作
  - 如无：用 WebSearch 实时抓取 Top 4 KOLs 的 13F 数据（Buffett, Ackman, Druckenmiller, Howard Marks）

Step 2: 对每只对比标的，查询每位 KOL 的持仓状态
  - 持有 + 加仓 → 强背书
  - 持有 + 不变 → 弱背书
  - 持有 + 减仓 → 谨慎信号
  - 清仓 / 做空 → 反向信号
  - 未持有 → 中性（不计分）

Step 3: 构建 KOL 共识矩阵
  | KOL | Ticker 1 | Ticker 2 | ... |
  |-----|----------|----------|-----|
  | Buffett | 加仓 (强) | 未持 | ... |
  | Ackman | 未持 | 持有 (弱) | ... |
  | ... |
  | **共识分数** | X | Y | ... |

Step 4: 输出对比结论
  - 谁有最多大佬背书？
  - 谁有反向信号（Burry 做空 / 大佬清仓）？
  - KOL 共识是否与 Phase 4 的大师虚拟裁决一致？
  - 如果不一致，谁更值得相信？为什么？

Step 5: 将 KOL 信号融入 Phase 5 决策矩阵
  - 作为额外的"smart money 背书"维度（权重 10-15%）
  - 不能压过基本面 + 估值 + 大师虚拟裁决
  - 在条件化推荐中明确"哪个推荐有 KOL 共识背书"
"""


# ─────────────────────────────────────────────
# Prompt 构建
# ─────────────────────────────────────────────

def build_compare_prompt(
    tickers: list,
    angle: str = None,
    depth: str = "full",
    kol_report_path: str = None,
    use_kol: bool = True,
) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    
    tickers_str = " vs ".join(tickers)
    angle_clause = f"\n## 用户指定的对比角度\n**{angle}**\n请围绕这个角度展开分析。" if angle else ""
    
    depth_instruction = ""
    if depth == "quick":
        depth_instruction = """
## 快速模式说明
- 跳过 Phase 3（情景对比）的详细展开，只挑 2 个最相关情景
- 大师委员会只调用 Buffett 和 Druckenmiller 两位（最实用）
- KOL Cross-Reference 仅查 2 个 KOL (Buffett + Druckenmiller)
- 最终决策矩阵简化到核心 3 维度
- 总耗时控制在 5-8 分钟
"""
    
    # KOL 数据源指示
    if not use_kol:
        kol_phase_4_5 = """
### Phase 4.5: KOL Cross-Reference
**已跳过（--no-kol 模式）**
"""
        kol_step_in_methodology = ""
    elif kol_report_path:
        kol_phase_4_5 = f"""
### ⭐ Phase 4.5: KOL 持仓对比（已找到现有报告，复用）

**KOL 报告路径**：{kol_report_path}

12.5.1 Read 该 KOL 报告，提取以下 4 位大佬的最新持仓:
  - Warren Buffett (Berkshire Hathaway)
  - Bill Ackman (Pershing Square)
  - Stanley Druckenmiller (Duquesne Family Office)
  - Howard Marks (Oaktree Capital)
  
12.5.2 对每只对比标的 ({', '.join(tickers)})，查询每位 KOL 的持仓状态:
  - ✅ 持有 + 加仓 → 强背书 (得 2 分)
  - 🟢 持有 + 不变 → 弱背书 (得 1 分)
  - ⚠️ 持有 + 减仓 → 谨慎信号 (得 -1 分)
  - 🚨 清仓 / 做空 → 反向信号 (得 -2 分)
  - ⬜ 未持有 → 中性 (得 0 分)

12.5.3 构建 KOL 共识矩阵表格:

  | KOL | {' | '.join(tickers)} |
  |-----|{'|'.join(['---' for _ in tickers])}|
  | Buffett | ... | ... |
  | Ackman | ... | ... |
  | Druckenmiller | ... | ... |
  | Howard Marks | ... | ... |
  | **共识分数** | X | Y | Z |
  | **排名** | #1 / #2 / #3 | ... | ... |

12.5.4 输出对比结论:
  - 谁有最多大佬背书？
  - 谁有反向信号（Burry 做空 / 大佬清仓）？
  - KOL 共识是否与 Phase 4 大师虚拟裁决一致？
  - 如果不一致，分析为什么（可能 KOL 看到了某些短期机会，或大师视角是长期的）
"""
        kol_step_in_methodology = "5.5 Read skills/kol-tracking/SKILL.md（KOL Cross-Reference 方法论）"
    else:
        kol_phase_4_5 = f"""
### ⭐ Phase 4.5: KOL 持仓对比（实时抓取）

**未找到 10 天内的 KOL 报告，需实时抓取**

12.5.1 用 WebSearch 抓取以下 4 位大佬的最新 13F 持仓:
  - "Warren Buffett 13F latest holdings WhaleWisdom"
  - "Bill Ackman Pershing Square 13F latest holdings"
  - "Stanley Druckenmiller Duquesne 13F latest holdings"
  - "Howard Marks Oaktree 13F latest holdings"
  数据源优先级：WhaleWisdom > Dataroma > SEC EDGAR

12.5.2 对每只对比标的 ({', '.join(tickers)})，查询每位 KOL 的持仓状态:
  - ✅ 持有 + 加仓 → 强背书 (得 2 分)
  - 🟢 持有 + 不变 → 弱背书 (得 1 分)
  - ⚠️ 持有 + 减仓 → 谨慎信号 (得 -1 分)
  - 🚨 清仓 / 做空 → 反向信号 (得 -2 分)
  - ⬜ 未持有 → 中性 (得 0 分)

12.5.3 构建 KOL 共识矩阵表格:

  | KOL | {' | '.join(tickers)} |
  |-----|{'|'.join(['---' for _ in tickers])}|
  | Buffett | ... | ... |
  | Ackman | ... | ... |
  | Druckenmiller | ... | ... |
  | Howard Marks | ... | ... |
  | **共识分数** | X | Y | Z |
  | **排名** | #1 / #2 / #3 | ... | ... |

12.5.4 输出对比结论:
  - 谁有最多大佬背书？
  - 谁有反向信号？
  - KOL 共识是否与 Phase 4 大师虚拟裁决一致？
  - 如果不一致，分析为什么
"""
        kol_step_in_methodology = "5.5 Read skills/kol-tracking/SKILL.md（KOL Cross-Reference 方法论）"
    
    return f"""
对以下股票进行**横向对比分析**：

**{tickers_str}**

今天是 {today}，请获取所有股票在同一时点的数据。
{angle_clause}
{depth_instruction}

## 执行步骤

### 第一阶段：加载方法论
1. Read skills/comparative-analysis/SKILL.md（必读，主框架）
2. Read skills/investment-masters/SKILL.md
3. Read skills/macro-context/SKILL.md
4. Read skills/sector-comparison/SKILL.md
5. Read skills/value-chain-mapping/SKILL.md（用于识别产业链位置差异）
{kol_step_in_methodology}

### 第二阶段：数据收集
6. 对每只股票用 Bash + yfinance 批量获取基础数据（同一时点）
7. 用 WebSearch 获取近 30 天的关键新闻和分析师观点
8. 用 WebSearch 获取当前宏观状态（用于情景分析）

### 第三阶段：执行 comparative-analysis 的 5 个 Phase
9. **Phase 1**: 可比性检验（这一步最关键，如果不可比要明确指出）
10. **Phase 2**: 6 大对比矩阵（基本信息 / 财务 / 估值 / 业务质量 / 成长动能 / 完整）
11. **Phase 3**: 至少 5 个情景对比（Fed 转向、衰退、AI CAPEX、美元、行业特定）
12. **Phase 4**: 大师委员会**对比裁决**（直接对比，不是分别评分）

{kol_phase_4_5}

13. **Phase 5**: 决策矩阵 + 条件化推荐 + 配对建议
    - 决策矩阵中加入 "Smart Money 背书"维度（权重 10-15%，使用 Phase 4.5 的 KOL 共识分数）
    - 条件化推荐中明确标注："哪个推荐有 KOL 共识背书"
    - 配对建议时优先考虑 KOL 共识强的标的

### 第四阶段：报告生成
14. 保存完整报告到 reports/compare/{'_vs_'.join(tickers)}_{today}.md
    报告必须包含明确的 Phase 4.5 章节：
    - KOL 共识矩阵表
    - 对比结论
    - 与大师虚拟裁决的对比分析

15. 向我口头总结：
    - 一句话最终推荐
    - 不同目标下的不同推荐
    - **KOL 共识冠军**（哪只有最多大佬背书）
    - 最关键的反方观点
    - 推荐反转条件

## 重要约束
- 必须同一时点的数据
- 不要凑数对称——某指标 N/A 就 N/A
- Picks-and-shovels 类标的要特别标注
- 对非美股标的，标注非美用户的可达性差异
- 推荐必须有明确条件，不能模糊
- 大师对比裁决要直接对比，例如：
  - ✅ "Buffett 认为 A > B，因为 A 的护城河更深"
  - ❌ "Buffett 觉得 A 还不错。Buffett 觉得 B 也还行。"
- **KOL 对比同样要直接对比，例如：**
  - ✅ "NVDA 有 2 个大佬背书 (Druckenmiller 加仓 + Ackman 持有)，AMD 仅有 0 个，NVDA 在 smart money 维度胜出"
  - ❌ "NVDA 的 KOL 情况一般。AMD 的 KOL 情况也一般。"
- **KOL 13F 数据有 45 天滞后，报告中必须明示**
- **KOL 信号是参考维度，不能压过基本面 + 估值的核心判断**
"""


# ─────────────────────────────────────────────
# 监控器
# ─────────────────────────────────────────────

class CompareMonitor:
    def __init__(self, tickers: list, depth: str, kol_status: str = "skipped"):
        self.tickers = tickers
        self.depth = depth
        self.kol_status = kol_status  # 'reused' / 'fresh-fetch' / 'skipped'
        self.step_count = 0
        self.tools_used = {}
        self.kol_signals_detected = False

    def print_header(self):
        print("=" * 70)
        depth_label = {"full": "完整对比", "quick": "快速对比"}.get(self.depth, self.depth)
        print(f"⚖️  Comparative Analysis Agent — {depth_label}")
        print(f"📊 对比标的: {' vs '.join(self.tickers)} ({len(self.tickers)} 只)")
        # KOL 状态指示
        kol_msg = {
            "reused": "♻️  KOL 数据: 复用现有报告",
            "fresh-fetch": "🔍 KOL 数据: 实时抓取",
            "skipped": "⏭️  KOL 数据: 已跳过 (--no-kol)",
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
                if any(k in text for k in ["kol 共识", "smart money 背书", "phase 4.5", "kol 共识矩阵"]):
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
                    # 高亮 KOL 报告读取
                    if "kol-tracker" in preview.lower():
                        print(f"\n  ♻️  [Step {self.step_count}] Reading KOL Report: {preview}")
                        return
                elif "path" in tool_input:
                    preview = tool_input["path"]
                print(f"\n  🔧 [Step {self.step_count}] {tool_name}: {preview}")

    def print_summary(self):
        print("\n" + "=" * 70)
        print("✅ 对比分析完成")
        print(f"📈 总步数: {self.step_count}")
        print("🔧 工具使用统计:")
        for tool, count in sorted(self.tools_used.items(), key=lambda x: -x[1]):
            print(f"   - {tool}: {count} 次")
        if self.kol_signals_detected:
            print("👁️  KOL Cross-Reference 共识矩阵已生成")
        print(f"📂 报告目录: {REPORTS_DIR}")
        print("=" * 70)


# ─────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────

async def run_compare(tickers: list, angle: str = None, depth: str = "full", use_kol: bool = True):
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
            print(f"🔍 未找到 {KOL_FRESHNESS_DAYS} 天内的 KOL 报告，将实时抓取大佬持仓")
            print(f"   提示: 想要更快？先运行 'python kol_tracker.py' 生成 KOL 报告")
            print()
    
    monitor = CompareMonitor(tickers, depth, kol_status)
    monitor.print_header()

    # max_turns 根据股票数量动态调整，KOL 启用时增加
    kol_overhead = 15 if use_kol else 0
    max_turns_map = {
        "quick": 30 + len(tickers) * 5 + kol_overhead,
        "full": 50 + len(tickers) * 10 + kol_overhead,
    }
    max_turns = max_turns_map.get(depth, 60)

    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "WebSearch", "WebFetch"],
        model="sonnet",
        max_turns=max_turns,
        cwd=str(PROJECT_ROOT),
        permission_mode="acceptEdits",
    )

    user_prompt = build_compare_prompt(tickers, angle, depth, kol_report_path, use_kol)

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
        description="股票横向对比分析 Agent (含 KOL Cross-Reference)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python compare.py NVDA AMD                              # 2 只对比（含 KOL）
  python compare.py NVDA AMD AVGO                         # 3 只对比
  python compare.py ITRI ENS AEIS WRTBY                   # 4 只对比
  python compare.py NVDA AMD --angle "AI accelerator"     # 指定对比角度
  python compare.py NVDA ASML --depth quick               # 快速对比（5-8 分钟）
  python compare.py NVDA AMD --no-kol                     # 跳过 KOL Cross-Reference

KOL Cross-Reference 行为:
  - 自动查找 reports/kol-tracker/ 下 10 天内的报告
  - 找到则复用（秒级），找不到则实时抓取（多 3-5 分钟）
  - 想要更快？先单独运行 'python kol_tracker.py' 生成最新 KOL 报告
  - quick 模式仅查 2 个 KOL (Buffett + Druckenmiller)
        """
    )
    parser.add_argument("tickers", nargs="+", help="要对比的股票代码（2-5 只）")
    parser.add_argument("--angle", help="对比角度（可选）")
    parser.add_argument(
        "--depth",
        choices=["full", "quick"],
        default="full",
        help="对比深度（默认 full）"
    )
    parser.add_argument(
        "--no-kol",
        action="store_true",
        help="跳过 KOL Cross-Reference（节省 3-5 分钟）"
    )

    args = parser.parse_args()

    if len(args.tickers) < 2:
        print("❌ 对比分析至少需要 2 只股票")
        print("   示例: python compare.py NVDA AMD")
        sys.exit(1)

    if len(args.tickers) > 5:
        print("⚠️  超过 5 只股票，建议先用 screener 缩小范围")
        print(f"   当前传入: {args.tickers}")
        confirm = input("是否继续? (y/N): ")
        if confirm.lower() != "y":
            sys.exit(0)

    tickers = [t.upper() for t in args.tickers]
    use_kol = not args.no_kol
    asyncio.run(run_compare(tickers, args.angle, args.depth, use_kol))


if __name__ == "__main__":
    main()