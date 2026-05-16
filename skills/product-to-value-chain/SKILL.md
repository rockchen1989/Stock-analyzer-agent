# Product-to-Value-Chain Reverse Mapping

> 从热门产品/技术出发，反推整条产业链与价值链，识别投资机会
> 达到专业研报水平（IBD / 卖方 thematic research 风格）

## When to use this skill

此 skill 在以下情况自动激活：

- 用户提到具体产品/技术名："Tesla Optimus", "ChatGPT", "Apple Vision Pro", "Nvidia Blackwell", "Boston Dynamics Atlas"
- 用户问"XX 产品的产业链", "XX 概念股", "谁是 XX 的供应商"
- 用户问"热点", "主题投资", "thematic investment"
- 调用 screener.py 的 `product` 模式

## When NOT to use this skill

- 用户只问"这个产品好不好用" → 这是产品评测，不是投资
- 用户已经指定了股票 → 直接用 sector-comparison
- 产品太新（< 6 个月）尚无可识别供应商 → 输出"产业链尚不清晰"警示

## Core Philosophy

> "卖给淘金者铲子的人，比淘金者更稳赚。"
> 一个产品的火爆 ≠ 这个产品的制造商最值得投资。

**反推原则：**
- 终端产品的胜负不可预测，但产业链的需求是确定的
- 越接近上游、越稀缺、越独家的环节，越值得投资
- Picks-and-shovels 优于纯粹押注终端品牌

## Output Specification

| 特征 | 规格 |
|------|------|
| **报告页数** | 15-25 页 Markdown（专业研报水平）|
| **图表** | 必含 1-2 张产业链图（ASCII / Mermaid）|
| **候选标的** | 8-15 只，按上下游分类 |
| **优先级排序** | 强烈推荐 (Top 3) / 关注 (Top 4-8) / 观察 (Top 9-15) |
| **DCF Quick Hit** | 对 Top 3 候选调用 dcf_builder.py |

---

## 6-Phase Workflow

### Phase 1: Product Decomposition（产品技术解构）

**目的**：把"产品"拆成"技术堆栈 + 物料清单 + 服务依赖"。

#### 1A. 5 层技术堆栈分解

| 层级 | 示例 (Tesla Optimus) | 示例 (ChatGPT) | 示例 (Apple Vision Pro) |
|------|---------------------|----------------|------------------------|
| **硬件** | 电机 / 减速器 / 传感器 / 电池 | GPU / 服务器 / 网络 / 存储 | 显示屏 / 传感器 / SoC |
| **核心组件** | Actuator / Force Sensor / IMU | H100/B200 / HBM / NVLink | Micro-OLED / 摄像头 / M2/R1 |
| **原材料** | 稀土永磁 / 铝合金 / 钢材 | 硅晶圆 / 化学品 / 关键矿物 | 镧系金属 / 玻璃 / 锂电池 |
| **能源** | 锂电池 | 电力（数据中心耗电）| 锂电池 |
| **软件** | 操作系统 / Vision / Motion Planning | LLM 训练框架 / 推理引擎 | visionOS / 应用生态 |
| **服务** | 充电 / 维修 / OTA | 数据 / 训练算力 / 网络带宽 | App Store / iCloud |

#### 1B. 物料清单（BOM）逆向工程

通过 WebSearch + 行业研报（teardown 报告、10-K、新闻），识别：
- **关键供应商**（已公开报道的）
- **替代供应商**（同等技术能力的）
- **关键瓶颈**（产能受限的环节）

#### 1C. 服务与基础设施依赖

产品运行需要的"看不见的"基础设施：
- 制造环节（代工厂 / 设备 / EMS）
- 物流（特种运输 / 冷链 / 危化品）
- 服务（售后 / 维护 / 升级）
- 监管 / 认证（FDA / FCC / CE / 出口管制）

#### 1D. 输出产品技术档案

