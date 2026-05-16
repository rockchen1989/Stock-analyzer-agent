# DCF Valuation & Financial Modeling

> 基于 Anthropic 官方 financial-services 的 dcf-model + creating-financial-models 方法论
> 集成价值投资 + Margin of Safety + 大师视角

## When to use this skill

此 skill 在以下情况自动激活：

- 用户明确请求："DCF", "intrinsic value", "估值", "内在价值", "discounted cash flow"
- 用户问 "fair value of XX", "XX 值多少钱", "XX 的合理价格"
- 在 analyze.py 的 Phase 3 (Valuation) 阶段，对核心持仓做深度估值
- 在 compare.py 中需要比较两只股票的内在价值
- 在 portfolio.py 中评估某持仓的"估值合理性"
- 用户在评估买入决策时希望看到"基于现金流的"估值（而非倍数估值）

## When NOT to use this skill

- 早期成长股（FCF 为负且短期不转正）→ 用 P/S 或其他方法
- 银行 / 保险 / REITs → 用专用的 DDM / NAV / FFO 方法（这个 skill 不适用）
- 周期性大宗（油气 / 矿业）→ 用 NAV 方法或 mid-cycle EBITDA
- 用户只要"一个数字" → 提示用户 DCF 是范围而非点估计

---

## Core Output Specification

| 特征 | 规格 |
|------|------|
| **主交付物** | XLSX 文件（含 live formulas，不是死值）|
| **报告页数** | 配套 Markdown 报告 4-8 页 |
| **预测期** | 通常 5-10 年（成熟公司 5 年、成长公司 10 年）|
| **敏感性分析** | 必含 2-3 维度（WACC × Terminal Growth × Margin）|
| **场景** | 必含 Bull / Base / Bear 三场景 |
| **蒙特卡洛** | 可选（推荐对核心持仓使用）|
| **颜色规范** | 蓝色=输入 / 黑色=公式 / 绿色=跨表引用 |

---

## Pre-flight Check（必做）

🚨 **DCF 对输入极度敏感，开始前必须验证数据**

```
Step 1: 确认今天的日期
Step 2: 获取最新 4 季度财务数据（10-Q / 10-K）
Step 3: 拉取当前 risk-free rate（10Y Treasury）
Step 4: 验证股票 Beta（最少 2 个独立数据源交叉验证）
Step 5: 确认股本数（diluted shares outstanding，最新值）
Step 6: 获取分析师 consensus（用作合理性检查的 sanity check）
```

如果关键数据缺失或不一致 → 暂停 DCF，先用 sector-comparison 做相对估值。

---

## DCF Workflow（6 个 Phase）

### Phase 1: Historical Data Foundation（30-45 分钟）

**目的**：DCF 的 future 必须 anchored 在过去的 reality。

#### 1A. Pull 历史财务数据（用 yfinance + 官方 10-K 交叉验证）

至少 5 年的：
- Revenue
- Operating Margin
- Capital Expenditure
- Working Capital changes
- Depreciation & Amortization
- Tax Rate
- Diluted Shares Outstanding

#### 1B. 计算关键比率的历史值

| 比率 | 过去 5 年均值 | 趋势 | 注释 |
|------|--------------|------|------|
| Revenue Growth | | 加速/减速/稳定 | |
| Operating Margin | | 扩张/压缩/稳定 | |
| FCF Margin | | | |
| Capex / Revenue | | | |
| Working Capital / Revenue | | | |
| ROIC | | | 资本回报趋势 |
| ROE | | | |

#### 1C. 历史质量检查 ⚠️

- 过去的 FCF 是否稳定？还是大起大落？
- 营业利润率波动率有多大？
- 是否有重大的一次性项目需要剔除？

**如果历史数据本身就 messy → DCF 的预测精度会很低，需要用更宽的敏感性区间。**

---

### Phase 2: WACC Calculation（30 分钟）⭐ 核心

