# TokenScope V5 产品优化开发方案 R2（D0 技术审查优化版）

日期：2026-11-30（Asia/Shanghai）｜负责人：`6a13aed6-044e-4e3a-b67a-e90eff546d28`（V5 产品优化线 Antigravity 副本）

**状态：已完成 D0 独立源码技术审查（[D0 技术审查报告](D0_TECHNICAL_REVIEW_20261130.md)）与 D1 前后端协议统一冻结（[D1 协议冻结规范](D1_PROTOCOL_FREEZE_20261130.md)），本文为当前开发基线，待用户授权后按 B0 → B1 → B2a → B3 → B4 → F0 → A0 启动实现；当前尚未开始产品编码。**

**基线与边界**：
- **前端展示基线**：已批准的 [TokenScope V5 统一静态 HTML](../frontend-demo/index.html)（[说明与源码定位](../frontend-demo/README.md)），原字节保持，不重复申请同稿展示审批。保留四入口与 L4/L5；MA 分窗内部处理、三份固定 prompt 供用户本人独立使用，均不新增产品界面。
- **用户已确认原则**：全量准确计算优先、允许后台数小时、先减少重复工作；不引入监控默认随机抽样；Token 异常新功能继续休眠；本线不承担 KV cache 策略实现（由主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e` 独立维护），不增加 V4.1 交付前置条件。
- **运行依据**：[11-26 全量回传核对](HUAWEI_FULL_RETURN_REVIEW_20261126.md)（原报告 SHA256 `fbc8a99df84ed0bf7012a73a680265f0eaf5c738d2b176b2b1f853bf0f967c60`）与本地实际源码只读审计。本文所有新增模块、字段、接口、版本均属拟议设计，待 D1 冻结后按批次实现。

---

## 1. D0 对 R1 的核心优化摘要

相较 R1，R2 基于源码逐行审计落实了 7 项关键工程收敛：

1. **精准切中 `JSON_NODE_LIMIT` 双根因**：发现 `evidence_json` 内 `source_fields` 导致 **9× 节点放大**，且 `selected_view()` 与 `sample_source.py` 均在后置阶段触发 200,000 节点上限。R2 同步瘦身 `light_evidence`、增加对象级停止诊断、在选窗前引入复杂度准入与单条跳过重选，并统一准备与诊断两阶段节点策略。
2. **精准消除 `aidevenv` 15+ 分钟冗余校验**：发现 `prepare_snapshot()` 前后两次全目录 ~100 GB `verify_seal()`（连不读取的 `input.csv`/`ledger.sqlite3` 都算两遍）及 `user_monitoring` 重复扫描 20 GB CSV。R2 引入分层受控校验（`scoped_member_and_manifest_seal`）与显式审计口径，既守住内容完整性，又消除百 GB 级无效扫描。
3. **精准削减 48 GB SQLite / 215 GB 磁盘膨胀并划清 B2a/B2b 切线**：发现 `statistics.py:69-71` 的 `facts` 表冗余复制了第二份 `evidence_json`/`events_json`。R2 在必入批次（B0/B2a）落地 `facts` 去冗余、`light_evidence` 瘦身、受控内容寻址输入去重和共享编码计算缓存；将取消热库 `request_input` 改冷/热分离（`BodyStore`）及跨运行只读 Token 切片引用明确拆为独立子批次 **B2b**。
4. **修复 cgroup v1 内存检测盲区**：发现 `execution_v3.py:available_memory()` 仅读 cgroup v2，在华为 V100（cgroup v1）会误读宿主机内存。R2 将 cgroup v1/v2 统一纳管并纳入 `ResourceTelemetry`。
5. **补齐共享编码缓存的 `json_tokens` 与身份维度**：核实 `json_tokens` 仍被统计/导出/冻结契约消费，缓存条目同时存 `json_tokens` + `prompt_ids`（一次命中省 2 次 tokenize + 1 次渲染），以独立 `encoding_cache_key_v1` 补齐 `deepseek_recipe` 摘要与运行时版本，保持旧 `encoder_identity` 零破坏。
6. **尊重 OpenAPI 14 操作强锁与 Ajv 严控**：核实前端 `assertUserContract` 严格断言 `/monitoring/user-v2/` 14 操作签名与 `ViewSnapshot` 禁额外字段。R2 明确旧接口零修改，通过 `user-contract 2.2.0` 新增独立 `/monitoring/user-v2/global-rankings` 与 `global_catalog.sqlite3` 发布期侧投影（沿用既有 `EXACT` 有理数排序）；总览第 3 主卡基于 `BigInt(P)/BigInt(N)` 精确派生。
7. **收敛长低确认协调器与 MA 长文件护栏**：新增后端事务级 `coordinated-launches` 解决 `submission_key` 无法跨双击/多标签复用及准备-诊断两步割裂问题；MA 单文件适配明确遇未声明的多小时长文件返回 `AMBIGUOUS_MULTI_HOUR_FILE`，绝不静默丢弃窗外记录。

---

## 2. 本版范围与最小入版切线

原 1–5 仍作为一个完整小版本交付，不拆成五次发布；底层资源与存储能力按 **最小必入（B0–B4/F0/A0）** 与 **独立可扩展子批次（B2b）** 明确切线：

| 范围模块 | 归属批次 | 入版定位 | 核心目标与硬边界 |
| --- | --- | --- | --- |
| 原 1：缺前导零 JSON 定向纠正与分阶段质量 | B0 | **必入** | 仅修根级 `temperature`/`top_p` 正小数缺前导零；词法状态机不碰字符串；原文/有效正文双摘要；保留旧 `Quality` 守恒，新增 `QualityProvenanceV2` |
| 资源与磁盘基础（cgroup v1、telemetry、`facts` 去重、`light_evidence` 瘦身） | B0 | **必入** | 修复 cgroup v1 内存读取；去除 `facts` 冗余列；`light_evidence` 瘦身（`/evidence` 按需派生）；补阶段耗时/内存/磁盘观测 |
| 原 2–4：均值/理想命中、全服务排行、均值排序 | B1 | **必入** | `global_catalog.sqlite3` 发布期侧投影；`EXACT` 有理数精确排序与固定并列键；`user-contract 2.2.0` 独立全局接口；旧 14 操作零破坏 |
| 受控输入内容去重 + 用户/MA 共享编码计算缓存 | B2a | **必入** | 受控内容仓库去重 20 GB 重复拷贝；`EncodingCacheStore` 按 `encoding_cache_key_v1` 缓存 `json_tokens`+`prompt_ids`，MA/用户仍各自独立回放 |
| 原文热冷分离（`BodyStore`）与跨运行只读 Token 引用 | B2b | **独立子批次** | 取消热库 `request_input` 副本与物理重复 Token 分片；须经统一 `BodyResolver` 适配 5 类消费者（含 KV 线）并保留旧 SQLite 只读兼容；未启用时明确声明热存保留 |
| 大 JSON 异常准备修复 + 分层校验 + 原 5 长低确认复用 | B3 | **必入** | 对象级 `JSON_NODE_LIMIT` 诊断 + 复杂度前置准入与单条跳过重选；准备/诊断规则一致；分层受控校验消除 200 GB 重复扫；`coordinated-launches` 事务幂等复用 |
| MA 单文件内部分窗适配 + 共享编码接入 | B4 | **必入** | 内部 CLI/API 单文件入口（无分窗 UI）；保留旧双文件 `Submit`；未配置长文件报 `AMBIGUOUS_MULTI_HOUR_FILE`；单源封存 `schema_version="1.1.0"` 兼容 KV 线 |
| 前端按统一 HTML 接入 | F0 | **必入** | 接入六卡原位替换、全服务搜索排行、质量折叠区、长低推荐确认与任务跟踪；同源更新 `user-contract 2.2.0` 与旧 14 操作回归锁 |
| 本机端到端验收 + 三份固定个人 prompt | A0 | **必入** | 独立新 state 冷启动验收 + 资源对照 + 三份个人 prompt（用户/MA/低命中）换数据验收；无产品按钮 |

**明确不做**：监控默认随机抽样、截断请求后仍称原口径、JSON5／通用容错、改写或迁移删除旧 state、NAS 现场迁移、MA 分窗界面、prompt 页面按钮、Token 异常新功能、KV 工作台策略实现。

---

## 3. 总体架构与精确源码落点

```mermaid
flowchart TD
  A[原始 CSV 与受控内容仓库 InputContentStore] --> B[定向词法补零 normalizer + 分阶段质量]
  B --> C[有效正文引用 effective_sha256 + encoding_cache_key_v1]
  C --> D[EncodingCacheStore 查询; 未命中才双次 tokenize]
  D --> E[用户监控完整序列回放 + 瘦身 light_evidence + 精简 facts]
  D --> F[MA 单/双文件按 UUID 独立预热与回放]
  E --> G[UserRunService.publish 原子更新 global_catalog.sqlite3]
  G --> H[全局排行 2.2.0 + 六卡原位均值 + 精确阈值推荐]
  H --> I[用户确认 -> coordinated-launches 事务级 reuse_key 协调]
  I --> J[分层校验 + 复杂度准入/单条跳过 -> 有界完整样本准备与诊断]
