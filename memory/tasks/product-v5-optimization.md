# 小版本产品优化方案记忆

2026-11-30按用户明确指示，由主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e` 创建本 Antigravity 新副本承接 **V5 产品优化线**。**本人已接收任务，自核实际ID为 `6a13aed6-044e-4e3a-b67a-e90eff546d28`**；本机环境 `ANTIGRAVITY_CONVERSATION_ID` 实测一致，确认与主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e` 及已废弃旧 Codex 会话 `01a21196-1e9b-7040-9dc2-b02d15ddd346` 不同。

- 入口：[小版本产品优化](../../docs/tasks/product-v5/product-optimization/ENTRY.md)。
- 历史来源（已废弃）：原 Codex 下两条旧 V5 会话（产品优化线 `01a21196-1e9b-7040-9dc2-b02d15ddd346`、KV 线 `01a20bb8-e535-7770-885d-3464ee46da75`）均已按用户 2026-11-30 指示废弃；其既有文档、全量回传核对、展示确认与[开发方案R1](../../docs/tasks/product-v5/product-optimization/DEVELOPMENT_PLAN_R1_20261126.md)保留作为本线历史／方案基线。
- 实际角色：独立负责 V5 产品优化线（原1–5产品优化方案，及抽样／资源、MA单文件内部分窗、三份固定分析prompt）。Antigravity 主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e` 独立负责 **V5 KV 同事工作台线**（`docs/tasks/product-v5/kv-cache/`、`docs/tasks/product-v5/frontend-demo/`、`memory/tasks/product-v5-kv-cache.md` 及本轮全局登记）。
- 阶段：11-26统一[TokenScope V5整合HTML](../../docs/tasks/product-v5/frontend-demo/index.html)已获用户审核通过；**2026-11-30 完成 D0 → D1 → B0 → B1 → B2a → B3 → B4 → F0 → A0 本机实现与冷启动验收，并获用户正式确认“通过本机验收”及采用「选项 A」**（[A0 本机冷启动联合验收报告](../../docs/tasks/product-v5/product-optimization/A0_LOCAL_ACCEPTANCE_20261130.md) + 三份固定个人操作 prompt `prompts/`）：暂不做 B2b，优先将已通过本机验收的 **V4.1 + V5 产品优化（不含 B2b，严格剔除未验收 KV 工作台代码）** 精准合入 `main`；KV 同事工作台待华为机真实数据验证后再决定是否合入 `main`。当前等待确认主会话静止及 Git 提交执行方，尚未执行 `git commit/push`。
- 依赖：等待全量回传的条件已满足。用户已选择全量准确性优先、允许后台数小时、先减少重复工作；不默认抽样监控。报告残留计数／收益／资源口径需按既有证据核对，不再阻塞方案启动。现场验收与KV主线独立。
- 固定决定：JSON只处理已知缺前导零（temperature `.1`、本次top_p `.8`）且不扩兼容；长低推荐后人工确认；排行每组当前默认完成结果、各自窗口、历史可查。**最新：MA分窗内部处理，不展示选窗界面；固定prompt给用户本人独立使用，不进产品页面。** 此决定覆盖此前MA交互答复。Token异常开发休眠。
- 当前产出：B0–B4 后端实现与 17 项专项单测、F0 前端实现与 369 项 Vitest/构建产物、`A0_LOCAL_ACCEPTANCE_20261130.md`、三份固定个人操作 prompt、D0 技术审查报告、开发方案 R2、D1 协议冻结规范（`v5-opt-d1-frozen-1.0.0`）与 `contracts-d1/`。
- 副本维护`docs/tasks/product-v5/product-optimization/`内产品方案与本记忆，并在获准批次内完成本机源码/前端实现与验收；不维护KV cache主线、不接管V4.1、未改统一 HTML、未修改共享全局文件（`SESSIONS.md`/`CURRENT.md`/`product-v5/ENTRY.md`），未打包镜像或推远端。

## 当前：2026-12-01 V5.1-A + V5.1-C 开发、100 MB 红队基准测试与第一顺位 `origin/main` 推送

- **依据**：按用户 2026-12-01 决策 1/2/3 与 [HANDOFF_V51_DEVELOPMENT_20261201.md](../../docs/tasks/delivery/HANDOFF_V51_DEVELOPMENT_20261201.md) 第一顺位完成 V5.1-A + V5.1-C（严格零冲突，未修改 `kv_workbench/`、`models/`、`env/encoding-assets.lock.json`、`docs/contracts/kv-workbench/`、`apps/viewer/src/features/kv/`、`docs/huawei/`、`docs/tasks/delivery/` 及共享全局文件）。
- **V5.1-A（基础可靠性与 20 GB 导入性能）**：
  1. `src/tokenscope/domain.py` + `src/tokenscope/monitoring/storage.py`：将 `"Qwen-V3.8-27B-Core-200K"` 正式纳入 `Qwen3.8-27B` `model_aliases`（已核查其余 7 模型现网服务名）；并在 `ControlStore._initialize()` 中增加 V5 → V5.1 `control.sqlite3` 只读兼容升级（对未定制的旧 `revision=1` 自动追加 `revision=2`，保留不可变 `revision=1`，确保华为 `$JOB/state` 原封复用立即可识别 Q38）；在 `csv_reader.py` / `storage.py` / `service.py` / `ma/{single_source,ingest}.py` 增加首批 1,000 行 `>90% MODEL_MISMATCH` 结构化快速告警（`HIGH_MODEL_MISMATCH_RATIO` + 观测模型名 Top 列表）。
  2. `src/tokenscope/monitoring/ma/single_source.py` & `ma/ingest.py`：修复 `candidate=False` 拒收行落入 `else:` 将 GB 级 `request_input` inline 写入 SQLite 缺陷（改为 `request_input=NULL`、`body_layout='rejected_omitted_v1'`，保留 `body_length_bytes` 与 `issues` 溯源，100% 兼容 V5 `legacy_sqlite_inline` 只读）。
  3. `deploy/monitoring/compose.yaml` + `src/tokenscope/resources.py` + `monitoring/service.py`：配置 `SQLITE_TMPDIR=/state/.sqlite_tmp` 并在服务初始化时自动创建可写目录，根除 SQLite 临时排序打爆 `512m` `/tmp` tmpfs。
  4. `src/tokenscope/ingestion/normalizer.py` + `csv_reader.py`：改用 CPython 编译 C 扩展 `json.JSONDecoder.raw_decode` + `scanstring` 单遍解析根对象并就地修复根级 `temperature`/`top_p` 缺前导零，单遍双 SHA256 与对象级 `measure_parsed_json_complexity`；**实测 105.66 MB JSON / 109.94 MB 全补零 CSV 基准（对比 `be1951b` 原版）**：
     - `_scan_leading_zero_insertions`：`27.32 MB/s` → **`764.11 MB/s`**（**27.97×**）
     - `normalize_leading_zero_json`：`23.97 MB/s` → **`441.05 MB/s`**（**18.40×**，远超 ≥10× & ≥20 MB/s 门禁，输出与原版 100% 字节一致）
     - `validate_and_normalize_request`（含全校验与复杂度）：`15.39 MB/s` → **`289.96 MB/s`**（**18.84×**）
- **V5.1-C（独立离线流式预处理 CLI：`tokenscope ingest-prepare`）**：
  - 新增 `src/tokenscope/ingest_prepare/{__init__.py,prepare.py}` 并接入 `src/tokenscope/cli.py`（独立运行，无需 `--input-root`/`--state-root`）；支持 `--mode <user|ma_single|ma_pair>`、`--model`、`--column-map`（严禁静默猜列，缺列立报检测表头）、`--timezone`（严禁静默猜时区）、`--split-window-seconds`、`--empty-completion-policy <zero|drop|keep>`、可重复 `--extra-alias`（精确相等匹配、严禁通配符模糊匹配，合并写入 `data_reality_card.json`）；输出标准 CSV、逐行 `row_lineage.csv`、1 页式 `data_reality_card.json` & `.md`（含原始/产物双 SHA256、`unmatched_observed_models`、`remediation_endpoint` 及先 `GET` 读取 `revision`/已有 `model_aliases` 合并追加再 `PUT` 的安全指引）。
  - 独立子进程流式实测 109.94 MB CSV：耗时 **2.20 s（50.07 MB/s）**，真实峰值 RSS **139.79 MiB**（`< 512 MiB`）。
- **2026-12-01 抽检修复与追加增强（响应打包线 `95d583b5`）**：
  1. 修复 `src/tokenscope/domain.py` 中 `check_model_mismatch_probe` 误插在 `class Quality` 字段与 `@model_validator def conserve` 之间的阻断级缺陷，恢复 `Quality.conserve` 守恒校验，并新增 `ValidationError` 单测断言。
  2. 为 `check_model_mismatch_probe` 与 `data_reality_card.json/.md` 补齐 `unmatched_observed_models`、`remediation_endpoint`（`PUT /monitoring/models/{model_id}/settings`）及 GET-合并-PUT 防覆盖提示；为 `tokenscope ingest-prepare` 新增可重复 `--extra-alias` 精确匹配参数。
  3. 回归验证：`pytest`（V5.1-A/C、V5 B0–B4、`ingestion`、`monitoring` 共 262 项）全通过，`ruff` 0 错。

## 历史：2026-11-30 打包审查 Stage B.3 `#/users` 质量溯源 422 缺陷修复并推送 `origin/main`

