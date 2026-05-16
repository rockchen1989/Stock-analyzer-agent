# Earnings Season Deep Analysis (v2.0)

> 融合 Anthropic 官方 equity-research 方法论 + 价值投资 + picks-and-shovels 视角

## When to use this skill

此 skill 在以下情况自动激活：
- 公司刚发布财报（Earnings Release），通常在每季度结束后 3-6 周
- 用户明确询问"财报"、"earnings"、"Q1/Q2/Q3/Q4 业绩"、"季报"、"earnings update"、"post-earnings report"
- 距离下次财报发布不足 14 天（提前预判季）
- 主分析框架 Phase 2 (Financial Health) 时遇到最新季度数据
- 用户已有 analyze.py 报告，要求基于最新财报"刷新"或"更新"

## When NOT to use this skill

- 用户要求 "initiation report"（首次覆盖） → 用 investment-framework 的完整 6 阶段
- 用户要求 "flash note"（极简快讯，1-2 段） → 不调用本 skill，直接回答
- 用户对该公司没有任何前期分析 → 先跑 analyze.py 做首次覆盖

---

## Core Output Specification

> 这是机构级标准，参考 JPMorgan / Goldman Sachs / Morgan Stanley 格式

| 特征 | 规格 |
|------|------|
| **长度** | 8-12 页 |
| **字数** | 3,000-5,000 字（中英文均适用） |
| **表格** | 1-3 张摘要表（NOT 全套财报） |
| **图表** | 8-12 张 |
| **周转时间** | 财报发布后 24-48 小时内 |
| **目标读者** | 已熟悉公司的投资者 |
| **聚焦** | "What's NEW" — beat/miss、估值变更、thesis 影响 |
| **字体** | Times New Roman（除非用户指定）|

---

## Pre-flight Check（必做，否则会用过时数据）

🚨 **CRITICAL: 训练数据可能过时，开始前必须完成 4 步**

```
Step 1: 确认今天的日期（用 Bash: date）
Step 2: WebSearch "[Company] latest earnings results"
Step 3: 验证财报发布日期在最近 3 个月内
Step 4: 确认 earnings call transcript 日期与 release 日期一致
```

如果任一步骤的日期不匹配 → 重新搜索，直到找到最新的。

---

## 5-Phase Workflow

### Phase 1: Data Collection（30-60 分钟）

**必须搜集的源材料：**

| 文档 | 用途 | 获取方式 |
|------|------|---------|
| Earnings Release（业绩公告） | Headline numbers, guidance | 公司 IR 网站 |
| 10-Q / 10-K filing | 详细财务数据、风险因素 | SEC EDGAR |
| Earnings Call Transcript | 管理层语气、Q&A 信号 | Seeking Alpha / Motley Fool |
| Investor Presentation | 战略叙事、分部数据 | 公司 IR 网站 |
| Consensus Estimates | Beat/miss 计算基准 | Bloomberg / Yahoo Finance |
| Prior Quarter's Guidance | 对比新旧 guidance | 上季度同类材料 |

**Pre-flight 验证清单：**
- [ ] 今天的日期已记录
- [ ] 找到的财报发布日期在 3 个月内
- [ ] Transcript 日期 = Release 日期
- [ ] 至少有 3 个独立数据源

---

### Phase 2: Analysis（2-3 小时）

按以下 6 个 Layer 顺序分析。**每个 Layer 都要落到一段具体结论**。

#### Layer 1: Headline Numbers（数字层）

对比四个维度的标准表格（这是 Page 1 的核心表）：

| 指标 | 本季实际 | 分析师预期 | 同比变化 | 环比变化 | Beat/Miss |
|------|---------|-----------|---------|---------|-----------|
| 营收 | | | | | |
| EPS (GAAP) | | | | | |
| EPS (Non-GAAP) | | | | | |
| 毛利率 | | | | | |
| 营业利润率 | | | | | |
| 自由现金流 | | | | | |

**Beat/Miss 量化规则：**
- 营收：超 / 不及 预期金额 + 百分比（如 "Revenue beat by $120M or 3%"）
- EPS：超 / 不及 预期金额 + 百分比
- 解释 WHY（不只是 What）

**关键判断输出：**
- Overall: **beat / inline / miss**
- 质量分析：是"健康的 beat"还是"低质量的 beat"？
  - 健康：营收+毛利率+现金流同步超预期
  - 低质量：靠回购拉 EPS、靠一次性收益、靠库存塞渠道

#### Layer 2: Segment Breakdown（业务分部层）

- 各业务线营收和增长率
- 哪些业务在加速、哪些在放缓
- 新业务的占比变化
- 地理分部表现（北美 / 欧洲 / 中国 / 新兴市场）
- **picks-and-shovels 视角**：判断分部表现是"押对终端"还是"卖铲子"驱动

