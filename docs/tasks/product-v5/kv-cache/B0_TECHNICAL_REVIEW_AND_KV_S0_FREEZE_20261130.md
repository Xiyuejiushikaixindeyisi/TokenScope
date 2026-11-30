# TokenScope V5 KV 同事工作台：B0 独立技术审查与 KV-S0 契约冻结规范

冻结日期：2026-11-30（Asia/Shanghai）｜契约包版本：`kv-workbench-s0-frozen-1.0.0`｜负责会话：`c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`

**状态：B0 独立技术审查与 KV-S0 契约冻结已完成（本轮仅执行源码/配置只读审查与独立契约/Golden 资产冻结，未修改 `src/`、`apps/`、`tests/` 或产品优化副本专属目录，确保与正在开发的 V5 产品优化副本 `6a13aed6-044e-4e3a-b67a-e90eff546d28` 零写冲突）。**

**配套机器校验资产（已冻结）**：
- [kv-workbench-1.0.0.schema.json](../../../contracts/kv-workbench/kv-workbench-1.0.0.schema.json)（11 项路由 DTO、严格 `additionalProperties: false`、UInt 十进制字符串、三模式驻留与 V6 `TierBudgetSpec` 预留字段）
- [model-layouts-1.0.0.json](../../../contracts/kv-workbench/model-layouts-1.0.0.json)（八模型独立 `KvLayoutSpec` 能力矩阵、4 份本地 `config.json` SHA256 与按层组件字节公式）
- [golden-fixtures-1.0.0.json](../../../contracts/kv-workbench/golden-fixtures-1.0.0.json)（已由独立参考解释器逐条验证的 2h 合并、三策略驱逐、S3-FIFO/频次准入、分 APPID 优先级降级、硬 TTL 级联失效、离群阈值与在线 1h→1h 切分 Golden 用例）

**前置依据**：2026-11-30 用户已明确“确认展示增量与 R2 方案通过，进入 B0 独立技术审查与 KV-S0 契约冻结”。对应基线为 [开发方案 R2](DEVELOPMENT_PLAN_R2_20261130.md) 与 [V5 R2 统一整合 HTML](../frontend-demo/README.md)（SHA256 `7e6cd6ff26e92a16e92dea374ac29012f123cc781b9bc1c0ae621ff7bfa51459`）。

---

## 1. B0 独立技术审查结论（只读核查当前源码、优化线 D1 与本地模型资产）

### 1.1 与 V5 产品优化副本（D1 已落地底座）的复用与协同审查

经只读核查 `src/tokenscope/monitoring/ma/pipeline.py`、`ingest.py`、`replay.py`、`service.py`、`api/app.py` 及产品优化线 [D1 冻结规范](../product-optimization/D1_PROTOCOL_FREEZE_20261130.md)，确认以下关键技术事实与复用约束：

