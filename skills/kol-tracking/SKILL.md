# KOL & Smart Money Tracking

> 追踪传统投资大佬 + 新型 AI/Tech KOL 的持仓与观点
> 每周生成调仓建议报告，与你的实际持仓做 cross-reference

## When to use this skill

此 skill 在以下情况自动激活：

- 用户问"巴菲特最近买了什么"、"Ackman 持仓"、"大佬动态"
- 用户问"AI 领域专家怎么看"、"Leopold 最新观点"
- 调用 kol_tracker.py
- 用户要求"每周大佬持仓报告"
- 涉及 13F filings 分析

## Tracked KOLs（三层结构）

### Tier 1: Traditional Value Investors（13F 季度披露）

| KOL | Fund | Tracking 方式 | 更新频率 |
|-----|------|--------------|---------|
| **Warren Buffett** | Berkshire Hathaway | SEC 13F | 季度 |
| **Bill Ackman** | Pershing Square | SEC 13F + Twitter @BillAckman | 季度 + 实时 |
| **Stanley Druckenmiller** | Duquesne Family Office | SEC 13F | 季度 |
| **Howard Marks** | Oaktree Capital | Memos (oaktreecapital.com) + 13F | 季度 |
| **Michael Burry** | Scion Asset Mgmt | SEC 13F + Twitter @michaeljburry | 季度 + 实时 |
| **David Tepper** | Appaloosa Mgmt | SEC 13F | 季度 |
| **Dan Loeb** | Third Point | SEC 13F + Investor Letters | 季度 |

### Tier 2: New-Gen Tech/AI KOLs（社交媒体 + 公开内容）

| KOL | 主要平台 | 关注主题 | Tracking 方式 |
|-----|---------|---------|--------------|
| **Leopold Aschenbrenner** | Substack (situational-awareness.ai) | AI 长期 / AGI 路线图 | WebFetch Substack |
| **@aleabitoreddit** (Alea) | X.com | AI 投资 / 早期信号 | WebSearch Twitter |
| **Chamath Palihapitiya** | All-In Podcast + Twitter @chamath | 科技长线 | WebFetch + Twitter |
| **Naval Ravikant** | Twitter @naval | 哲学 + 投资 | Twitter |

### Tier 3: Daily Disclosure（每日披露）

| KOL | URL |
|-----|-----|
| **Cathie Wood (ARK)** | https://ark-funds.com/funds/arkk |

### Tier 4: 推荐补充（可在 watchlist 中开启）

| KOL | 风格 |
|-----|------|
| Joel Greenblatt | Magic Formula / Quality Value |
| Mohnish Pabrai | Concentrated Value (Buffett 学派) |
| Li Lu | 价值投资 + 中国视角 |
| Terry Smith (Fundsmith) | Quality Compounders |

## Data Sources（优先级）

### 13F 数据（传统大佬）

| 数据源 | 优点 | 缺点 |
|--------|------|------|
| **WhaleWisdom.com** | 整理好 / 含历史 | 部分功能付费 |
| **Dataroma.com** | 顶级投资者免费汇总 | 只覆盖部分 |
| **HedgeFollow.com** | 详细的持仓变动 | UI 一般 |
| **SEC EDGAR** | 官方权威 / 免费 | 需自己解析 / 滞后 45 天 |

**优先级：** WhaleWisdom / Dataroma → SEC EDGAR（验证异常变动）

### 实时 Social Media

| 数据源 | 用法 |
|--------|------|
| Twitter / X | WebSearch "site:x.com @username" |
| Substack | WebFetch 文章 URL |
| YouTube | WebSearch 频道 + 最新视频标题 |
| Podcasts | All-In, Acquired, Invest Like the Best |

## Output Specification

### Weekly Report Standard Format（4 部分必含）

#### Part 1: 13F Tracking Updates（最新一季季度数据）

```markdown
## Part 1: 季度 13F 持仓变动

> 数据截止：[Last 13F filing date]
> 下次更新：[Next expected 13F date]

### 1.1 Buffett (Berkshire) 最新持仓变动

| Ticker | Position | Change vs Q-1 | % of Portfolio |
|--------|----------|---------------|----------------|
| AAPL | Held | -10% (减仓) | 28% |
| ... | ... | ... | ... |

**关键变化：**
- New positions: [list]
- Increased: [list]
- Decreased: [list]
- Exited: [list]

**Buffett's Lens（基于 13F 推测意图）:**
- 为什么减仓 AAPL? → [分析]
- 为什么加仓 X? → [分析]
```

每个 KOL 重复此结构。

#### Part 2: Social Media / Public Statements（本周新内容）

