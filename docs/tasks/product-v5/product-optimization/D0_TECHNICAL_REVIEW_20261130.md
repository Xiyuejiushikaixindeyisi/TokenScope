# TokenScope V5 产品优化线：D0 技术审查报告

日期：2026-11-30（Asia/Shanghai）｜执行会话：`6a13aed6-044e-4e3a-b67a-e90eff546d28`（V5 产品优化线 Antigravity 副本）

**审查对象**：[开发方案 R1](DEVELOPMENT_PLAN_R1_20261126.md)（基线依据：[11-26 全量回传核对](HUAWEI_FULL_RETURN_REVIEW_20261126.md)、[V5 统一已批准 HTML 说明](../frontend-demo/README.md)、[KV 同事工作台开发方案 R1](../kv-cache/DEVELOPMENT_PLAN_R1_20261126.md)）。

**审查性质与边界**：本轮仅执行本地源码与既有文档的只读技术审查，未修改任何产品源码、前端代码、统一 HTML、原始华为报告或共享全局登记，未启停服务、未打包、未执行现场任务。

---

## 1. D0 审查结论总览

R1 的产品方向、准确性原则（全量有效集精确计量、不引入监控抽样、允许后台数小时、优先消除重复工作）和展示边界（不新增 MA 分窗或 prompt 界面、保留四入口与 L4/L5）均成立。但对照当前本地源码逐项核验后，发现 **9 项必须写入方案的精确代码事实与隐性风险**，据此形成 [开发方案 R2](DEVELOPMENT_PLAN_R2_20261130.md)，并完成 D0 退出标准收敛：