| 审查发现 | 源码实证 | KV-S0 冻结对策（避免重复造轮子与接口错位） |
| --- | --- | --- |
| **F1：MA 封存已演进为 `1.0.0` 与 `1.1.0` 双版本** | `ma/pipeline.py#L57-L65`：`1.0.0` 含 `pre.csv`/`now.csv`，优化线新增 `1.1.0` 单源封存含 `source.csv`/`window_manifest.json`；两版 `requests.sqlite3` 均以 `UNIQUE(role, source_record_index)` 存 `pre`/`now` 与 `token_slice` | `ma_run_full_2h` 适配器强制同时支持 `1.0.0` 与 `1.1.0` 两种 MA manifest；仅依赖 `manifest.json`、`summary.json`、`requests.sqlite3` 与 `tokens/` 分片，不硬编码 `pre.csv` 存在 |
| **F2：旧 MA 回放按 `role` 先于 `handle_ns` 排序且遇冲突跳过 `ideal_hit`** | `ma/replay.py#L116-L138`：先判 `max(pre.handle_ns) > min(now.handle_ns)` 置 `warmup_order_conflict` 并跳过回放；否则按 `role, handle_ns, source_record_index` 排序 | KV 工作台使用**完整 2 小时无预热冷起点**，合并 `pre ∪ now` 后严格按 **`(handle_ns ASC, source_role_order ASC, source_record_index ASC)`** 排序（`pre/single=0, now=1`）。即使旧 MA run 存在 `warmup_order_conflict` 导致 `ideal_hit IS NULL`，其已封存 `local_prompt` 与 `token_slice` 依然完全可复用 |
| **F3：共享编码缓存与单源去重已落地** | `ma/pipeline.py#L147-L214` 与 `ma/replay.py#L48-L55`：已提供 `InputContentStore`、`validate_and_normalize_request` (`leading-zero-v1`)、`EncodingCacheStore` (`compute_json_tokens=False`) 与 `collect_resource_telemetry` | `ma_file_2h` 直接复用上述四个公共底座（`consumer_kind="kv_workbench"`、`compute_json_tokens=False`）；0% 重叠冷编码亦可立省 ~40–50% CPU，且绝不跨线复用 `PrefixLedger` 或 `H` |
| **F4：现有 MA 前缀链作用域键格式** | `ma/replay.py#L132-L134` 与 `monitoring/simulation.py#L61-L77`：采用 `chain-sha256-uint32le-v1`，MA 作用域为 `["ma-v1", model_standard_name, instance_uuid]` | KV 工作台严格沿用相同 `chain-sha256-uint32le-v1` 与 `["ma-v1", model_standard_name, instance_uuid]` 块身份哈希规则，确保相同模型/设置/序列下完整块身份与 MA 监控 100% 一致 |
| **F5：Dispatcher 轮转公平性边界** | `monitoring/dispatcher.py#L26-L57`：按 `dispatcher.cursor` 轮转各 Processor，每次 `process_next()` 由各 Processor 独占 `worker.lock` | KV 长任务（2h 编码、事实构建、多点比较）禁止整任务独占 `worker.lock`；冻结 `KvWorkbenchProcessor.process_next()` 每次至多执行**一个可检查点工作单元（目标量子 10 秒，提交于安全请求或单容量点边界）**即释放锁，保障用户监控、MA 监控与诊断 V3 不饿死 |
| **F6：HTTP 守卫头与错误封装规范** | `api/app.py#L90-L124`：监控路由统一采用 `X-TokenScope-Instance-Id` 守卫头与 `{"error": {"code", "message"}}` 错误信封 | KV 工作台冻结独立命名空间 **`/monitoring/kv-workbench/*`**，强制携带 `X-TokenScope-Instance-Id`，全部 `GET` 返回 `Cache-Control: no-store` 且零副作用，不改动任何旧路由或 OpenAPI 既有操作签名 |

---

### 1.2 八模型本地 `config.json` 独立核查与 `KvLayoutSpec` 能力矩阵冻结

经直接读取 `models/` 下全部 8 个模型目录与 4 份本地 `config.json` 并计算完整 SHA256，冻结结果如下（完整机器定义见 [model-layouts-1.0.0.json](../../../contracts/kv-workbench/model-layouts-1.0.0.json)）：