WACC 的精度直接决定 DCF 的精度。**不要用书本上的简化公式，要用现代版本**。

#### 2A. 计算 Cost of Equity (Ke) — CAPM 模型

```
Ke = Rf + β × ERP + Country Risk Premium (如适用)
```

| 输入 | 数据源 | 当前典型值（2026 Q2）|
|------|--------|---------------------|
| **Rf** (Risk-free rate) | 10Y US Treasury | 用 WebSearch 取最新值 |
| **β** (Beta) | yfinance / Bloomberg / 自己回归 | 5 年月度回归 vs SPY |
| **ERP** (Equity Risk Premium) | Damodaran 当年数据 | ~5-6% (2026 历史均值) |
| **CRP** (Country Risk Premium) | Damodaran | 美股=0, 欧股小幅, 港股/A股较高 |

**关键提示：**
- Beta 不要用 yfinance 默认值（只回归 36 个月），应自己用 5 年月度数据回归
- Rf 用 spot rate，不要用历史均值
- ERP 用 Damodaran 的最新发布（每年 1 月和 7 月更新）
- 对于 ADR / 非美股，需要加 Country Risk Premium

#### 2B. 计算 Cost of Debt (Kd)

```
Kd = (Interest Expense / Total Debt) × (1 - Tax Rate)
```

或更精确的：用公司发行债券的 YTM（从 FINRA / Bloomberg 查）。

**如果公司无 debt 或债务可忽略：**
- 跳过 Kd 计算
- WACC = Ke

#### 2C. 计算 WACC

```
WACC = (E/V) × Ke + (D/V) × Kd × (1 - Tax Rate)

其中：
- E = Market Cap
- D = Total Debt (book value 通常可用)
- V = E + D
- Tax Rate = 用 effective tax rate 过去 3 年均值（通常 21-25%）
```

**Sanity Check：**
- 大盘蓝筹 WACC 通常 7-9%
- 高质量成长股 WACC 通常 9-11%
- 小盘 / 高风险 WACC 通常 11-15%
- 如果计算出 < 7% 或 > 16% → 重新检查输入

#### 2D. 三档 WACC 用于敏感性分析

```
Bear WACC = Base WACC + 100bp
Base WACC = 计算值
Bull WACC = Base WACC - 100bp
```

---

### Phase 3: Free Cash Flow Projection（1-1.5 小时）

预测期：**5 年（成熟公司）或 10 年（高增长公司）**

#### 3A. 预测各项的标准方法

| 项目 | 预测方法 |
|------|---------|
| **Revenue** | 三场景：top-down (TAM × market share) + bottom-up (segment-by-segment) |
| **Operating Margin** | 历史均值为基础，根据规模效应/竞争压力调整 |
| **EBIT** | Revenue × Operating Margin |
| **Tax** | EBIT × Effective Tax Rate（用过去 3 年均值）|
| **NOPAT** | EBIT × (1 - Tax Rate) |
| **D&A** | 占 Revenue 百分比，参考历史 |
| **Capex** | 占 Revenue 百分比，参考历史 + 公司 guidance |
| **ΔWorking Capital** | (Working Capital / Revenue) × ΔRevenue |
| **FCF** | NOPAT + D&A - Capex - ΔWC |

#### 3B. 三场景（Bull / Base / Bear）

**对每年的每个驱动因子，设定三个值：**

| Driver | Bear | Base | Bull |
|--------|------|------|------|
| Revenue Growth Y1 | | | |
| Revenue Growth Y2-5 | | | |
| Operating Margin Terminal | | | |
| Capex / Revenue | | | |

**场景设置的"价值投资者纪律"：**
- **Base case ≠ analyst consensus**，应基于自己对生意本质的判断
- Bear case 必须考虑 "what if the thesis breaks"（thesis 失败的具体情形）
- Bull case 不要"幻想式乐观"，应基于明确的 catalyst

#### 3C. FCF 投影表格（Excel 主表）

