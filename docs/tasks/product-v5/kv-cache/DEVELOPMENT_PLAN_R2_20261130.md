# KV 同事工作台开发方案 R2

2026-11-30（Asia/Shanghai） · 负责会话：Antigravity 主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`（承接已废弃旧 Codex 会话 `01a20bb8-e535-7770-885d-3464ee46da75` 的 [R1 基线](DEVELOPMENT_PLAN_R1_20261126.md)）

**状态：按 2026-11-30 用户审批决定完成 R2 修订，供独立技术审查（B0）收敛 KV-S0；未启动产品编码。** 配套展示同步升级至 [TokenScope V5 最终整合 HTML](../frontend-demo/index.html)（说明见 [frontend-demo/README.md](../frontend-demo/README.md)）。本文所有模块、字段、API 和策略版本均为**设计规格**，当前代码事实与实测边界单列；不把合成曲线或示例参数当作真实仿真结果或生产默认配置。

依据：[R1 历史基线](DEVELOPMENT_PLAN_R1_20261126.md)、[实现研究 R1](IMPLEMENTATION_RESEARCH_R1_20261126.md)、[驻留研究](RETENTION_STRATEGY_RESEARCH_20261126.md)、[源码来源审计](PUBLIC_SOURCE_AUDIT_20261126.json)、[华为数据探测 pending](HUAWEI_KV_PROBE_PENDING_20261126.md)、[DeepInfer/Mooncake 架构对比](../../product-v4/INFERX_DEEPSEEK_MOONCAKE_ARCHITECTURE_COMPARISON_20261114.md) 及 2026-11-30 新增业界调研（SGLang HiCache、FlatCake、ICLR 2026 C2C 论文）。

## 0. R2 相对 R1 的核心修订摘要（2026-11-30 用户已批准）

| 编号 | 修订项 | R1 原设计 | R2 修订后设计 |
| --- | --- | --- | --- |
| M1 | **输入时间窗修正** | 使用已完成 MA run 的 `now`（1 小时）或单份文件 | **统一使用完整 2 小时数据**（已完成 MA run 的完整 `pre ∪ now` 连续 2 小时，或完整 2 小时单份 MA 文件）；仍保持空缓存冷起点、无预热、全 2 小时完整计量 |
| M2 | **上手引导与术语悬浮解释** | 仅顶部弹窗提供口径，专业名词无就地解释 | 新增页面顶部可折叠「输入 → 仿真流程 → 输出决策」引导条；全界面专业术语通俗化并配标准化 Hover/Focus Tooltip（白话含义 / 怎么算 / 怎么用），明确“热点 KV Cache = 前缀树合并的完整共享前缀链” |
| M3 | **数据分析页按 APPID 拆热点链** | 全实例混排 Top 热点表 | 保留两类 CDF 与全实例热点榜，**新增按 APPID 维度的流量画像与热点前缀链下钻**（每个 APPID 的请求占比、热点链数、占用 GB、专属复用间隔 P50/P90、观测活跃跨度 P50/P90、一次性冷块占比、流量类型标签，支持点击筛选该 APPID 热点链） |
| M4 | **驻留策略页三模式重构** | 仅全局统一滑动硬 TTL + LRU（命中恒≤无 TTL，缺乏正向参考价值） | 重构为三种工程模式：① **自动抗扫描保护**（`LRU` vs `S3-FIFO` vs `频次准入`）；② **按 APPID / 热点链差异化保护**（TensorRT-LLM 优先级 + 保护期到期降级 + 保护配额上限 + 分 APPID 收益与挤占影响表 + 离线潜力上界/在线前 1h 发现后 1h 验证区分）；③ **硬 TTL 回收成本对照**（降为辅助成本评估） |
| M5 | **L1 / L2 / L3 架构预留（V6 路线）** | 仅单层净载荷预算，未预留多级接口 | HTML V5 聚焦打磨现有三页，**L1/L2/L3 独立页面规划至 TokenScope V6**；R2 在核心回放与契约层提前预留 `TierBudgetSpec`、`write_policy`、层级间搬运字节统计（GB/s 带宽换算）与分 APPID 落位建议接口 |
| M6 | **C2C 论文定位** | 未纳入 | 收录 *Cache-to-Cache* (ICLR 2026, `thu-nics/C2C`) 作为“层异质性/混合层布局启发 + 未来跨模型重复度探测”的业界参考，**明确不混入当前无损精确前缀命中率仿真口径** |

---

## 1. 目标、范围、交付顺序与工作台心智模型

### 1.1 面向初次使用同事的“输入 → 仿真 → 输出”心智模型
- **输入**：某模型服务在**完整 2 小时窗口**内的 MA 推理日志（`request_input`、`appid`、`instance_uuid`、`request_time`、`model_handle_start_time`、`prompt_tokens`、`cached_tokens` 等十字段），绑定该模型冻结的 Tokenizer、Chat Template、Block Size `B` 与 KV 布局参数。
- **目标**：在**无需 GPU 推理、离线低成本离散事件仿真**的前提下，量化真实业务流量的前缀复用规律、有限容量拐点与差异化保护收益，辅助工程师做容量配置、精度取舍与驻留策略决策（并为 V6 的 L1/L2/L3 规划奠定数据与内核基础）。
- **三页递进输出**：
  1. **KV 数据分析（流量体检）**：有没有值得缓存的复用？每个 APPID 的哪条完整前缀链是热点？复用间隔与活跃跨度多长？一次性冷流量占多少？
  2. **KV 驱逐策略（空间与精度配比）**：配多大 GB、换什么精度（FP16/FP8/INT8/INT4）、选哪种基础淘汰算法（LRU/FIFO/LFU）出现边际拐点？
  3. **KV 驻留策略（差异化保护与防污染）**：用自动抗扫描（S3-FIFO/频次准入）或按 APPID/热点链差异化优先级保护（到期降级），相比统一 LRU 能净赚多少命中率、是否会挤占其他租户？若设硬 TTL 回收内存，代价是多少？

### 1.2 V5 范围与 V6 演进边界

| 部分 | V5 本方案明确范围 | 后续扩展与 V6 演进 |
| --- | --- | --- |
| 数据分析 | 完整 2h 同规格摘要、代表 UUID、明显离群 UUID、两类 CDF、**按 APPID 流量画像与热点前缀链下钻**、原文/JSON/2h 趋势 | 跨模型同上下文重复度探测（受 C2C 启发）；模板语义聚类 |
| 驱逐策略 | 同一逻辑缓存模型下 LRU / FIFO / LFU；相同 GB 容量、四精度、完整 2h 数据集；冷起点无限容量参照 | LiteHit 多容量加速（在基线正确后评估） |
| 驻留策略 | 三种工程模式统一接口：① 自动抗扫描（`S3-FIFO` / 频次准入）；② 按 APPID/热点链优先级保护（到期降级 + 配额上限 + 挤占表）；③ 硬 TTL 回收成本对照 | 默认秒数与现场推荐参数仍依赖[华为探测 pending](HUAWEI_KV_PROBE_PENDING_20261126.md)真实 2h 数据；工作流前瞻驻留（KVFlow 类）后置 |
| L1/L2/L3 分级规划 | **R2 架构与回放接口预留**（`TierBudgetSpec`、`write_policy`、层级搬运字节统计、分 APPID 落位画像字段）；**不在 V5 新增独立页面** | **TokenScope V6**：L1(HBM)/L2(DRAM)/L3(SSD/3FS) 独立规划页、带宽/重算盈亏平衡标定、多实例共享池仿真 |
| 展示与易用性 | 打磨现有三页（引导条 + 术语悬浮 Tooltip + APPID 画像下钻 + 三模式驻留页）；保持四入口与 L4/L5 | V6 独立规划页另行评审 DEMO |

推荐交付顺序：**B0 技术审查与 KV-S0 冻结 → B1 完整 2h 来源与前缀事实 → B2 数据分析（含 APPID 热点链画像）与第一页 → B3 基础驱逐与真实模型 GB 布局页 → P1 华为 2h 画像探测（pending） → B4 三模式驻留策略与第三页 → B5 联合验收**。P1 不阻塞 B1—B3，也不阻塞 B4 的算法机制实现与离线验证，仅用于校准华为现场默认保护时长与推荐配置。

实例选择保持用户决定：每个同规格组随机选 1 个代表 UUID；仅在存在明显流量离群时追加异常 UUID，无明显异常不追加。选定 UUID 内不随机删请求；所有仿真均从**空缓存冷起点**开始，完整 2 小时计量，不使用预热文件或丢弃前半段。

---

## 2. 已有能力、复用边界与模块分工

### 2.1 当前代码事实（经本地源码核对）

| 已核事实 | 可复用部分 | 不能直接复用的部分 |
| --- | --- | --- |
| [MA 成品封存](../../../../src/tokenscope/monitoring/ma/pipeline.py)：CSV、records 库、token 分片、summary、manifest | 已完成来源（含 `pre` 与 `now` 两段记录与已验证 token 分片）、摘要、原文引用、冻结 runtime | 旧 `ideal_hit` 仅对 `now` 计量且以 `pre` 作预热，不能作为新 2 小时冷起点结果 |
| [MA 导入](../../../../src/tokenscope/monitoring/ma/ingest.py)：字段有效性、逻辑记录号/物理行、双时间戳 | 字段验证与来源追溯方法 | 旧 Submit 强制双文件且强制预热/分析两段语义；不能直接充当 2h 合并单窗任务 |
| [FullBlockStrategy](../../../../src/tokenscope/monitoring/simulation.py)：前缀链、先查后写、末 token/MTP 规则 | 前缀身份与可命中 token 规则 | `PrefixLedger` 无限容量、无热度/优先级/期限/分层元数据 |
| [TokenShard](../../../../src/tokenscope/encoding/shards.py)、[EncodingBatchService](../../../../src/tokenscope/encoding/batch.py) | 统一编码与摘要核验，避免重复 tokenize | 单条 token 读取可展开整请求；需配合大请求分块与内存预算控制 |
| [MA 服务与存储](../../../../src/tokenscope/monitoring/ma/service.py) | 幂等回执、完成目录、只读快照、catalog revision 模式 | 新契约独立于 `kv-workbench`，不向冻结 MA schema 塞字段 |
| [Dispatcher](../../../../src/tokenscope/monitoring/dispatcher.py) | 处理器注册与共享 worker 锁 | 仅任务间轮转，需为 KV 长任务补充工作单元检查点 |
| [前端 TaskTracker](../../../../apps/viewer/src/state/v2-task.ts) | 任务与展示隔离、防竞态串页 | 原型合成数据与曲线不得作为产品逻辑 |

### 2.2 拟议模块结构（新增 `src/tokenscope/kv_workbench/`）

| 模块 | 责任 |
| --- | --- |
| `contracts.py`、`identity.py` | 严格 DTO、schema/算法版本、不可变来源与任务身份（含 2h 完整窗口与 V6 分层配置预留字段） |
| `sources.py`、`selection.py` | `ma_run_full_2h` / `ma_file_2h` 适配，全 UUID 轻量摘要、确定性抽签与保守离群检测 |
| `facts.py`、`statistics.py`、`hotspots.py` | 前缀树构建与路径压缩、精确两类 CDF、**分 APPID 流量画像与热点前缀链提取**、原文/JSON 证据 |
| `replay.py`、`policies/` | 统一叶约束查找/发布顺序、容量与可驱逐规则；内置基础驱逐（LRU/FIFO/LFU）、自动抗扫描（S3-FIFO/频次准入）、按 APPID/热点链优先级保护（到期降级+配额上限）、硬 TTL 对照；预留 `TieredPolicyHooks` |
| `layouts.py` | 独立 `KvLayoutSpec`（按层/组件建模，兼容 GQA/MLA/混合注意力/线性状态）、四精度与十进制 GB 换算 |
| `storage.py`、`pipeline.py`、`service.py` | 控制库、可检查点工作单元、封存/恢复、只读投影 |
| `api/kv_workbench.py` | 独立只读与任务 API 路由，沿用实例 guard 与错误封装 |
| `apps/viewer/.../kv/` | 数据分析（含引导、Tooltip、APPID 画像下钻）、驱逐策略、三模式驻留策略页面；沿用 AppShell |

```mermaid
flowchart LR
  A["已完成MA完整2h(pre+now) 或 2h单份MA文件"] --> B["全UUID轻量摘要与代表/离群选择"]
  B --> C["复用已核Token分片 或 仅编码选中UUID"]
  C --> D["封存完整2h前缀访问事实(空起点)"]
  D --> E["两类CDF + 全实例/分APPID热点前缀链 + 原文"]
  D --> F["基础驱逐回放(LRU/FIFO/LFU)"]
  D --> R["三模式驻留回放(抗扫描/分APPID保护/硬TTL)"]
  L["独立KvLayoutSpec与四精度"] --> F
  L --> R
  E --> G["不可变结果与只读API"]
  F --> G
  R --> G
  G --> H["V5 KV三页(含引导与Hover Tooltip)"]
  D -. "V6扩展预留: TierBudgetSpec / 搬运字节" .-> V6["TokenScope V6: L1/L2/L3容量与落位规划"]