| 审查议题 | 代码核验核心发现 | R2 收敛决定 |
| --- | --- | --- |
| 1. `JSON_NODE_LIMIT` 根因 | `selected_view()` 先用 200,000 节点上限检查 `evidence_json` 再检查 `request_input`；`source_fields` 为请求内每个字符串写 9 个 JSON 节点，产生 **9× 节点放大**；`sample_source.py` 诊断期也会再次触发 `guard_json`；停止无对象级诊断且不重试 | 增加对象级诊断与预算；`light_evidence` 瘦身（移除逐字符串 `source_fields` 落盘，`/evidence` 按需派生）；前置记录/准入节点复杂度，单条超限断开连续段排除而非终止全准备；准备与诊断统一节点规则 |
| 2. `aidevenv` 15+ 分钟根因 | `prepare_snapshot()` 前后**两次**调用 `resolve_scope()` → `verify_seal()`，每次对 `manifest.json` 内全部文件（含不读取的 `input.csv`、`ledger.sqlite3` 及全量 `tokens/*.bin`）算整文件 SHA256，2 条记录扫 ~200 GB；`user_monitoring` 建索引前同样再扫一次全目录与 20.58 GB CSV | 拆出**分层受控校验（`scoped_member_and_manifest_seal`）**与 `full_directory_seal` 审计口径，不盲扫无关大文件、绝不静默关 SHA；`user_monitoring` 同源入库免重扫 20 GB CSV 与 `ledger/tokens` |
| 3. `requests.sqlite3` 48 GB 膨胀 | `statistics.py:69-71` `CREATE TABLE facts AS SELECT ..., e.*` 将 `evidence_json` 与 `events_json` **完整复制了第二份**且无任何下游消费者读取；叠加 `source_fields` 膨胀及 `input.csv` / `request_input` 多份物理拷贝 | B0/B2a 立即移除 `facts` 表冗余列 + 瘦身 `light_evidence` + 受控内容寻址输入去重（硬链接/只读引用），不改旧 run 可读性；将“取消热库 `request_input` 改 `BodyStore` 冷/热分离”单列为 **B2b 独立子批次**，明确最小入版切线 |
| 4. cgroup v1 内存限额盲区 | `execution_v3.py:50-55` 的 `available_memory()` **仅读 cgroup v2**（`memory.max`/`memory.current`），在华为 V100（cgroup v1）容器内会回退读取宿主机 `/proc/meminfo`，严重高估容器可用内存与 `RLIMIT_AS` | B0 修复 `available_memory()` 同时支持 cgroup v1/v2 并识别无限制哨兵值；`ResourceTelemetry` 严格区分进程 RSS/VmPeak 与 cgroup usage/rss/cache/max_usage/failcnt |
| 5. 双次 Tokenize 与缓存身份 | `encoding/batch.py:94-101` 每条请求 tokenize **两次**（一次 raw JSON 算 `json_tokens`，一次 rendered prompt 算 `prompt_ids`）；`json_tokens` 仍被统计/导出/冻结 OpenAPI 消费不可删除；`ModelEncoder.identity` 未绑定 `deepseek_recipe` 摘要与运行时版本 | 共享编码缓存同时缓存 `json_tokens`、`prompt_ids`、`prompt_digest` 与瘦身 `light_evidence`，一次命中省 2 次 tokenize + 1 次渲染；新增独立 `encoding_cache_key_v1`（保留旧 `encoder_identity` 语义不变） |
| 6. 定向补零与双阶段质量 | `validate_request()` 在入库与 `ModelEncoder.prepare()` 被调用两次；`row_errors` 共用主键；冻结的 `Quality(read_rows, valid_rows, skipped_rows)` 禁止额外字段 | 新增公共词法状态机 `ingestion/normalizer.py`（仅修根对象 `temperature`/`top_p` 缺前导零正小数），同时保存 `raw_sha256`、`effective_sha256` 与补丁映射；保留旧 `Quality` 守恒，新增独立 `QualityProvenanceV2` 互斥分阶段计数 |
| 7. 全局排行与 OpenAPI 强锁 | `apps/viewer/src/api/v2/user-contract.ts:6-19` 在启动期强制断言 `/monitoring/user-v2/` 下 **GET/POST 严格为 14 个操作** 且签名逐字节匹配 `hv2.openapi.json`；`ViewSnapshot` 受 Ajv `removeAdditional: false` 严控；`Discovery.catalog()` 每次 GET 重算所有索引与 manifest SHA | 保持既有 14 个 `/monitoring/user-v2/*` 与 `ViewSnapshot` 零破坏；D1 升级契约至 `2.2.0` 新增独立 `/monitoring/user-v2/global-rankings`（后端 `global_catalog.sqlite3` 发布期侧投影 + SQLite `EXACT` 有理数排序，GET 零文件重算）；前端总览第 3 主卡用 `BigInt(P)/BigInt(N)` 精确派生，同时新接口显式下发 `mean_input_tokens` |
| 8. 长低确认与同源任务复用 | `PreparationStore` 与 `DiagnosticStore3` 仅按 `submission_key` 去重，不按 `intent` 复用；`PreparationRequest3.intent_digest` 未含策略/算法版本且 `expected_index_revision` 可空；准备与诊断两步分离易生孤儿任务 | 新增事务级协调启动接口（`POST /diagnostics/v3/coordinated-launches`），按完整固定来源 + `expected_index_revision` + 策略/算法版本生成 `reuse_key`；原子复用活跃/已完成任务，终态失败需显式 `retry` 建新 `attempt` |
| 9. MA 单文件长文件默认策略 | `ma/contracts.py:36` 禁止 `pre_file_ref == now_file_ref`，`ma/ingest.py:119` 遇窗外即整批 `OUTSIDE_WINDOW` 报错，`ma/pipeline.py:51` 封存校验硬编码 `pre.csv` + `now.csv` | 保留旧双文件入口不变；新增内部单文件适配 `ma-submit-single` / `/monitoring/ma/single-source-runs`（无新 UI）；未显式配置窗口且检测到窗外数据时返回 `AMBIGUOUS_MULTI_HOUR_FILE`（附观测时间分布），绝不静默丢弃窗外记录；单源封存升 `schema_version="1.1.0"` |

---

## 2. 逐项源码审计证据

### 2.1 `JSON_NODE_LIMIT` 的双触发路径与 9× 节点放大