```
              Year 1  Year 2  Year 3  Year 4  Year 5  Terminal
Revenue       [输入]  [公式]  [公式]  [公式]  [公式]
× Op Margin   [输入]  [输入]  [输入]  [输入]  [输入]
= EBIT        [公式]  [公式]  [公式]  [公式]  [公式]
× (1-Tax)     [输入]  [输入]  [输入]  [输入]  [输入]
= NOPAT       [公式]  [公式]  [公式]  [公式]  [公式]
+ D&A         [公式]  [公式]  [公式]  [公式]  [公式]
- Capex       [公式]  [公式]  [公式]  [公式]  [公式]
- ΔWC         [公式]  [公式]  [公式]  [公式]  [公式]
= FCF         [公式]  [公式]  [公式]  [公式]  [公式]
```

---

### Phase 4: Terminal Value（30 分钟）⭐ DCF 的"半壁江山"

Terminal Value 通常占总企业价值的 60-80%，**它的设定错误会让整个 DCF 失真**。

必须计算**两种方法**并取均值或区间：

#### 方法 1: 永续增长法（Gordon Growth Model）

```
Terminal Value = FCF(Year N+1) / (WACC - g)

其中：
- g = 永续增长率
- 必须满足 g < WACC（否则数学上不成立）
```

**g 的设定纪律：**
- **绝不超过长期 GDP 增长率**（美国 2-3%, 欧洲 1-2%, 全球 2.5%）
- 一般取 2-2.5% 是合理的
- 对成熟行业可取 1.5-2%
- 对衰退行业可取 0-1%
- 永远不要超过 3.5% — 这是数学陷阱（隐含公司将主导经济）

#### 方法 2: Exit Multiple 法

```
Terminal Value = EBITDA(Year N) × Exit Multiple
```

**Exit Multiple 的设定方法：**
- 用当前同业 EV/EBITDA 中位数
- 参考公司过去 5-10 年 EV/EBITDA 历史均值
- 取两者较低值（保守原则）
- 对成熟公司用 8-12x，对成长公司用 12-18x

#### 方法 3: 二者交叉验证

```
| 方法 | Terminal Value | Implied Multiple | Implied Growth |
|------|---------------|-----------------|----------------|
| Gordon Growth | $X.X B | (反算 EV/EBITDA) | (输入的 g) |
| Exit Multiple | $Y.Y B | (输入的倍数) | (反算 g) |
| 二者差异 | X% |
```

**如果二者差异 > 30% → 至少一个假设不合理，需要重新审视**

---

### Phase 5: Enterprise Value → Equity Value → Price per Share（15 分钟）

#### 5A. 折现 FCF 到 PV

```
Enterprise Value = Σ [FCF(t) / (1+WACC)^t] + Terminal Value / (1+WACC)^N
```

#### 5B. 从 EV 到 Equity Value

```
Equity Value = Enterprise Value
              - Total Debt
              + Cash & Marketable Securities
              - Minority Interest (如有)
              - Preferred Equity (如有)
              + Investments in Associates (如有)
```

#### 5C. Price per Share

```
Implied Price per Share = Equity Value / Diluted Shares Outstanding
```

**使用 diluted shares，不是 basic shares**（因为股权激励会稀释）

#### 5D. 与当前价对比

```
Current Price: $XXX
Bear Case Implied: $YYY  (Upside/Downside: -X%)
Base Case Implied: $ZZZ  (Upside/Downside: +X%)
Bull Case Implied: $WWW  (Upside/Downside: +Y%)

Margin of Safety (Base):  (Base Case - Current Price) / Base Case
```

**价值投资者纪律：**
- **Margin of Safety 至少 25-30%** 才考虑买入
- Buffett 说："如果你需要计算器算 4 位小数才能判断便宜，那它就不便宜"
- 如果 Base case implied 价格 ≈ current price，不要为了 buy 而 buy

---

### Phase 6: Sensitivity Analysis & Monte Carlo（30-60 分钟）