```

---

## 3. 完整 2 小时输入、双时间轴与实例选择契约

### 3.1 两种完整 2 小时来源，共用一个分析契约

| 来源类型 | 绑定内容 | 处理方式 |
| --- | --- | --- |
| `ma_run_full_2h`（替代 R1 的 `ma_run_now`） | 服务实例 ID、已完成 MA run ID、manifest SHA、**完整 2 小时窗口 `[pre_start, now_end)`（合并 `pre` 与 `now`）**、冻结 runtime | 同时只读 `pre` 与 `now` 的记录与已验证 token 分片，按时间合并为完整 2 小时序列；**不把 `pre` 当作丢弃预热**，也不修改原 MA run 或复用旧 `ideal_hit`。若某历史 MA run 仅保留单段有效数据，须显式标记 `window_coverage=partial_1h`，不得冒充完整 2 小时 |
| `ma_file_2h`（完整 2 小时单份 MA 文件） | 已登记单份文件 ref/SHA、模型与规格绑定、完整 2 小时成员窗口、编码配置快照 | 一次轻量扫描全部 UUID 摘要，仅对选中 UUID 编码；不调用旧 MA 双文件 Submit |

- **唯一记录身份**：合并 `pre` 与 `now` 时，两段各自从 0 开始的 `source_record_index` 会重叠，因此统一记录身份必须为 `(source_digest, source_role, source_record_index)`（`source_role ∈ {pre, now, single}`），回放稳定排序键为 `(model_handle_start_time_ns, source_role_order, source_record_index)`（其中 `pre=0, now=1, single=0`）。
- **十字段与去重**：沿用用户十字段；`hash_id` 仅为来源请求标识，**不是 KV 块列表，也不是自动去重键**；重复请求保留并统计。

### 3.2 双时间轴与有效集合
- **成员窗口**：`request_time ∈ [window_start, window_end)`（标准为完整 2 小时，UTC 纳秒存储，展示转北京时间 UTC+8）。
- **回放顺序**：`(model_handle_start_time_ns, source_role_order, source_record_index)`。`model_handle_start_time` 落在成员窗口外仍保留并报告 `outside_handle_count`，不二次过滤偷换集合。
- **冷起点与五集合（A / P / R / E / Q）**：沿用 R1 严格定义（A 选中记录、P 现场 prompt 有效、R 现场 cached 有效、E 编码成功且摘要通过、Q=E∩R）。全部策略（含驱逐、驻留与无限容量参照）在**完全相同的 E 与顺序**上从空缓存启动、完整 2 小时计量。
- **在线验证切分窗口（仅用于驻留策略可落地验证）**：基于完整 2 小时序列 `E`，支持按时间中点切分为**发现窗（前 1 小时）**与**验证窗（后 1 小时）**——仅用发现窗产生热点链名单/APPID 建议配置，在验证窗独立冷起点回放评估泛化效果，彻底消除未来信息泄漏；全窗主分析与基线对比仍覆盖完整 2 小时。

### 3.3 同规格摘要与选择计划
沿用 R1 的不可变 `scope_plan`：以完整 2 小时窗口秒数（7,200s）为分母统计全 UUID 的 `req/s`、输入/输出 `token/s`、平均输入长度与字段覆盖；采用确定性抽签 `SHA256(seed + canonical_uuid)` 选出 1 个代表 UUID；保守离群规则（`n ≥ 5`、`robust z-score > 3.5` 且 ≥ 2 倍差异及绝对差异下限，MAD=0 单独兜底，不强制 Top-K），`outlier_status ∈ {none, found, insufficient_evidence}`，具体阈值在 B0 用已有 MA 摘要校准冻结。

---

## 4. 不可变身份、存储与来源保留

结果根目录为 `<state_root>/kv-workbench/`（`control.sqlite3`、`plans/`、`analyses/`、`comparisons/`、`work/<job_id>.partial/`）。沿用 R1 五类不可变身份摘要（`source`、`encoding`、`facts`、`comparison`、`display`），其中 `source identity` 明确记录合并角色列表（`["pre", "now"]` 或 `["single"]`）及完整 2 小时窗口边界。

在原有六类事实结构（`requests`、`blocks`、`request_blocks`、`quality`、`hotspots`、`projections`）基础上，新增两类只读汇总结构：

| 新增结构 | 主要字段与用途 |
| --- | --- |
| `appid_profiles` | `appid`、`request_count`、`request_share`、`input_tokens`、`ideal_hit_rate`、`unique_block_count`、`one_shot_block_ratio`、`hotspot_chain_count`、`hotspot_working_set_blocks`（按布局换算 GB）、`reuse_interval_p50_ns` / `p90_ns`、`active_span_p50_ns` / `p90_ns`、`traffic_archetype`（规则标签） |
| `retention_appid_breakdown` | 每次驻留比较结果按 `appid` 拆分的 `baseline_hit_rate`、`candidate_hit_rate`、`delta_pp`、`protected_blocks_peak`、`eviction_impact_tokens`（被保护区挤出的命中代价） |

---

## 5. 数据分析计算口径（清晰定义 + APPID 热点链下钻）

### 5.1 前缀身份与完整 2 小时理想参照
沿用现有 SHA 前缀链（绑定模型、编码资产、scope=`规格+UUID` 和冻结块大小 `B`）。每请求输入长度 `L` 生成 `floor(L/B)` 个完整块；尾 token 计入输入分母。从空状态跑完整 2 小时生成无限容量参照，每个被记为理想命中的块累计 `B` 个 `ideal_credited_tokens`，全块之和严格等于无限容量总命中 token。

### 5.2 两类 CDF 的精确口径与工程解释
- **复用间隔 CDF（Reuse Interval CDF）**：同一完整前缀块相邻两次不同请求访问的 `handle_ns` 差值；仅统计已发生复用事件（总数 `Σ max(access_count - 1, 0)`）；只出现 1 次的块单独列为“一次性冷块占比”，不计入 0 秒；同时间戳合法记录产生的 0 间隔单列保留。**用途**：确定保护时长分位（如 P80/P90）与 L1/L2/L3 分层时间边界。
- **观测活跃跨度 CDF（Observed Active Span CDF）**：每个唯一前缀块的 `last_handle_ns - first_handle_ns`；分母为全部唯一块 `U`，单次块跨度为 0。明确标注受 2 小时观测窗首尾截断限制，不冒充物理销毁寿命。**用途**：区分“常驻模板（跨度接近 2h）”“多轮会话（跨度几分钟）”与“一次性冷流量（跨度=0）”。
- 后端保存精确纳秒分布及整数分子/分母，图表展示抽点标 `display_downsampled`，支持查看数值与流式导出。

### 5.3 热点 KV Cache = 前缀树路径压缩后的完整共享前缀链 + 按 APPID 下钻
- **不是单个孤立 block**：将选中 UUID 完整 2 小时序列插入前缀树（Radix Tree），合并“单子链且访问请求数相同”的连续块为一条**热点前缀链段**。
- **展示口径与防重复记账**：每条热点链展示**从根到该节点的完整前缀 Token 长度**、对应原文片段、原始请求 JSON 节选及完整 2 小时分桶趋势（如每 10 分钟一桶，共 12 桶）；命中贡献严格按**互斥增量块**记账，确保全树贡献之和 = 无限容量总命中 Token。
- **按 APPID 拆解与下钻（R2 新增）**：
  1. 在全实例概览之下提供 **「按 APPID 流量画像表」**：逐一展示每个 APPID 的请求数/占比、热点前缀链条数、热点总容量（按当前所选精度与布局换算为 GB）、专属复用间隔 P50/P90、专属观测活跃跨度 P50/P90、一次性冷块占比及可解释类型标签：
     - `高频短间隔（Agent 型）`：一次性占比低且复用间隔 P50 短（如 ≤ 60s）
     - `长跨度常驻模板型`：存在高复用长前缀链且活跃跨度接近观测窗
     - `中长间隔多轮型`：存在明显复用但间隔 P90 较长（数分钟至数十分钟）
     - `高一次性冷流量型`：一次性冷块占比高（如 ≥ 60%），建议准入过滤/跳过热区
  2. 点击任意 APPID 行即可**过滤下方的「热点前缀链明细表」**，直接查看该 APPID 专属的热点前缀链、原文、JSON 与 2 小时复用趋势，并可一键带入驻留策略页作为该 APPID 的保护参考。

---

## 6. 基础驱逐回放（`prefix_leaf_atomic_v1`）

完整保留 R1 第 6 节的统一逻辑前缀缓存语义（`lru_leaf_v1`、`fifo_leaf_v1`、`lfu_leaf_v1`），保证三策略在相同完整 2 小时有效集 `E`、相同前缀闭合、叶节点驱逐、先查后写、末 token/MTP 扣减及超容量请求完整计量规则下公平比较，并继续以第 6.2 节手工可核算 golden 用例对接独立参照解释器逐请求校验。

---

## 7. GB、四精度与模型能力矩阵（含 C2C 层异质性启发）

完整保留 R1 第 7 节独立 `KvLayoutSpec` 与十进制 GB（`1 GB = 10⁹ bytes`）及四精度（FP16/FP8/INT8/INT4）规则，保持八模型核查边界（GLM-5.3 的 MLA/indexer、Qwen3.8 的 Full+Linear 混合层及 FP32 state 不得套用示例 GQA 公式；布局未知标 `unavailable`，不阻断数据分析页）。

结合 2026-11-30 论文调研（ICLR 2026 *Cache-to-Cache* 及 ShadowKV），进一步固化**按层组件建模原则**：`KvLayoutSpec` 显式区分不同注意力层/状态组件（Full Attention KV、MLA Latent/RoPE、Linear/SWA State、Indexer），支持每组件独立声明可量化性与未来分层落位属性（例如 V6 中允许 SWA/Linear 状态常驻内存而主块 KV 下沉共享存储，对齐 DeepInfer 架构）。

---

## 8. KV 驻留策略重构（R2 重大升级：三模式工程仿真）

R1 仅在前端展示了全局滑动硬 TTL，已证明在纯 LRU 固定容量下硬 TTL 无法高于无 TTL 基线。R2 将驻留策略接口与页面重构为**三种有明确工程用途的模式**，共用同一 `facts`、同一 GB 预算与四精度：

### 8.1 模式 ①：自动抗扫描保护（免人工配置，针对一次性冷流量）
解决“30%–60% 一次性冷块冲刷热前缀链”的普遍生产痛点，固定与 `lru_leaf_v1` 同容量对照：

| 策略 ID | 核心机制 | 前缀闭合适配规则 | 权威出处 |
| --- | --- | --- | --- |
| `lru_leaf_v1` | 无保护基线（全量准入 + 叶节点 LRU） | 沿第 6 节统一规则 | 基线对照 |
| `s3fifo_prefix_v1` | Small 试用区（默认 10% 容量）+ Main 保护区（90%）+ Ghost 仅存身份队列；新块先入 Small，再次命中晋升 Main；Ghost 命中计 **miss** 但加速下次入 Main | 淘汰仅选前缀叶节点；驱逐父块前须先清理/联动无保护后代，保证缓存集合前缀闭合 | SOSP'23 S3-FIFO；[vLLM AIBrix L1 实现](https://github.com/vllm-project/aibrix/blob/ae040c23ccefe188f51acdff68c38c1c61fedaa8/python/aibrix_kvcache/aibrix_kvcache/l1/eviction_policy/s3fifo.py) |
| `freq_admit_lru_v1` | 频次门槛准入（仅记录轻量计数元数据，达到 `admit_threshold ≥ 2` 次访问才进入主保护区，未达标只在小缓冲/试用区） | 沿前缀链顺序检查并保持闭合；未达标冷块不挤占主保护区 | SGLang HiCache `write_through_selective` 频次门槛思想 |

### 8.2 模式 ②：按 APPID / 热点链差异化保护（核心推荐，对齐业务差异）
基于 **NVIDIA TensorRT-LLM `KvCacheRetentionConfig`**（优先级 + 保护期，**到期降级而非硬删除**）与 **DeepSeek DeepInfer**（按场景差异化保留）范式：

1. **配置契约（`AppidRetentionRule`）**：针对每个 APPID（或勾选其 Top 热点前缀链）配置：
   - `tier`：`high`（高优先级保护）/ `normal`（默认普通）/ `bypass`（高一次性冷流量跳过热区，仅允许低优先级或极小试用区）；
   - `protection_duration_ns`：保护期时长，界面默认按该 APPID 在数据分析页算出的**复用间隔 P80/P90**给出参考建议，用户可按 APPID 独立调节（例如高频 Agent 设 180s，长间隔模板设 1,200s）；
   - `refresh_mode`：`sliding`（命中续期，明确记录起点为本次 handle 时刻）或 `fixed`（首次入保护期起算不续期）；
   - `protection_cap_ratio`：全实例高优先级保护区总容量上限（默认建议 50%，范围 10%–80%），防止单一租户或超长前缀把全实例缓存钉死。
2. **核心动作语义（到期降级 ≠ 硬删除）**：
   - 保护期内块优先保留；容量紧张时，先淘汰 `normal` 优先级叶块，仅当 `normal` 区已空或保护区触及 `protection_cap_ratio` 时，才在保护区内按 LRU 淘汰最旧叶块；
   - **超过 `protection_duration_ns` 后，块自动降级为 `normal` 优先级，不主动删除**——容量宽裕时依然可以命中，杜绝硬 TTL 的无谓损失。
3. **必备评估输出（防“顾此失彼”）**：
   - 总体容量—命中率曲线（`按 APPID 差异化保护` vs `基线 LRU` vs `无限容量参照`）；
   - **分 APPID 收益与挤占影响明细表**：逐个 APPID 列出基线命中率、策略命中率、`Δpp`、保护区峰值占用（GB）以及对非保护 APPID 的挤占影响，确保工程师能做透明权衡。
4. **防未来信息泄漏的双口径标识**：
   - `offline_upper_bound`（离线潜力上界）：使用完整 2 小时发现的热点链/APPID 画像作为保护名单，衡量理论天花板；
   - `online_split_validated`（在线可落地验证）：仅用前 1 小时发现热点链与分位建议，在后 1 小时独立冷启动回放验证泛化收益，**只有该口径的结果才可用于形成线上配置建议**。

### 8.3 模式 ③：硬 TTL 回收成本对照（降为辅助评估模式）
保留 R1 的滑动硬 TTL（`last_access + TTL` 到期失效，边界 `>=`）与固定起点硬 TTL，容量不足由 LRU 兜底，父块失效联动清理后代保持前缀闭合。界面与文档明确标注其工程用途是**“评估租约到期或主动回收内存带来的命中率代价（成本评估）”**，不将其宣传为提升命中率的手段。

---

## 9. 面向 TokenScope V6 的 L1 / L2 / L3 架构预留（离散事件演进路线）

按 2026-11-30 用户决定：**V5 HTML 聚焦打磨数据/驱逐/三模式驻留三页，L1/L2/L3 独立规划页面纳入 TokenScope V6**；但 V5 后端契约与回放内核提前预留以下非侵入式扩展点，避免 V6 重构：

1. **多级容量与写入策略预留契约（V5 默认单层 `tiers=[L1]`，V6 启用三级）**：
   - `TierBudgetSpec`：`[{tier: "L1_HBM", capacity_gb, precision}, {tier: "L2_DRAM", capacity_gb, precision}, {tier: "L3_SSD", capacity_gb, precision}]`；
   - `TierWritePolicy`：`write_through`（全量下沉）、`write_through_selective(min_hits)`（频次过滤写放大，对齐 SGLang HiCache）、`write_back`（淘汰下沉）、`creation_time_placement`（按 APPID/前缀跨度直达目标层，对齐 FlatCake）。
2. **纯离散事件层级搬运指标（无需 GPU 时延物理建模）**：
   - `TieredTrafficStats`：记录 `l1_hit_tokens`、`l2_hit_tokens`、`l3_hit_tokens` 与跨层搬运净字节 `l1_to_l2_evict_bytes`、`l2_to_l3_write_bytes`、`l3_to_l1_read_bytes`。将搬运字节除以完整 2 小时秒数（7,200s），即可直接给出**平均层级带宽需求（GB/s）**供工程师对照 PCIe / RDMA / NVMe 规格。
3. **分 APPID 落位画像（V5 数据分析已算出核心输入，V6 直接消费）**：
   - 基于 V5 已产出的每个 APPID 的「热点工作集 GB × 复用间隔 P50/P90 × 一次性冷块占比」，V6 直接映射出 L1（高频短间隔）/ L2（中长间隔大模板）/ L3（跨小时/跨实例共享）/ Bypass（高一次性冷流量）四类建议落位；并可在 V6 进一步引入静态硬件带宽常数与 Prefill 重算标定 `τ` 计算“读回 vs 重算盈亏平衡点”以及多实例共享池仿真（对齐 DeepInfer 3FS / Mooncake）。

---

## 10. API、作业、前端连接与术语交互规范

### 10.1 拟议 API 增量（在 R1 基础上增补 APPID 与三模式驻留路由）
在 R1 第 9 节路由基础上，新增/细化：
- `GET /kv-workbench/analyses/{id}/instances/{uuid}/appids`：返回按 APPID 拆分的流量画像（工作集、复用间隔/活跃跨度分位、一次性占比、热点链数、类型标签）。
- `GET /kv-workbench/analyses/{id}/instances/{uuid}/hotspots?appid={appid}&sort={reuse|tokens}`：支持按 APPID 过滤热点前缀链明细。
- `POST /kv-workbench/comparisons`：请求体支持 `comparison_kind ∈ {eviction, retention_auto, retention_appid_priority, retention_hard_ttl}`、`validation_mode ∈ {full_2h_offline, split_h1_to_h2_online}`、`appid_rules`、`protection_cap_ratio` 及可选预留字段 `tier_budgets`（V5 默认单层）。
- `GET /kv-workbench/comparisons/{id}/results`：除容量—命中点位外，对 `retention_appid_priority` 必返回 `appid_breakdown`（各 APPID 增益与挤占明细）。

其余异步 202 回执、幂等 `submission_key`、严格 DTO、UInt 字符串、原子封存发布、检查点工作单元与调度量子均完整沿用 R1 第 9.2–9.3 节与第 10 节资源控制方案。

### 10.2 前端易用性与交互规范（已同步至 V5 HTML DEMO）
1. **顶部可折叠新手引导条**：默认精简可展开，清晰呈现「① 输入：完整 2h MA 日志 + 冻结模型配置 → ② 仿真：空缓存冷起点离散事件回放 → ③ 输出：体检热点链 / 选容量精度 / 定差异化保护」。
2. **全界面标准 Hover/Focus Tooltip**：所有专业名词、核心指标卡、图表标题与策略控件均提供统一虚线提示标识，鼠标悬停或键盘聚焦即展开结构化卡片（**含义 / 怎么算 / 怎么用**），同时保留移动端/点击可达性。
3. **禁止 GET 触发计算**：前端切换 APPID 筛选、切换驻留模式仅读取已计算结果；修改 APPID 保护规则后触发显式“提交对比任务”动作（DEMO 中以本地即时示例仿真演示交互，正式产品接入异步 202 任务）。

---

## 11. 验证标准、开发批次与业界参考定位

### 11.1 新增验证判据（叠加于 R1 第 11 节）
- **完整 2 小时合并**：`ma_run_full_2h` 合并 `pre` 与 `now` 时无 `source_record_index` 冲突；`pre/now` 跨边界时间排序与单份 2h 文件逐请求等价；不改写原 MA run 任何文件或摘要。
- **APPID 画像与热点链守恒**：各 APPID 有效请求数之和等于实例有效请求总数 `E`；前缀树互斥增量段总贡献等于无限容量总命中 Token；按 APPID 过滤结果与全量一致。
- **三模式驻留语义**：
  - `s3fifo_prefix_v1` 中 Ghost 命中严格计 miss 且不破坏前缀闭合；高一次性污染样例下命中率显著优于纯 LRU；
  - `retention_appid_priority` 到期后仅降级不删除（容量充足时仍可命中），保护区占用永不越过 `protection_cap_ratio`，`appid_breakdown` 分子分母之和严格守恒；
  - `split_h1_to_h2_online` 严禁读取后 1 小时任何热点/统计信息参与规则生成。
- **前端易用性与零回归**：引导条可展开/收起；核心术语 Tooltip 悬停/聚焦正常展示且不溢出视口；监控优化 1–5 既有 16 组样例、排序、筛选与确认复用零回归。

### 11.2 开发批次（B0—B5）
沿用 R1 第 12 节 B0—B5 与 P1 依赖关系：
- **B0 技术审查与 KV-S0**：冻结 2h 双来源契约、APPID 画像 schema、`prefix_leaf_atomic_v1` + 三模式驻留语义、八模型 `KvLayoutSpec`、离群阈值、资源预算及 V6 `TierBudgetSpec` 预留字段。
- **B1 完整 2h 来源与前缀事实** → **B2 数据分析（含 APPID 热点链画像）与第一页** → **B3 基础驱逐与真实模型 GB 布局页** → **P1 华为 2h 画像探测（pending）** → **B4 三模式驻留策略实现与第三页** → **B5 联合验收**。

### 11.3 业界开源与论文参考定位（新增 C2C 与 HiCache / FlatCake）

| 参考来源 | R2 定位与采用边界 |
| --- | --- |
| [KVCache.AI Lab](https://github.com/kvcache-ai/kvcache-blog/tree/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator) | 容量—命中曲线与布局换算参照；不用其默认预热/GiB/加速倍数 |
| [Alibaba Tair Optimizer](https://github.com/alibaba/tair-kvcache/tree/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer) & [*KVCache in the Wild* (USENIX ATC'25)](https://arxiv.org/html/2506.02634v1) | 复用间隔/活跃跨度方法、热点前缀树、不同业务差异化负载特征依据；不引入其 C++ 在线服务依赖 |
| [NVIDIA TensorRT-LLM Retention](https://nvidia.github.io/TensorRT-LLM/latest/features/kvcache.html) | 模式 ②「优先级 + 保护期（到期降级而非硬删除）」直接语义原型 |
| [vLLM AIBrix S3-FIFO](https://github.com/vllm-project/aibrix/blob/ae040c23ccefe188f51acdff68c38c1c61fedaa8/python/aibrix_kvcache/aibrix_kvcache/l1/eviction_policy/s3fifo.py) | 模式 ① 抗扫描分段保护原型（需适配前缀闭合） |
| [DeepSeek DeepInfer 部署 Q&A](https://github.com/deepseek-ai/DeepInfer/blob/main/doc/inference_deployment_qa.md) / SGLang HiCache / Mooncake / FlatCake | 按场景差异化保留依据 + V6 L1/L2/L3 写入策略（`write_through_selective` / `write_back` / 创建期直达落位）与共享存储演进架构参考 |
| [*Cache-to-Cache (C2C)* (ICLR 2026)](https://github.com/thu-nics/C2C) | **前沿研究参考（不混入当前无损精确前缀命中仿真）**：① 其可学习层门控印证不同层 KV 价值高度不均，启发按层组件建模 `KvLayoutSpec` 与 V6 分层落位；② 启发未来在全服务日志层增加“跨模型同上下文重复度”机会探测器，评估多模型协作场景引入语义级 KV 通信的潜在价值 |

---

本轮产出 R2 方案及配套 V5 HTML 升级版供审查；未改动正式产品源码、前后端运行代码、服务、现场数据、V4.1 交付文件或 Git 提交状态。