```

### 3.1 拟议源码改动地图（精确到现有模块）

| 层级 | 现有模块 / 新增模块 | 具体职责与兼容约束 |
| --- | --- | --- |
| 输入纠正 | 新增 `src/tokenscope/ingestion/normalizer.py`；修改 `ingestion/csv_reader.py`、`monitoring/ma/ingest.py` | 状态机定向补零（根对象 `temperature`/`top_p`），产出 `original_sha256`、`effective_sha256`、`rule_version`、`patches`；可供 KV 线复用 |
| 存储与输入去重 | 修改 `paths.py`、`monitoring/storage.py`、`monitoring/statistics.py`、`monitoring/views.py`；新增 `src/tokenscope/storage/content_store.py`（B2b 增加 `body_store.py`） | 内容寻址只读快照去重；`facts` 移除 `evidence_json`/`events_json`；`views.py:/evidence` 对新运行按需派生 `source_fields`/`special_ranges`；旧库只读全兼容 |
| 共享编码 | 新增 `src/tokenscope/encoding/cache.py`；修改 `encoding/batch.py`、`encoding/stage.py`、`monitoring/ma/replay.py` | `EncodingCacheStore` 按 `encoding_cache_key_v1` 缓存 `json_tokens`、`prompt_ids`、`prompt_digest`、瘦身证据；原子写入、校验后发布、记录命中统计；保留原 `encoder_identity` |
| 资源与遥测 | 修改 `analysis_common/execution_v3.py`、`monitoring/pipeline.py`、`monitoring/ma/pipeline.py` | 修复 `available_memory()` 支持 cgroup v1/v2；记录阶段耗时、RSS/VmPeak、cgroup usage/rss/cache/max_usage/failcnt、磁盘预检与编码复用计数 |
| 全局投影与排行 | 新增 `src/tokenscope/user_monitoring/global_catalog.py`、`global_contracts.py`；修改 `user_monitoring/service.py`、`api/user.py` | `UserRunService.publish()` 与显式 backfill 事务更新 `global_catalog.sqlite3`；新增 `/monitoring/user-v2/global-rankings`（`user-contract 2.2.0`），复用 `EXACT` collation；旧 14 操作零改动 |
| 诊断准备与复用 | 修改 `analysis_common/runtime_v3.py`、`source_preparation.py`、`sampling_v3.py`、`sample_source.py`、`worker_v3.py`、`source.py`、`preparation_store.py`、`diagnostic_store_v3.py`、`service_v3.py`、`api/diagnostics_v3.py` | `guard_json` 返回对象级诊断；选窗前置节点复杂度准入与单条跳过重选（同步 `sample_source.py`）；`scoped_member_and_manifest_seal` 消除双次全目录 200 GB 扫；`coordinated-launches` 按 `reuse_key` 事务复用与自动串联准备→诊断 |
| MA 单文件适配 | 新增 `src/tokenscope/monitoring/ma/single_source.py`；修改 `monitoring/ma/contracts.py`、`ingest.py`、`pipeline.py`、`service.py`、`api/ma.py`、`cli.py` | 新增 `ma-submit-single` 与 `/monitoring/ma/single-source-runs`；默认 `t0` 整点双窗 + 长文件 `AMBIGUOUS_MULTI_HOUR_FILE` 护栏；单源封存 `schema_version="1.1.0"` 保持 `requests.sqlite3` 与 KV 线兼容 |
| 前端接入 | 修改 `apps/viewer/src/features/overview/Overview.tsx`、`features/v2/UserMonitor.tsx`、`features/v2/Ranking.tsx`、`api/v2/user-contract.ts`、`api/v2/client.ts`、`api/analysis/sample-v3.ts` 及同源生成 schema | 严格对照已批准 [统一 HTML](../frontend-demo/index.html) 接入六卡、全局排行、质量折叠区、推荐确认与状态跟踪；升级 `user-contract 2.2.0` 并保留旧 14 操作等价断言 |

---

## 4. 核心子系统技术设计（D0 收敛版）

### 4.1 定向补零与双阶段质量口径（B0）

- **词法状态机规则（`normalizer_rule_v1`）**：
  1. 先走既有严格 JSON 解析；通过则直接放行，零额外开销。
  2. 失败时运行状态机扫描器：严格追踪 `in_string`、`escaped`、容器栈（仅在 `depth == 1` 的根对象键名严格等于 `"temperature"` 或 `"top_p"` 且刚越过 `:` 处于值起点时生效）；当值以 `.` 开头并匹配 `[0-9]+(?:[eE][+-]?[0-9]+)?` 且紧随合法 JSON 分隔符（`,`、`}`、空白）时，仅在 `.` 前插入单个 `'0'`。
  3. 绝不改写字符串字面量、嵌套对象、数组、`messages`、`tools` 或转义 JSON 文本；不扩展负数变体、NaN、尾逗号或 JSON5。
  4. 纠正后必须完整重跑 `validate_request()`（含孤立代理项、重复键、非有限数与模型/消息结构校验）；不通过仍拒收，不计入成功。
- **双摘要与质量守恒**：
  - 每条记录保留 `raw_sha256`（原始 CSV 单元格 UTF-8 摘要）与 `effective_sha256`（纠正后用于编码、解释与异常诊断的唯一正文摘要），以及 `normalizer_rule_version` 与 `patches`（字段路径 + UTF-8 偏移列表）；原 CSV 字节永不改写。
  - 旧 `Quality(read_rows, valid_rows, skipped_rows)` 保持 `read_rows == valid_rows + skipped_rows` 与原字段含义不变。
  - 新增 `QualityProvenanceV2` 明确 `scope`（`file` | `appid`）与互斥终态：`records_read = encoded_valid + rejected_csv + rejected_syntax + rejected_schema + rejected_encoding`，同时单列 `syntax_repaired_leading_zero`（其中进一步细分 `repaired_and_encoded` 与 `repaired_then_rejected`），杜绝跨阶段数字重复相减。

### 4.2 磁盘瘦身、cgroup v1 修正与共享编码（B0 / B2a / B2b）

- **B0 立即落地的零风险磁盘瘦身**：
  1. `statistics.py:69-71`：`facts` 表改为显式列清单（`source_record_index, hash_id, appid, time_ns, time_utc, completion_tokens, json_tokens, prompt_tokens, ideal_cached_input_tokens, ideal_compute_input_tokens, cache_status`），**不再从 `encoded_requests` 复制 `evidence_json` 与 `events_json`**（单次 20 GB 运行直接减少约 10–15 GB 冗余写入与封存 SHA 时间）。
  2. `light_evidence` 瘦身（`evidence_schema_version = 2`）：`encoded_requests.evidence_json` 仅存 `raw_json_sha256`、`effective_raw_sha256`、`normalizer_rule_version`、`rendered_sha256`、`rendered_characters`、`rendered_utf8_bytes`、`special_ranges_count`、`source_fields_count`、`effective_options`、`source_attribution*`。`views.py:/evidence` 读取旧 run（`evidence_schema_version` 缺失）仍直读存储数组；读取新 run 时从已验证正文按需生成分页的 `source_fields` 或按需渲染生成 `special_ranges`，对外 `/evidence` 契约零变更。
- **B0 cgroup v1/v2 统一资源检测**：
  - `available_memory()` 依次检测 cgroup v2（`/sys/fs/cgroup/memory.max` + `memory.current`）与 cgroup v1（`/sys/fs/cgroup/memory/memory.limit_in_bytes` + `memory.usage_in_bytes` 及 `memory.stat` 中的 `total_inactive_file`），忽略 `>= 2**60` 的无限制哨兵值，并与 `/proc/meminfo` `MemAvailable` 取最小值；`ResourceTelemetry` 分栏记录 `process_rss_bytes`、`process_vm_peak_bytes`、`cgroup_version`、`cgroup_limit_bytes`、`cgroup_usage_bytes`、`cgroup_rss_bytes`、`cgroup_file_cache_bytes`、`cgroup_max_usage_bytes`、`cgroup_failcnt`。
- **B2a 受控输入去重与两级选择性共享编码缓存（兼容 0% 重叠与 MA 额外字段）**：
  - `InputContentStore`（`<state_root>/content-inputs/<sha256[:2]>/<sha256>.csv`）：`InputRoot.snapshot()` 仍检验并发写入不变性，落盘到不可变内容仓库后，run 目录通过同文件系统硬链接（跨卷降级拷贝）引用，并由引用清单登记受控生命周期；同文件多次运行零重复 20 GB 拷贝。
  - `EncodingCacheStore`（`<state_root>/encoding-cache/v1/`，详见 [D1 协议冻结 §1 与 §7](D1_PROTOCOL_FREEZE_20261130.md)）：
    - **逐条先查后分流（L1 + L2 两级精确跳过）**：
      1. 阶段启动先做 1 次 `EXISTS(encoder_partition)` 短路检查，冷库 0 次跨运行查表；
      2. **L1（`body_cache_key_v1`）** 按 `effective_raw_sha256 + encoder_identity + recipe_digest + runtime_versions` 批量探测，命中即跳过模板渲染与全部 BPE；MA CSV 外围多出的列（`instance_uuid`/`request_time`/`prompt_tokens` 等）不进入 `request_input`，L1 天然免疫；
      3. **批内/运行内去重 + L2（`rendered_cache_key_v1`）**：对唯一 L1 miss 执行 `ModelEncoder.render()` 后按 `rendered_sha256 + special_ranges_sha256 + encoder_identity + runtime_versions_bpe` 探测 L2；若 MA 的 `request_input` JSON 内多出非模板字段（如 `stream`/`max_tokens`/`metadata`）但渲染结果逐字节一致，L2 命中仍直接跳过昂贵 Rust BPE Tokenize，绝不模糊删字段或重排 `tools`；
      4. **仅对 L1+L2 双未命中的唯一子集调用 Rust `encode_batch_fast()`**：若用户与 MA 数据完全不同（0% 重叠），无缝正常编码且探表开销 < 1 ms/批；同时因 MA 从未消费 `json_tokens`，MA 调用 `encode_batch(..., compute_json_tokens=False)` 直接跳过原始 JSON 的 `plain` Tokenize（即使 0% 重叠也立省 ~40–50% MA 编码算力），缓存写 `json_tokens = null`，若用户监控后续命中仅补算 `json_tokens` 并回填。
    - **隔离原则**：`hash_id` 仅作可选关联提示，不作命中依据；重复请求可复用一次编码计算，但**绝不从 N 或回放事件中去重**；用户监控按 appid 独立回放、MA 按 UUID + pre/now 独立回放，**模拟层 `PrefixLedger`（前缀 hash 链）与 `H` 绝不跨线复用**。
- **B2b 独立子批次（原文冷/热分离与跨运行只读 Token 引用）**：
  - 若需进一步压降 `requests.sqlite3` 内 `request_input`（~20 GB）与跨运行 `tokens/*.bin` 物理副本，引入统一只读接口 `BodyResolver` 与可索引逻辑记录分块文件（`bodies-000001.bin` + 逻辑记录偏移/长度/摘要索引，严格按 CSV 逻辑记录边界写入，不按物理行硬切），并先完成 5 类消费者适配（`views.py`、`explain_encoding`、`analysis_common/source.py`、`source_preparation.py`、KV 工作台）及旧 SQLite 只读兼容；跨运行 Token 分片引用须带显式引用清单与防误删保护。

### 4.3 大 JSON 异常准备修复与分层封存校验（B3）

- **解决 `JSON_NODE_LIMIT` 的四步闭环**：
  1. **对象级诊断**：`guard_json()` 改为返回或抛出带上下文的 `JsonGuardFailure(code, target_kind, record_index, measured_bytes, measured_nodes, measured_depth, limit_bytes, limit_nodes, limit_depth)`，并持久化到 `worker-result.json` 的 `telemetry` 中（绝不写入原文内容）。
  2. **消除元数据误伤**：新运行 `light_evidence` 瘦身后仅几十个节点；对旧运行（既有 `requests.sqlite3` 中含大 `evidence_json`），`selected_view()` 对 `evidence_json` 采用轻量键抽取或独立元数据节点限额，不让冗余 `source_fields` 阻塞一条合法 `request_input` 的准备！对 `manifest.json`（含大量 token shard 条目）使用独立的元数据流式/条目上限校验，与单条请求节点预算分离。
  3. **前置复杂度准入与单条跳过重选**：
     - 新运行在入库/编码阶段记录每条请求的 `json_nodes` 与 `json_depth` 到 `request_records`（零重复扫描）；
     - 选窗阶段（`sampling_v3.py`）将 `max_record_json_nodes`、`max_record_json_depth` 纳入与 `max_record_bytes`/`max_record_tokens` 同级的准入条件；
     - 对旧运行（缺少预存节点计数列），当 `selected_view()` 遇到单条 `request_input` 超限时，不终止整次准备，而是将该 `source_record_index` 记入本次准备的 `excluded_by_node_limit` 集合（记录原因 `RECORD_JSON_NODE_LIMIT`），断开连续段重新调用 `select_windows()` 选取可处理的完整连续窗口；若整个作用域全部请求均超限，明确返回 `NO_ADMISSIBLE_SAMPLE` + 精确排除统计与 Token 覆盖，绝不截断 `tools`/`messages` 后冒充原请求算收益，也绝不显示“无异常”。
  4. **准备与诊断规则一致**：`sample_source.py` 在诊断阶段沿用与准备阶段完全相同的 `max_json_nodes` / `max_json_depth` 与已验证 `.view` 结构，杜绝“准备成功、诊断必挂”。
- **解决 `aidevenv` 15+ 分钟耗时的分层封存校验**：
  - 在 `source.py` / `source_preparation.py` 引入受控的 **`scoped_member_and_manifest_seal`**（与完整目录审计 `full_directory_seal` 显式区分并写入 `SampleManifest3.verification_mode`）：
    1. 快照前：完整校验 `manifest.json`、`summary.json`、`user_index.sqlite3`（如 `user_v2`）的 SHA256 与绑定关系，并校验 `manifest.json` 覆盖的 `requests.sqlite3` 与所需分片的元数据存在性（`st_dev/st_ino/st_size/st_mtime_ns`），开启 SQLite 只读事务快照；
    2. 快照中：每条选中记录在 `selected_view()` 强制校验 `sha256(effective_body) == raw_json_sha256`（或 `effective_raw_sha256`），每个选中切片在 `copy_tokens()` 强制校验 `sha256(slice) == TokenSlice.sha256`；
    3. 快照后：复核 `manifest.json` 与 `summary.json` SHA256、`requests.sqlite3` 的 `dev/ino/size` 及 `scope` 成员列表摘要未变化。
    4. 对于新运行，可进一步在 `manifest.json` 中为大文件记录固定 16 MiB 分块摘要表（Merkle/chunk digests），支持按页按块强验证；**绝不静默跳过 SHA 校验，也不用单个 `mtime` 替代选中数据的内容 SHA**。
  - `user_monitoring/service.py` 同步优化：对本服务刚封存完成的 `base_run`，建用户索引时仅校验 `manifest.json`、`summary.json`、`requests.sqlite3`（不重扫 `ledger.sqlite3` 与全部 `tokens/*.bin`），且对提交前已绑定相同 `input_sha256` 完成 `common_name` 检查的运行免去第二次 20 GB CSV 全扫。

### 4.4 全局排行侧投影与推荐确认协调（B1 / B3）

- **全局侧投影（`global_catalog.sqlite3`）**：
  - 存放于 `<state_root>/user_monitoring/global_catalog.sqlite3`，包含 `catalog_meta(id=1, catalog_revision INTEGER, updated_at TEXT)`、`global_default_groups(...)`、`catalog_coverage(...)`。
  - 默认选择策略严格沿用既有 `latest_registered_published_run_per_appid_model_service`：按 `(appid, model_id, common_name)` 分组取已发布（`state='ready'`）用户运行中注册顺序（`rowid`）最新者；排队/失败运行绝不覆盖既有默认结果；历史固定运行仍可按 `user_run_id + index_revision` 打开。
  - **覆盖口径**：覆盖全部已发布的 `user_v2` 运行；尚未绑定 `user_v2` 的历史基础运行不在 GET 时自动补绑定，而在 `coverage` 中显式返回 `published_user_runs`、`default_group_count`、`unbound_base_runs_count`、`incomplete_or_corrupted_runs_count`；提供显式后台 `rebuild-global-catalog` 维护命令，GET 严格只读且零重编码。
  - **精确计算与排序**：
    - `mean_input_tokens = P / N`（精确分数 `{numerator: P, denominator: N}`，`N == 0` 为 `null`，`N > 0 && P == 0` 为 `0/1`）；
    - `ideal_hit_rate = H / P`（`P == 0` 为 `null`）；`P == H + C` 严格守恒；
    - 长低推荐条件严格按整数判断：`N > 0 and P > 0 and P > 10000 * N and 2 * H < P`（等于 10,000 或 50% 均不触发；仅 2 条如 `aidevenv` 达标时保留 `N` 与样本范围提示，不加最小样本硬门槛）；
    - SQLite 注册既有 `EXACT`（`Fraction`）collation，先在完整候选集按过滤条件筛选、再按 `ORDER BY {sort} IS NULL, {sort} COLLATE EXACT {direction}, appid COLLATE BINARY ASC, model_id COLLATE BINARY ASC, common_name COLLATE BINARY ASC, user_run_id COLLATE BINARY ASC` 排序后分页；分页绑定 `catalog_revision`，版本变更返回 `409 CATALOG_REVISION_CONFLICT` 由前端从首屏重读。
- **长低推荐确认与同源任务复用（`POST /diagnostics/v3/coordinated-launches`）**：
  - 请求体必填：`submission_key`、`source`（`SourceSelection`，`user_v2` 强制非空 `expected_index_revision`，整 appid 强制 `window: null`）、`direction: "low_hit"`、`mode: "reuse_or_create" | "retry"`（`retry` 必须带新 `submission_key` 及可选 `previous_attempt_id`）。
  - 后端在 `BEGIN IMMEDIATE` 事务内计算 `reuse_key = sha256(canonical({service_instance_id, pinned_source, source_manifest_sha256, direction, sampling_strategy_version, diagnostic_algorithm_version, policy_profile_class}))`：
    1. 同 `submission_key`：校验绑定一致返回原回执（不一致 `409 SUBMISSION_CONFLICT`）；
    2. `mode="reuse_or_create"` 且存在同 `reuse_key` 的活跃（`queued`/`running`）或已完成可读任务：直接复用返回 `launch_status: "reused_active" | "reused_completed"`；
    3. 存在同 `reuse_key` 的终态失败/停止/中断任务且 `mode="reuse_or_create"`：返回 `launch_status: "existing_terminal"`（含原因码、对象诊断与可读部分结果），不静默重跑也不永久锁死，提示用户可显式 `retry`；
    4. `mode="retry"` 或无匹配记录：原子创建新的 `attempt`（生成 `preparation_id` 并登记协调关联，准备完成后由后台 worker 自动衔接创建对应诊断 `task_id`）。

### 4.5 MA 单文件内部分窗与三份固定个人 prompt（B4 / A0）

- **MA 单文件内部适配（无新前端分窗 UI）**：
  - 保留原有 `POST /monitoring/ma/runs` 与 `tokenscope ma-submit` 双文件契约零修改；
  - 新增内部入口 `tokenscope ma-submit-single` 与 `POST /monitoring/ma/single-source-runs`：
    - 参数：`submission_key`、`file_ref`、`model_standard_name`、`model_id`、可选显式窗口 `(pre_start, now_start, now_end)`、`outside_window_policy: "reject" | "record_and_exclude"`（未显式传窗口时强制为 `"reject"`）。
    - 自动双窗推导（未传窗口时）：单遍流式扫描找到最早有效 `request_time` 所在 UTC 整小时 `t0`，令 `pre = [t0, t0+1h)`、`now = [t0+1h, t0+2h)`；`t0+1h` 归 `now`，`t0+2h` 为窗外。
    - **长文件护栏**：若自动推导模式下检测到任何窗外有效记录，拒绝执行并返回 `422 AMBIGUOUS_MULTI_HOUR_FILE`（附观测 `min_request_time_utc`、`max_request_time_utc` 与逐小时计数摘要），由用户在 CLI/个人 prompt 参数中显式指定目标 2h 窗口及 `outside_window_policy="record_and_exclude"`；绝不静默丢弃窗外记录，也不扩展为多窗引擎。
    - 时间轴与存储兼容：`request_time` 负责归窗，`model_handle_start_time` 继续负责回放顺序与预热冲突检测；`window_manifest.json` 守恒记录 `records_read = pre_count + now_count + outside_window_count + unparseable_time_count`；单源封存以 `schema_version="1.1.0"` 保存 `source.csv`（经内容仓库去重）+ `window_manifest.json` + `requests.sqlite3` + `tokens/`，与旧 MA 查询及 KV 工作台 `ma_run_now` 读取完全兼容。
- **三份固定个人 prompt（A0 交付，不进产品 UI）**：
  - 待 B0–B4 本机验收稳定后成稿：① 用户监控日常分析 prompt、② MA 单文件/双文件监控 prompt、③ 低命中异常分析 prompt。
  - 固定段：版本/健康检查、不可变来源身份核对、提交/轮询模板、质量/覆盖/资源核对项、结果回传模板；变量区仅保留数据路径、模型服务映射、可选目标 2h 窗口与预算；严禁包含自动换版、清 state 或再部署指令。

---

## 5. D1 前后端协议统一冻结清单

用户批准进入 D1 后，将以下 8 项契约形成版本化 OpenAPI / JSON Schema、正反例 fixtures、前端生成类型与回归锁测试：

| 契约编号 | 契约对象与拟议路径 | 冻结要点与向后兼容要求 |
| --- | --- | --- |
| P1 | `user-contract 2.2.0`：`GET /monitoring/user-v2/global-rankings` | 独立于既有 14 个 2.1.0 操作；含 `catalog_revision`、`default_policy`、`coverage`、`rows[]`（`TraceSource`、`N/P/H/C`、`mean_input_tokens:{numerator,denominator}`、`ideal_hit_rate`、`typical_compute_tokens`、`long_low_recommended`、`file_observed_time_range_utc`）；旧 14 操作签名断言零变更 |
| P2 | `QualityProvenanceV2`（独立查询或 2.2.0 扩展端点） | 保持原 `ViewSnapshot.quality` 与 `User.Quality` 零字段增删；新结构显式区分 `scope=file|appid`、补零纠正数、互斥终止阶段计数与 `normalizer_rule_version` |
| P3 | `CoordinatedLaunchRequest` / `CoordinatedLaunchReceipt`：`POST/GET /diagnostics/v3/coordinated-launches` | 强绑 `expected_index_revision`、`window:null`、`reuse_key`、`launch_status`（`created|reused_active|reused_completed|existing_terminal`）、`attempt_number`、`preparation_id`、`task_id`、对象级停止诊断摘要；保留旧 `/source-preparations` 与 `/tasks` |
| P4 | `SampleManifest3`（additive 版本升级如 `diagnostics-sampling-3.1`） | 增加 `verification_mode`（`full_directory_seal` \| `scoped_member_and_manifest_seal`）、`exclusion_counts` 含 `RECORD_JSON_NODE_LIMIT` / `RECORD_JSON_DEPTH_LIMIT`、`telemetry.stop_diagnostics`；兼容读取旧 `diagnostics-sampling-3` 产物 |
| P5 | `ResourceTelemetry`（运行 summary 与 worker-result 扩展） | 严格区分 `process_rss_bytes`、`process_vm_peak_bytes`、`cgroup_version`、`cgroup_limit_bytes`、`cgroup_usage_bytes`、`cgroup_rss_bytes`、`cgroup_file_cache_bytes`、`cgroup_max_usage_bytes`、`cgroup_failcnt`、编码缓存命中/新编码数、校验读取字节 |
| P6 | `EncodingCacheEntry` 与 `ContentRef`（内部存储契约） | 冻结 `encoding_cache_key_v1` 构成、原子发布规则、引用清单与损坏失效行为；预留 B2b `BodyResolver` 抽象接口并与 KV 工作台共享 |
| P7 | `MaSingleSourceSubmit`：`POST /monitoring/ma/single-source-runs` + `ma-submit-single` | 独立于冻结双文件 `POST /monitoring/ma/runs`；冻结自动双窗规则、`outside_window_policy`、`AMBIGUOUS_MULTI_HOUR_FILE` 错误载荷与单源封存 `schema_version="1.1.0"` |
| P8 | 前端第 3 主卡与严格校验对齐 | 总览第 3 主卡用 `BigInt(P)/BigInt(N)` 精确渲染（零破坏 `ViewSnapshot`）；全局排行与推荐确认接入 `2.2.0` 与 `coordinated-launches`；所有整数沿十进制字符串传输，前端全程 `BigInt` |

---

## 6. 实现批次、依赖与退出标准

当前仍处于方案阶段，以下批次待 D1 冻结并获实现授权后逐批闭环：

| 批次 | 主要交付内容 | 退出标准与回退保障 |
| --- | --- | --- |
| **D0（已完成）** | 独立源码技术审查 + [D0 报告](D0_TECHNICAL_REVIEW_20261130.md) + 本 R2 方案 | 关键归因均有源码行号实证；最小入版范围、B2a/B2b 切线、OpenAPI 2.2.0 与 KV 跨线边界已收敛 |
| **D1 协议统一** | 产出第 5 节 8 项正式 OpenAPI / JSON Schema、示例、错误码表、前端类型生成方案与向后兼容清单 | 后端 Pydantic/OpenAPI 与前端 Ajv/TS 校验器同源一致；旧 14 操作与 `ViewSnapshot` 零破坏；已批准统一 HTML 保持原字节 |
| **B0 后端输入与资源基础** | `normalizer.py` 定向补零、双摘要、`QualityProvenanceV2`、`available_memory()` cgroup v1/v2 修复、`facts` 去冗余、`light_evidence` 瘦身（`/evidence` 按需派生）、阶段 telemetry | 合法输入计量与旧版逐条一致；补零边界单测全绿；`facts` 体积下降可测；旧 run `/evidence` 与历史读取 100% 回归通过 |
| **B1 全局投影与排行** | `global_catalog.sqlite3` 发布期维护与显式 backfill、`GET /monitoring/user-v2/global-rankings`、`EXACT` 排序与精确阈值判断 | 完整候选集先筛选排序再分页；并列键方向固定；>2^53 整数精确无损；GET 零文件重算；可回退至旧单 run 排行 |
| **B2a 输入去重与共享编码** | `InputContentStore` 内容寻址去重、`EncodingCacheStore`（缓存 `json_tokens`+`prompt_ids`），接入用户监控与 MA 编码 | 缓存开/关的 Token 摘要与 `N/P/H/C` 逐条完全一致；同正文二次运行新增编码调用为 0；损坏缓存自动回退重算；MA/用户回放隔离 |
| **B2b（可选扩展）** | `BodyResolver` + `BodyStore` 热冷分离与跨运行只读 Token 切片引用（含 KV 线适配） | 5 类消费者与旧 SQLite 历史读取全绿；缺源明确报错；未合入则明确登记热库 `request_input` 保留 |
| **B3 大 JSON 准备与同源复用** | 对象级 `JSON_NODE_LIMIT` 诊断、复杂度前置准入与单条跳过重选（准备+诊断一致）、`scoped_member_and_manifest_seal`、`coordinated-launches` 事务复用 | 合成 773 级高节点大 JSON 样例完成可处理样本准备；2 条小 appid 在大运行上的准备校验 I/O 从整目录降至 MB 级；并发双击仅启 1 任务 |
| **B4 MA 单文件内部适配** | `ma-submit-single`、`/monitoring/ma/single-source-runs`、长文件 `AMBIGUOUS_MULTI_HOUR_FILE` 护栏、单源封存 `1.1.0`、接入 B2a 共享编码 | 单文件与等价双文件产出的 UUID/有效集/P/H/C/可用性逐项一致；无新增前端分窗 UI；KV 线只读消费兼容 |
| **F0 前端接入** | 按已批准统一 HTML 接入六卡均值、全服务排行、质量折叠区、推荐确认与任务跟踪；升级 `user-contract 2.2.0` 与旧 14 操作锁 | 严格符合已批准展示布局与四入口/L4/L5；无前端重计量或 GET 隐式触发；旧单 run/历史/TTFT/MA/异常页回归通过 |
| **A0 联合验收与个人 prompt** | 按 [TASK_SESSION_WORKFLOW.md](../../../architecture/TASK_SESSION_WORKFLOW.md) 核停旧服务、独立新 state 冷启动 E2E、对照压测、三份固定个人 prompt 换数据验证 | 技术验收与用户需求验收分别留证；打包构建与华为现场执行另按用户授权启动 |

---

## 7. 验证与本机复现矩阵

开发实现阶段必须产出覆盖以下 11 类场景的自动化测试与本机对照证据（本轮 D0 未执行产品测试）：

| 验证类别 | 关键场景与通过判据 |
| --- | --- |
| 1. 定向补零与质量 | 根级 `temperature: .1` / `top_p: .8` / `.7e0` 成功；合法 `0.1` 不改；`messages`/`tools` 内字符串和转义 JSON 原样保留；非法负号/尾逗号/NaN 仍拒收；修复后再编码失败计数互斥不重叠；`raw_sha256` 与 `effective_sha256` 独立可追溯 |
| 2. 磁盘瘦身与旧 run 兼容 | 新 run `facts` 无 `evidence_json`/`events_json` 列；新 run `/evidence?section=source_fields` 与 `special_ranges` 分页返回与旧逻辑等价；预置旧版 V4.1 state 只读读取、详情、导出、历史排行 100% 兼容 |
| 3. cgroup v1/v2 限额 | Mock cgroup v1 32 GiB 限额、v1 无限制哨兵（`>=2^60`）、cgroup v2 限额及降级 `/proc/meminfo` 四路径；`automatic_profile()` 绝不超出容器可用内存 |
| 4. 全局排行精确性 | >2^53 整数、极接近均值并列、多服务多历史、`is_default` 按注册顺序非完成时间、先全局筛选排序再分页、并列键不随主方向反转、刷新 `catalog_revision` 冲突 409、含未绑定 base run 时准确报告 `coverage` |
| 5. 长低推荐阈值与边界 | 精确边界：`P == 10000*N`（不推荐）、`P == 10000*N + 1`（满足长度）、`2*H == P`（不推荐）、`2*H == P - 1`（满足低命中）、`N=0`、`P=0`、仅 2 条样本（推荐但带样本数提示）；显示舍入不影响判断；GET 不自动提交 |
| 6. 同源任务事务复用 | 同 `reuse_key` 并发双击 / 多标签 / 跨浏览器仅创建 1 次准备与 1 次诊断；不同 `index_revision`/窗口/配置不复用；终态失败返回原因不静默重跑，显式 `retry` 创建新 `attempt` 并串联 `parent_attempt_id` |
| 7. 大 JSON 准备与诊断（773 复现） | 构造 3 类合成样例：① 25,000+ 字符串导致旧版 `evidence_json` 超 200,000 节点但正文合规（新版必须成功完成准备与诊断）；② 单条 `request_input` 超 200,000 节点夹在正常请求间（新版单条记 `RECORD_JSON_NODE_LIMIT` 断开连续段，其余可处理请求完成准备与诊断）；③ 全量均超限（明确 `NO_ADMISSIBLE_SAMPLE` 与对象诊断，不截断算收益、不报“无异常”） |
| 8. 分层封存校验（`aidevenv` 复现） | 在多 GB 合成 run 中为 2 条记录的小 appid 执行准备：验证 `verification_bytes` 从整目录 2× 体积降至仅元数据+选中切片量级；篡改 `manifest.json`、篡改选中 `request_input` 或篡改选中 token 切片时必须立即报 409 拒绝 |
| 9. 共享编码与隔离 | 同 `hash_id` 不同正文必须 miss；同正文不同模型/profile/recipe 必须 miss；重复请求命中缓存但保留全部 N 与回放事件；损坏缓存分片自动回退重算；MA 与用户监控开启/关闭缓存的结果逐请求一致 |
| 10. MA 单文件分窗 | 常规 2h 单文件与等价双文件结果逐项一致；`t0+1h` / `t0+2h` 边界精确；多小时长文件未配窗口时返回 `AMBIGUOUS_MULTI_HOUR_FILE`；显式配窗 + `record_and_exclude` 时 `records_read` 守恒；KV 工作台只读读取单源封存 `1.1.0` 通过 |
| 11. 契约锁与前端回归 | OpenAPI `user-contract 2.2.0` 完整校验 + 原 14 个 2.1.0 操作签名零变化断言 + `ViewSnapshot` Ajv 校验通过；前端 4 入口与 L4/L5 无退化 |

---

## 8. 下一步交接

- **本轮完成**：D0 独立源码技术审查（[D0 技术审查报告](D0_TECHNICAL_REVIEW_20261130.md)）与本方案 [开发方案 R2](DEVELOPMENT_PLAN_R2_20261130.md)。
- **未执行动作**：未修改产品源码、前端代码、统一 HTML、原始报告或共享全局登记；未启停服务、未打包、未执行现场任务。
- **待用户决策**：
  1. 确认是否认可 D0 审查结论与 R2 最小入版切线（B0–B4/F0/A0 必入；B2b 原文热冷分离作为独立子批次在 B2a 压测后再定是否同版合入）；
  2. 批准后即可启动 **D1 前后端协议统一与契约冻结**。