| 模型 ID | 默认 B (`domain.py`) | 本地 `config.json` 存在与 SHA256 | 核查架构与组件构成 | 净载荷计算特性 | KV-S0 布局状态 |
| --- | ---: | --- | --- | --- | --- |
| **GLM-5.3** | 128 | 有 · `3ac72612...572e69` | `GlmMoeDsaForCausalLM`：78 层全 MLA（`kv_lora_rank=512`, `qk_rope_head_dim=64`）+ DSA Indexer（21 `full` / 57 `shared`, `index_head_dim=128`） | **MLA 核心**：`78 × (512+64) = 44,928` 元素/token（FP16 `89,856 B/tok`，B128 约 `11.50 MB/块`），可随精度缩放；DSA Indexer 21 层按 `conditional` 附加组件列明（约 +6%） | **`verified_payload`**（MLA 核心已核；含 Indexer 总计标 `conditional_estimate`） |
| **Qwen3.8-27B** | 896 | 有 · `191e0af2...203aab` | `Qwen3_5ForConditionalGeneration`：16 层 Full-GQA（`kv_heads=4, head_dim=256`）+ 48 层 Linear-SSM（`k_heads=16, v_heads=48, dim=128, conv=4, mamba_ssm_dtype=float32`） | **Full-GQA**：`16×2×4×256 = 32,768` 元素/token（可随精度缩放，B896 BF16 约 `58.72 MB/块`）；**Linear-SSM**：每检查点固定 FP32 状态约 `150.99 MB` + BF16 conv 约 `2.95 MB`，**严禁随 FP8/INT4 等比例缩减** | **`conditional_estimate`**（分层组件已核；检查点驻留密度依赖引擎混合块分配器） |
| **Qwen3.8-Flash-Next** | 896 | 有 · `889658f2...d2e74b` | `Qwen4ExpForConditionalGeneration`：12 层 Full-GQA（`kv_heads=2, head_dim=256`）+ 压缩 Indexer（`kv_heads=1, dim=128, ratio=4`）+ 36 层 Linear-SSM（FP32）+ PLE conv | Full-GQA `12,288` 元素/token（可量化）+ 36 层固定 FP32 状态（不可按 KV 精度缩放）+ Indexer；且现场服务名未核 | **`conditional_estimate`** |
| **GLM-5.3-Flash** | 640 | 有 · `bb8f01c4...f23e9f` | `Glm5NextForConditionalGeneration`：11 层 MLA/DSA（`kv_lora_rank=512, qk_rope_head_dim=0`）+ 34 层 KDA Linear（`heads=64, dim=128, conv=4`） | MLA `5,632` 元素/token（可量化）+ 34 层 KDA 固定状态（FP32 不可按 KV 精度缩放）；B640 为暂定值 | **`conditional_estimate`** |
| **GLM-5.2** | 128 | **无本地 `config.json`** | 仅存 tokenizer 资产 | 缺层数与注意力维度证据，严禁按名称猜 GQA | **`unavailable`** (`MODEL_CONFIG_MISSING`) |
| **Qwen3.6-27B** | 1536 | **无本地 `config.json`** | 仅存 tokenizer 资产 | 缺混合层与注意力配置证据 | **`unavailable`** (`MODEL_CONFIG_MISSING`) |
| **DeepSeek-V4-Flash-0731** | 4096 | **无本地 `config.json`** | 仅存 tokenizer 资产 | 缺 MLA/稀疏层配置证据 | **`unavailable`** (`MODEL_CONFIG_MISSING`) |
| **DeepSeek-V4.1-Flash** | 128 | **无本地 `config.json`** | 仅存 tokenizer 资产 | 缺 CSA2/MLA/FP4 布局配置证据 | **`unavailable`** (`MODEL_CONFIG_MISSING`) |

**冻结规则**：
1. **`unavailable` 布局绝不阻断 KV 数据分析（Page 1）**：全部 8 模型均可完整运行 2 小时前缀事实、两类 CDF、分 APPID 流量画像与热点前缀链分析。
2. **GB 容量曲线严禁借用 DEMO GQA 公式**：当模型布局为 `unavailable` 时，提交 GB 容量比较返回明确错误 `LAYOUT_UNAVAILABLE`（`422`）及原因 `MODEL_CONFIG_MISSING`；若为 `conditional_estimate`（如 `Qwen3.8-27B`），API 与前端必须显式展示其**可量化分量与不可量化 FP32 状态分量**，并用十进制 `Decimal` 整数运算换算 `capacity_blocks = floor(budget_bytes / charge_bytes_per_logical_block)`（`1 GB = 10⁹ bytes`）。
3. **B3 首批目标布局**：以 **`GLM-5.3`（MLA 核心 `verified_payload`）** 与 **`Qwen3.8-27B`（混合组件 `conditional_estimate`）** 作为首批真实模型布局验收对象；补齐其余 4 模型固定 revision 的 `config.json` 后按同一 schema 增量激活，无需改回放代码。

---

### 1.3 回放算法、前缀闭合不变量与离群阈值冻结

所有有限容量回放均共享 **`prefix_leaf_atomic_v1`** 基础框架，保证零孤儿块、严格前缀闭合（`resident(b) => resident(parent(b))`）与 100% 确定性：

1. **完整 2 小时有效集 `E` 与排序**：按 `(handle_ns ASC, source_role_order ASC, source_record_index ASC)` 逐条处理；单条请求输入长度 `L`，冻结有效块大小 `B = block_size * cp_world_size`：
   - 完整块数 `K = floor(L / B)`；可参与命中查询的块数 `limit = floor(max(L - 1, 0) / B)`（保留末 token 限制）；
   - 连续前缀匹配 `h` 块后计量命中 `hit_tokens = max(h - int(mtp), 0) * B`（输入分母恒为 `L`）；
   - 先查后写（本请求不命中自身新写入块）；写入期间本请求已命中及本次已接纳路径受保护；超容量长请求保留头部可容纳前缀并记录 `unadmitted_blocks`，仍完整计量。