#### 6A. 二维敏感性表（必含）

WACC × Terminal Growth 的隐含价格表：

```
              Terminal Growth Rate
              1.5%    2.0%    2.5%    3.0%    3.5%
WACC
6%           $XXX    $XXX    $XXX    $XXX    $XXX
7%           $XXX    $XXX    $XXX    $XXX    $XXX
8%           $XXX    $XXX    $XXX    $XXX    $XXX  ← Base
9%           $XXX    $XXX    $XXX    $XXX    $XXX
10%          $XXX    $XXX    $XXX    $XXX    $XXX
```

#### 6B. 另一个二维表

Revenue Growth × Operating Margin 的隐含价格表（结构同上）

#### 6C. Tornado Chart（必做）

识别**哪个驱动因子对估值影响最大**：

```
                ↑ -20% | Base | +20% ↑
Terminal Growth ←─────|██████|─────→
WACC            ←─────|██████|─────→
Rev Growth Y1-5 ←─────|██████|─────→
Operating Margin←─────|██████|─────→
Capex/Revenue   ←─────|██████|─────→
Tax Rate        ←─────|██████|─────→
```

**Tornado 揭示的核心信息：**
- 最长的那个 bar = 估值最敏感的因子
- 这就是你**真正需要关注的关键变量**
- 该变量的 monitoring 应该列入"投资逻辑监控指标"

#### 6D. Monte Carlo Simulation（推荐用于核心持仓）

```python
import numpy as np

# 对每个不确定变量设定分布
revenue_growth_dist = np.random.triangular(left=0.05, mode=0.10, right=0.15, size=10000)
operating_margin_dist = np.random.normal(loc=0.25, scale=0.03, size=10000)
wacc_dist = np.random.normal(loc=0.08, scale=0.01, size=10000)
terminal_growth_dist = np.random.uniform(low=0.015, high=0.025, size=10000)

# 跑 10,000 次模拟
implied_prices = []
for i in range(10000):
    # ... DCF 计算 ...
    implied_prices.append(price_per_share)

# 统计输出
mean_price = np.mean(implied_prices)
median_price = np.median(implied_prices)
p10 = np.percentile(implied_prices, 10)
p90 = np.percentile(implied_prices, 90)
prob_above_current = np.mean(np.array(implied_prices) > current_price)
```

**Monte Carlo 关键输出：**

| 指标 | 值 | 解读 |
|------|---|------|
| Mean Implied Price | $XXX | 均值 |
| Median Implied Price | $YYY | 中位数 |
| 10th Percentile | $ZZZ | 悲观情景 |
| 90th Percentile | $WWW | 乐观情景 |
| **Prob(Implied > Current)** | X% | 看涨概率（重要！）|
| Standard Deviation | $XX | 价格分布的离散度 |

**决策应用：**
- **Prob(Implied > Current) > 70%** → 大概率被低估，可买入
- **Prob(Implied > Current) 50-70%** → 边缘机会，需要更多 margin of safety
- **Prob(Implied > Current) < 50%** → 大概率被高估，不要买

---

## Output File Specification

### Primary Deliverable: XLSX File

**File Name 规范：**
```
[Company]_DCF_Model_[YYYY-MM-DD].xlsx
```

**示例：**
- `NVIDIA_DCF_Model_2026-05-15.xlsx`
- `ASML_DCF_Model_2026-05-15.xlsx`

**保存位置：**
```
reports/dcf/[Company]_DCF_Model_[Date].xlsx
```

**XLSX 文件标准 Sheet 结构：**

| Sheet 名 | 内容 |
|---------|------|
| **1. Summary** | 三场景价格、当前价、Margin of Safety、决策建议 |
| **2. Assumptions** | 所有输入参数（蓝色单元格）|
| **3. Historicals** | 过去 5-10 年财务数据 |
| **4. Projections** | 5-10 年 FCF 预测 |
| **5. WACC** | WACC 计算明细 |
| **6. Terminal Value** | 两种方法对比 |
| **7. Valuation** | EV → Equity Value → Price |
| **8. Sensitivity** | 敏感性分析（2D 表 + Tornado）|
| **9. Monte Carlo** | 模拟结果分布（可选）|
| **10. Charts** | 关键图表 |
| **11. Sources** | 数据来源、引用链接 |