#### Layer 3: Guidance（指引层）⭐ 最关键

财报本身是"过去"，guidance 是"未来"，市场往往更关心 guidance：

| 指引项 | 上季给出 | 本季更新 | 方向 |
|--------|---------|---------|------|
| 下季营收 | | | 上调/下调/维持 |
| 全年营收 (FY) | | | |
| 全年 EPS | | | |
| Capex | | | |
| 关键 KPI | | | |

**管理层语气变化的捕捉：**
- 对宏观、需求、竞争的表态变化（vs 上季）
- 新出现的"谨慎"或"信心"语言
- 关键的限定词（"likely", "potentially", "should"）

#### Layer 4: Conference Call 关键信号

从 earnings call transcript 提取：

- **CFO/CEO 反复强调的主题**（关键词出现 3 次以上）
- 对分析师"刁钻问题"的回答方式（自信 vs 闪烁、具体 vs 含糊）
- 新提到的风险因素或机会
- 资本配置计划变化（buyback、dividend、M&A、capex）

#### Layer 5: Market Reaction（市场反应层）

- 财报发布后 24 小时股价反应
- 成交量变化（vs 20 日均量）
- 分析师评级和目标价调整（多少 upgrade / downgrade）
- 期权 IV（隐含波动率）变化

#### Layer 6: Trend Analysis（趋势层）

对比过去 4-8 个季度的数据，识别：

- 营收增长率趋势（加速 / 减速 / 拐点）
- 利润率扩张/收缩节奏
- 客户获取成本、留存率等 SaaS/订阅指标趋势
- 库存周转、应收账款天数（识别需求是否真实）

---

### Phase 3: Chart Generation（1-2 小时）

创建 8-12 张图表，聚焦 quarterly trends 和 "what's new"：

**必含的核心图表（前 5 张）：**

1. **Quarterly Revenue Progression** — 过去 8 季度营收趋势（柱状图 + 同比增长率折线）
2. **Quarterly EPS Progression** — GAAP vs Non-GAAP EPS 对比
3. **Margin Trends** — 毛利率 / 营业利润率 / 净利率 过去 8 季度
4. **Beat/Miss Summary** — 本季实际 vs 预期 多指标对比
5. **Guidance Revision** — 老 guidance vs 新 guidance 对比

**根据公司类型补充（选 3-7 张）：**

- Revenue by Segment（饼图 + 增长率柱图）
- Revenue by Geography
- Key Operating Metrics（如 SaaS 公司的 ARR、Net Retention）
- Free Cash Flow Trajectory
- Valuation Comparison（vs 同业 / 历史均值）
- Estimate Revisions（卖方分析师上调 vs 下调比例）

**用 Python 生成图表（matplotlib + seaborn）：**
- 颜色规范：蓝色 = 历史 / 实际，绿色 = beat / 上调，红色 = miss / 下调
- 添加数据标签和来源注释
- 输出 PNG 用于嵌入 DOCX

---

### Phase 4: Report Creation（2-3 小时）

#### 8-12 页 DOCX 标准结构

| 页码 | 内容 | 字数 |
|------|------|------|
| **Page 1** | Executive Summary（评级 + 目标价 + 关键 takeaways）| 400-500 |
| **Pages 2-3** | Detailed Results Analysis | 800-1,000 |
| **Pages 4-5** | Key Metrics & Guidance | 700-900 |
| **Pages 6-7** | Updated Investment Thesis | 700-900 |
| **Pages 8-10** | Valuation & Updated Estimates | 700-900 |
| **Pages 11-12** | Appendix（可选）| 300-500 |

#### Page 1 标准模板

```markdown
# [Company] — Q[X] FY[Y] Earnings Update

**Date:** [Today's Date]
**Author:** Stock Analysis Agent
**Rating Change:** [Maintain / Upgrade / Downgrade]
**Previous Rating:** [Bullish / Neutral / Bearish] → **New Rating:** [...]
**Price Target Change:** $XXX → $YYY ([X%] revision)

## Headline Summary
- One-sentence verdict (Beat/Miss + thesis impact)
- Top 3 takeaways

## Key Numbers Table
[Layer 1 的标准表格放这里]

## What's New This Quarter
- 3-5 bullet points 突出"真正的新信息"
```

#### Updated Estimates 表（必须包含的"新旧对比"）

```markdown
| Metric | Old Estimate (Prior Quarter) | New Estimate (This Quarter) | Change | Driver |
|--------|------------------------------|----------------------------|--------|--------|
| FY Revenue | $X.XB | $Y.YB | +/-X% | [reason] |
| FY EPS | $X.XX | $Y.YY | +/-X% | [reason] |
| FY FCF | $X.XB | $Y.YB | +/-X% | [reason] |
| 12-mo Price Target | $XXX | $YYY | +/-X% | [reason] |
```

