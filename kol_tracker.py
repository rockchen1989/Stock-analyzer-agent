"""
KOL & Smart Money Tracker
=========================
追踪传统投资大佬 + 新型 AI/Tech KOL 的持仓与观点
每周生成调仓建议报告

用法:
  python kol_tracker.py                                # 完整周报
  python kol_tracker.py --mode quick                   # 仅本周动态
  python kol_tracker.py --mode 13f                     # 季度 13F 更新
  python kol_tracker.py --kol "Warren Buffett"         # 深度追踪单人
  python kol_tracker.py --portfolio my_portfolio.xlsx  # 与你的持仓交叉

首次运行会自动生成 kol_watchlist.json，可编辑以启用/禁用某个 KOL。
"""

import asyncio
import sys
import argparse
import json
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

# ─────────────────────────────────────────────
# 配置
# ─────────────────────────────────────────────

PROJECT_ROOT = Path(__file__).parent.absolute()
SKILLS_DIR = PROJECT_ROOT / "skills"
REPORTS_DIR = PROJECT_ROOT / "reports" / "kol-tracker"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

WATCHLIST_FILE = PROJECT_ROOT / "kol_watchlist.json"

# 默认 watchlist（首次运行时创建）
DEFAULT_WATCHLIST = {
    "tier_1_traditional": [
        {"name": "Warren Buffett", "fund": "Berkshire Hathaway",
         "cik": "0001067983", "enabled": True},
        {"name": "Bill Ackman", "fund": "Pershing Square",
         "cik": "0001336528", "enabled": True},
        {"name": "Stanley Druckenmiller", "fund": "Duquesne",
         "cik": "0001536411", "enabled": True},
        {"name": "Howard Marks", "fund": "Oaktree",
         "cik": "0000949509", "enabled": True},
        {"name": "Michael Burry", "fund": "Scion",
         "cik": "0001649339", "enabled": False},
        {"name": "David Tepper", "fund": "Appaloosa",
         "cik": "0001656456", "enabled": False},
        {"name": "Dan Loeb", "fund": "Third Point",
         "cik": "0001040273", "enabled": False},
        {"name": "Joel Greenblatt", "fund": "Gotham Capital",
         "cik": None, "enabled": False},
        {"name": "Mohnish Pabrai", "fund": "Pabrai Investment Funds",
         "cik": None, "enabled": False},
    ],
    "tier_2_tech_kols": [
        {"name": "Leopold Aschenbrenner", "platform": "Substack",
         "url": "https://situational-awareness.ai", "enabled": True},
        {"name": "Alea", "platform": "X.com",
         "handle": "@aleabitoreddit", "enabled": True},
        {"name": "Chamath Palihapitiya", "platform": "X.com",
         "handle": "@chamath", "enabled": False},
        {"name": "Naval Ravikant", "platform": "X.com",
         "handle": "@naval", "enabled": False},
        {"name": "Balaji Srinivasan", "platform": "X.com",
         "handle": "@balajis", "enabled": False},
    ],
    "tier_3_daily_disclosure": [
        {"name": "Cathie Wood ARK", "url": "https://ark-funds.com/funds/arkk",
         "enabled": True},
    ]
}


# ─────────────────────────────────────────────
# Watchlist 管理
# ─────────────────────────────────────────────

