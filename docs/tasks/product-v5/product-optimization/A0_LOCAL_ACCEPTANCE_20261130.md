# TokenScope V5 产品优化线 · A0 本机冷启动联合验收报告（2026-11-30）

> **会话身份**：Antigravity 副本 `6a13aed6-044e-4e3a-b67a-e90eff546d28`（V5 产品优化线）  
> **授权范围**：按用户 2026-11-30 一次性授权完成 `B0 → B1 → B2a → B3 → B4 → F0 → A0` 本机实现与冷启动端到端技术验收；**未构建 Docker 镜像、未打交付包、未部署华为机、未执行 `git push`**。  
> **事实与状态区分**：本报告记录本机源码、单元测试、前端构建测试及冷启动 HTTP 端到端实测结果；**用户已于 2026-11-30 正式批准“通过本机验收”，并拍板采用「选项 A」**：暂不做 B2b，先将已通过本机验收的 **V4.1 + V5 产品优化（B0–B4 / F0 / A0，不含 B2b）** 精准挑拣合入 `main`（严格剔除未验收的 KV 同事工作台代码），以减少变量；KV 同事工作台待华为机真实数据验证后再决定是否合入 `main`，B2b 留待后续独立评估。

---

## 一、交付批次与实现清单

| 批次 | 核心交付内容 | 关键源码路径 | 验证状态 |
|---|---|---|---|
| **B0** | 定向补零词法状态机（`leading-zero-v1`，仅根 `temperature`/`top_p`）、双阶段互斥质量来源（`QualityProvenanceV2`）、cgroup v1/v2 统一资源检测（`ResourceTelemetry`）、`facts` 去冗余列与 `evidence_json` v2 瘦身（保留紧凑 `special_ranges`，`/evidence?section=source_fields` 纯 JSON 按需派生） | `src/tokenscope/ingestion/normalizer.py`、`src/tokenscope/resources.py`、`src/tokenscope/monitoring/statistics.py`、`src/tokenscope/encoding/batch.py`、`src/tokenscope/monitoring/views.py` | 本机单元测试 + 集成回归 + 冷启动 E2E **通过** |
| **B1** | 全服务默认对象侧投影（`global_catalog.sqlite3`）、精确有理数排序（SQLite `EXACT` collation + 固定升序 tie-break）、长低严格整数判断（`N>0 && P>0 && P>10000*N && 2*H<P`）、`user-v2` 增量 2.2.0 只读端点（`/global-rankings`、`/runs/{id}/quality-provenance`） | `src/tokenscope/user_monitoring/global_contracts.py`、`src/tokenscope/user_monitoring/global_catalog.py`、`src/tokenscope/api/user.py` | 本机单元测试 + 契约兼容 + 冷启动 E2E **通过** |
| **B2a** | 受控输入内容仓库硬链接去重（`InputContentStore`）、两级选择性共享编码缓存（`EncodingCacheStore`：空分区短路、L1 `effective_raw_sha256` 批量探测、批内去重、L2 `rendered_sha256 + special_ranges_sha256` 免疫 MA 额外 JSON 字段、MA `compute_json_tokens=False` 跳过原 JSON Tokenize 与 User 按需回填、损坏分片回退实算） | `src/tokenscope/storage/content_store.py`、`src/tokenscope/encoding/cache.py`、`src/tokenscope/monitoring/pipeline.py`、`src/tokenscope/monitoring/ma/replay.py` | 本机单元测试 + 冷启动 E2E **通过** |
| **B3** | 对象级 `JSON_NODE_LIMIT` 诊断与 `selected_view` 旧版大 `source_fields` 剥离、单条超限排除重选窗口（`RECORD_JSON_NODE_LIMIT` / `NO_ADMISSIBLE_SAMPLE` + 脱敏 `StopDiagnostics`）、默认 `scoped_member_and_manifest_seal` 分层封存校验（DB inode/size + 逐条/逐切片 SHA256，保持冻结 `SampleManifest3` 线缆字节兼容）、原子同源协调发起/复用/受控重试（`POST/GET /diagnostics/v3/coordinated-launches`） | `src/tokenscope/analysis_common/coordinated_launch.py`、`src/tokenscope/analysis_common/source_preparation.py`、`src/tokenscope/analysis_common/sampling_v3.py`、`src/tokenscope/analysis_common/source.py`、`src/tokenscope/api/diagnostics_v3.py` | 本机单元测试 + V3 冻结契约测试 + 冷启动 E2E **通过** |
| **B4** | MA 单文件内部 2 小时分窗（`POST /monitoring/ma/single-source-runs` & `tokenscope ma-submit-single`，不新增前端分窗 UI）、长文件自动推导护栏（`422 AMBIGUOUS_MULTI_HOUR_FILE` + `hourly_buckets`）、显式 `window_override` + `record_and_exclude`、单源 `schema_version="1.1.0"` 与 `window_manifest.json` 守恒 | `src/tokenscope/monitoring/ma/single_source.py`、`src/tokenscope/monitoring/ma/storage.py`、`src/tokenscope/monitoring/ma/pipeline.py`、`src/tokenscope/api/ma.py`、`src/tokenscope/cli.py` | 本机单元测试 + 冷启动 E2E **通过** |
| **F0** | `Overview` 第 3 卡精确 `BigInt` 替换为“请求平均输入长度”（原 5 项精确总量保留在展开区）、`Ranking` 接入全局 `2.2.0` 默认对象排行（默认按 `mean_input_tokens desc`、服务筛选、5 项数值边界、`CATALOG_REVISION_CONFLICT` 重试、只读历史查看、低命中确认）、`UserMonitor` 严苛长低推荐横幅 + `LowHitLaunchModal` 协调复用/重试 + `QualityProvenanceV2` 展开懒加载、`assertUserContract` 兼容锁定 `2.1.0`（14 操作）+ `2.2.0`（2 增量操作） | `apps/viewer/src/api/v2/v22-contracts.ts`、`apps/viewer/src/api/v2/user-contract.ts`、`apps/viewer/src/api/v2/client.ts`、`apps/viewer/src/api/analysis/sample-v3.ts`、`apps/viewer/src/features/overview/Overview.tsx`、`apps/viewer/src/features/v2/Ranking.tsx`、`apps/viewer/src/features/v2/LowHitLaunchModal.tsx`、`apps/viewer/src/features/v2/UserMonitor.tsx`、`apps/viewer/src/features/v2/numbers.ts` | `tsc --noEmit` 0 错 + `vitest` 38 文件 369 用例全过 + `vite build` **通过** |
| **A0** | 本机冷启动全链路 HTTP 验收（独立新 `state_root` + 生产构建 `apps/viewer/dist`）、三份个人固定操作 prompt（独立 Markdown，不进 UI） | [USER_MONITORING_PROMPT.md](prompts/USER_MONITORING_PROMPT.md)、[MA_MONITORING_PROMPT.md](prompts/MA_MONITORING_PROMPT.md)、[LOW_HIT_DIAGNOSIS_PROMPT.md](prompts/LOW_HIT_DIAGNOSIS_PROMPT.md) | 7/7 冷启动 HTTP 实测 **通过** |

