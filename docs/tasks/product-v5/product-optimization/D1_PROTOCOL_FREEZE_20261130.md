# TokenScope V5 产品优化线：D1 前后端协议统一与契约冻结规范

冻结日期：2026-11-30（Asia/Shanghai）｜契约包版本：`v5-opt-d1-frozen-1.0.0`｜负责人：`6a13aed6-044e-4e3a-b67a-e90eff546d28`

**状态：D1 协议统一与契约冻结已完成（本轮仅冻结协议文档、JSON Schema 与正反例 Fixtures，未开始 B0–B4/F0 产品编码，未修改既有产品源码、统一 HTML 或共享全局文件）。**

**配套机器校验资产**：
- [user-global-2.2.0.schema.json](contracts-d1/user-global-2.2.0.schema.json)（P1 全局排行 + P2 质量溯源）
- [diagnostics-launch-3.1.schema.json](contracts-d1/diagnostics-launch-3.1.schema.json)（P3 协调启动 + P4 采样 3.1/对象停止诊断 + P5 资源遥测）
- [encoding-storage-1.0.schema.json](contracts-d1/encoding-storage-1.0.schema.json)（P6 L1/L2 选择性编码缓存 + 内容去重 + BodyResolver）
- [ma-single-source-1.1.schema.json](contracts-d1/ma-single-source-1.1.schema.json)（P7 MA 单文件内部分窗与 `1.1.0` 单源封存）
- [fixtures.json](contracts-d1/fixtures.json)（覆盖正常、空集、零分母、>2^53 整数、精确阈值边界、旧版兼容、同源复用/重试、大 JSON 停止、0% 重叠/L1/L2 遥测、长文件拒绝与版本冲突的正反例集）

---

## 0. 冻结边界与旧契约零破坏声明

| 既有契约 | 冻结状态 | 保护规则 |
| --- | --- | --- |
| `ViewSnapshot` 1.0.0（[monitoring_view_v41_openapi.json](../../../../src/tokenscope/api/monitoring_view_v41_openapi.json)） | **零变更** | Ajv `removeAdditional: false` 严格校验；不增删字段。总览第 3 主卡“请求平均输入长度”由前端基于既有 `metrics.totals.prompt_tokens (P)` 与 `metrics.request_count (N)` 用 `BigInt` 精确派生，折叠区精确总量保留 |
| `/monitoring/user-v2/*` 原 14 操作（`user-contract 2.1.0`） | **签名零变更** | 保留全部 14 个路由与既有 DTO（`RankRow`、`Ranking`、`Quality` 等 `extra="forbid"`）；本版升级 `user-contract 2.2.0` 仅以 additive 方式新增路由，前端锁测试同时断言原 14 操作签名等价 |
| `/monitoring/ma/runs` 双文件 Submit（`schema_version="1.0.0"`） | **零变更** | 保持 `pre_file_ref != now_file_ref` 与两小时连续校验；单文件能力走独立内部适配入口 |
| `/diagnostics/v3/source-preparations` 与 `/tasks` | **向后兼容** | 保留原有两步调用接口；新增独立协调启动接口 `/diagnostics/v3/coordinated-launches` |
| [TokenScope V5 统一 HTML](../frontend-demo/index.html) | **原字节保持** | 不改动展示基线，不新增 MA 分窗 UI 或个人 prompt 按钮 |