2. **六项冻结策略 ID（均经独立 Python 参考解释器验证 Golden 用例通过）**：
   - **基础驱逐（Page 2）**：`lru_leaf_v1`（最旧 touch 叶块，请求内逆序 touch 使头部更新）、`fifo_leaf_v1`（最早接纳叶块）、`lfu_leaf_v1`（驻留期频次最低、同频次最旧 touch 叶块）。
   - **模式 ① 自动抗扫描（Page 3）**：
     - `s3fifo_prefix_v1`：默认 `small_ratio = 0.10`（`small_cap = max(1, floor(C * 0.10))` 当 `C >= 2`），`main_cap = C - small_cap`，`ghost_cap = max(1, main_cap)`（仅存 `block_id` 摘要、**命中 ghost 严格计 miss**）；淘汰仅选非保护叶块，Small 晋升 Main 时同步晋升其在 Small 中的祖先链以维持前缀闭合；当 Small 无可驱逐叶块时回退淘汰 Main 叶块，确保必然终止。
     - `freq_admit_lru_v1`：轻量访问计数表（无 KV 载荷，有界 LRU 元数据上限 `4 * C`），仅访问频次 `>= admit_threshold`（默认 `2`）的块可进入 Main 保护区，未达标块仅停留在小试用区（`trial_ratio = 0.10`），隔离一次性冷流量。
   - **模式 ② 按 APPID / 热点链差异化保护（Page 3）**：
     - `retention_appid_priority_v1`：每 APPID 绑定 `tier ∈ {high, normal, bypass}`、`protection_duration_ns >= 0`、`refresh_mode ∈ {sliding, fixed}`；全局 `protection_cap_ratio ∈ [0.10, 0.80]`（默认 `0.50`）决定 `high_cap = floor(C * protection_cap_ratio)`。
     - **核心语义**：`bypass` 请求允许命中已有缓存但**跳过写入缺失块**；`high` 块超过 `expires_at_ns`（`now_ns >= expires_at_ns`）后**懒降级为 `normal` 优先级而不主动删除**，容量充足时继续可命中；容量紧张时优先淘汰 `normal` 最旧叶块，仅当 `high_count > high_cap` 或无可用 `normal` 叶块时淘汰 `high` 最旧叶块。
     - **验证口径防泄漏**：`validation_mode = "split_h1_to_h2_online"` 时，规则生成仅可读 `[window_start, window_start + 3600s)` 统计，回放评估仅在 `[window_start + 3600s, window_end)` 独立空缓存起跑；`validation_mode = "full_2h_offline"` 显式标记为离线潜力上界。
   - **模式 ③ 硬 TTL 回收成本对照（Page 3 辅助）**：
     - `hard_ttl_lru_v1`：`mode ∈ {sliding, fixed}`，`ttl_ns > 0`，`now_ns >= expires_at_ns` 强制失效并**级联失效全部后代**保持前缀闭合，容量不足由 LRU 兜底。
3. **保守离群阈值冻结（`selection_policy_version = "conservative-mad-v1"`）**：
   - 同规格有效实例数 `n < 5` → `outlier_status = "insufficient_evidence"`（仅选代表 UUID，不追加）；
   - `n >= 5` 时对三个核心流量指标分别检验：`req_per_sec`（绝对差异下限 `>= 0.25 req/s`）、`input_tokens_per_sec`（绝对差异下限 `>= 500 tok/s`）、`mean_input_tokens`（绝对差异下限 `>= 1000 tok`）；
   - 当 `MAD > 0`：同时满足 `robust_z = 0.67449 * |x - median| / MAD > 3.5`、`max(x, median) / max(min(x, median), 1e-9) >= 2.0` 且 `|x - median| >= abs_floor` 才判为离群；
   - 当 `MAD == 0` 且 `median > 0`：同时满足 `max(x, median) / min(x, median) >= 3.0` 且 `|x - median| >= 2 * abs_floor` 判为离群；当 `MAD == 0` 且 `median == 0`：满足 `x >= 2 * abs_floor` 判为离群；
   - 最多追加 2 个最显著离群 UUID（按标准化偏离度降序、UUID 字典序并列破平）；无异常返回 `outlier_status = "none"`。