- **问题根因**（源自打包线 `95d583b5-1cc1-440d-9947-3224eaf99eab` 在 `c290ee9` 容器浏览器实测）：`apps/viewer/src/features/v2/UserMonitor.tsx` 中 `loadQualityProvenance()` 仅传 `{ appid }` 未传 `scope`，触发后端冻结 2.2.0 校验 `scope="file" and appid is not None` 返回 HTTP 422。
- **修复口径**（严格遵循 D1 契约，后端零改动）：
  - 展开「数据质量与版本」时，以 `AbortController` 并发只读请求两份明确 `scope` 参数：
    1. `GET /monitoring/user-v2/runs/{user_run_id}/quality-provenance?scope=file`（严格不传 `appid`），完整展示整文件 `records_read`/`encoded_valid`/`skipped_rows`、四阶段互斥拒收（`CSV`/`语法`/`Schema`/`编码`）及整文件 `leading-zero-v1` 补零统计；
    2. `GET /monitoring/user-v2/runs/{user_run_id}/quality-provenance?scope=appid&appid={appid}`，清晰区分并展示当前 APPID 有效编码数、编码阶段拒收数、重复 `hash_id` 行及本组 `leading-zero-v1` 补零统计（明确说明整文件 CSV/语法/Schema 坏行留在整文件口径、不分摊给单个 APPID）；
    3. 兼容 `legacy_v1_compat` 历史运行，空字段以 `—` 展示、不编造 0。