**颜色规范（机构标准）：**
- 🔵 蓝色字体 = 硬编码输入（assumptions）
- ⚫ 黑色字体 = 公式计算结果
- 🟢 绿色字体 = 跨 Sheet 引用
- 🔴 红色字体 = 警示项（违反 sanity check）

### Companion Deliverable: Markdown Report

**File Name:**
```
[Company]_DCF_Report_[YYYY-MM-DD].md
```

**保存位置：**
```
reports/dcf/[Company]_DCF_Report_[Date].md
```

**Markdown 报告结构（4-8 页）：**

1. Executive Summary（含三场景目标价 + 决策建议）
2. Investment Thesis 简述
3. 核心假设清单（含合理性论证）
4. WACC 推导
5. FCF 投影逻辑
6. Terminal Value 两种方法对比
7. 敏感性分析关键发现
8. Monte Carlo 结果（如适用）
9. 与当前价对比、Margin of Safety、买入建议
10. 监控指标清单（estimate 推翻的触发条件）
11. Sources & References（hyperlink 化）

---

## Value Investor's Discipline（你独有的纪律）

DCF 是数学，价值投资是判断。一份合格的 DCF 报告必须额外回答这些问题：

### 1. Buffett's Test — DCF 算的是不是"好生意"？

- 这家公司的 ROIC 持续高于 WACC 吗？（如果不是，FCF 增长就是"幻觉"）
- 它的 FCF 是否可持续？还是依赖一次性优势？
- 在 10 年后，这家公司还存在吗？还在赚钱吗？

### 2. Margin of Safety Test

- 我的 Base case 是不是已经隐含了乐观假设？
- 真正的 Margin of Safety 应该用 Bear case vs Current Price 算
- Bear case 是否真的 "Bear"？还是只是 "Slightly less Bullish"?

### 3. 反方观点（Devil's Advocate）

在 DCF 完成后，主动列出：
- 我的假设里**最脆弱**的是哪 3 个？
- 如果错了，下行风险有多大？
- 是否有"我看不到"的尾部风险？

### 4. Sanity Check vs Reality

- Implied price 是否远超公司历史最高 P/E?
- Implied growth 是否要求公司 GDP 多倍速增长？
- Implied margin 是否要求公司利润率永远扩张？

**如果 DCF 的 base case 价格 = 历史最高 + 50%，那不是 DCF 算出来的，是你的假设算出来的。**

### 5. Picks-and-Shovels Lens

- 这家公司如果是 picks-and-shovels，它对终端胜负的"独立性"如何？
- 如果终端市场涨 10x，这家公司涨多少？(beta to industry)
- 如果终端市场跌 50%，这家公司跌多少？(下行 beta)

---

## Critical Rules（铁律）

1. **DCF 是估值范围，不是点估计**
   - 永远输出三场景 + 敏感性分析
   - 拒绝任何 "DCF 给出 $XXX" 的单点说法

2. **Terminal Value 用两种方法交叉验证**
   - 单方法的 Terminal Value 是高风险的
   - 两种方法差异 > 30% → 假设有问题

3. **g 不超过长期 GDP 增长**
   - 这是数学纪律，不是判断
   - 例外：对短期高速增长公司，可设两阶段（高速 → 永续 GDP）

4. **WACC 不要"舒服化"**
   - 不要为了让 DCF 给出"漂亮数字"而降低 WACC
   - WACC 反映的是真实的资金成本和风险

5. **Capex 不要被"轻资产"幻觉欺骗**
   - 真正的 capex 包括 R&D capitalization、acquisitions、SBC
   - 软件公司也有 capex，只是形式不同