> **明确边界声明（B2b 未启用）**：按 D0/R2 审慎结论，**B2b（热库 `requests.sqlite3` 中 `request_input` 正文冷/热分离为独立逻辑记录分块文件 `bodies-*.bin`）未在本最小可交付版本中启用**（仅预留只读 `BodyResolver` 协议接口）；当前已完成的是 B0 `facts` 去冗余、`evidence_json` v2 瘦身与 B2a 输入 CSV 内容仓库硬链接去重。报告与对外口径均不宣称已移除热库 `request_input`。

---

## 二、自动化测试与静态检查实测结果

### 2.1 后端测试与 Lint
- **V5 专项单元测试（B0–B4）**：
  - 命令：`.venv/bin/pytest tests/unit/test_v5_b0_foundation.py tests/unit/test_v5_b1_global_ranking.py tests/unit/test_v5_b2a_cache_and_dedup.py tests/unit/test_v5_b3_diagnostics_and_reuse.py tests/unit/test_v5_b4_ma_single_source.py -q`
  - 结果：**17 passed**（耗时 41.99s）。
- **既有冻结契约与核心集成回归**：
  - `tests/unit/analysis_common/test_contracts_v3.py` + `tests/integration/monitoring/test_user_discovery_defaults.py` + `tests/unit/test_v5_b3_diagnostics_and_reuse.py`：**26 passed**（确认 V3 `SampleManifest3`/`SampleLimits`/`SampleMetadata` 线缆字节与既有 `user-v2` 14 项 2.1.0 操作零漂移）。
  - `tests/integration/monitoring/test_view_operations.py` + `tests/integration/monitoring/test_pipeline.py`：**全部通过**（含 Presentation GET 不调用分析/编码器红线）。
- **Ruff 静态逻辑与导入检查**：
  - `.venv/bin/ruff check --ignore E501` 覆盖全部 13 个 V5 新增 Python 模块与测试文件：**`All checks passed!`**。

### 2.2 前端类型检查、单测/组件测与生产构建
- `npm --prefix apps/viewer run typecheck`（`tsc --noEmit`）：**0 errors**。
- `npm --prefix apps/viewer run test`（`vitest run`）：**38 passed (38), 369 passed (369)**（含新增 `tests/component/v5-f0-integration.test.tsx` 5 项 F0 专项测试）。
- `npm --prefix apps/viewer run build`（`vite build`）：**构建成功**（耗时 348ms，产物输出 `apps/viewer/dist/`）。

---

## 三、本机冷启动端到端（HTTP）实测记录

按 `docs/architecture/TASK_SESSION_WORKFLOW.md` 冷启动验收规程：
1. 验收前核实无旧版 TokenScope 进程与监听端口占用；
2. 以独立新临时目录（`/tmp/tokenscope-v5-a0-e2e-*`）冷启动候选服务：
   `.venv/bin/tokenscope --input-root <tmp>/inputs --state-root <tmp>/state serve --host 127.0.0.1 --port 18195 --viewer-root apps/viewer/dist`；
3. 执行全链路 7 项实时 HTTP 实测并确认全部通过：