- **新增回归与验证**：
  - 新增 `apps/viewer/tests/component/user-quality-provenance.test.tsx`（含与后端一致的 422 规则断言，覆盖 `quality-provenance-2` 与 `legacy_v1_compat`）；
  - `apps/viewer`：`tsc --noEmit` 0 错、`eslint` 0 错、`vitest run` 40 文件 / 377 用例全过、`vite build` 构建成功；真实 FastAPI `create_app` `TestClient` 实测 `scope=file` 200、`scope=appid&appid=...` 200、缺 `scope` 带 `appid` 422。
- **边界遵守**：仅精确提交上述 3 个文件至 `main` 并 `git push origin main`；严格未暂存他线未提交的共享文档/记忆与 `docs/tasks/delivery/`、`artifacts/`，未占用 `18002` 端口；修复推送后已回信打包线 `95d583b5-1cc1-440d-9947-3224eaf99eab`。

## 历史：2026-11-30 B0 → B1 → B2a → B3 → B4 → F0 → A0 本机开发与冷启动联合验收完成

- 按用户一次性授权逐批完成并验证：
  - **B0**：`normalizer.py`（`leading-zero-v1` 词法状态机，仅根 `temperature`/`top_p`）、`resources.py`（cgroup v1/v2 统一资源检测 + `ResourceTelemetry`）、`QualityProvenanceV2` 互斥阶段统计、`statistics.py` `facts` 去冗余列、`evidence_json` v2 瘦身（保留紧凑 `special_ranges`，`/evidence?section=source_fields` 纯 JSON 按需派生不触发 `ModelEncoder`）。
  - **B1**：`global_catalog.sqlite3` 侧投影（SQLite `EXACT` 有理数排序 + 固定升序 tie-break）、`evaluate_long_low` 严苛整数门槛（`N>0 && P>0 && P>10000*N && 2*H<P`）、`user-v2` 增量 `2.2.0` 只读端点 `/global-rankings` 与 `/runs/{id}/quality-provenance`（原 14 项 `2.1.0` 操作逐字节兼容）。
  - **B2a**：`InputContentStore` 受控 CSV 内容仓库硬链接去重、`EncodingCacheStore` 逐条 check-then-split L1/L2 选择性共享编码缓存（空分区短路、L1 `effective_raw_sha256`、批内去重、L2 `rendered_sha256 + special_ranges_sha256` 免疫 MA 额外 JSON 字段、MA `compute_json_tokens=False` 跳过原 JSON Tokenize 与 User 按需回填、损坏分片自动回退）。B2b（热库 `request_input` 冷/热分离）明确未启用。
  - **B3**：对象级 `JSON_NODE_LIMIT` 诊断与 `selected_view` 剥离旧版大 `source_fields`、单条超限排除重选窗口（`RECORD_JSON_NODE_LIMIT` / `NO_ADMISSIBLE_SAMPLE` + 脱敏 `StopDiagnostics`）、默认 `scoped_member_and_manifest_seal` 分层封存校验（并确保冻结 V3 契约 `SampleManifest3`/`SampleLimits`/`SampleMetadata` 线缆字节 100% 兼容）、原子同源协调发起/复用/受控重试（`POST/GET /diagnostics/v3/coordinated-launches` + 准备完成后后台 worker 自动衔接诊断）。
  - **B4**：MA 单文件内部 2h 分窗（`POST /monitoring/ma/single-source-runs` & `tokenscope ma-submit-single`，无新增前端 UI）、长文件护栏 `422 AMBIGUOUS_MULTI_HOUR_FILE` + `hourly_buckets`、显式 `window_override` + `record_and_exclude`、单源 `schema_version="1.1.0"` 与 `window_manifest.json` 守恒。
  - **F0**：`Overview.tsx` 第 3 卡精确 `BigInt` 替换为“请求平均输入长度”（原 5 项精确总量保留在展开区）、`Ranking.tsx` 接入 `2.2.0` 全局默认对象排行（支持冷启动直达 `#/users/ranking`、默认 `mean_input_tokens desc`、服务筛选、5 项数值边界、`CATALOG_REVISION_CONFLICT` 重试、只读历史与确认低命中分析）、`LowHitLaunchModal.tsx` 与 `UserMonitor.tsx` 长低推荐横幅 + 协调复用/重试 + `QualityProvenanceV2` 展开懒加载、`user-contract.ts` 兼容锁定 `2.1.0`（14 操作）+ `2.2.0`（2 增量操作）。
  - **A0**：核查无旧进程/端口后，以独立新 `state_root` + 生产构建 `apps/viewer/dist` 冷启动 `tokenscope serve`（18195 端口），7/7 项实时 HTTP 端到端实测全部通过并干净停服释放端口；落盘三份固定个人操作 prompt（经真实接口逐项校核且不含任何换版/清库/打包/推送指令）与 [A0_LOCAL_ACCEPTANCE_20261130.md](../../docs/tasks/product-v5/product-optimization/A0_LOCAL_ACCEPTANCE_20261130.md)。