```markdown
## Product Technical Profile: [Product Name]

### Layer 1: Final Assembly
- 制造商: ...
- 上市时间: ...
- 关键技术差异: ...

### Layer 2: Core Components
| 组件 | 占成本% | 主要供应商 | 替代供应商 | 议价能力 |
|------|--------|----------|----------|---------|
| ... | ... | ... | ... | ... |

### Layer 3: Raw Materials / Inputs
...

### Layer 4: Software / Services
...

### Layer 5: Infrastructure
...
```

---

### Phase 2: Value Chain Mapping（产业链全景图）

#### 2A. 构建端到端产业链图

用 ASCII 绘制（在 Markdown 中可读性最好）。示例：

```
Tesla Optimus 产业链：

[原材料层]
稀土 (NdFeB) → MP Materials, Lynas, China RE
高强度铝 → Alcoa, Norsk Hydro
锂矿 → ALB, SQM, LAC

         ↓

[关键零部件层]
精密减速器 → Harmonic Drive (日本 6324.T), Nabtesco
伺服电机 → Yaskawa (日本 6506.T), ABB, Siemens
力矩传感器 → ATI Industrial, Schunk
视觉传感器 → Sony Semi, OmniVision
IMU → InvenSense, Bosch
电池 (4680) → CATL, Panasonic, Tesla 自产
电池材料 → ALB, Livent, Pilbara

         ↓

[系统集成层]
PCB / Connector → TE Connectivity, Amphenol
电源管理 IC → Texas Instruments, Analog Devices
SoC / 计算 → Tesla 自研 (Dojo) + NVDA

         ↓

[制造与代工]
机器人代工厂 → 未明确 (可能 Foxconn / Quanta)
Tesla 自有工厂

         ↓

[终端]
Tesla Inc (TSLA) — 主品牌

         ↓

[下游应用与生态]
工业用户 (制造业)
服务行业 (家政)
军用 (国防部)

         ↓

[基础设施]
充电网络 (Tesla Supercharger)
软件更新 (OTA)
维修服务网络
```

#### 2B. 标记每个环节的"关键属性"

| 环节 | 集中度 | 技术壁垒 | 替代难度 | 中国玩家比重 |
|------|--------|---------|---------|-----------|
| 稀土 | 高 | 低 | 高（中国主导）| 极高 |
| 精密减速器 | 极高 | 极高 | 高（日本垄断）| 低 |
| 伺服电机 | 中 | 高 | 中 | 中 |
| 电池 | 中 | 高 | 低（多供选择）| 高 |
| SoC | 中 | 极高 | 极高 | 低 |

---

### Phase 3: Investment Thesis Construction（投资逻辑构建）

#### 3A. 识别四类机会

按"投资逻辑清晰度"分类：

**Type 1: Direct Beneficiary（直接受益者）**
- 终端产品制造商本身（Tesla / OpenAI 投资人）
- 风险：估值已 priced-in，下行空间大

**Type 2: Indispensable Supplier（不可替代供应商）⭐ 最佳**
- 关键零部件唯一/极少数供应商
- 例：Tesla Optimus 用 Harmonic Drive 减速器，全球替代品极少
- 例：ChatGPT 用 NVDA H100/B200，短期无替代
- **picks-and-shovels 黄金标的**

**Type 3: Picks-and-Shovels Adjacent（侧翼受益者）⭐**
- 不直接为该产品供货，但服务整个赛道
- 例：Vertiv 为所有数据中心提供电力管理 → 受益于所有 LLM
- 例：Eaton 为所有 AI 数据中心提供电力 → 不押注 OpenAI vs Anthropic

**Type 4: Second-Order Beneficiary（次级受益者）**
- 产品成功后的"间接需求方"
- 例：Optimus 上量后，培训数据需求 → Scale AI
- 例：ChatGPT 火 → AI 教育 / AI 安全 / 内容真伪检测需求

#### 3B. 对每个候选打"投资吸引力"分数

