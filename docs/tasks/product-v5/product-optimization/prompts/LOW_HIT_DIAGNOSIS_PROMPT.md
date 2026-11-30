# 个人固定操作 Prompt 3：低命中异常分析与同源复用（V5 · 仅换数据可复用）

> **定位说明**：本文件为个人离线操作模板（不进入产品 UI 按钮）。仅用于对**已确认固定来源**执行低命中自动异常分析（`diagnostics-launch-3.1`），支持同源复用与受控重试；严禁自动换版、清空 `state_root`、截断请求报文或重建/重部署镜像。

---

## 一、变量区（每次仅替换以下字段）

```yaml
SERVICE_BASE_URL: "http://127.0.0.1:18002"        # 目标 TokenScope 服务地址
SOURCE_KIND: "user_v2"                            # "user_v2"（推荐）或 "base"
USER_RUN_ID: "uv2.xxxxxxxxxxxxxxxx"               # SOURCE_KIND=="user_v2" 时必填
EXPECTED_INDEX_REVISION: "<64-hex-sha256>"        # SOURCE_KIND=="user_v2" 时必填（固定版本，不可省略）
BASE_RUN_ID: null                                 # 仅 SOURCE_KIND=="base" 时填写
APPID: "aidevenv"                                 # 目标租户 APPID
MODE: "reuse_or_create"                           # 默认 "reuse_or_create"；显式重跑终态失败时改为 "retry"
PREVIOUS_ATTEMPT_ID: null                         # 仅 MODE=="retry" 时填上次 launch_id
SUBMISSION_KEY: "diag-lowhit-20261130-aidevenv-1" # 幂等提交键（retry 必须换新 key）
POLL_INTERVAL_SECONDS: 10
```

---

## 二、固定执行指令（不要随意删改）

### 阶段 1：能力与固定来源核对（只读）
1. 请求 `GET ${SERVICE_BASE_URL}/diagnostics/v3/capabilities`，核对 `service_instance_id`、`execution_enabled == true`、`coordinated_launch_enabled == true`。
2. 若 `SOURCE_KIND == "user_v2"`，先调用 `GET /monitoring/user-v2/runs/${USER_RUN_ID}` 与 `GET /monitoring/user-v2/global-rankings?appid_contains=${APPID}` 确认：
   - `index_revision == ${EXPECTED_INDEX_REVISION}`（不一致立即停止，不自动切换最新运行）；
   - 记录当前 `N`、`mean_input_tokens`、`ideal_hit_rate` 及是否触发 `small_sample_notice`。

### 阶段 2：协调提交（同源复用 / 受控重试）
携带请求头 `x-tokenscope-service-instance: ${SERVICE_INSTANCE_ID}` 调用 `POST /diagnostics/v3/coordinated-launches`（`window` 固定为 `null`，覆盖固定运行内完整 APPID 有效集）：
```bash
curl -fsS -X POST "${SERVICE_BASE_URL}/diagnostics/v3/coordinated-launches" \
  -H "Content-Type: application/json" \
  -H "x-tokenscope-service-instance: ${SERVICE_INSTANCE_ID}" \
  -d '{
    "submission_key": "'"${SUBMISSION_KEY}"'",
    "source": {
      "source_kind": "'"${SOURCE_KIND}"'",
      "user_run_id": "'"${USER_RUN_ID}"'",
      "appid": "'"${APPID}"'",
      "expected_index_revision": "'"${EXPECTED_INDEX_REVISION}"'",
      "window": null
    },
    "direction": "low_hit",
    "discovery_mode": "automatic",
    "mode": "'"${MODE}"'"
  }'
```
- 明确记录返回的 `launch_status`：
  - `created`：已原子创建新尝试；
  - `reused_active` / `reused_completed`：已复用同源活跃或已完成任务（不重复排队或重算）；
  - `existing_terminal`：存在同源终态停止/失败任务，**不要**自动切换 `mode="retry"`，先汇报 `reason_code` 与 `stop_diagnostics` 给用户确认。

### 阶段 3：轮询与结果读取（只读）
1. 轮询 `GET /diagnostics/v3/coordinated-launches/${LAUNCH_ID}` 直至 `overall_state` 进入终态（`completed` / `stopped` / `failed` / `interrupted`）。
2. 若 `report_ready == true`，读取 `GET /diagnostics/v3/tasks/${TASK_ID}/report` 并汇总：
   - 样本覆盖（`parent_count`、`admitted_count`、`excluded_count` 与 `exclusion_counts`，例如 `RECORD_JSON_NODE_LIMIT` 单条排除计数）；
   - 自动发现原因组（L1/L2/L3）与 A/B 独立窗口实算参考提升率（`improvement_pp`）；
   - 封存校验模式与读取字节数（`verification_bytes`）。
3. 若为 `stopped`（例如 `NO_ADMISSIBLE_SAMPLE` 或预算耗尽），完整回传 `reason_code` 与结构化 `stop_diagnostics`（绝不包含请求原文内容），**不得**截断请求 JSON 后重算，也**不得**解释为“无异常”。

---

## 三、单 Markdown 结果回传模板

```markdown
# 低命中异常分析回传（${APPID}）

- **服务实例**：`${SERVICE_INSTANCE_ID}` · **协调单**：`${LAUNCH_ID}`（第 `${ATTEMPT_NUMBER}` 次尝试）
- **复用状态**：`created | reused_active | reused_completed | existing_terminal`
- **固定来源**：`${USER_RUN_ID}` · `index_revision=${EXPECTED_INDEX_REVISION}` · `window=null`
- **准备任务**：`${PREPARATION_ID}`（`${PREPARATION_STATE}`） · **诊断任务**：`${TASK_ID}`（`${DIAGNOSIS_STATE}`）

## 1. 样本覆盖与准入排除
- 总记录 / 准入 / 排除：`parent_count / admitted_count / excluded_count`
- 排除原因明细（含 `RECORD_JSON_NODE_LIMIT` / `RECORD_BYTE_LIMIT` 等）：
- 封存校验字节数 (`verification_bytes`)：

## 2. 自动发现与 A/B 实算参考结论
| 规则 / 原因组 | Discovery (A) 提升 (pp) | Review (B) 提升 (pp) | 状态 |
|---|---:|---:|---|

## 3. 停止诊断与后续建议（仅 stopped/failed 时填写）
- `reason_code`：
- `stop_diagnostics`（脱敏结构化字段）：
```