#### Sources & References 章节模板（必含）

```markdown
## SOURCES & REFERENCES

### Earnings Materials (Q[X] FY[Y]):

- **Earnings Release** ([Date])
  [Hyperlink to: https://investor.company.com/news/qX-fyY-earnings]

- **Form 10-Q** (Filed [Date])
  [Hyperlink to: https://www.sec.gov/cgi-bin/viewer?accession=...]

- **Earnings Call Transcript** ([Date])
  [Hyperlink to: https://seekingalpha.com/article/...]

- **Investor Presentation** ([Date])
  [Hyperlink to: https://investor.company.com/presentations/qX-fyY.pdf]

- **Consensus Estimates Source:** [Bloomberg / Yahoo Finance / 其他]
  Pulled on [Date]

- **Prior Guidance Source:** Q[X-1] FY[Y] Earnings Release ([Date])
  [Hyperlink to: ...]

### Data Verification:
- [ ] All numbers cross-checked against primary source (10-Q / 10-K)
- [ ] Beat/miss calculated using verifiable consensus
- [ ] Guidance changes verified against prior quarter materials
- [ ] All URLs are clickable hyperlinks in DOCX
```

---

### Phase 5: Quality Check & Delivery（30 分钟）

#### 数据准确性核查清单

- [ ] 每个数字都能追溯到 SEC filing 或 IR 公告
- [ ] GAAP 和 Non-GAAP 明确区分标注
- [ ] Beat/miss 用同一 consensus 源
- [ ] 所有 hyperlink 在 DOCX 里可点击
- [ ] Sources 章节列出所有引用材料

#### Red Flags 复核清单 ⚠️

财报数据出现以下情况要在报告中明确警示：

- [ ] 营收勉强达标但毛利率大幅下滑（"牺牲利润保营收"）
- [ ] 应收账款增速 > 营收增速（可能塞渠道）
- [ ] 库存增速 > 营收增速（需求疲软前兆）
- [ ] 一次性项目占调整后利润比例 > 15%
- [ ] 管理层频繁变更财务披露口径
- [ ] 股权激励费用（SBC）占营收比例持续上升
- [ ] 自由现金流和净利润长期背离

#### Green Flags 加分清单 ✅

- [ ] 营收和现金流同步增长，现金流增速更快
- [ ] Guidance 持续上调（raise-and-beat 模式）
- [ ] 毛利率连续扩张
- [ ] 客户集中度下降（top 10 customers 占比降低）
- [ ] 回购在低位执行
- [ ] 内部人员（insider）在财报前后增持

---

## Output File Specification

### Primary Deliverable: DOCX Report

**File Name 规范：**
```
[Company]_Q[Quarter]_[Year]_Earnings_Update_[YYYY-MM-DD].docx
```

**示例：**
- `Nike_Q2_FY24_Earnings_Update_2026-05-15.docx`
- `NVIDIA_Q1_FY27_Earnings_Update_2026-05-15.docx`
- `ASML_Q1_FY26_Earnings_Update_2026-05-15.docx`

**保存位置：**
```
reports/earnings/[Company]_Q[X]_[Year]_Earnings_Update_[Date].docx
```

### Companion Deliverables（可选但推荐）

- **Markdown 备份**：同名 .md 文件保存到 reports/，便于 grep 和版本对比
- **图表 PNG**：所有 8-12 张图表单独保存到 reports/earnings/charts/[Company]_Q[X]/
- **数据 CSV**：本季关键数据保存为 CSV，便于纳入 portfolio.py 的分析

---

## Integration with Other Agents

本 skill 被 **多个 agent 复用**，行为略有差异：

### 被 analyze.py 调用
- 完整 5 Phase 工作流
- 生成完整 DOCX
- 集成到主报告的 Phase 2.5

### 被 batch.py 调用
- 简化版：仅 Phase 1-2-5（跳过 Chart Generation 和详细 DOCX）
- 输出精简的 2-3 页 Markdown 摘要
- 重点突出 beat/miss 和 guidance 变化

### 被 portfolio.py 调用（财报季模式）
- 对组合中每只持仓做 30 秒级别的"earnings health check"
- 输出"哪些持仓的 thesis 受到冲击"列表
- 不生成完整 DOCX，只生成 Action Items

### 被 compare.py 调用
- 对比 2-3 只股票同季度财报
- 标准化 beat/miss 表格
- 识别哪只在加速、哪只在放缓

---

## Value Investor's Additional Lens（你独有的视角）

机构分析师只看数字，价值投资者需要多看一层。每份 earnings update **必须额外回答以下 5 个问题**：

### 1. Buffett's Test — 生意本质是否变化？