- **触发点清单**：
  - [execution_v3.py](../../../../src/tokenscope/analysis_common/execution_v3.py#L110-L112)：`max_json_depth = 128`、`max_json_nodes = 200000`。
  - [runtime_v3.py](../../../../src/tokenscope/analysis_common/runtime_v3.py#L109-L146)：`guard_json()` 逐字符词法计数，键名、字符串值、`{`/`[` 与标量各计 1 节点。
  - [source_preparation.py](../../../../src/tokenscope/analysis_common/source_preparation.py#L71-L84)：`PreparationIO.read_metadata()` 对 `manifest.json`、`summary.json` 调用 `guard()`。
  - [source_preparation.py](../../../../src/tokenscope/analysis_common/source_preparation.py#L215-L218)：`selected_view()` 先对 `evidence_json`、`token_slice_json` 调用 `guard()`，随后才对 `request_input` 调用 `guard()`。
  - [sample_source.py](../../../../src/tokenscope/analysis_common/sample_source.py#L86-L115)：诊断阶段读取 `.view` 与 `.raw` 时再次调用 `guard_json()`。
- **`evidence_json` 节点爆炸核算**：
  - [models.py](../../../../src/tokenscope/encoding/models.py#L36-L60) 的 `source_fields(request)` 遍历请求 JSON 内**每一个字符串**，输出 `{"json_pointer", "characters", "utf8_bytes", "sha256"}`（单条占 1 个 `{` + 4 键 + 4 值 = **9 个词法节点**）。
  - [batch.py](../../../../src/tokenscope/encoding/batch.py#L128-L140) 还将全部 `special_ranges`（每项 `[start, end]` 占 **3 个词法节点**）与 `source_fields` 一起写入 `encoded_requests.evidence_json`。
  - 因此，即使一条请求本身的 `request_input` 未达 200,000 节点，只要包含约 22,000+ 个字符串（例如大量 tool schema / 多轮消息数组），其 `evidence_json` 就会先在 `source_preparation.py:217` 触发 `JSON_NODE_LIMIT`。
- **失败放大的链路缺陷**：
  - [sampling_v3.py](../../../../src/tokenscope/analysis_common/sampling_v3.py#L155-L172) 选窗阶段只看 `raw_bytes` 与 `prompt_tokens`，不检查 JSON 节点数／深度。
  - [worker_v3.py](../../../../src/tokenscope/analysis_common/worker_v3.py#L180-L184) 仅对 `MEMORY_PRESSURE` 和 `SNAPSHOT_DISK_LIMIT` 收缩重试；任何一条被选中的记录触发 `JSON_NODE_LIMIT` 即直接中止整次准备，且 `worker-result.json` 不含触发对象类别与记录号。
- **下游消费核验**：
  - [source.py](../../../../src/tokenscope/analysis_common/source.py#L59-L90) 读取 `evidence_json` 仅使用 `raw_json_sha256` 与 `effective_options`（其余整体透传为 `light_evidence_json`）。
  - [views.py](../../../../src/tokenscope/monitoring/views.py#L189-L207) 的 `detail()` 仅需 `special_ranges_count`、`source_fields_count`、`effective_options_json` 及基础摘要字段；只有按需分页接口 `GET /analysis-runs/{run_id}/requests/{index}/evidence`（[views.py](../../../../src/tokenscope/monitoring/views.py#L256-L277)）真正读取 `source_fields` 与 `special_ranges` 列表。
  - 因此，新运行完全可以将 `evidence_json` 瘦身为固定小对象（仅几十个节点），`/evidence` 分页接口对新运行按需从已验证的 `request_input`（及受控渲染）派生 `source_fields`／`special_ranges`，旧运行保持直读既有 `evidence_json`。

### 2.2 重复封存校验与 I/O 放大（解释 `aidevenv` 15+ 分钟）

- **异常准备链路**：
  - [source_preparation.py](../../../../src/tokenscope/analysis_common/source_preparation.py#L251-L254)（快照前）与 [source_preparation.py](../../../../src/tokenscope/analysis_common/source_preparation.py#L314-L320)（快照后）**两次**调用 `resolver.resolve_scope()`。
  - [source.py](../../../../src/tokenscope/analysis_common/source.py#L165-L171) 调用 [pipeline.py](../../../../src/tokenscope/monitoring/pipeline.py#L69-L105) 的 `verify_seal()`，对 `manifest.json` 列出**所有文件**执行全量 SHA256：`input.csv`（20.58 GB）+ `requests.sqlite3`（48 GB）+ `tokens/*.bin`（~20 GB）+ `ledger.sqlite3`（数 GB），单次 ~95–100 GB，前后两次合计 **~200 GB**。
  - 实际上，`prepare_snapshot()` 从不读取 `input.csv` 与 `ledger.sqlite3`；对选中的 token 切片在 [source_preparation.py](../../../../src/tokenscope/analysis_common/source_preparation.py#L152-L177) 的 `copy_tokens()` 已逐切片校验 `ref.sha256`，对选中的 `request_input` 在 [source.py](../../../../src/tokenscope/analysis_common/source.py#L63-L64) 已逐条校验 `raw_json_sha256`。
  - 同时，[user_monitoring/service.py](../../../../src/tokenscope/user_monitoring/service.py#L160-L185) 在提交时 `check_csv` 扫一次整份 20.58 GB CSV，基础运行 `seal` 算一次全目录 SHA256，用户建索引时又 `verify_seal()` 全目录 + 第二次 `check_csv` 扫整份 `input.csv`。

### 2.3 磁盘 48 GB / 215 GB 构成与共享编码身份

- **`requests.sqlite3` 内部双份大字段**：
  - [statistics.py](../../../../src/tokenscope/monitoring/statistics.py#L69-L71)：`CREATE TABLE facts AS SELECT r.hash_id, r.appid, r.time_ns, r.time_utc, r.completion_tokens, e.* FROM request_records r JOIN encoded_requests e USING(source_record_index)`。
  - `e.*` 将 `encoded_requests.evidence_json` 与 `events_json` **原样复制到 `facts` 表**。经全仓核查（`statistics.py`、`view_projection.py`、`user_monitoring/projection.py`、`monitoring/service.py:lengths`），没有任何消费者从 `facts` 读取这两列。
- **输入多份拷贝**：
  - [paths.py](../../../../src/tokenscope/paths.py#L82-L110) 的 `InputRoot.snapshot()` 每次运行逐字节拷贝整份 `input.csv`；随后 [storage.py](../../../../src/tokenscope/monitoring/storage.py#L497-L500) 再把全部 `request_input` 写入 `request_records`。
- **双次 Tokenize 与缓存身份**：
  - [batch.py](../../../../src/tokenscope/encoding/batch.py#L94-L101) 为每条有效请求先后调用 `plain.encode_batch_fast(raw_requests)`（算 `json_tokens`）和 `full.encode_batch_fast(rendered)`（或 DeepSeek 分段 `plain`，算 `prompt_ids`）。
  - `json_tokens` 仍被 `statistics.py`、`view_projection.py`、`view_export.py`、`rules.py`、`analysis_common/encoding.py:54` 及冻结 OpenAPI 引用，不可删除；故缓存值必须同时保留 `json_tokens` 与 `prompt_ids`。
  - [models.py](../../../../src/tokenscope/encoding/models.py#L148-L158) 的 `ModelEncoder.identity` 包含 `asset_identity`、`profile`（不含 `cpu_budget`）、`model`、`adapter`，但未包含 `deepseek_recipe` 实现摘要及 `tokenizers`/`transformers` 运行时版本。共享编码缓存需使用独立 `encoding_cache_key_v1` 补齐这些维度，而不改动既有 `encoder_identity` 字符串，确保旧 run 与旧校验全兼容。

### 2.4 cgroup v1 内存检测盲区

- [execution_v3.py](../../../../src/tokenscope/analysis_common/execution_v3.py#L43-L58) 的 `available_memory()` 只检查 `/sys/fs/cgroup/memory.max` 和 `/sys/fs/cgroup/memory.current`。
- 在 cgroup v1 环境下（如华为 V100 32 GiB 容器），上述路径不存在，函数仅使用宿主机 `/proc/meminfo` 的 `MemAvailable`，导致 `address_space_bytes`、`soft_rss_bytes` 和默认 `SampleLimits` 超出容器实际内存配额。

### 2.5 前端与 OpenAPI 严格契约锁

- [user-contract.ts](../../../../apps/viewer/src/api/v2/user-contract.ts#L6-L19)：前端启动时校验 `/monitoring/user-v2/` 下 GET/POST 路由数量必须为 `14`，且每个操作解析后的 OpenAPI 签名必须与 [hv2.openapi.json](../../../../apps/viewer/src/api/v2/generated/user/hv2.openapi.json) 完全一致；同时校验原 9 个旧操作与 `legacy.openapi.json` 等价。
- [openapi.py](../../../../src/tokenscope/api/openapi.py#L11-L45) 与 [validate.ts](../../../../apps/viewer/src/api/validate.ts#L7-L30)：`ViewSnapshot` 等 V1 展示契约受 `monitoring_view_v41_openapi.json` 与 Ajv `removeAdditional: false` 强校验。
- [Overview.tsx](../../../../apps/viewer/src/features/overview/Overview.tsx#L10-L18)：总览 6 卡直接消费 `ViewSnapshot` 中的 `s.metrics.request_count`（`N`）与 `s.metrics.totals.prompt_tokens`（`P`），前端无需破坏 `ViewSnapshot` 即可用 `BigInt` 精确计算并显示第三主卡“请求平均输入长度”，同时保留精确总量折叠区。
- [discovery.py](../../../../src/tokenscope/user_monitoring/discovery.py#L96-L164)：`Discovery.catalog()` 每次 GET 遍历全部已发布 `user_run` 并重算索引与 manifest SHA，无法直接用于全服务搜索排行；必须建立发布期侧投影表（`global_catalog.sqlite3`），并使用既有 [ranking.py](../../../../src/tokenscope/user_monitoring/ranking.py#L76-L78) 的 `EXACT`（`Fraction`）collation 在全候选集上先过滤排序再分页。

### 2.6 同源任务复用与 MA 单文件适配

- [preparation_store.py](../../../../src/tokenscope/analysis_common/preparation_store.py#L51-L84) 已保存 `intent`，但仅查 `submission_key`；[diagnostic_store_v3.py](../../../../src/tokenscope/analysis_common/diagnostic_store_v3.py#L25-L48) 同样仅查 `submission_key`。
- [contracts_v3.py](../../../../src/tokenscope/analysis_common/contracts_v3.py#L20-L28) 的 `PreparationRequest3.intent_digest` 未纳入样本策略／诊断算法版本，且 `SourceSelection.expected_index_revision` 允许为空。
- [ma/contracts.py](../../../../src/tokenscope/monitoring/ma/contracts.py#L18-L38) 禁止 `pre_file_ref == now_file_ref`；[ma/ingest.py](../../../../src/tokenscope/monitoring/ma/ingest.py#L119-L122) 对任何窗外 `request_time` 抛 `OUTSIDE_WINDOW`；[ma/pipeline.py](../../../../src/tokenscope/monitoring/ma/pipeline.py#L51-L56) 要求封存目录必含 `pre.csv` 和 `now.csv`。因此单文件适配必须作为独立内部适配入口与 `schema_version="1.1.0"` 单源封存格式加入，保留旧双文件契约零变更。

---

## 3. R1 待收敛项的 D0 决定

### 3.1 最小入版范围与 B2 切线（明确区分 B2a 与 B2b）

- **本小版本必入（核心闭环）**：
  - **B0**：定向补零词法扫描器 + 双阶段质量计数 + `available_memory()` cgroup v1/v2 修复 + 阶段资源 telemetry + `facts` 去冗余列 + `light_evidence` 瘦身（`/evidence` 按需派生）。
  - **B1**：全局默认结果侧投影（`global_catalog.sqlite3`）+ 精确均值／阈值／`EXACT` 全服务排行接口（`user-contract 2.2.0`）。
  - **B2a**：受控内容寻址输入去重（消除 `inputs/` → `runs/` 重复拷贝）+ 用户／MA 共享编码计算缓存（`EncodingCacheStore`，先复用计算、各运行保留独立 Token 分片与读取兼容）。
  - **B3**：`JSON_NODE_LIMIT` 对象级诊断 + 复杂度前置准入与单条跳过重选（同步覆盖准备与诊断）+ 分层受控封存校验（消除 `aidevenv` 200 GB 冗余扫描）+ 事务级同源协调启动（`coordinated-launches`）。
  - **B4**：MA 单文件内部分窗适配（含 `AMBIGUOUS_MULTI_HOUR_FILE` 护栏，无新 UI）+ 接入共享编码缓存。
  - **F0**：严格按已批准 [V5 统一 HTML](../frontend-demo/index.html) 接入六卡原位替换、全服务排行、质量折叠区、长低推荐确认与同源状态跟踪，升级 `user-contract 2.2.0` 锁与旧 14 操作等价回归。
  - **A0**：本机端到端验收（冷启动新 state）、合成大 JSON / 2 条小 appid / cgroup v1 / 并发提交对照验证 + 三份个人固定 prompt 成稿与换数据验收。
- **独立可切分扩展（B2b，按本机压测收益与工期评审决定是否同版合入）**：
  - 取消热库 `request_records.request_input` 改用可索引逻辑记录分块仓库（`BodyStore`）与跨运行只读 Token 分片引用（取消物理 Token 副本）。
  - **前提条件**：必须先通过统一 `BodyResolver` 适配全部 5 类消费者（`views.py`、`explain_encoding`、`analysis_common/source.py`、`source_preparation.py`、**V5 KV 工作台**），保留旧 SQLite 只读适配；若本小版本仅交付 B2a，验收文档必须明示热库 `request_input` 仍保留，不得声称已移除热存原文。

### 3.2 跨线对齐（与 V5 KV 同事工作台）

对照 [KV 同事工作台开发方案 R1](../kv-cache/DEVELOPMENT_PLAN_R1_20261126.md) §2–§4：
1. **定向补零共享**：`src/tokenscope/ingestion/normalizer.py` 产出统一的 `raw_sha256`、`effective_sha256`、`normalizer_rule_version`；KV 线明确不自写宽松解析器，后续可直接复用同一模块。
2. **MA 成品只读兼容**：MA 单文件适配（B4）产出的 `requests.sqlite3` 表结构（`records(role, source_record_index, instance_uuid, ...)`）与 `tokens/*.bin` 切片契约保持与旧 MA 一致，确保 KV 工作台 `ma_run_now` 来源零破坏读取。
3. **共享编码与 `BodyResolver` 边界**：`EncodingCacheStore` 与未来 `BodyResolver` 放在公共 `tokenscope.encoding` / `tokenscope.storage` 层，只读依赖显式登记，避免两线各自维护一套编码或原文定位逻辑。
4. **前端展示隔离**：本线仅实施已批准 V5 HTML 中的用户监控与排行优化部分，不改动 KV 三页或统一 HTML 原稿。

### 3.3 事实边界：已证实根因 vs. 现场待补证数据点

- **已在本地源码证实、无需等待现场即可推进 D1/B0–B4**：
  1. `JSON_NODE_LIMIT` 的 `evidence_json` 9× 放大与后置检查机制；
  2. `aidevenv` 15+ 分钟对应的双次全目录 `verify_seal()` 路径；
  3. `requests.sqlite3` 48 GB 中 `facts` 冗余复制与 `source_fields` 膨胀机制；
  4. `available_memory()` 缺 cgroup v1 支持；
  5. `assertUserContract` 14 操作契约锁与 `PreparationStore`/`DiagnosticStore3` 缺同源复用机制。
- **属于华为现场产物、本机未持有（不阻塞 D1/本地开发，后续如只读取证可补充）**：
  1. 华为 773 作业实际 `phase.json` / `worker-result.json` 中率先超 200,000 节点的是 `evidence_json` 还是 `request_input`（R2 同步修复两者并输出精确诊断）；
  2. 华为 MA 与用户监控真实 `effective_raw_sha256` 精确重叠率（不预先承诺 11,072 条全部免编码）；
  3. 华为 B08 报告 §7.3 `+1.35pp` 文本与 `P/H` 算术冲突的原任务报告 JSON 核对。

---

## 4. D0 退出状态与下一步

D0 技术审查退出标准已满足：关键归因与源码定位均有确切证据，最小入版范围、B2a/B2b 切线、MA 长文件默认策略、OpenAPI 2.2.0 升级路径与 KV 跨线边界均已收敛，并已固化至 [开发方案 R2](DEVELOPMENT_PLAN_R2_20261130.md)。

**下一步**：请用户审阅本 D0 审查结论与 [开发方案 R2](DEVELOPMENT_PLAN_R2_20261130.md)，确认后进入 **D1 前后端协议统一与契约冻结**。