```markdown
## Part 2: 本周公开发言摘要

### 2.1 Leopold Aschenbrenner
**Latest essay**: [title] ([URL])
**Key takeaways:**
- ...
**投资暗示:**
- ...

### 2.2 @aleabitoreddit (本周 X 主题)
- ...

### 2.3 Cathie Wood ARK Daily（本周净买卖）
- Top buys: [list]
- Top sells: [list]
```

#### Part 3: Convergence Analysis（共识识别）⭐ 核心价值

**关键问题：** 多个 KOL 在同一只股票/赛道上**做相同动作**时，信号最强。

```markdown
## Part 3: 共识信号

### Strong Buy Signals（≥3 个 KOL 加仓）
| Ticker | KOLs | 共识理由 |
|--------|------|---------|
| ... | Buffett, Ackman, Druck | ... |

### Strong Sell Signals（≥3 个 KOL 减仓）
| Ticker | KOLs | 共识理由 |
|--------|------|---------|
| ... | ... | ... |

### Contrarian Signals（大佬 vs 大佬，重要！）
| Ticker | 加仓方 | 减仓方 | 分歧原因 |
|--------|--------|--------|---------|
| ... | ... | ... | ... |
```

#### Part 4: Action Recommendations ⭐ 最高价值

```markdown
## Part 4: 调仓建议（基于用户持仓做 cross-reference）

### 4.1 Cross-Reference 你的持仓 vs KOL 持仓
- 你持有的、大佬也在加仓：[list] → 持有信心+
- 你持有的、大佬在减仓：[list] → 重新评估
- 你没持有、大佬强共识：[list] → 考虑买入

### 4.2 Smart Money Convergence on 你的关注赛道
- 能源储能: [KOL 动作]
- 半导体: [KOL 动作]
- AI 基建: [KOL 动作]
- 关键矿产: [KOL 动作]
- 机器人: [KOL 动作]
- 防务: [KOL 动作]

### 4.3 Specific Action Items (优先级排序)
🔴 紧急 (本周做): [...]
🟠 较高 (2 周内): [...]
🟡 中等 (本月内): [...]

### 4.4 大师 vs KOL: 谁更值得听？
基于价值投资 + picks-and-shovels 风格：
- Buffett / Marks / Druckenmiller → 高权重
- Burry → 警示价值，权重中
- Cathie Wood → 反方观点，权重低
- Leopold → AI 主题专家，权重中高
- @aleabitoreddit → 信号验证，权重低-中
```

---

## 6-Phase Workflow

### Phase 1: Determine Update Type

判断本次运行是：
- **Full Weekly Report**: 完整 4 部分
- **Quick Check**: 只看本周新动态
- **13F Refresh**: 季度更新时（2/15, 5/15, 8/15, 11/15 前后）
- **Specific KOL**: 只看某个 KOL

### Phase 2: 13F Data Collection

#### 数据获取流程
1. WebSearch `[KOL name] 13F latest holdings WhaleWisdom`
2. WebFetch WhaleWisdom 页面或 Dataroma
3. 提取 Top 10 持仓 + 本季度变动
4. 对比上季度数据，识别变动

#### 数据验证
- 至少 2 个独立来源（WhaleWisdom + Dataroma）交叉验证
- 异常变动（>50% 仓位变化）必须找原始 13F filing 确认

### Phase 3: Social Media / Public Content Scan

#### 对每个 Tier 2 KOL
1. WebSearch `site:x.com @[username] since:[last week]`
2. WebFetch Substack 最新文章（如适用）
3. 提取关键投资观点（不只是 chatter）

#### 内容质量过滤
- 只保留涉及具体股票、行业、宏观判断的内容
- 忽略个人生活、回应黑粉、纯哲学讨论

### Phase 4: Convergence Analysis

#### 多 KOL 重叠识别
1. 列出本季度有 ≥2 个 KOL 同向动作的标的
2. 标记"强共识"（≥3 个）vs "中等共识"（2 个）

#### 与用户持仓交叉
1. 读取用户持仓 xlsx（用 --portfolio 传入路径）
2. 对比每只持仓 vs KOL 动作
3. 输出 3 类：
   - Validated holdings（大佬也在加仓）
   - Contested holdings（大佬在减仓）
   - Missed opportunities（大佬重仓但你没有）

### Phase 5: Master Committee Integration

调用 investment-masters skill：

- **Buffett vs Ackman 重叠**：通常意味着"高质量、长期"机会
- **Druckenmiller 独家动作**：通常意味着"宏观趋势 + 趋势加速"
- **Burry 独家动作**：通常意味着"逆向 / 系统性风险信号"
- **Cathie Wood 独家**：通常意味着"颠覆性创新 + 高风险"
- **Leopold + Tech KOLs 共识**：AI 长期主题信号

### Phase 6: Generate Action Report