---

## 2. KV-S0 API 与协议冻结（`kv-workbench-contract 1.0.0`）

完整 JSON Schema 见 [kv-workbench-1.0.0.schema.json](../../../contracts/kv-workbench/kv-workbench-1.0.0.schema.json)。

### 2.1 路由清单（11 项操作，统一前缀 `/monitoring/kv-workbench`）

| 序号 | 方法与路由 | 语义与状态码 | 只读/副作用 |
| ---: | --- | --- | --- |
| 1 | `GET /monitoring/kv-workbench/layouts` | 查询 8 模型独立 `KvLayoutSpec` 能力矩阵与精确组件公式（`200`） | 严格只读 |
| 2 | `POST /monitoring/kv-workbench/scope-plans` | 提交全 UUID 轻量摘要与代表/离群选择计划（支持 `ma_run_full_2h` 与 `ma_file_2h`）；`202` 新建 / `200` 幂等复用 / `409` key 冲突 | 异步入队 |
| 3 | `GET /monitoring/kv-workbench/scope-plans/{plan_id}` | 读取选择计划状态、全 UUID 流量摘要与选定代表/离群列表（`200`） | 严格只读 |
| 4 | `POST /monitoring/kv-workbench/analyses` | 基于已完成 `plan_id` + `plan_manifest_sha256` 提交完整 2h 前缀事实与数据分析任务；`202` / `200` / `409` | 异步入队 |
| 5 | `GET /monitoring/kv-workbench/analyses/{analysis_id}` | 读取分析任务回执、检查点进度、质量与资源遥测（`200`） | 严格只读 |
| 6 | `GET /monitoring/kv-workbench/catalog` | 分页列出已完成 `analyses` 目录（绑定 `catalog_revision`，`offset > 0` 必填 revision）（`200` / `409`） | 严格只读 |
| 7 | `GET /monitoring/kv-workbench/analyses/{analysis_id}/instances/{uuid}/data` | 返回数据页核心概览 KPI、两类 CDF 展示点（`<= 256` 点）、质量覆盖与布局能力（`200`） | 严格只读 |
| 8 | `GET /monitoring/kv-workbench/analyses/{analysis_id}/instances/{uuid}/appids` | 返回按 APPID 拆分的完整流量画像、工作集块数、复用间隔/跨度分位与类型标签（`200`） | 严格只读 |
| 9 | `GET /monitoring/kv-workbench/analyses/{analysis_id}/instances/{uuid}/hotspots` | 分页返回前缀树合并后的热点前缀链明细（支持 `?appid=...&sort=reuse\|tokens\|credited_tokens`）；单条详情走 `.../hotspots/{hotspot_id}`（`200`） | 严格只读 |
| 10 | `POST /monitoring/kv-workbench/comparisons` | 基于固定 `analysis_id` + `facts_digest` + `uuid` 提交驱逐或三模式驻留比较（单次上限 128 逻辑组合，预留 `tier_budgets` 字段）（`202` / `200` / `409` / `422`） | 异步入队 |
| 11 | `GET /monitoring/kv-workbench/comparisons/{comparison_id}/results` | 读取不可变策略曲线点、无限容量参照、模式 ② 必含 `appid_breakdown` 及流式导出入口（`.../export`）（`200`） | 严格只读 |

### 2.2 错误码与幂等表（冻结）