**通用线缆与数值约定（全契约强制）**：
- 所有模型禁止额外字段（`additionalProperties: false` / Pydantic `extra="forbid", strict=True`）。
- 所有计数、Token、字节、纳秒、偏移、版本序号均以**规范十进制字符串**传输（`UInt`: `^(0|[1-9][0-9]*)$`，`PositiveIntText`: `^[1-9][0-9]*$`），前端全程使用 `BigInt` 或精确分数运算，禁止以 IEEE-754 `Number` 参与阈值比较、大整数排序或纳秒运算。
- 所有只读接口（`GET`）严格无副作用，绝不触发纠正、编码、回放、绑定、建索引或异常准备，响应头带 `Cache-Control: no-store`。
- 服务实例守卫沿用既有头：`/monitoring/user-v2/*` 与 `/monitoring/ma/*` 使用 `X-TokenScope-Instance-Id`；`/diagnostics/v3/*` 使用 `X-TokenScope-Service-Instance`（与既有 [diagnostics_v3.py](../../../../src/tokenscope/api/diagnostics_v3.py#L38) 一致）；`/analysis-runs/*` 使用 `X-TokenScope-Instance-Id`。

---

## 1. 专项设计冻结：用户监控与 MA 监控 0% 重叠／字段差异时的选择性跳过策略

针对用户 2026-11-30 提出的边界问题——**“若用户监控与 MA 监控确实不存在可复用的 hash 链（数据完全不同），且 MA 数据比用户监控多出很多字段，应如何处理？”**——D1 正式冻结以下工程契约，纳入 P5/P6：

### 1.1 明确区分两类“hash 链”与两类“额外字段”

1. **严禁跨线复用模拟层前缀 hash 链（`PrefixLedger`）与 `H`**：
   - 现有 [simulation.py](../../../../src/tokenscope/monitoring/simulation.py#L61-L73) 的 `chain-sha256-uint32le-v1` 显式绑定作用域（用户监控按 `appid`，MA 按 `["ma-v1", model_standard_name, instance_uuid]`），且回放序列、预热窗口与缓存域完全不同。
   - **冻结规则**：即使两条线请求 100% 重合，也**绝不共享 `PrefixLedger` 或 `ideal_cached_input_tokens (H)`**；可复用的仅是**确定性编码产物（Token IDs 等）**。
2. **MA 的两类额外字段分别处理**：
   - **第一类：CSV 外围列更多**（MA 相比用户 CSV 多出 `instance_uuid`、`request_time`、`prompt_tokens`、`cached_tokens`、`model_standard_name`）：这些列完全在 `request_input` 之外，**不进入编码输入**，对 L1 缓存键零影响。
   - **第二类：`request_input` JSON 内部多出非模板字段**（如 MA 网关记录了额外的 `stream`、`max_tokens`、`user`、`metadata`、`temperature`/`top_p` 或空白符差异，但 `messages`/`tools`/模板选项一致）：若只做单层原始 JSON 哈希（L1），会导致全部 miss。因此本契约冻结 **L1 + L2 两级精确缓存**，绝不做模糊字段裁剪或重排 `tools`。

### 1.2 逐条“先查后分流”两级选择性跳过流水线（Per-Record Check-Then-Split）

编码阶段绝不做“全复用或全不复用”的粗粒度假设，而是按每批有效请求（默认 `batch_rows=256` / `batch_bytes=16MiB`）执行严格分流：

```mermaid
flowchart TD
  A[输入批次: N 条已规范化有效记录] --> B{阶段启动短路检查:<br/>该 encoder_partition 历史缓存为空?}
  B -->|是| C[跳过跨运行 L1 查库, 仅做批内/运行内精确去重]
  B -->|否| D[Step 1: 批量查询 L1 body_cache_key_v1]
  D --> E[L1 命中子集]
  E --> E1{是否缺 json_tokens 且<br/>调用方需要 json_tokens?}
  E1 -->|否| DONE1[直接复用 prompt_ids + 瘦身证据<br/>跳过 render 与全部 BPE]
  E1 -->|是| E2[仅对该子集补算 plain raw json_tokens<br/>并回填缓存; 仍跳过 render 与 full BPE]
  D --> F[L1 未命中子集 -> 批内按 body_key 去重]
  C --> F
  F --> G[Step 2: 仅对唯一 L1 miss 执行 ModelEncoder.render]
  G --> H{历史 L2 分区非空?}
  H -->|是| I[批量查询 L2 rendered_cache_key_v1]
  H -->|否| K[唯一 L1+L2 双 miss 子集]
  I --> J[L2 命中子集: 校验后直接复用 prompt_ids<br/>跳过昂贵 Rust full/segment BPE]
  I --> K
  K --> L[Step 3: 仅对双 miss 唯一子集执行 Rust BPE Tokenize]
  L --> M{调用方需要 json_tokens?}
  M -->|用户监控: True| M1[同时算 plain raw json_tokens]
  M -->|MA 监控: False| M2[跳过 plain raw Tokenize<br/>冷 miss 立省 ~40-50% 算力]
  M1 --> N[原子写回 L1/L2 缓存并按原批次顺序展开全部 N 条]
  M2 --> N
```

### 1.3 0% 重叠场景下的四项硬保障

| 保障维度 | 冻结机制 | 效果与边界 |
| --- | --- | --- |
| **1. 正确性零退化** | 所有 L1/L2 miss 均无缝回退至标准 `ModelEncoder` 编码；原批次顺序、重复行计数 `N`、来源行号和独立回放 100% 不变 | 0% 重叠时输出与关缓存逐条 bit-exact 一致 |
| **2. 零/极低探测开销** | ① 阶段启动做 1 次 `EXISTS(encoder_partition)` 短路，冷库 0 次跨运行查表；② 热库按主键批量 `IN` 查询 256 条 < 1 ms（6 万条总计 < 0.25 s）；③ 若连续多批命中率为 0 可记录遥测并允许运行配置 `encoding_cache_mode = "auto" \| "read_only" \| "write_only" \| "disabled"` | 不会因查缓存拖慢 0% 重叠场景 |
| **3. MA 专属保底收益（0% 重叠仍提速）** | 经 D0 源码核实，[ma/replay.py](../../../../src/tokenscope/monitoring/ma/replay.py#L43-L67) 从未存储或消费 `json_tokens`。冻结 `EncodingBatchService.encode_batch(..., compute_json_tokens: bool = True)`：MA 传 `False`，跳过对原始 JSON 的 `plain.encode_batch_fast`，仅在缓存中存 `json_tokens = null` | **即使 User 与 MA 0% 重叠，MA 冷编码直接免除一半 Rust Tokenize（~40–50% CPU 节省）**；若后续 User 命中 MA 条目，只需补算 `json_tokens` 并回填，仍省去渲染与主模板 BPE |
| **4. 单文件内重复与重跑收益** | 即使 User↔MA 0% 重叠，同一文件内重复请求（重试、固定模板探活）经批内/运行内去重仅编码 1 次；同一文件修改 `block_size`/`cp_world_size`/`mtp`/`prefix_cache_enabled` 或 MA 切窗重跑 100% 命中 L1 | 所有跳过与回退统计如实落入 `ResourceTelemetry.encoding_cache` |

---

## 2. P1：`user-contract 2.2.0` 全服务搜索与排行契约

### 2.1 路由与版本升级规则

- **新增路由 1**：`GET /monitoring/user-v2/global-rankings`（必填头：`X-TokenScope-Instance-Id`）
- **新增路由 2**（见 P2）：`GET /monitoring/user-v2/runs/{user_run_id}/quality-provenance`（必填头：`X-TokenScope-Instance-Id`）
- **版本升级**：`/monitoring/user-v2/*` 路由 `x-user-contract-version` 升为 `"2.2.0"`，操作总数由 14 增至 **16**；前端 `assertUserContract` 同步升级为：
  1. 校验 16 个操作与 `hv2-2.2.0.openapi.json` 一致；
  2. 额外断言原有 14 个 `2.1.0` 操作（除 `x-user-contract-version` 标记外）解析后签名与 `hv2-2.1.0` 冻结快照**逐字节等价**。

### 2.2 查询参数（`GlobalRankQuery`，`extra="forbid"`）

| 参数 | 类型与约束 | 默认值 | 说明 |
| --- | --- | --- | --- |
| `catalog_revision` | `Revision` (`^(0\|[1-9][0-9]*)$`) \| `null` | `null` | `offset > 0` 时必填；与服务端当前版本不同返 `409 CATALOG_REVISION_CONFLICT` |
| `bin_width` | `1000 \| 2000 \| 5000` | `5000` | 仅影响 `typical_compute_tokens` 与 `representative_bin` |
| `appid_contains` | `string` (1..4096) \| `null` | `null` | 区分大小写字面子串（`instr(appid, ?) > 0`） |
| `common_name` | `string` (1..4096) \| `null` | `null` | 精确匹配模型服务名 |
| `model_id` | `ModelId` \| `null` | `null` | 精确匹配 8 个受支持模型 ID |
| `long_low_recommended_only` | `boolean` | `false` | 仅返回严格满足长输入低命中推荐条件的对象 |
| `sort` | `"mean_input_tokens" \| "request_count" \| "ideal_hit_rate" \| "total_ideal_compute_tokens" \| "typical_ideal_compute_tokens"` | `"mean_input_tokens"` | 排序指标（与已批准统一 HTML 5 项排序一致） |
| `direction` | `"desc" \| "asc"` | `"desc"` | 仅控制主排序键方向，**绝不反转并列键** |
| `mean_input_tokens_min` / `_max` | `DecimalText` \| `null` | `null` | 精确有理数闭区间 `[min, max]` |
| `request_count_min` / `_max` | `Count` (`^(0\|[1-9][0-9]*)$`) \| `null` | `null` | 精确整数闭区间 |
| `ideal_hit_rate_min` / `_max` | `DecimalText` (`0..1`) \| `null` | `null` | 精确有理数闭区间（前端输入 `0–100%` 转为 `0..1` 十进制字符串） |
| `total_ideal_compute_tokens_min` / `_max` | `Count` \| `null` | `null` | 精确整数闭区间 |
| `typical_ideal_compute_tokens_min` / `_max` | `DecimalText` \| `null` | `null` | 精确有理数闭区间 |
| `offset` | `Unsigned` (<= `2^63-1`) | `"0"` | 全局排序过滤后的偏移量 |
| `limit` | `integer` (`1..1000`) | `20` | 每页行数（前端默认 20） |

**校验规则**：任意 `min > max` 或 `ideal_hit_rate` 超出 `[0, 1]` 返 `422 INVALID_ARGUMENT`；`offset > 0` 且缺少 `catalog_revision` 返 `409 CATALOG_REVISION_CONFLICT`。

### 2.3 精确排序与响应结构（`GlobalRankingPage`）

- **默认集合策略**：`latest_registered_published_run_per_appid_model_service`，按 `(appid, model_id, common_name)` 取 `state = 'ready'` 且注册顺序 `rowid` 最大者；从 `global_catalog.sqlite3` 读取，GET 零磁盘索引重扫。
- **固定排序 SQL 语义**：
  `ORDER BY {sort_col} IS NULL ASC, {sort_col} COLLATE EXACT {direction}, appid COLLATE BINARY ASC, model_id COLLATE BINARY ASC, common_name COLLATE BINARY ASC, user_run_id COLLATE BINARY ASC`
  （`NULL` 恒排末尾；`EXACT` 使用 Python `Fraction` 精确比较，禁浮点 `CAST`）。
- **核心响应字段**（完整 Schema 见 [user-global-2.2.0.schema.json](contracts-d1/user-global-2.2.0.schema.json)）：
  - `service_instance_id`、`contract_version: "2.2.0"`、`catalog_revision`、`default_policy`、`bin_width`、`total`、`next_offset`
  - `coverage`: `{ status: "complete" | "partial_degraded", published_user_runs, default_group_count, unbound_base_runs_count, corrupted_or_pending_runs_count, available_services: [{ common_name, model_id, default_group_count }] }`
  - `rows[]`（`GlobalRankRow`）：
    - `source`: 完整 `TraceSource`（含 `base_run_id`、`user_run_id`、`common_name`、`model_id`、`index_revision`、`input_sha256`、`manifest_sha256`、`settings_sha256`、`encoder_identity`、`asset_identity`、`file_observed_time_range_utc`、`range_kind: "entire_appid_valid_set"`）
    - `appid`、`registration_order`、`is_default: true`、`history_run_count`（该 `(appid, model_id, common_name)` 已发布历史总数，供“历史”按钮提示）
    - `request_count (N)`、`total_prompt_tokens (P)`、`total_ideal_cached_tokens (H)`、`total_ideal_compute_tokens (C)`、`prompt_p90`
    - `mean_input_tokens`: `{ numerator: P, denominator: N } | null`（仅 `N == 0` 时 `null`；`N > 0 && P == 0` 为 `{"numerator": "0", "denominator": N}`）
    - `ideal_hit_rate`: `number | null`（`P == 0` 为 `null`）+ `ideal_hit_rate_exact`: `{ numerator: H, denominator: P } | null`
    - `typical_compute_tokens`: `Fraction`、`representative_bin`: `ModeBin`、`tie_count`
    - `long_low_recommendation`: `{ recommended: boolean, rule_version: "long-low-v1", mean_gt_10000: boolean, hit_lt_50pct: boolean, sample_count: N, small_sample_notice: boolean }`（严格按整数 `N > 0 && P > 0 && P > 10000*N && 2*H < P` 判定；`small_sample_notice` 仅作提示如 `N < 30`，绝不阻断推荐）

---

## 3. P2：分阶段质量溯源契约（`QualityProvenanceV2`）

- **端点**：
  - `GET /analysis-runs/{run_id}/quality-provenance?scope=file` 或 `?scope=appid&appid={appid}`
  - `GET /monitoring/user-v2/runs/{user_run_id}/quality-provenance?scope=file|appid&appid=...`（转发至其绑定 `base_run_id`，并附 `user_run_id` 与 `index_revision`）
- **向后兼容**：原 `ViewSnapshot.quality` 与 `User.Quality` 零改动；读取旧 V4.1 运行时返回 `provenance_version: "legacy_v1_compat"`，已具备字段如实填充，缺失的补零细分字段明确返回 `null`（不编造 0）。
- **新运行严格守恒公式（`provenance_version: "quality-provenance-2"`）**：
  - 当 `scope == "file"`：
    - `records_read == encoded_valid + rejected_by_stage.csv + rejected_by_stage.syntax + rejected_by_stage.schema + rejected_by_stage.encoding`
    - `skipped_rows == records_read - encoded_valid`（与旧 `Quality.skipped_rows` 严格相等）
    - `normalization.syntax_repaired_leading_zero == normalization.repaired_and_encoded + normalization.repaired_then_rejected_schema + normalization.repaired_then_rejected_encoding`
    - `normalization.rule_version`: `"leading-zero-v1"`，`repaired_fields`: `["temperature", "top_p"]`
  - 当 `scope == "appid"`：
    - 仅统计已归属该 `appid` 的记录；无法归属 `appid` 的坏行留在 `file` 级，绝不分摊；显式带 `unattributed_file_skips_in_file_scope: true`。

---

## 4. P3：长低确认与同源任务协调启动契约（`CoordinatedLaunch` v3.1）

### 4.1 端点与语义

- `POST /diagnostics/v3/coordinated-launches`（头：`X-TokenScope-Service-Instance`，状态码：`202` 新建 / `200` 复用或返回已有终态）
- `GET /diagnostics/v3/coordinated-launches/{launch_id}`（查询协调状态与关联 `preparation_id` / `task_id` / `report_url`）
- `GET /diagnostics/v3/coordinated-launches?reuse_key={digest}`（只读按 `reuse_key` 查询当前最新状态，页面打开时可展示“已有进行中/已完成任务”而不提交新任务！）
- `GET /diagnostics/v3/capabilities`：additive 增加 `coordinated_launch_enabled: true`、`coordinated_launch_url: "/diagnostics/v3/coordinated-launches"`、`sampling_versions: ["diagnostics-sampling-3", "diagnostics-sampling-3.1"]`。

### 4.2 请求体（`CoordinatedLaunchRequest`）

- `submission_key`: `string` (`1..128`)
- `source`: `SourceSelection`（强约束：当 `source_kind == "user_v2"` 时 **`expected_index_revision` 必填**；来自推荐入口的整 appid 分析 `window` 必须为 `null`，**严禁把 `file_observed_time_range_utc` 填入 `window`**）
- `direction`: `"low_hit"`
- `discovery_mode`: `"automatic"`
- `mode`: `"reuse_or_create" | "retry"`（默认 `"reuse_or_create"`）
- `previous_attempt_id`: `string | null`（仅 `mode == "retry"` 可填）

### 4.3 `reuse_key` 构成与事务状态机

- **后端计算 `reuse_key`**（在 `BEGIN IMMEDIATE` 事务内校验来源仍可读后生成）：
  ```text
  reuse_key = "reuse:" + sha256(canonical({
    "service_instance_id": instance_id,
    "source_kind": source.source_kind,
    "base_run_id": pinned_base_run_id,
    "user_run_id": source.user_run_id,
    "index_revision": pinned_index_revision,
    "manifest_sha256": source_manifest_sha256,
    "appid": source.appid,
    "window": source.window,
    "direction": "low_hit",
    "discovery_mode": "automatic",
    "sampling_version": "diagnostics-sampling-3.1",
    "diagnostic_algorithm_version": current_diag_algo_version,
    "policy_profile_class": "automatic_v31"
  }))
  ```
- **原子决策表（防双击／多标签／并发竞态）**：

| 场景 | 服务端事务决策 | HTTP | `launch_status` |
| --- | --- | --- | --- |
| 同 `submission_key` 且绑定一致 | 返回原回执（幂等） | `200` / `202` | 同原记录 |
| 同 `submission_key` 但来源/mode 不一致 | 拒绝 | `409` | 错误 `SUBMISSION_CONFLICT` |
| `mode="reuse_or_create"` 且同 `reuse_key` 存在活跃任务（`queued` / `running`） | 原子复用，不新建 preparation/task | `200` | `"reused_active"` |
| `mode="reuse_or_create"` 且同 `reuse_key` 存在已完成可读诊断报告 | 原子复用，直接附 `task_id` 与 `report_url` | `200` | `"reused_completed"` |
| `mode="reuse_or_create"` 且同 `reuse_key` 最新为终态失败/停止/中断（`stopped`/`failed`/`interrupted`） | 返回该终态及 `stop_diagnostics` / 部分结果摘要，**不静默重跑、不永久锁死** | `200` | `"existing_terminal"` |
| `mode="retry"`（必须新 `submission_key`）或无匹配记录 | 原子创建新 `attempt`（`attempt_number = prev + 1`），入队 `preparation_id` 并登记完成后自动衔接创建 `task_id` | `202` | `"created"` |

---

## 5. P4：`diagnostics-sampling-3.1` 采样清单与对象级停止诊断契约

- **版本升级**：`SampleManifest31.version = "diagnostics-sampling-3.1"`，完全向后兼容读取既有 `diagnostics-sampling-3`。
- **关键新增字段**：
  - `verification_mode`: `"full_directory_seal" | "scoped_member_and_manifest_seal"`（明确区分全目录审计与分层受控校验，严禁静默跳 SHA）。
  - `decision.exclusion_counts` 新增受控排除原因码：`"RECORD_JSON_NODE_LIMIT"`、`"RECORD_JSON_DEPTH_LIMIT"`（与既有 `UNENCODED_RECORD`、`RECORD_BYTE_LIMIT`、`RECORD_TOKEN_LIMIT` 并列，仍满足 `parent_count == admitted_count + excluded_count` 守恒）。
  - `decision.limits` 扩展：`max_record_json_nodes`（默认 `200000` 或按校准 profile）、`max_record_json_depth`（默认 `128`），在准备与诊断（`sample_source.py`）两阶段强制保持一致。
- **对象级停止诊断（`StopDiagnostics`，写入 `Execution3.telemetry.stop_diagnostics` 与 `CoordinatedLaunchReceipt.stop_diagnostics`）**：
  - 字段：`reason_code`、`phase`、`target_kind`（`"manifest" | "summary" | "evidence_json" | "token_slice_json" | "request_input" | "sample_view" | "unknown"`）、`source_record_index`（`UInt | null`）、`measured_bytes`、`measured_nodes`、`measured_depth`、`limit_bytes`、`limit_nodes`、`limit_depth`、`excluded_by_node_limit_count`、`admissible_count_remaining`。
  - **隐私与安全约束**：严禁在 `StopDiagnostics` 或任何错误消息中包含 `request_input` 原文或片段。

---

## 6. P5：`ResourceTelemetry` v1 统一资源与缓存遥测契约

附加于基础运行 `summary.json`、MA `summary.json` 及诊断 `worker-result.json` 的独立 `resource_telemetry` 块（与业务计量 `N/P/H/C` 严格分离）：

- `schema_version`: `"resource-telemetry-1"`
- `process`: `{ rss_current_bytes, rss_peak_bytes, vm_peak_bytes, rss_peak_scope }`
- `cgroup`: `{ version: "v1" | "v2" | "none", limit_bytes: UInt | null, usage_bytes: UInt | null, rss_bytes: UInt | null, file_cache_bytes: UInt | null, max_usage_bytes: UInt | null, failcnt: UInt | null, oom_killed_observed: boolean | null }`
  （明确区分 `rss_bytes` 与 `file_cache_bytes`，绝不将单点 RSS 宣称为全程峰值，也不将 cgroup v1 哨兵 `>=2^60` 当真实限额）
- `disk`: `{ state_root_free_bytes_before, state_root_free_bytes_after, run_directory_bytes, sqlite_bytes, token_shards_bytes, input_snapshot_mode: "hardlink" | "copy" | "content_ref" }`
- `verification`: `{ mode, bytes_read, elapsed_ms }`
- `encoding_cache`: `{ mode: "auto" | "read_only" | "write_only" | "disabled", empty_partition_short_circuit: boolean, candidates: UInt, l1_hits: UInt, l1_hits_backfilled_json_tokens: UInt, l2_hits: UInt, intra_run_dedup_hits: UInt, misses: UInt, corrupt_fallbacks: UInt, json_tokens_skipped_for_ma: UInt, probe_elapsed_ms: UInt }`

---

## 7. P6：内部存储、L1/L2 编码缓存与 `BodyResolver` 抽象契约

完整 JSON Schema 见 [encoding-storage-1.0.schema.json](contracts-d1/encoding-storage-1.0.schema.json)。

### 7.1 `EncodingCacheStore`（`<state_root>/encoding-cache/v1/`）

- **L1 键（有效正文级）**：
  `body_cache_key_v1 = sha256(canonical({ "schema": 1, "level": "L1", "effective_raw_sha256", "encoder_identity", "recipe_digest", "runtime_versions" }))`
  - 其中 `runtime_versions = { "tokenizers": ..., "transformers": ..., "normalizer_rule_version": "leading-zero-v1" }`；`recipe_digest` 对 DeepSeek 模型为 `deepseek_recipe` 模块源码 SHA256，其余模型为 `null`。
  - **保持既有 `encoder_identity` 字符串语义零变更**，不破坏旧 run。
- **L2 键（渲染后文本级，应对 MA 含额外 JSON 字段）**：
  `rendered_cache_key_v1 = sha256(canonical({ "schema": 1, "level": "L2", "rendered_sha256", "special_ranges_sha256", "encoder_identity", "runtime_versions_bpe" }))`
- **缓存值（`EncodingCacheEntry`）**：
  - `prompt_tokens`、`prompt_digest`、`token_slice`（指向缓存区只读 uint32 分片）、`json_tokens`（`UInt | null`，MA 首次写入可为 `null`，User 命中时补算并原子更新）、`rendered_sha256`、`rendered_characters`、`rendered_utf8_bytes`、`special_ranges_count`、`source_fields_count`、`effective_options`、`evidence_schema_version: 2`。
- **一致性与容错**：写入经 `.partial` → SHA256 → `fsync` → 原子 `rename` → SQLite `BEGIN IMMEDIATE` 提交；读取时强制校验 `token_slice.sha256`，任何缺片或摘要失配记 `corrupt_fallbacks += 1` 并自动回退重算。

### 7.2 `InputContentStore` 与预留 B2b `BodyResolver`（与 KV 线共享）

- **`InputContentStore`**（B2a 必入）：`<state_root>/content-inputs/<sha256[:2]>/<sha256>.csv` + `refs.sqlite3`（登记 `(content_sha256, consumer_kind, consumer_id)`），run 内 `input.csv` / `source.csv` 优先同卷硬链接，引用计数 > 0 禁止删除。
- **`BodyResolver`**（B2a 冻结抽象，B2b 落地冷/热分块实现）：
  - 统一只读方法：`resolve_body_meta(run_id, source_record_index) -> BodyMeta(raw_sha256, effective_sha256, utf8_bytes, json_nodes, json_depth)`、`read_effective_body(run_id, source_record_index, max_bytes) -> str`、`stream_effective_body(run_id, source_record_index, chunk_bytes) -> Iterator[bytes]`。
  - 同时支持 `legacy_sqlite_inline`（旧 V4.1 与 B2a）与 `indexed_body_chunks_v1`（B2b），确保 `views.py`、`explain_encoding`、`analysis_common/source.py`、`source_preparation.py` 以及 **V5 KV 同事工作台** 统一接入、零重复适配。

---

## 8. P7：MA 单文件内部分窗与 `1.1.0` 单源封存契约

完整 Schema 见 [ma-single-source-1.1.schema.json](contracts-d1/ma-single-source-1.1.schema.json)。

- **入口（仅 CLI 与内部 API，无任何产品前端界面）**：
  - CLI：`tokenscope ma-submit-single --json '{...}'`
  - HTTP：`POST /monitoring/ma/single-source-runs`（头：`X-TokenScope-Instance-Id`，状态码：`202`）
- **请求体（`MaSingleSourceSubmit`）**：
  - `submission_key`、`file_ref`、`model_standard_name`、`model_id`、`source_timezone: "UTC"`
  - `window_override`: `{ pre_start, now_start, now_end } | null`（若提供须严格满足连续两个整小时 `now_start - pre_start == 1h` 且 `now_end - now_start == 1h`）
  - `outside_window_policy`: `"reject" | "record_and_exclude"`（当 `window_override == null` 时强制仅允许 `"reject"`！）
- **默认双窗推导与长文件护栏**：
  - 未传 `window_override` 时，流式扫描获取最早有效 `request_time` 所在 UTC 整小时 `t0`，推导 `pre = [t0, t0+1h)`、`now = [t0+1h, t0+2h)`；`t0+1h` 归 `now`，`t0+2h` 为窗外。
  - 若存在任意窗外有效记录且未显式提供 `window_override` + `"record_and_exclude"`，拒绝并返 `422 AMBIGUOUS_MULTI_HOUR_FILE`，载荷 `details` 含 `observed_min_request_time_utc`、`observed_max_request_time_utc`、`inferred_t0_utc`、`outside_window_count`、`hourly_buckets[]`（最多 72 桶 + 溢出计数），指引在 CLI/个人 prompt 中显式指定目标 2h 窗口。
- **封存与跨线兼容**：
  - `window_manifest.json` 守恒：`records_read == pre_count + now_count + outside_window_count + unparseable_time_count`。
  - 单源封存 `manifest.json` 使用 `schema_version = "1.1.0"`，必含 `source.csv`、`window_manifest.json`、`requests.sqlite3`、`summary.json`；`requests.sqlite3` 表结构与 `(role, source_record_index)` 语义与 `1.0.0` 完全一致，保证现有 MA 目录/详情/可用性与 **V5 KV 工作台 `ma_run_now`** 无缝读取。

---

## 9. P8：前端接入与精确数值边界契约

1. **总览第 3 主卡（`Overview.tsx`）**：
   - 原第 3 卡“原始 JSON Token”原位替换为 **“请求平均输入长度”**，其余五卡不变。
   - 精确计算规则：从 `ViewSnapshot.metrics` 取 `P = BigInt(totals.prompt_tokens)`、`N = BigInt(request_count)`：
     - `N === 0n` → 显示 `—`（不可显示 `0`）；
     - `N > 0n && P === 0n` → 显示 `0`；
     - `N > 0n && P > 0n` → 用 `BigInt` 精确四舍五入至小数点后 2 位（`(P * 100n + N / 2n) / N`），`title` 提示精确分数 `P / N Token`；
   - “查看精确 Token 总量”折叠区保留全部 5 项原有精确总量（含 `json_tokens`）。
2. **全服务搜索与排行（`Ranking.tsx`）**：
   - 接入 `GET /monitoring/user-v2/global-rankings`，默认按 `mean_input_tokens desc` 排序，每页 20 条；
   - 筛选与排序全部下推服务端，禁止前端拼接多服务前 20 条；
   - 遇到 `409 CATALOG_REVISION_CONFLICT` 时提示版本更新并自动重读首屏（最多 1 次）；
   - 显示行级 `file_observed_time_range_utc`（明确标注“文件观测范围，非租户裁剪窗”），点击“历史”只读查询 `GET /monitoring/user-v2/runs?appid=...&common_name=...&model_id=...`。
3. **长输入低命中推荐与确认**：
   - 前端直接消费服务端 `long_low_recommendation.recommended`（总览页亦可用同等 `BigInt` 精确式 `N > 0n && P > 0n && P > 10000n * N && 2n * H < P` 互验，绝不以展示舍入值判断）；
   - 推荐仅展示按钮与确认弹窗，确认后调用 `POST /diagnostics/v3/coordinated-launches`（固定 `TraceSource`、`expected_index_revision`、`window: null`）；
   - 按钮防连点仅作体验层，权威幂等与并发唯一由后端 `reuse_key` 事务保障；展示 `reused_active` / `reused_completed` / `existing_terminal` 状态，失败时允许用户显式点“重试分析”触发 `mode: "retry"`。
4. **数据质量折叠区**：
   - 保留原有摘要行；展开后只读请求 `QualityProvenanceV2` 展示 `normalizer_rule_v1` 补零纠正数与互斥分阶段拒绝计数（旧 run 明确标注“历史版本运行，无补零分阶段明细”）。

---

## 10. 统一错误码、HTTP 状态码与重试约定

| 错误码 | HTTP | 所属契约 | 是否可原样重试 | 客户端／调用方处理约定 |
| --- | :---: | --- | :---: | --- |
| `INSTANCE_MISMATCH` / `SERVICE_INSTANCE_MISMATCH` | `409` | 全部 | 否 | 重新加载服务实例身份与目录 |
| `CATALOG_REVISION_CONFLICT` | `409` | P1 | 否 | 清空 `catalog_revision` 与 `offset`，重读第 1 页 |
| `SUBMISSION_CONFLICT` | `409` | P3/P7 | 否 | 同 `submission_key` 载荷冲突，需修正输入或换新 key |
| `INDEX_REVISION_CONFLICT` | `409` | P3 | 否 | 固定历史版本已变更，提示用户刷新来源，不静默替换 |
| `SOURCE_CHANGED` / `RESULT_SEAL_INVALID` | `409` | P3/P4 | 否 | 来源封存或内容摘要校验失败，阻断任务并提示核查 |
| `INVALID_ARGUMENT` | `422` | 全部 | 否 | 参数校验失败（如区间反转、`window` 非空、缺少 `expected_index_revision`） |
| `AMBIGUOUS_MULTI_HOUR_FILE` | `422` | P7 | 否 | MA 单文件跨多小时且未配窗；按 `details.hourly_buckets` 显式传 `window_override` 重提 |
| `NO_ADMISSIBLE_SAMPLE` | `422` | P4 | 否 | 作用域内无满足节点/字节/Token 预算的完整请求；展示 `exclusion_counts` 与对象诊断，不报“无异常” |
| `JSON_NODE_LIMIT` / `JSON_DEPTH_LIMIT` | `409` | P4 | 仅调整范围后 | 仅在元数据或单条排除后仍不可处理时作为停止码返回，附 `stop_diagnostics` |
| `VIEW_INDEX_NOT_READY` / `GLOBAL_CATALOG_NOT_READY` | `503` | P1/P2 | 是（退避） | 后台投影重建中，稍后重试 |
| `STORAGE_UNAVAILABLE` | `503` | 全部 | 是（同 key） | 磁盘/IO 临时不可用，用原 `submission_key` 幂等重试 |

---

## 11. 迁移、旧数据只读兼容与回退策略

1. **旧 state 零迁移破坏**：不改写既有 V4.1 `runs/`、`user_monitoring/`、`ma/runs/` 或 `diagnostics-v3/` 数据；新运行写新格式字段，旧读取路径完整保留。
2. **显式后台补建**：`global_catalog.sqlite3` 首次启动或维护时仅通过后台显式 backfill 扫描已发布 `user_monitoring/*.sqlite3` 构建，不重编码、不修改封存索引，GET 绝不触发补建。
3. **可控回退**：
   - 停用全局侧投影可无缝回退至既有 14 个 `/monitoring/user-v2/*` 单 run 端点；
   - 将 `encoding_cache_mode` 置 `"disabled"` 可立即关闭 L1/L2 缓存回到纯原生编码路径；
   - `verification_mode` 可按配置切回 `"full_directory_seal"` 做全目录强审计。

---

## 12. D1 冻结核验与退出记录

- **机器校验结果（2026-11-30）**：使用 `python3` + `jsonschema 3.2.0` 对 [fixtures.json](contracts-d1/fixtures.json) 全部 13 组正反例（9 组正例 + 4 组反例）及语义守恒不变量（`P == H + C`、`long_low_recommendation` 整数边界、`QualityProvenanceV2` 互斥分阶段守恒、`EncodingCacheTelemetry` 候选计数守恒）执行验证，**13/13 全部通过**（正例 0 错误，反例 100% 被拒）。
- **冻结资产校验摘要**：

| 文件 | 字节数 | SHA256 |
| --- | ---: | --- |
| [user-global-2.2.0.schema.json](contracts-d1/user-global-2.2.0.schema.json) | 11,817 | `73eb25246623287aca169efb438ac60e6b1d73ca78b521e6dc27093064ab9eda` |
| [diagnostics-launch-3.1.schema.json](contracts-d1/diagnostics-launch-3.1.schema.json) | 12,501 | `f3a53cadcaadc73f308a5de96902399c2c6cc45d0484eadea6f35c5c1f479a47` |
| [encoding-storage-1.0.schema.json](contracts-d1/encoding-storage-1.0.schema.json) | 5,438 | `b4ff0df0e2f3a36e5a80419f91027a22fe566c38197595e0e6934cba5d8f7043` |
| [ma-single-source-1.1.schema.json](contracts-d1/ma-single-source-1.1.schema.json) | 4,462 | `938414803782b49650fd2c0b8d8c6a5a7b1eac1bd4b459721553287bbc0fe6da` |
| [fixtures.json](contracts-d1/fixtures.json) | 18,305 | `da7a8f1478571e3320884c352927e44ae18902dd8511ba888906092b806bcbc2` |

- **退出状态**：D1 协议冻结清单（P1–P8）与“0% 重叠／MA 额外字段”两级选择性跳过机制已全部冻结并完成机器校验，可直接作为 **B0 → B1 → B2a → B3 → B4 → F0 → A0** 的唯一前后端同源实现契约。待用户授权后启动 B0 后端实现。