生成完整 Markdown 周报，保存到：
```
reports/kol-tracker/Weekly_Report_[YYYY-MM-DD].md
```

---

## Output File Specification

### Primary Deliverable: Weekly Report

**File Name:**
```
Weekly_KOL_Report_[YYYY-MM-DD].md
```

**保存位置：**
```
reports/kol-tracker/Weekly_KOL_Report_[Date].md
```

### Supplementary Files

**KOL Holdings Database (CSV, 累积更新):**
```
reports/kol-tracker/kol_holdings_history.csv
```

每次运行追加行：[Date, KOL, Ticker, Position, Change]

便于未来分析"哪些 KOL 在什么时候开始建仓某只股票"。

---

## Watchlist Configuration

KOL 追踪列表通过 `kol_watchlist.json` 配置（项目根目录）：

```json
{
  "tier_1_traditional": [
    {"name": "Warren Buffett", "fund": "Berkshire Hathaway", "cik": "0001067983", "enabled": true},
    {"name": "Bill Ackman", "fund": "Pershing Square", "cik": "0001336528", "enabled": true},
    {"name": "Stanley Druckenmiller", "fund": "Duquesne", "cik": "0001536411", "enabled": true},
    {"name": "Howard Marks", "fund": "Oaktree", "cik": "0000949509", "enabled": true},
    {"name": "Michael Burry", "fund": "Scion", "cik": "0001649339", "enabled": false},
    {"name": "David Tepper", "fund": "Appaloosa", "cik": "0001656456", "enabled": false},
    {"name": "Dan Loeb", "fund": "Third Point", "cik": "0001040273", "enabled": false}
  ],
  "tier_2_tech_kols": [
    {"name": "Leopold Aschenbrenner", "platform": "Substack", "url": "https://situational-awareness.ai", "enabled": true},
    {"name": "Alea", "platform": "X.com", "handle": "@aleabitoreddit", "enabled": true},
    {"name": "Chamath", "platform": "X.com", "handle": "@chamath", "enabled": false},
    {"name": "Naval", "platform": "X.com", "handle": "@naval", "enabled": false}
  ],
  "tier_3_daily_disclosure": [
    {"name": "Cathie Wood ARK", "url": "https://ark-funds.com/funds/arkk", "enabled": true}
  ]
}
```

用户可通过编辑此文件来开启/关闭追踪某个 KOL。

---

## Critical Rules

1. **13F 数据有 45 天滞后**
   - 不要把 13F 当成"实时持仓"
   - 大佬可能在 45 天内已经卖光
   - 重点看趋势（连续两季加仓 vs 一次性买入）

2. **Cathie Wood 例外**
   - ARK 每日披露买卖
   - 是唯一可以"实时跟踪"的大基金
   - 但她的风格偏向颠覆性创新，与价值投资有距离

3. **Twitter 信号≠投资建议**
   - 大佬在 Twitter 上"提到"某股 ≠ 持仓变动
   - 必须与 13F / 实际持仓数据交叉验证

4. **不要无脑跟单**
   - 大佬的入场价、风险承受、时间窗口与你不同
   - 报告必须提示"为什么大佬这么做 + 这是否适合你"

5. **重视分歧**
   - Buffett 加仓 vs Burry 减仓 = 重要信号
   - 报告中明确指出分歧点

6. **共识强度**
   - 1 个大佬动作：噪音
   - 2 个：值得关注
   - 3+ 个：强信号

7. **结合用户持仓做 cross-reference**
   - 这是本 skill 最高价值的部分
   - 不只是"大佬动了什么"，而是"对你的组合意味着什么"

---

## Integration with Other Skills

| 调用的 Skill | 用途 |
|-------------|------|
| `portfolio-analysis` | 读取 my_portfolio.xlsx 做 cross-reference |
| `investment-masters` | 让 4 位大师评论 KOL 共识 |
| `rebalancing-strategy` | 生成具体 Action Items |
| `macro-context` | 解读 KOL 动作的宏观背景 |

---

## Common Mistakes to Avoid

❌ 把 13F 数据当成"今天"的持仓（实际滞后 45 天）
❌ 看到一个大佬加仓就推荐你买（需要共识验证）
❌ 忽略 KOL 的风格差异（Cathie Wood vs Buffett 完全不同）
❌ Twitter 抓到的只言片语当成"信号"
❌ 不做 cross-reference 与用户实际持仓
❌ 报告只列数据不给 Action Items
❌ 不提供"反方观点"（如 Burry 在做空你的持仓）
❌ 不更新 kol_holdings_history.csv（失去时间序列分析能力）

---

## Version History

- **v1.0** (2026-05-15)：初版，4 类 KOL + 6-Phase workflow + cross-reference