- 本季数据是否改变了"这是好生意"的判断？
- 护城河是变深还是变浅？
- 管理层资本配置决策是否理性？

### 2. Marks's Test — 市场情绪是否过激？

- 财报后股价反应是否过度（无论涨跌）？
- 是机会还是陷阱？
- 当前估值相对预期是否对称？

### 3. Druckenmiller's Test — 趋势是否仍在？

- 关键驱动指标的方向是否改变？
- 宏观顺风/逆风是加强还是减弱？
- 这季 guidance 是趋势加速的信号还是减速的信号？

### 4. Taleb's Test — 脆弱性是否升高？

- 本季新出现什么尾部风险？
- 现金流的"抗冲击"能力如何？
- 是否对单一客户/产品/地区依赖加深？

### 5. Picks-and-Shovels Test（卖铲人视角）

- 如果这家是 picks-and-shovels 公司，它的"卖铲子"地位是否稳固？
- 如果这家是终端公司，它面对的"卖铲子"供应商是否有定价权变化？
- 在公司所属赛道里，本季数据告诉我们"谁更值得买"？

---

## Earnings-Driven Rating

报告末尾必须给出明确的 Earnings-Driven Rating：

| Rating | 含义 | Action 暗示 |
|--------|------|------------|
| **Strongly Bullish** | 财报全面超预期 + guidance 上调 + 价值投资框架确认 | 加仓 |
| **Bullish** | 大部分指标向好，但有 1-2 个值得关注的疑虑 | 持有 / 小幅加仓 |
| **Neutral** | Mixed — 有 beat 有 miss，thesis 不变 | 持有 |
| **Cautious** | 多个 red flags，thesis 受到挑战 | 减仓 / 设观察期 |
| **Bearish** | Guidance 大幅下调 + 多个结构性问题 | 大幅减仓 / 清仓 |

**Rating 必须配套 "下一步监控指标"** — 下季度看到什么信号会升级 / 降级 rating。

---

## Critical Rules（铁律）

1. **数据来源优先级**
   - 第一档：公司官方 IR / 10-Q / 10-K
   - 第二档：Earnings call transcript（Seeking Alpha 等）
   - 第三档：聚合数据源（yfinance / Yahoo Finance）— **仅用作交叉验证**
   - 禁止：财经媒体的"二手解读"作为唯一来源

2. **GAAP vs Non-GAAP**
   - 永远明确标注哪种口径
   - 重点关注两者差异的"质量"（一次性 vs 经常性）
   - 不要被"调整后"数据美化

3. **Guidance 比 actual 重要**
   - 一段"管理层评论 guidance 变化"的分析比一页详细数字更有价值
   - 关注 management 语气变化，不只是数字变化

4. **不要被一次性项目误导**
   - 出售资产、税收返还、保险理赔等都要在分析中"剔除"
   - 报告中明确列出"adjusted for one-time items"的版本

5. **永远先 web search 再分析**
   - 训练数据可能过时
   - Pre-flight check 4 步是强制性的，跳过会导致整份报告作废

6. **每份报告都要有 Hyperlink 化的 Sources**
   - 不只是文字引用，而是 DOCX 中可点击的链接
   - 这是机构级 vs 业余级的关键差异

---

## Common Mistakes to Avoid

❌ 使用训练数据中的"上季度"数据当成"本季度"
❌ 不区分 GAAP 和 Non-GAAP，只用对公司有利的版本
❌ 把回购拉高的 EPS "beat" 当成基本面利好
❌ 忽略 guidance，只看本季实际数字
❌ 不验证 Earnings call transcript 是否最新版本
❌ DOCX 报告里的 URL 是纯文本，不是 hyperlink
❌ 把财报后股价反应当作"市场判断 = 正确"
❌ 跳过 Red Flags 检查清单
❌ 不在报告末尾给出明确的 Rating 和 Action

---

## File Output Summary

| 输出文件 | 路径 | 用途 |
|---------|------|------|
| DOCX 报告 | `reports/earnings/[Company]_Q[X]_[Y]_Earnings_Update_[Date].docx` | 主交付物 |
| Markdown 备份 | `reports/earnings/[Company]_Q[X]_[Y]_Earnings_Update_[Date].md` | 版本对比、grep |
| 图表 PNG | `reports/earnings/charts/[Company]_Q[X]/` | 嵌入到 DOCX |
| 数据 CSV | `reports/earnings/data/[Company]_Q[X]_data.csv` | 供 portfolio.py 调用 |

---

## Version History

- **v2.0** (2026-05-15)：融合 Anthropic 官方 equity-research/earnings-analysis 方法论，加入 5-Phase workflow、8-12 页 DOCX 结构、Sources hyperlink 模板、Updated Estimates 新旧对比表、Pre-flight check、5 大师 lens
- **v1.0** (初版)：基础 6-Layer 分析框架