| HTTP | 错误码 | 触发场景 |
| ---: | --- | --- |
| `400` / `422` | `INVALID_ARGUMENT` | 额外字段、非法 UInt/Decimal、超出 128 组合上限、`protection_cap_ratio` 越界、未知模型/精度 |
| `409` | `INSTANCE_MISMATCH` | `X-TokenScope-Instance-Id` 与当前服务实例不匹配 |
| `409` | `SUBMISSION_CONFLICT` | 同一 `submission_key` 绑定了不同来源/参数 |
| `409` | `CATALOG_REVISION_CONFLICT` | 分页 `catalog_revision` 已过期或 `offset > 0` 缺 revision |
| `409` | `SOURCE_UNAVAILABLE` | 依赖的 MA run token 分片或原始内容库缺失/摘要损坏（不静默重算） |
| `422` | `LAYOUT_UNAVAILABLE` | 请求 GB 比较的模型布局状态为 `unavailable`（附 `MODEL_CONFIG_MISSING`） |
| `422` | `UNSUPPORTED_CACHE_MODE` | 增强 `hybrid` 模式（沿用 `domain.capability` 限制） |
| `422` | `V6_TIERED_NOT_ENABLED` | V5 阶段请求 `tier_budgets` 超过 1 层（明确提示分级多槽位仿真于 V6 启用） |
| `503` | `RESOURCE_BUDGET_EXCEEDED` / `STORAGE_UNAVAILABLE` | 磁盘预检不足或受控内存/工作量预算触顶（保留已提交检查点） |

---

## 3. 资源控制、检查点调度与 V6 预留边界

1. **初始工程预算（B0 冻结基准，B1–B3 压力测试校准并记录于 `ResourceTelemetry`）**：
   - 并发度：全服务同时最多 `1` 个 KV 工作单元运行（沿共享 `worker.lock`）；
   - 调度量子：目标 `10 秒`（每批 256 请求 / 16 MiB 编码批或 65,536 块访问 / 1 个策略容量点为最小安全提交边界，提交后即释放锁）；
   - 单条巨型请求保护：复用优化线 `BodyResolver` 准入与分块 token 读取，单条请求原文字节上限 `32 MiB`、单条 token 上限 `524,288`（超限明确记质量原因并排除，绝不静默截断）；
   - 磁盘预检：任务启动前检查 `state_root` 剩余空间至少 `>= max(2 GiB, 2 × 预估事实分片体积)`，不足返 `RESOURCE_BUDGET_EXCEEDED` 而不删除旧成果；
   - API 响应上限：分页默认 `100`、最大 `500`；CDF 展示最多 `256` 精确抽点；热点原文预览最多 `256 KiB` 并标 `truncated: true`。
2. **V6 `TierBudgetSpec` 与 `TieredTrafficStats` 预留**：
   - `ComparisonSubmit` 已包含可选字段 `tier_budgets`（V5 默认省略或单元素 `[L1]`；传入 `>1` 层时 V5 显式返回 `422 V6_TIERED_NOT_ENABLED`）与 `write_policy`；
   - `ComparisonPoint` 已预留可选 `tiered_stats: null`（V6 启用后填充 `l1_hit_tokens` / `l2_hit_tokens` / `l3_hit_tokens` 与层级搬运字节），确保 V5 → V6 协议平滑向后兼容。

---

## 4. B0 退出检查与下一批次（B1）进入条件

- [x] V5 R2 展示增量与 R2 开发方案已获用户明确审批通过；
- [x] Live `src/tokenscope/`（含优化副本已落地的 MA `1.1.0` 单源、`EncodingCacheStore`、`InputContentStore`、`ResourceTelemetry`）已只读核查完毕，零架构冲突；
- [x] 8 个模型本地 `config.json` SHA256 与按层组件公式已逐一核验并冻结于 [model-layouts-1.0.0.json](../../../contracts/kv-workbench/model-layouts-1.0.0.json)；
- [x] 6 项回放策略、完整 2h 合并、离群阈值与在线 1h→1h 切分已由独立参考解释器逐条验证并冻结于 [golden-fixtures-1.0.0.json](../../../contracts/kv-workbench/golden-fixtures-1.0.0.json)；
- [x] 11 项路由 DTO Schema 已冻结于 [kv-workbench-1.0.0.schema.json](../../../contracts/kv-workbench/kv-workbench-1.0.0.schema.json)。

**进入 B1（来源与完整 2h 数据事实编码）前置提醒**：
- 因 V5 产品优化副本当前正在同一工作区进行 `src/tokenscope/` 代码开发与测试，建议待优化线当前代码批次收敛（或用户明确授权 KV 线启动 `src/tokenscope/kv_workbench/` 独立目录编码且确认共享文件 `api/app.py` 接入时机）后再开工 B1，避免并行修改共享入口文件产生合并冲突。
