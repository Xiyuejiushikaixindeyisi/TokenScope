# 个人固定操作 Prompt 2：MA 监控单文件 / 双文件分析（V5 · 仅换数据可复用）

> **定位说明**：本文件为个人离线操作模板（不进入产品 UI 按钮；MA 单文件 2 小时分窗属于内部处理入口，不新增前端分窗 UI）。使用时**仅替换下方「变量区」**；严禁自动换版、清空 `state_root`、改写原始 CSV 或重建/重部署镜像。

---

## 一、变量区（每次仅替换以下字段）

```yaml
SERVICE_BASE_URL: "http://127.0.0.1:18002"        # 目标 TokenScope 服务地址
MODE: "single_source"                             # "single_source"（单文件2h）或 "dual_file"（旧双文件）
MODEL_STANDARD_NAME: "GLM-5.2-STD"                # MA 侧标准模型名
MODEL_ID: "GLM-5.2"                               # 后端已登记模型规格 ID
SUBMISSION_KEY: "ma-daily-20261130-glm52-01"      # 幂等提交键

# --- 当 MODE == "single_source" 时填写 ---
FILE_REF: "2026-11-30/ma_2h.csv"                  # 单源 CSV 相对路径
WINDOW_OVERRIDE: null                             # 自动推导填 null；显式窗口填 {"pre_start":"...Z","now_start":"...Z","now_end":"...Z"}
OUTSIDE_WINDOW_POLICY: "reject"                   # 自动推导必须为 "reject"；显式窗口按需改为 "record_and_exclude"

# --- 当 MODE == "dual_file" 时填写 ---
PRE_FILE_REF: null                                # 仅 dual_file 使用
NOW_FILE_REF: null                                # 仅 dual_file 使用

POLL_INTERVAL_SECONDS: 15
```

---

## 二、固定执行指令（不要随意删改）

### 阶段 1：版本、健康与来源核对（只读）
1. 依次请求 `GET ${SERVICE_BASE_URL}/readyz`、`GET ${SERVICE_BASE_URL}/version`、`GET ${SERVICE_BASE_URL}/monitoring/catalog` 与 `GET ${SERVICE_BASE_URL}/models`，从 `/monitoring/catalog` 记录 `service_instance_id` 并确认目标 `${MODEL_ID}` 已就绪。
2. 核对目标 CSV 文件大小与 `sha256sum`；确认包含必需列（`instance_uuid`、`hash_id`、`appid`、`request_time`、`model_handle_start_time`、`prompt_tokens`、`cached_tokens`、`completion_tokens`、`request_input`）。

### 阶段 2：幂等提交
- **若 `MODE == "single_source"`**，调用内部单源端点 `POST /monitoring/ma/single-source-runs`（或本机 CLI `tokenscope ma-submit-single --json ...`）：
  ```bash
  curl -fsS -X POST "${SERVICE_BASE_URL}/monitoring/ma/single-source-runs" \
    -H "Content-Type: application/json" \
    -H "X-TokenScope-Instance-Id: ${SERVICE_INSTANCE_ID}" \
    -d '{
      "submission_key": "'"${SUBMISSION_KEY}"'",
      "file_ref": "'"${FILE_REF}"'",
      "model_standard_name": "'"${MODEL_STANDARD_NAME}"'",
      "model_id": "'"${MODEL_ID}"'",
      "window_override": '"${WINDOW_OVERRIDE}"',
      "outside_window_policy": "'"${OUTSIDE_WINDOW_POLICY}"'"
    }'
  ```
  - **长文件护栏处理**：若返回 `422 AMBIGUOUS_MULTI_HOUR_FILE`，**不要**私自截断文件！将错误详情中的 `min_request_time_utc`、`max_request_time_utc` 与 `hourly_buckets` 原样汇报给用户，待用户在变量区显式填入 `WINDOW_OVERRIDE` 与 `OUTSIDE_WINDOW_POLICY: "record_and_exclude"` 后使用新 `SUBMISSION_KEY` 提交。
- **若 `MODE == "dual_file"`**，继续使用原 `POST /monitoring/ma/runs` 契约（零变更）。

### 阶段 3：轮询与结果核对（只读）
1. 轮询 `GET /monitoring/ma/runs/${MA_RUN_ID}` 直至终态（`completed` / `failed` / `interrupted`）。
2. 读取 `GET /monitoring/ma/catalog`、`GET /monitoring/ma/runs/${MA_RUN_ID}/instances/{instance_uuid}` 与 `GET /monitoring/ma/runs/${MA_RUN_ID}/quality`。
3. 若为单源运行，核对运行目录下 `window_manifest.json` 守恒：
   `records_read == pre_count + now_count + outside_window_count + unparseable_time_count`。
4. 核对编码共享与隔离原则：
   - 记录编码缓存 L1 / L2 命中与 `compute_json_tokens=False` 跳过统计；
   - 确认 MA 回放独立按 `instance_uuid` + `pre/now` 执行，未跨线复用用户监控前缀链。

---

## 三、单 Markdown 结果回传模板

```markdown
# MA 监控分析回传（${MODEL_STANDARD_NAME} / ${MODEL_ID}）

- **服务实例**：`${SERVICE_INSTANCE_ID}` · **MA 运行 ID**：`${MA_RUN_ID}` · **模式**：`${MODE}`
- **输入 SHA256**：`${INPUT_SHA256}` · **最终状态**：`completed | failed | interrupted | rejected_ambiguous`

## 1. 窗口与守恒核对（单源运行填写）
- `pre` 窗口：`[pre_start, now_start)`（条数：`pre_count`）
- `now` 窗口：`[now_start, now_end)`（条数：`now_count`）
- 窗外排除 (`outside_window_count`) / 不可解析时间 (`unparseable_time_count`) / 总读取 (`records_read`)：

## 2. 集群与实例关键指标（Snapshot）
- 有效实例 UUID 数 / 总有效请求数：
- 实际命中率 vs 理想命中率（注意配对 null 保持不可计算）：
- 预热时间轴冲突（若有，明确列出受影响 UUID）：

## 3. 资源与编码缓存遥测
- 进程 RSS / cgroup 用量：
- L1 命中 / L2 命中（含 MA 额外字段免疫）/ BPE 实算次数：
```