- **验证汇总**：后端 V5 专项单测 17/17、V3 冻结契约与用户发现回归 26/26、视图与管线回归全过、Ruff 检查 0 错；前端 `tsc --noEmit` 0 错、`vitest` 38 文件 369/369 通过、`vite build` 构建成功。
- **用户 2026-11-30 正式验收结论（选项 A）**：**通过本机验收**；暂不做 B2b，优先将已验收的 **V4.1 + V5 产品优化（不含 B2b，严格剔除 KV 同事工作台未验收代码）** 合入 `main`；KV 同事工作台待华为机真实数据验证后再决定是否合入 `main`。待确认主会话静止及由谁执行 Git 提交后再操作。
- **边界遵守**：未修改统一 HTML、KV 线文档、`docs/huawei/` 原报告或共享全局文件（`memory/SESSIONS.md`、`memory/CURRENT.md`、`docs/tasks/product-v5/ENTRY.md`）；未构建 Docker 镜像、未打交付包、未推远端、未发跨会话消息。

## 历史：2026-11-30 D1 前后端协议统一与契约冻结（含 0% 重叠与 MA 额外字段选择性跳过）

- 按用户指令启动 D1 协议冻结，并深度设计了“用户监控与 MA 监控 0% 重叠（无可复用 hash 链）且 MA 字段更多”的工程契约：
  1. **严禁跨线复用模拟层前缀 hash 链（`PrefixLedger`）与 `H`**，可复用的仅是确定性编码产物。
  2. **逐条先查后分流 + L1/L2 两级精确跳过**：
     - MA CSV 外围多出的列（`instance_uuid`/`request_time`/`prompt_tokens` 等）不在 `request_input` 内，**L1（`body_cache_key_v1`）** 天然免疫；
     - 若 MA 的 `request_input` JSON 内多出非模板字段（如 `stream`/`max_tokens`/`metadata`），L1 miss 后走廉价 `render()`，再以 **L2（`rendered_cache_key_v1`）** 精确命中，照样跳过昂贵 Rust BPE Tokenize（100% 逐字节等价，绝不删字段或重排 `tools`）；
     - 仅对 L1+L2 双未命中的唯一子集调用 Rust `encode_batch_fast()`，0% 重叠时无缝回退正常编码；阶段启动 `EXISTS(encoder_partition)` 短路使冷库 0 次跨运行查表。
  3. **0% 重叠时的 MA 保底 CPU 收益**：源码核实 `src/tokenscope/monitoring/ma/` 从未存储或消费 `json_tokens`；MA 编码传入 `compute_json_tokens=False` 直接跳过对原始 JSON 的 `plain` Tokenize，即使与用户监控 **0% 重叠** 也立省约 40–50% 编码算力（缓存写 `json_tokens=null`，用户监控若后续命中仅补算 `json_tokens` 并回填）。
- **冻结产出**：[D1_PROTOCOL_FREEZE_20261130.md](../../docs/tasks/product-v5/product-optimization/D1_PROTOCOL_FREEZE_20261130.md) + `contracts-d1/` 下 4 份 JSON Schema（`user-global-2.2.0`、`diagnostics-launch-3.1`、`encoding-storage-1.0`、`ma-single-source-1.1`）+ `fixtures.json`（13/13 正反例 + 语义守恒不变量经 `jsonschema` 自动化校验 100% 通过，并锁定全部 SHA256）。
- **边界遵守**：未修改产品源码、前端代码、统一 HTML、原始报告或共享全局文件；未启停服务或发跨会话消息。下一步待用户授权启动 **B0 后端输入与资源基础**。

## 历史：2026-11-30 D0 独立源码技术审查与开发方案 R2

