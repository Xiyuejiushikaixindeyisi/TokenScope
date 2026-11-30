# 个人固定操作 Prompt 1：用户监控日常分析（V5 · 仅换数据可复用）

> **定位说明**：本文件为个人离线操作模板（不进入产品 UI 按钮）。使用时**仅替换下方「变量区」**，严禁修改固定校验段；严禁在执行过程中自动升级版本、清理 `state_root`、修改原始 CSV 或重建/重部署镜像。

---

## 一、变量区（每次仅替换以下字段）

```yaml
SERVICE_BASE_URL: "http://127.0.0.1:18002"        # 目标 TokenScope 服务地址
FILE_REF: "2026-11-30/user_trace.csv"             # 受控 input_root 内相对路径
MODEL_ID: "GLM-5.2"                               # 后端已登记模型规格 ID
COMMON_NAME: "GLM-V5.2"                           # 模型服务 common_name
SUBMISSION_KEY: "user-daily-20261130-glm52-01"    # 幂等提交键（重试原任务保持不变）
POLL_INTERVAL_SECONDS: 15                         # 轮询间隔（秒）
```

---

## 二、固定执行指令（不要随意删改）

请你作为本机运维与数据分析助手，严格按以下 5 个阶段执行用户监控分析，并在最后按第 6 节模板回传**单份 Markdown 报告**：

### 阶段 1：版本与健康检查（只读）
1. 依次请求 `GET ${SERVICE_BASE_URL}/readyz`、`GET ${SERVICE_BASE_URL}/version`、`GET ${SERVICE_BASE_URL}/monitoring/catalog` 与 `GET ${SERVICE_BASE_URL}/models`，从 `/monitoring/catalog` 记录 `service_instance_id` 并确认 `code_version` 与 `${MODEL_ID}` 已就绪；若 `/readyz` 非 `200` 或模型未就绪，立即停止并报告。
2. 请求 `GET ${SERVICE_BASE_URL}/openapi.json`，确认存在 `/monitoring/user-v2/global-rankings` 与 `/monitoring/user-v2/runs/{user_run_id}/quality-provenance`（`x-user-contract-version: "2.2.0"`）。
3. **禁止**重启服务、**禁止**修改任何配置文件或清空 `state_root`。

### 阶段 2：不可变来源核对（只读）
1. 核实 `${FILE_REF}` 位于受控输入目录内、文件非空且无并发写入，记录文件字节大小与 `sha256sum`。
2. 绝不修改原始 CSV 字节；含根字段 `.1`/`.8` 缺前导零的 `temperature`/`top_p` 由后端 `leading-zero-v1` 在内存中定向纠正并落盘双摘要。

### 阶段 3：幂等提交与显式轮询
1. 携带请求头 `X-TokenScope-Instance-Id: ${SERVICE_INSTANCE_ID}` 调用：
   ```bash
   curl -fsS -X POST "${SERVICE_BASE_URL}/monitoring/user-v2/runs" \
     -H "Content-Type: application/json" \
     -H "X-TokenScope-Instance-Id: ${SERVICE_INSTANCE_ID}" \
     -d '{
       "submission_key": "'"${SUBMISSION_KEY}"'",
       "file_ref": "'"${FILE_REF}"'",
       "model_id": "'"${MODEL_ID}"'",
       "common_name": "'"${COMMON_NAME}"'"
     }'
   ```
2. 记录返回的 `user_run_id`，按 `${POLL_INTERVAL_SECONDS}` 秒间隔轮询 `GET /monitoring/user-v2/runs/${USER_RUN_ID}` 直至终态（`ready` / `empty` / `failed` / `interrupted`）。
3. 若返回 `failed` 或 `interrupted`，保留现场与错误码，**不要**自动清 state 重跑。

### 阶段 4：质量、全局排行与资源核对（全部只读）
1. 读取 `GET /monitoring/user-v2/runs/${USER_RUN_ID}/quality-provenance`，核对守恒：`records_read == encoded_valid + rejected_by_stage.(csv + syntax + schema + encoding)`，并记录 `leading-zero-v1` 纠正数（`syntax_repaired_leading_zero` / `repaired_and_encoded` / 纠正后拒收数）。
2. 读取 `GET /monitoring/user-v2/global-rankings?sort=mean_input_tokens&direction=desc&limit=20`，记录当前 `catalog_revision`、服务覆盖数与满足长输入低命中推荐（`mean > 10,000` 且 `ideal_hit_rate < 50%`）的 Top APPID（明确标注样本量 `N` 与 `small_sample_notice`）。
3. 读取对应基础运行 `summary.json` 中的 `resource_telemetry`（进程 RSS/VmPeak、cgroup v1/v2 限制与用量、`encoding_cache` L1/L2 命中与 BPE 调用次数）。

### 阶段 5：安全红线
- 不自动提交低命中异常分析（仅在报告中列出推荐对象及固定 `user_run_id` / `index_revision`，交由用户确认）。
- 不做随机采样，不修改既有历史默认结果。

---

## 三、单 Markdown 结果回传模板

```markdown
# 用户监控分析回传（${COMMON_NAME} / ${MODEL_ID}）

- **服务实例**：`${SERVICE_INSTANCE_ID}` · **运行 ID**：`${USER_RUN_ID}`（基础 `${BASE_RUN_ID}`）
- **索引版本**：`${INDEX_REVISION}` · **输入 SHA256**：`${INPUT_SHA256}`
- **最终状态**：`ready | empty | failed`

## 1. 质量与定向补零核对（QualityProvenanceV2）
| 指标 | 数值 |
|---|---:|
| 总读取行 (`records_read`) | |
| 成功编码 (`encoded_valid`) | |
| 阶段拒收 (`csv / syntax / schema / encoding`) | |
| 定向补零 (`leading-zero-v1` 总计 / 成功编码 / 纠正后拒收) | |

## 2. 全局排行 Top 对象（按平均输入长度降序）
| APPID | 模型服务 | 请求数 N | 平均输入 Token | 理想命中率 | 推荐低命中分析 | 来源观察范围 (UTC) |
|---|---|---:|---:|---:|---|---|

## 3. 资源与缓存遥测
- 进程 RSS / VmPeak：
- cgroup 版本 / 上限 / 峰值用量：
- 共享编码缓存（L1 命中 / L2 命中 / BPE 调用）：
```