| 检查项 | 实测观测结果 | 结论 |
|---|---|---|
| **1. 生产构建前端同源托管** | `GET /` 返回 `200`，包含 Vite 打包根容器与构建资源 | **PASS** |
| **2. 在线 OpenAPI 与 V3 能力握手** | `/openapi.json` 包含 16 项 `/monitoring/user-v2/` 操作（14 项 2.1.0 + 2 项 2.2.0）；`/diagnostics/v3/capabilities` 中 `report`/`execution`/`receipt` 与 `apps/viewer/src/api/analysis/generated/diagnostics-*.json` 逐字段一致，且 `coordinated_launch_enabled: true` | **PASS** |
| **3. B0 定向补零、双阶段质量与瘦身落盘** | 7 行输入中 2 条 `.1`/`.8` 缺前导零被 `leading-zero-v1` 纠正并成功编码，1 条语法坏行按 `syntax` 拒收（`records_read="7"`, `encoded_valid="6"`）；`facts` 表无 `evidence_json`/`events_json`；`encoded_requests.evidence_json` 为 v2 瘦身格式；`GET /analysis-runs/{id}/requests/1/evidence?appid=app_normal&section=source_fields` 200 按需派生；`summary.json` 含 `resource_telemetry`（`rss_current_bytes="516870144"`, `input_snapshot_mode="hardlink"`） | **PASS** |
| **4. B1 多服务全局排行 2.2.0** | 跨 `GLM-V5.2` + `Qwen-V3.6-27B` 两服务共 3 默认对象；默认 `mean_input_tokens desc` 首位为 `aidevenv`（`mean_input_tokens=57824/2`，`long_low_recommendation.recommended=true`、`small_sample_notice=true`）；过期 `catalog_revision=999999` 返回 `409 CATALOG_REVISION_CONFLICT` | **PASS** |
| **5. B2a 输入硬链接去重与 L1 编码缓存** | 同 CSV 二次运行 `input.csv` inode 与首次一致（`hardlink_inode_match=true`）；编码缓存统计 `candidates="6"`, `l1_hits="6"`, `misses="0"`, `probe_elapsed_ms="0"` | **PASS** |
| **6. B4 MA 单文件 2h 护栏与显式窗口** | 3 小时 MA CSV 自动推导触发 `422 AMBIGUOUS_MULTI_HOUR_FILE`；显式 `window_override` + `record_and_exclude` 运行完成（`state="completed"`），`window_manifest.json` 守恒 `4 == 1 (pre) + 2 (now) + 1 (outside)`，`GET /monitoring/ma/runs/{id}/instances/uuid-1` 200 | **PASS** |
| **7. B3 同源协调发起、复用与自动诊断闭环** | 首次 `POST /diagnostics/v3/coordinated-launches` 返回 `202 created`；不同 `submission_key` 同源二次请求返回 `200 reused_active`（同一 `launch_id`）；后台 worker 自动衔接完成准备与诊断，终态 `overall_state="completed"`, `preparation_state="completed"`, `diagnosis_state="completed"`, `report_ready=true` | **PASS** |

4. 验收结束后终止临时进程、核实端口 `18195` 完全释放并清理临时测试目录，不污染既有项目状态。

---

## 四、三份固定个人操作 Prompt（独立文档，不进产品 UI）

按用户 R2 决定，三份固定个人操作 prompt 均已落盘为独立 Markdown 文件，且在 A0 实测中完成了真实接口路径（`/readyz`、`/version`、`/monitoring/catalog`、`/monitoring/ma/runs/{id}/instances/{uuid}`、`window_override` 与 MA 9 必需列）的逐项校核，不含任何自动换版、清 `state_root`、`docker build` 或 `git push` 指令：

1. [用户监控日常分析 Prompt](prompts/USER_MONITORING_PROMPT.md)
2. [MA 监控单文件 / 双文件分析 Prompt](prompts/MA_MONITORING_PROMPT.md)
3. [低命中异常分析与同源复用 Prompt](prompts/LOW_HIT_DIAGNOSIS_PROMPT.md)

---

## 五、工作边界核查与用户验收结论（2026-11-30）

- **严格未触碰的文件边界**：未修改统一整合 HTML（`docs/tasks/product-v5/frontend-demo/index.html`）、KV 线目录（`docs/tasks/product-v5/kv-cache/`）、华为原始报告（`docs/huawei/`）及全局共享文件（`memory/SESSIONS.md`、`memory/CURRENT.md`、`docs/tasks/product-v5/ENTRY.md`）。
- **用户 2026-11-30 正式结论（选项 A）**：
  1. **本机验收通过**（V5 产品优化线 B0–B4 / F0 / A0 与三份个人固定操作 prompt 闭环）；
  2. **暂不做 B2b**，优先将已通过本机验收的 **V4.1 + V5 产品优化（不含 B2b）** 精准合入 `main`（严格剔除同工作区内未验收的 KV 同事工作台代码，隔离变量）；
  3. **V5 KV 同事工作台**待华为机真实数据验证与报告回传后再决定是否合入 `main`；B2b 视后续大文件压降需求独立安排。