- 按用户指令启动 D0 技术审查，对 `src/tokenscope/`（`ingestion`、`encoding`、`monitoring`、`user_monitoring`、`monitoring/ma`、`analysis_common`、`api`、`paths`）与 `apps/viewer/src/`（`Overview.tsx`、`UserMonitor.tsx`、`Ranking.tsx`、`user-contract.ts`、`validate.ts`）执行只读逐行核查，并对照 [KV 方案 R1](../../docs/tasks/product-v5/kv-cache/DEVELOPMENT_PLAN_R1_20261126.md) 对齐跨线公共接口。
- **核心源码实证发现（9 项）**：
  1. `JSON_NODE_LIMIT`（200,000）双触发路径：`selected_view()` 先查 `evidence_json` 再查 `request_input`；`source_fields` 为请求内每个字符串写 9 个 JSON 节点造成 **9× 节点放大**；`sample_source.py` 诊断期也复查 `guard_json`；停止无对象级诊断且不重试。
  2. `aidevenv` 15+ 分钟根因：`prepare_snapshot()` 前后两次调用 `resolve_scope()` → `verify_seal()` 扫完 `manifest.json` 全部文件（含不读取的 `input.csv`、`ledger.sqlite3` 及全量 `tokens/*.bin`），2 条记录扫 ~200 GB；`user_monitoring` 建索引前也重复全目录校验 + 20 GB CSV 全扫。
  3. `requests.sqlite3` 48 GB 膨胀：`statistics.py:69-71` 的 `CREATE TABLE facts AS SELECT ..., e.*` 完整复制了第二份 `evidence_json`/`events_json` 且无任何消费者读取；叠加 `source_fields` 膨胀与 `InputRoot.snapshot` 重复拷贝。
  4. `execution_v3.py:available_memory()` 仅读 cgroup v2（`memory.max`/`memory.current`），在华为 V100（cgroup v1）会漏读 32 GiB 限额而误用宿主机内存。
  5. `encoding/batch.py` 每条请求 tokenize 两次（`json_tokens` + `prompt_ids`），而 `json_tokens` 仍被统计/导出/冻结 OpenAPI 消费不可删除；`ModelEncoder.identity` 未绑定 `deepseek_recipe` 摘要与运行时版本。
  6. `user-contract.ts` 启动期强校验 `/monitoring/user-v2/` 严格为 14 操作且签名逐字节匹配 `hv2.openapi.json`；`ViewSnapshot` 受 Ajv `removeAdditional: false` 强控。
  7. `PreparationStore` 与 `DiagnosticStore3` 仅按 `submission_key` 去重，未按 `reuse_key` 事务复用，且 `PreparationRequest3.intent_digest` 缺策略/算法版本与强制 `expected_index_revision`。
  8. `ma/contracts.py` 禁同文件双窗、`ma/ingest.py` 遇窗外即整批报错、`ma/pipeline.py` 硬编码 `pre.csv`/`now.csv`。
  9. 明确区分本地已证实代码根因与仍属华为现场产物的待补数据点（773 实测对象、MA/用户精确重叠率、§7.3 `+1.35pp` 原任务 JSON），不阻塞 D1/B0–B4 推进。
- **产出交付**：[D0 技术审查报告](../../docs/tasks/product-v5/product-optimization/D0_TECHNICAL_REVIEW_20261130.md)、[开发方案 R2](../../docs/tasks/product-v5/product-optimization/DEVELOPMENT_PLAN_R2_20261130.md)（保留 R1 原稿不变），明确 B0–B4/F0/A0 最小必入与 B2b 原文热冷分离独立切线、OpenAPI `2.2.0` 升级路径、MA 长文件 `AMBIGUOUS_MULTI_HOUR_FILE` 护栏及 KV 线兼容接口。
- **边界遵守**：仅新增 2 份本线文档并更新本线 `ENTRY.md` 与本记忆；未改产品源码、前端代码、统一 HTML、原始报告或共享全局文件（`SESSIONS.md`/`CURRENT.md`/`product-v5/ENTRY.md`），未启停服务或发送跨会话消息。下一步待用户审阅确认 R2 后进入 **D1 协议统一**。

## 历史：2026-11-30 Antigravity 新副本首次交接与身份自核