def load_or_init_watchlist():
    """加载或初始化 KOL watchlist"""
    if not WATCHLIST_FILE.exists():
        print(f"📝 首次运行：创建默认 KOL watchlist → {WATCHLIST_FILE}")
        print(f"   你可以编辑这个文件来启用/禁用某个 KOL")
        with open(WATCHLIST_FILE, "w", encoding="utf-8") as f:
            json.dump(DEFAULT_WATCHLIST, f, indent=2, ensure_ascii=False)
        return DEFAULT_WATCHLIST
    
    with open(WATCHLIST_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def get_enabled_kols(watchlist: dict) -> dict:
    """筛选启用的 KOL"""
    return {
        "traditional": [k for k in watchlist.get("tier_1_traditional", []) if k.get("enabled")],
        "tech_kols": [k for k in watchlist.get("tier_2_tech_kols", []) if k.get("enabled")],
        "daily": [k for k in watchlist.get("tier_3_daily_disclosure", []) if k.get("enabled")],
    }


# ─────────────────────────────────────────────
# System Prompt
# ─────────────────────────────────────────────

SYSTEM_PROMPT = f"""
你是一名 smart money 追踪分析师，风格偏向价值投资 + picks-and-shovels（卖铲人）。

## 默认用户画像（可在 user prompt 中覆盖）
- 投资风格：价值投资 + picks-and-shovels + 长期主义
- 默认关注赛道：能源储能、半导体、AI 基建、机器人、关键矿产、防务
- 关注的大师视角：Buffett, Marks, Druckenmiller, Taleb
- 不喜欢：盲目追涨、纯粹概念炒作

## 核心工作原则
1. 严格按 skills/kol-tracking/SKILL.md 的 6-Phase 工作流
2. 13F 数据有 45 天滞后，必须明示
3. Twitter 信号必须与 13F 交叉验证
4. 共识强度比单一信号重要
5. 如有用户持仓文件，必须与之做 cross-reference

## 可用工具
- Bash: 跑 Python 脚本（pandas 处理数据）
- WebSearch: 搜索 13F filings, Twitter, Substack
- WebFetch: 抓取 WhaleWisdom / Dataroma / Substack 页面
- Read / Write / Glob: 文件操作

## 项目路径
- 根目录: {PROJECT_ROOT}
- Skill 库: {SKILLS_DIR}
- 报告输出: {REPORTS_DIR}

## 强制行为
- 开始任何 tracking 前，先 Read skills/kol-tracking/SKILL.md
- 必读：skills/portfolio-analysis/SKILL.md（用于持仓 cross-reference）
- 必读：skills/investment-masters/SKILL.md（用于大师评论 KOL 共识）
- 数据获取失败时明确说明
- 报告必须含 4 部分：13F Updates / Social Media / Convergence Analysis / Action Items
"""


# ─────────────────────────────────────────────
# Prompt 构建器
# ─────────────────────────────────────────────

def build_full_weekly_prompt(enabled_kols: dict, portfolio_file: str = None) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    
    kol_list_str = "\n".join([
        f"### Tier 1: Traditional Value Investors (13F-based)",
        *[f"- {k['name']} ({k['fund']}) — CIK: {k.get('cik', 'N/A')}"
          for k in enabled_kols["traditional"]],
        "",
        f"### Tier 2: New-Gen Tech/AI KOLs (Social Media)",
        *[f"- {k['name']} on {k['platform']} ({k.get('handle') or k.get('url', '')})"
          for k in enabled_kols["tech_kols"]],
        "",
        f"### Tier 3: Daily Disclosure",
        *[f"- {k['name']} ({k.get('url', '')})"
          for k in enabled_kols["daily"]],
    ])
    
    portfolio_clause = ""
    if portfolio_file:
        portfolio_clause = f"""
## 与用户持仓 Cross-Reference
读取用户持仓文件: {portfolio_file}
对每只用户持仓:
- 大佬是否在加仓 (Validated holdings)
- 大佬是否在减仓 (Contested holdings)
对每个 KOL 强共识标的:
- 用户是否已持有 (Held convergence)
- 用户是否未持有 (Missed opportunities)
"""

    return f"""
执行 **完整 KOL Weekly Report**。今天是 {today}。

## 追踪范围
{kol_list_str}

{portfolio_clause}

## 执行步骤（按 skills/kol-tracking/SKILL.md 的 6-Phase 工作流）

### Phase 1: 加载方法论
1. Read skills/kol-tracking/SKILL.md
2. Read skills/investment-masters/SKILL.md
3. Read skills/portfolio-analysis/SKILL.md（如有持仓文件）
4. Read skills/macro-context/SKILL.md

### Phase 2: 13F Data Collection
对每个启用的 Tier 1 KOL：
5. WebSearch "[KOL name] 13F latest holdings WhaleWisdom"
6. WebFetch 找到的 WhaleWisdom 页面
7. 提取 Top 10 持仓 + 本季度变动
8. 同时 WebSearch Dataroma 作为交叉验证
9. 异常变动用 SEC EDGAR 原始 filing 确认

### Phase 3: Social Media / Public Content Scan
对每个 Tier 2 KOL：
10. WebSearch site:x.com [handle] OR Substack 最新文章
11. 提取关键投资观点（具体股票/赛道/宏观）
12. 忽略个人闲聊、回应黑粉

### Phase 4: Convergence Analysis
13. 列出本季度 ≥2 个 KOL 同向动作的标的
14. 标记"强共识"（≥3）vs "中等共识"（2）
15. 列出 KOL 间分歧（重要信号）

### Phase 5: Master Committee Integration
16. 调用 investment-masters，让 4 位大师评论 KOL 共识：
    - Buffett: 共识标的是否符合"好生意"？
    - Marks: 共识买入是否处于周期顶部风险？
    - Druckenmiller: 宏观环境是否支持共识？
    - Taleb: 共识的脆弱性？

### Phase 6: Action Report Generation
17. 生成 4 部分完整 Markdown 周报到:
    `{REPORTS_DIR}/Weekly_KOL_Report_{today}.md`

报告必须含：
- **Part 1**: 季度 13F 持仓变动（每个 KOL 一个章节）
- **Part 2**: 本周社交媒体 / 公开发言摘要
- **Part 3**: Convergence Analysis（强共识 / 中等共识 / 分歧）
- **Part 4**: Action Recommendations
  - Cross-reference 持仓 vs KOL（如有）
  - Smart money convergence on 关注赛道
  - 具体 Action Items（优先级排序）
  - 大师 vs KOL 加权建议

18. 同时更新累积数据库:
    `{REPORTS_DIR}/kol_holdings_history.csv`
    追加本次抓取的 [Date, KOL, Ticker, Position, Change] 行

19. 向我口头总结：
    - 本周最强共识标的（top 3）
    - 最值得关注的分歧
    - 对用户持仓的最高优先级建议
    - 推荐反转条件

## 重要约束
- 13F 数据滞后 45 天，必须明示
- 不要无脑推荐"跟单"，要解释为什么大佬这么做 + 是否适合用户风格
- 共识强度：1 个 = 噪音, 2 个 = 关注, 3+ 个 = 信号
- Twitter 只言片语 ≠ 持仓信号
- 必须给出明确反方观点（如 Burry 在做空用户的某持仓）
"""


def build_quick_prompt(enabled_kols: dict) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    
    all_kols = (
        [k['name'] for k in enabled_kols['traditional']] +
        [k['name'] for k in enabled_kols['tech_kols']]
    )
    
    return f"""
执行 **Quick Check** — 仅本周新动态（不跑完整 13F）。

今天是 {today}。

## 执行步骤
1. Read skills/kol-tracking/SKILL.md
2. WebSearch 本周（last 7 days）以下 KOL 的公开发言：
   {', '.join(all_kols)}
3. WebFetch ARK Daily Disclosures（本周）
4. 识别本周"值得关注"的动作（3-5 个）
5. 输出 2-3 页简报到 `{REPORTS_DIR}/Quick_KOL_Update_{today}.md`

要求快、不要 13F 深度分析，重点是"本周新信号"。
"""


def build_13f_prompt(enabled_kols: dict, portfolio_file: str = None) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    portfolio_clause = f"\n持仓文件: {portfolio_file}" if portfolio_file else ""
    
    return f"""
执行 **Quarterly 13F Refresh**。今天是 {today}。
{portfolio_clause}

## 重点：最新季度 13F 全部刷新

1. Read skills/kol-tracking/SKILL.md
2. 对每个 Tier 1 KOL 做完整 13F 更新（不只是 quick scan）
3. 对比上一季度持仓，识别所有变动
4. 输出完整 13F 报告到 `{REPORTS_DIR}/13F_Refresh_{today}.md`
5. 更新 kol_holdings_history.csv

报告结构：
- 每个 KOL 一个完整章节（包括 Top 15 持仓 + 本季变动）
- 全部 KOL 共识分析
- 对用户持仓的 cross-reference（如有）
"""


def build_single_kol_prompt(kol_name: str) -> str:
    today = datetime.now().strftime("%Y-%m-%d")
    safe_name = kol_name.replace(' ', '_').replace('@', '')
    return f"""
深度追踪单个 KOL: **{kol_name}**

今天是 {today}。

## 执行步骤
1. Read skills/kol-tracking/SKILL.md
2. 对 {kol_name} 做完整画像：
   - 最新 13F（如适用）
   - 历史业绩（5 年 / 10 年回报）
   - 投资风格特征
   - 本周公开发言
   - Top 持仓变动趋势
3. 评估 {kol_name} 的观点对价值投资 + picks-and-shovels 风格的相关度
4. 输出深度报告到 `{REPORTS_DIR}/Deep_Track_{safe_name}_{today}.md`

## 重点章节
- 这个 KOL 的"独特投资逻辑"是什么？
- 他/她的风格与价值投资 + picks-and-shovels 风格的契合度？
- 最近 3 个季度的"信念交易"（持仓 > 10% 的 stock）
- 与其他 KOL 的分歧/共识
"""


# ─────────────────────────────────────────────
# 监控器
# ─────────────────────────────────────────────

class KOLMonitor:
    def __init__(self, mode: str):
        self.mode = mode
        self.step_count = 0
        self.tools_used = {}

    def print_header(self):
        print("=" * 70)
        mode_name = {
            "full": "Full Weekly Report",
            "quick": "Quick Check (本周动态)",
            "13f": "Quarterly 13F Refresh",
            "single": "Single KOL Deep Track",
        }.get(self.mode, self.mode)
        print(f"👁️  KOL & Smart Money Tracker — {mode_name}")
        print(f"⏰ 启动时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("=" * 70)
        print()

    def on_assistant_message(self, message):
        for block in message.content:
            if isinstance(block, TextBlock):
                print(block.text, end="", flush=True)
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
                elif "url" in tool_input:
                    preview = tool_input["url"][:80]
                elif "file_path" in tool_input:
                    preview = tool_input["file_path"]
                elif "path" in tool_input:
                    preview = tool_input["path"]
                print(f"\n  🔧 [Step {self.step_count}] {tool_name}: {preview}")

    def print_summary(self):
        print("\n" + "=" * 70)
        print("✅ KOL tracking 完成")
        print(f"📈 总步数: {self.step_count}")
        print("🔧 工具使用统计:")
        for tool, count in sorted(self.tools_used.items(), key=lambda x: -x[1]):
            print(f"   - {tool}: {count} 次")
        print(f"📂 报告目录: {REPORTS_DIR}")
        print("=" * 70)


# ─────────────────────────────────────────────
# 主流程
# ─────────────────────────────────────────────

async def run_kol_tracker(
    mode: str = "full",
    kol_name: str = None,
    portfolio_file: str = None,
):
    # 加载 watchlist
    watchlist = load_or_init_watchlist()
    enabled_kols = get_enabled_kols(watchlist)
    
    total_enabled = sum(len(v) for v in enabled_kols.values())
    
    monitor = KOLMonitor(mode)
    monitor.print_header()
    
    print(f"📋 启用的 KOL: {total_enabled} 个")
    print(f"   - Tier 1 (传统 13F): {len(enabled_kols['traditional'])} 个")
    for k in enabled_kols['traditional']:
        print(f"      • {k['name']} ({k['fund']})")
    print(f"   - Tier 2 (新型 KOL): {len(enabled_kols['tech_kols'])} 个")
    for k in enabled_kols['tech_kols']:
        print(f"      • {k['name']} on {k['platform']}")
    print(f"   - Tier 3 (每日披露): {len(enabled_kols['daily'])} 个")
    for k in enabled_kols['daily']:
        print(f"      • {k['name']}")
    print()
    
    if total_enabled == 0:
        print("❌ 没有启用任何 KOL！请编辑 kol_watchlist.json 把至少一个 KOL 的 enabled 设为 true")
        return

    options = ClaudeAgentOptions(
        system_prompt=SYSTEM_PROMPT,
        allowed_tools=["Bash", "Read", "Write", "Edit", "Glob", "WebSearch", "WebFetch"],
        model="sonnet",
        max_turns=120,  # KOL tracking 涉及多个 KOL，需要较多步骤
        cwd=str(PROJECT_ROOT),
        permission_mode="acceptEdits",
    )

    # 选择 prompt
    if mode == "single":
        if not kol_name:
            print("❌ --kol 参数必须指定 KOL 名字")
            return
        user_prompt = build_single_kol_prompt(kol_name)
    elif mode == "quick":
        user_prompt = build_quick_prompt(enabled_kols)
    elif mode == "13f":
        user_prompt = build_13f_prompt(enabled_kols, portfolio_file)
    else:  # full
        user_prompt = build_full_weekly_prompt(enabled_kols, portfolio_file)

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
            # 报告路径提示
            if mode == "full":
                report = REPORTS_DIR / f"Weekly_KOL_Report_{today}.md"
            elif mode == "quick":
                report = REPORTS_DIR / f"Quick_KOL_Update_{today}.md"
            elif mode == "13f":
                report = REPORTS_DIR / f"13F_Refresh_{today}.md"
            else:
                safe_name = kol_name.replace(' ', '_').replace('@', '') if kol_name else "unknown"
                report = REPORTS_DIR / f"Deep_Track_{safe_name}_{today}.md"
            
            if report.exists():
                print(f"\n📄 报告已生成: {report}")
                print(f"   大小: {report.stat().st_size / 1024:.1f} KB")


def main():
    parser = argparse.ArgumentParser(
        description="KOL & Smart Money Tracker — 追踪大佬持仓与观点",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python kol_tracker.py                                # 完整周报
  python kol_tracker.py --mode quick                   # 仅本周动态
  python kol_tracker.py --mode 13f                     # 季度 13F 更新
  python kol_tracker.py --kol "Warren Buffett"         # 深度追踪单人
  python kol_tracker.py --portfolio my_portfolio.xlsx  # 与你的持仓交叉

首次运行会生成 kol_watchlist.json，可编辑以启用/禁用某个 KOL。
        """
    )
    parser.add_argument(
        "--mode", choices=["full", "quick", "13f", "single"], default="full",
        help="运行模式（默认 full）"
    )
    parser.add_argument("--kol", help="指定 KOL 名字（仅 single 模式）")
    parser.add_argument("--portfolio", help="持仓 Excel 文件路径（用于 cross-reference）")
    
    args = parser.parse_args()
    
    # 如果指定了 --kol，自动切换到 single 模式
    if args.kol:
        args.mode = "single"
    
    asyncio.run(run_kol_tracker(args.mode, args.kol, args.portfolio))


if __name__ == "__main__":
    main()