| 维度 | 权重 | 评分标准 |
|------|------|---------|
| 不可替代性 | 25% | 越独家越高分 |
| 议价能力 | 20% | 越接近垄断越高分 |
| 估值合理性 | 20% | 当前 P/E / EV/EBITDA 相对历史 |
| 财务健康度 | 15% | ROE, FCF, 负债 |
| Picks-and-shovels 程度 | 10% | 越客户多元化越高分 |
| 信息不对称机会 | 10% | 越冷门越高分（你的优势）|

---

### Phase 4: Geopolitical & Regulatory Lens（地缘与监管）

**对每个候选标记：**

| 标的 | 美国可达 | 欧洲可达 | 中国可达 | 制裁风险 | 关键监管 |
|------|---------|---------|---------|---------|---------|
| TSLA | ✅ | ✅ | ✅ | 中 | NHTSA, FDA |
| Harmonic Drive (6324.T) | ✅ (ADR) | ✅ | ⚠️ | 低 | 日本出口管制 |
| MP Materials | ✅ | ✅ | ❌ | 低 | US Defense Production Act |
| ... | | | | | |

**地缘特别警示：**
- 中国主导稀土、关键矿物 → 美国 picks-and-shovels 是"国家安全押注"
- 日本垄断精密减速器 → 出口管制风险
- 半导体设备 → 美国对中国出口管制
- 非美用户优先标注欧股可达性（如 ASML、Hexagon、SKF 等）

---

### Phase 5: Candidate Filtering & Ranking（筛选与排名）

#### 5A. 应用筛选条件（基于 stock-screener Mode A Step A4）

| 条件 | 阈值 |
|------|------|
| 市值 | > $300M（避免流动性陷阱）|
| ROE | > 10% |
| 负债率 | < 60% |
| 经营现金流 | 正且 3 年趋势改善 |
| 估值 | 不超过同业中位数 × 1.5 |
| 涨幅 | 过去 6 个月涨幅 < 80%（避免追高）|

#### 5B. 三档排名

**🔥 Tier 1 - Strongly Recommended (Top 3)**
- 不可替代供应商 + 估值合理 + 财务健康
- **必须做 DCF Quick Hit**（调用 dcf_builder.py）

**⭐ Tier 2 - Watchlist (Top 4-8)**
- Picks-and-shovels adjacent + 估值偏高但基本面稳
- 等回调机会

**👀 Tier 3 - Monitor (Top 9-15)**
- 早期机会 + 风险较大
- 关注下季度数据再决策

---

### Phase 6: Master Committee Verdict（大师委员会主题级裁决）

调用 investment-masters skill，让 4 位大师**对整个主题**做判断：

#### Buffett's Test
- 这个主题是否符合"长期看好生意"？
- 哪个候选 10 年后还存在？
- 是不是"在淘金热中卖铲子"的 picks-and-shovels 机会？

#### Marks's Test
- 这个主题当前处于市场周期的哪个阶段？
- 还是"概念早期"还是"已经 priced in"?
- 哪个候选的风险/回报对称性最好？

#### Druckenmiller's Test
- 这是一个**真正的趋势**还是短期热点？
- 12-24 个月内可能影响这个主题的关键宏观信号？
- 哪个候选的盈利预期上修最快？

#### Taleb's Test
- 哪些候选有**反脆弱**特征（多场景受益）？
- 哪些是**脆弱**的单点押注？
- 隐藏的尾部风险？

#### Picks-and-Shovels Lens（卖铲人视角，独家加分项）
- Top 3 中哪个最不依赖"终端胜负"？
- 哪个客户多元化最佳？

---

## Output File Specification

### Primary Deliverable: Markdown Report

**File Name 规范：**
```
[ProductSlug]_ValueChain_Research_[YYYY-MM-DD].md
```

**示例：**
- `tesla-optimus_ValueChain_Research_2026-05-15.md`
- `chatgpt_ValueChain_Research_2026-05-15.md`
- `apple-vision-pro_ValueChain_Research_2026-05-15.md`
- `nvidia-blackwell_ValueChain_Research_2026-05-15.md`