- 承接时间：2026-11-30。已按约定依次读取 `AGENTS.md`、`memory/CURRENT.md`、`memory/SESSIONS.md`、`docs/README.md`、`docs/tasks/product-v5/product-optimization/ENTRY.md`、`DEVELOPMENT_PLAN_R1_20261126.md`、`memory/tasks/product-v5-optimization.md`。
- 环境核验：在当前会话环境中核实 `ANTIGRAVITY_CONVERSATION_ID=6a13aed6-044e-4e3a-b67a-e90eff546d28`，确认与主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e` 及已废弃旧 Codex 会话 `01a21196-1e9b-7040-9dc2-b02d15ddd346` 不同。
- 交接动作与边界：本轮仅更新专属文件 `docs/tasks/product-v5/product-optimization/ENTRY.md` 与 `memory/tasks/product-v5-optimization.md`；未修改 `memory/SESSIONS.md`、`memory/CURRENT.md` 或 `docs/tasks/product-v5/ENTRY.md`（由主会话同步更新，避免并发写冲突）。首轮未做产品编码、未改统一 HTML、未创建子副本或向其他会话发送消息。
- 下一步：等待用户指示，准备按 `DEVELOPMENT_PLAN_R1_20261126.md` 进入 **D0 技术审查 → D1 协议统一 → B0–B4 后端 → F0 前端 → A0 联合验收**。

## 历史（原 Codex 会话基线）：11-26全量回传评阅与开发方案R1

- 最新报告SHA256 `fbc8a99df84ed0bf7012a73a680265f0eaf5c738d2b176b2b1f853bf0f967c60`，28,651字节；[评阅](../../docs/tasks/product-v5/product-optimization/HUAWEI_FULL_RETURN_REVIEW_20261126.md)将修复后全量结果与旧拒收路径分开。Q38文件20.58GB／63,896条，最终有效63,415条；大appid63,413条、均值79,817.99、理想命中81.5486%，约3.5小时监控完成，报告未观察到OOM。单点RSS不是峰值，也不能忽略cgroup文件缓存与磁盘215G成本。
- 用户确认：“优先保留全量准确计算，允许后台数小时，先减少重复工作”。监控保留全量有效序列和历史状态；抽样只作为已有有界诊断机制，不取代全量H/P。
- 大appid准备停止码JSON_NODE_LIMIT，诊断任务未创建；当前未证明触发对象是正文而非manifest／evidence。方案先定位对象，再按完整请求复杂度准入；不截断tools、不全局调大限额、不把明确拒绝当问题全部解决。报告收益率与P/H仍冲突，保留原文另记核对。
- 两项只读并行核查覆盖资源／存储／编码与现有排行／提交契约。沿用N/P/H/C、既有典型重算、注册顺序默认来源、完整TraceSource和精确排序；全局排行采用发布期侧投影、独立DTO，GET不触发分析。共享编码必须同时匹配有效正文摘要和编码身份，hash_id只作候选关联，MA与用户仍独立回放。
- [开发方案R1](../../docs/tasks/product-v5/product-optimization/DEVELOPMENT_PLAN_R1_20261126.md)给出JSON、全量资源、原文可回读、全服务排行、确认／同源复用、MA内部适配、个人prompt，以及D0/D1、B0–B4、F0、A0批次。原1–5是一版；存储等扩展建议待技术审查收敛，字段／API尚未冻结。
- 统一HTML及源码保持；仅更新本线文档、记忆与共享入口中的本线状态。未运行产品测试、服务、现场数据、打包或Git发布，不改原报告，不向父session或现场发送消息。既有44项原型QA仍是父线证据，本轮不冒充复测。

## 历史：11-26接收统一DEMO交接，当时等待全量性能证据

- 收到父session明确交接：按用户授权整合完整V5单文件HTML并归档旧DEMO，要求本线更新自身入口／记忆。本人已重读约定和当前入口，Windows SESSION／THREAD再次核实仍为本线ID。
- 当前唯一展示参考：[frontend-demo/index.html](../../docs/tasks/product-v5/frontend-demo/index.html)；[说明与源码地图](../../docs/tasks/product-v5/frontend-demo/README.md)。已读取README、build-info及44项QA记录，未独立复跑，不将父线检查冒充本人测试。原1–5确认保持，KV新增展示由父线继续评审；MA分窗／个人prompt不加界面。
- 本人逐项重算[归档manifest](../../achieve/2026-11-26/v5-demo-consolidation/manifest.json)的82文件SHA256，全部一致；旧单文件摘要仍为`5d187d4d48de2598869adc641e6295e05fc34e6747c4cfbdb91110cff07b9ded`。旧工作路径已改为跳转，历史正文和摘要保留，不恢复旧稿维护。
- 交接身份核查发现换行差异：本轮读取统一稿落盘1,918,092字节，SHA256 `60c149a846bd252c7f16e07308be1b9c4dd298af58f4ff1d8203f9904c28a550`；将48,246处CRLF规范为LF后为1,869,846字节、SHA256 `1f8294e342842f3971a742657114f3f48a121aec78255692a31b1f7f40aedf09`，与build-info记录完全相同。属于摘要记录口径差异，非内容丢失；维护方后续应按实际落盘字节更新身份记录。本线不改统一稿或其元数据。
- 本轮只更新本线ENTRY、方案首选参考、展示确认中的追溯链接、本记忆及SESSIONS本人行；CURRENT／V5总入口／KV记忆由父线维护。未修改HTML、正式产品、前端、服务、原始报告、现场任务或Git，也未主动发送跨会话消息。等待全量资源／准确度证据与后续四阶段安排保持。

## 历史：11-25展示确认、静态交付与全量性能问题

- 后续用户指出DEMO必须为静态HTML供开发参考。已交[独立单文件](../../docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r2/static-html/index.html)及README代码地图；导出已确认布局的真实HTML／SVG、内嵌CSS及原生交互，无React／iframe／接口／CDN／服务要求，约1.82MB。原R2确认文件与服务保持，不影响父线引用18766。
- 静态原型31项检查通过：file协议打开仅加载HTML一次、无网络／脚本错误、禁用JS仍显示默认六卡与三图、关键几何位置和排行文本与确认稿一致、筛选／排序／模型和APPID切换／推荐确认及手机溢出检查通过；截图已查看。旧运行时补丁有时在样例加载前插入信号，静态导出按既定阈值明确写入达标按钮，未改规则。正式产品未改，等待回传阶段保持。
- 用户明确“前端展示方案已经确定”，已登记[确认稿及后续阶段](../../docs/tasks/product-v5/product-optimization/DISPLAY_APPROVAL_AND_NEXT_STAGE_20261125.md)，记录R2最终文件摘要；同稿不再待审，不要求重复审批。本轮本人SESSION／THREAD再次核实一致。
- 用户补充等待原因：超大appid两小时约20G原始CSV／6万条、memory32G，严肃分析避免OOM同时保持理想命中率准确度。已交[专项分析](../../docs/tasks/product-v5/product-optimization/LARGE_APPID_RESOURCE_AND_ACCURACY_20261125.md)，标明用户规模信息与报告／源码证据区别。
- 只读核查CSV分批、编码中间表示、Token分片、SQLite前缀ledger、统计与发布；所核九文件与报告B08 commit `370eb67565ba496acaa24f0f9e84a56cfaa8d342`无diff。已有落盘基础不证明32G全量安全；单条超长、原生编码分配、共享资源及磁盘成本待测。
- 优先验证全量有界处理并保持跨批次历史状态；随机抽行或每段清空历史会改变命中条件，不能直接以样本H/P替代全量。抽样方法、比例、误差容忍度尚未确定；不恢复父线KV技术研究。
- 本轮仅文档、只读源码及SQLite／Linux官方资料核查，无产品代码／前端／服务／真实数据实验／现场prompt／Git发布／跨会话动作。等待报告后再做开发阶段工作；报告评阅清单不成为V4.1新增验收条件。

## 历史：11-25用户纠偏与局部增量R2（随后已确认）

- 后续用户明确请求平均输入长度替换原始JSON Token。已在独立DEMO第三格原位替换，撤掉模板后输入卡重复均值小字，六卡布局和其余五卡保持。典型重算长度“若需额外开发不展示，已有能力可保留”；只读核实projection.py、Ranking.tsx及B08排行返回均已具备，故保留既有字段，补口径说明，不新增统计功能。该指标为重算众数箱内均值（并列取最低起点），不是全量平均输入；已更新方案与范围记录。
- 本次原型检查27项通过，包含第三卡替换、无重复小字、原样对照和典型重算列；原始B08资产仍未改，正式产品／前端未改。未将局部选择记成整体“前端展示审批通过”。

- 用户明确1–5只是局部字段／功能，没必要重新设计前端；原DEMO R1被退回。随后再次明确MA分窗不展示、固定prompt仅给本人使用。已写[范围纠正R2](../../docs/tasks/product-v5/product-optimization/SCOPE_CORRECTION_R2_20261125.md)，同步本线ENTRY与方案R1当前段落。
- 已交[R2对照原型](../../docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r2/README.md)：复制B08验收dist三份资产，字节保持；画布外工具栏切换原样／增量。六卡、P90、三分布图、请求明细和原操作位置保留，仅加均值、质量说明、全服务排行／排序和推荐确认。
- 数据只来自已保存的B08合成验收样例；浏览器内演示适配，不接产品后端。该轮Windows127.0.0.1:18002未连接成功，未因此启停或恢复产品服务。新原型静态预览18766／exec session22837，与V4.1任务独立；open_in_codex返回queued，不推定用户已查看。
- R2不重新实现MA或异常页，保留导航外观并在评审层解释无改动；不添加MA窗编辑／图或prompt按钮。长低外部演示入口明确示例数值与真实当前指标分开。旧R1及其prompt草稿仅作历史，不是当前规格或执行材料。
- 当前仅本线独立原型和文档，未改正式源码／前端／state、现场报告、包、Git或跨会话动作。展示审批仍待用户决定。
- R2原型25项检查通过，脚本错误0；原六卡及内容区标题顺序一致，三份B08资产摘要一致；桌面／手机截图已查看。R1旧入口已替换为退回说明，原HTML另存`superseded-index.html`，防止继续把旧MA／prompt界面当现行规格。共享CURRENT／SESSIONS仅精确更新本人状态，保留父线最新两梯队R2文本；本线diff空白检查通过。

## 历史：11-25独立DEMO R1供审（已退回）

- 用户要求讲解方案R1并直接给出前端DEMO供审批；已交[修改地图与评审说明](../../docs/tasks/product-v5/product-optimization/FRONTEND_DEMO_R1_REVIEW_20261125.md)及[交互原型](../../docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r1/index.html)。本人Windows SESSION／THREAD再次核实为上述ID。
- 原1–5合组，界面沿四入口与L4／L5；实现原型质量对照、精确指标、全服务搜索／均值排序、推荐确认／任务复用、MA建议窗调整与验证、三份prompt结构预览／复制／下载。抽样未选算法或比例；MA与prompt仍为入版候选，范围未冻结。
- 全部合成数据，未复用华为有口径分歧的收益。原型可直接打开HTML；本机127.0.0.1:18765静态预览由exec session 99239运行，仅提供三个前端静态文件，与产品服务／state隔离，未触碰18002。open_in_codex返回queued，不能记成用户已查看。
- [原型QA](../../docs/tasks/product-v5/product-optimization/prototypes/optimization-demo-r1/README.md)：Windows Chrome 30项检查通过、11张截图；主页面／弹窗／手机布局已目视检查，无脚本错误或产品API请求。此为原型检查，不是产品／现场验收。
- **待用户展示审批**；可审布局与流程。默认均值降序、10k=10000、MA先连续两个一小时窗均为DEMO建议；正式推荐规则、非整点计数、抽样及最终prompt参数继续收敛。
- 修改仅本人文档、独立原型与共享登记本人状态，无正式产品源码／前端、真实数据处理、现有服务启停、现场、打包、Git发布或跨session操作；未将本轮需求加入V4.1。

## 依据：11-25首份华为回传接收与产品评阅

- 用户指定`docs/huawei/HUAWEI_V41_B08_ACCEPTANCE_REPORT.md`已回传，说明华为正在数据修复与重跑；明确无需等全量报告。本人已全文读取并登记SHA256 `2944e2cc4174cd05c09303accdef9842d5b070382b5652a2d0fec703cdf4b8c4`，原文未改。
- 已交[产品评阅与四类补充清单](../../docs/tasks/product-v5/product-optimization/HUAWEI_B08_PRODUCT_REVIEW_20261125.md)，同步方案R1。可立即推进1–5、MA分窗、固定prompt；sample用途可讨论，具体算法／预算还缺成功路径性能证据，不阻塞其余范围。
- 新证据：Q38用户63896条因top_p `.8`全部拒收；DS41用户2705／7312有效；Q38 MA已在产品外完成5446／5626分窗；真实命中可用但理想命中缺失必须分开说明。上述是报告事实，未独立重跑。
- 文本算术复核：DS41监控有效集均值约56320.89、理想命中约92.264%，不达长低推荐；DS41 MA paired合计996／3017约33.01%。§7.2样本H/P与所写命中率／+1.35pp不一致，只标引用限制，待既有任务结果核对，不改报告、不据此认定产品计算bug。
- 一次补充收敛为：修复规则／残留与最小对照；质量和指标阶段口径；成功处理路径耗时／资源及用户等待偏好；MA／prompt操作习惯。优先读取已有JOB证据和当前修复记录，不另派现场任务、不要求全量重跑。
- Q38约10.5分钟是0有效的拒收路径；64MB是内存采样而非峰值，不用来定sample比例／正常全量吞吐。浏览器NOT_RUN和用户验收待定仍由交付线维护，不被产品评阅覆盖。
- 仅产品文档与本人状态更新；无原始证据改写、产品／前端／现场修复／服务／测试／打包／Git发布或跨会话动作。

## 历史：11-25本人首轮接收与讨论（当时未找到回传）

- 已交[方案R1](../../docs/tasks/product-v5/product-optimization/PRODUCT_PROPOSAL_R1_20261125.md)：1–5按完整使用流程合组；初步倾向优先评估MA单文件分窗和固定prompt，sample按瓶颈证据决定适用环节。最终范围未冻结。
- 用户本轮明确MA方式为“系统建议一组时间窗，可调整后提交”，已写入方案和ENTRY；不再重问。具体推荐规则仍待数据分布和后续讨论。
- 已读交付ENTRY，定向检索docs/huawei与docs/tasks/delivery文件；当前入口仍是B08本机交付／R2现场prompt准备，本线尚未找到对应华为V4.1验收回传。不能推断现场实际没有运行。
- 本人只读核了MA Submit两文件／连续两小时契约、R2第五节产品外分窗和取证要求、11-23报告`.1`证据、V3补证预算取样边界；其他排行／指标静态观察引用父线记录，未冒充本轮运行验证。原CSV未重算。
- 预备信息清单等待回传去重后形成一次补充收集；没有向现场发送指令或改R2。继续讨论均值默认排序、MA推荐窗规则、sample用途与固定prompt必要变量，不先定比例、工期或性能收益。
- 本轮仅本人文档和共享入口中本人状态；未修改父session KV材料、产品／前端／配置／冻结契约，未运行服务／产品测试／数据处理／打包／Git或跨会话动作。