6. **保留 Margin of Safety**
   - Base case ≠ buy signal
   - Base case - 25-30% = 你的真正买入价

7. **每个数字都要追溯到来源**
   - Historical：10-K / 10-Q（带 URL）
   - Future：基于哪个 driver、为什么这样选
   - Rf, β, ERP：注明数据日期和来源

8. **DCF 不能用于早期成长股**
   - 早期成长股 FCF 为负 → DCF 完全失真
   - 用 P/S, EV/Sales 或更简单方法
   - 这种情况下本 skill 应明确警告并切换方法

---

## Common Mistakes to Avoid

❌ 用 yfinance 默认 Beta（只回归 36 个月）
❌ Terminal Growth 设到 4-5%（数学上不可持续）
❌ Discount Rate 用"我希望的回报率"代替 WACC
❌ 用 GAAP EPS 代替 FCF 做投影（忽略 SBC、Capex）
❌ 忽略 Working Capital 变化（对成长公司影响巨大）
❌ Operating Margin 永久扩张（违反 mean reversion）
❌ 不做敏感性分析，单点估计
❌ 把 DCF base case 当成 "should buy now"（忘了 Margin of Safety）
❌ 用 DCF 估早期成长股 / 周期性股票 / 银行
❌ 不交叉验证两种 Terminal Value 方法
❌ Excel 单元格用死值，不用公式（无法调整假设）
❌ 报告里没有 Sources & References hyperlink

---

## Integration with Other Agents

### 被 analyze.py 调用
- 作为 Phase 3 (Valuation) 的"深度版本"
- 完整 6 Phase 执行
- 输出 XLSX + Markdown 双交付

### 被 compare.py 调用
- 对 2-3 只股票分别做简化 DCF
- 重点对比 Margin of Safety 大小
- 不需要完整 XLSX，输出对比 Markdown 表格

### 被 portfolio.py 调用
- 对组合中前 10 大持仓做"DCF 健康度评分"
- 识别哪些持仓的当前价 > Bear case（潜在高估）
- 识别哪些持仓的当前价 < Base case × 0.7（潜在机会）

### 被 screener.py 调用（Mode C 多因子）
- 简化版 DCF：只算 base case，作为 Value Score 的"绝对估值"维度
- 与相对估值（P/E / EV/EBITDA）配合使用

---

## Quality Checklist（交付前必查）

### 数据完整性
- [ ] 5+ 年历史数据完整
- [ ] WACC 输入全部来源标注
- [ ] Diluted shares 用最新值
- [ ] Net Debt 用最新 balance sheet

### 模型完整性
- [ ] 5-10 年 FCF 投影完成
- [ ] 三场景（Bull/Base/Bear）都填了
- [ ] Terminal Value 两种方法都算了
- [ ] 二维敏感性表至少 2 张
- [ ] Tornado chart 完成

### 输出完整性
- [ ] XLSX 文件 11 个 Sheet 齐全
- [ ] 蓝/黑/绿颜色规范执行
- [ ] Markdown 报告 4-8 页
- [ ] Sources hyperlink 化

### 价值投资 lens
- [ ] Margin of Safety 明确计算
- [ ] 5 个 Buffett/Marks/Druckenmiller/Taleb/Picks-and-shovels 测试通过
- [ ] Tornado 揭示的"关键监控指标"已列出
- [ ] Bear case 是真正的 Bear（不是 "Less Bull"）

### Sanity Check
- [ ] Implied P/E 不超过历史均值 × 2
- [ ] g 不超过长期 GDP
- [ ] WACC 在 7-15% 合理区间
- [ ] Terminal Value 占 EV 不超过 80%
- [ ] 与卖方 consensus 价的偏差 < 30%（如偏差大，明确解释为什么自己对而 sell-side 错）

---

## Version History

- **v1.0** (2026-05-15)：初版，融合 Anthropic 官方 dcf-model + creating-financial-models 方法论