**保存位置：**
```
reports/product-research/[ProductSlug]_ValueChain_Research_[Date].md
```

**报告标准结构（15-25 页）：**

1. **Executive Summary** (1 页)
   - 产品名 + 制造商 + 上市时间
   - 主题投资逻辑（3 句话）
   - Top 3 强烈推荐标的 + 1 句理由
   - 关键风险

2. **Product Technical Profile** (2-3 页)
   - 5 层技术堆栈分解
   - 物料清单逆向工程
   - 关键瓶颈识别

3. **Value Chain Full Map** (3-4 页)
   - 产业链 ASCII 图
   - 每个环节的属性表（集中度、技术壁垒、地缘风险）

4. **Investment Opportunity Analysis** (4-5 页)
   - 四类机会分类
   - 每类的代表标的

5. **Candidate Stocks - Tier 1 Strongly Recommended** (3-4 页)
   - 每只标的的：
     - Why it's indispensable（1 段）
     - 关键财务指标
     - 估值现状
     - 风险点
     - **DCF Quick Hit**（调用 dcf_builder.py 简化版）

6. **Candidate Stocks - Tier 2 Watchlist** (2 页)
7. **Candidate Stocks - Tier 3 Monitor** (1-2 页)
8. **Geopolitical & Regulatory Analysis** (1-2 页)
9. **Master Committee Verdict** (1-2 页)
10. **Action Items** (1 页)
    - 立刻可做：Top 3 中跑 analyze.py 深度分析
    - 短期：等回调的 watchlist
    - 监控信号：什么变化会改变推荐
11. **Sources & References** (1 页，hyperlink 化)

---

## Integration with Other Skills

| 调用的 Skill | 用途 |
|-------------|------|
| `value-chain-mapping` | 提供产业链结构方法论 |
| `stock-screener` Mode A | 提供筛选条件（Step A4） |
| `investment-masters` | 主题层面的大师裁决 |
| `dcf-valuation` | 对 Top 3 做 DCF Quick Hit（调用 dcf_builder.py） |
| `macro-context` | 地缘 / 监管 lens |
| `sector-comparison` | 候选股的相对估值 |

---

## Critical Rules（铁律）

1. **产业链分析必须基于事实，不能凭想象**
   - 每个供应商关系必须有 WebSearch 验证（10-K filings, news, industry reports）
   - 不确定的关系明确标注 "Unverified" 或 "Inferred"

2. **不要被产品热度带偏**
   - 产品火爆 ≠ 制造商值得买
   - 反过来，产品平庸 ≠ 供应商不值得买
   - 用基本面而非情绪做最终判断

3. **必须涵盖整条产业链，不能漏环节**
   - 5 层技术堆栈每层都要分析
   - 不能只列"明显的供应商"

4. **地缘 lens 是必需的**
   - 对每个候选标注美/欧/中可达性
   - 标注制裁、出口管制风险

5. **Picks-and-shovels 优先**
   - Tier 1 必须至少 2/3 是 picks-and-shovels
   - 纯粹押注终端品牌不进 Tier 1

6. **Top 3 必须有 DCF Quick Hit**
   - 用 dcf_builder.py 生成简化 XLSX
   - 不能只给"看起来便宜"的口头判断

---

## Common Mistakes to Avoid

❌ 只识别"明显的"供应商，忽略上游瓶颈（如稀土、关键矿物）
❌ 把"概念股"等同于"产业链受益者"（很多概念股根本不为该产品供货）
❌ 忽略地缘风险（中国可达性、出口管制）
❌ 推荐已涨 100%+ 的明星股
❌ 不给具体的投资逻辑，只列"概念关联"
❌ Tier 1 全是终端品牌，没有 picks-and-shovels
❌ 对供应商关系不做来源验证
❌ 忽略软件 / 数据 / 服务等非硬件环节
❌ 不做大师委员会主题层面的判断

---

## Version History

- **v1.0** (2026-05-15): 初版，融合 picks-and-shovels 投资哲学 + 卖方 thematic research 方法论
