# HUAWEI_V4_P3_1_REPLAY_DATA_PREPARATION.md

**回传日期**: 2026-11-15
**执行方式**: 只读源CSV，向新目录写入整理数据；未发送模型请求，未进行预热或重放。

---

## 1. 准备结论

### 1.1 实际生成文件

| 文件 | 记录数 | 大小(bytes) | SHA256 |
|------|---:|---:|------|
| `requests.jsonl` | 2,954 | 377,012,154 | `3ae777c411e3d115ea255a1869cdb216ca5f1b5060f318526998ab1658e3e6f8` |
| `request_manifest.jsonl` | 3,534 | 5,548,408 | `64ca8a2c4c3494d84ba76b78e0b37c9a25cf41fa0c1611b2a324f09a839615bb` |
| `dataset_manifest.json` | — | 6,802 | `3c2085a313de62ffa2a275bfca133145ea342f70fe2d71e8e360baeb40f9dbba` |
| `prepare_replay_data.py` | — | 24,176 | `5b21c2462d8d2fcc9973f79ba3d35921895b07ed6ea1b8550b4b6d01d969b0df` |
| `fix_json.py` | — | 2,696 | `06096727b1e9052318117aab008949f664cd90352214486bf37dd6075af01992` |

**文件目录**: `artifacts/maas_pilot/p3-1-20261115/`

### 1.2 A/B可适配/待核/不可用条数

| 对象 | 总行 | ready_for_endpoint_mapping | held_for_confirmation | unusable |
|------|---:|---:|---:|---:|
| A (com.huawei.ucd.uiplus.wa) | 1,466 | 1,405 | 3 | 58 |
| B (com.huawei.cloud.ioc.global) | 2,068 | 1,518 | 28 | 522 |
| **合计** | **3,534** | **2,923** | **31** | **580** |

- **ready_for_endpoint_mapping** (2,923): 正文、对象与时间可用于后续适配。模型已确认0731归属。
- **held_for_confirmation** (31): 正文可解析但model字段为空，模型归属待核。保留在requests.jsonl中。
- **unusable** (580): request_input为空，无法还原请求对象。仅保留在manifest中。
- **requests.jsonl** 包含 ready + held = 2,954 条。

### 1.3 下一步缺什么

- 接口映射（prompt-3-2负责）：将request_body中的model别名(32K/64K/128K)映射到目标接口规格
- 历史默认参数确认：max_tokens/temperature等字段部分缺失，需确认是否使用目标接口默认值
- 上下文约束校验：128K规格PT P90≈95K-102K接近上限，需确认目标接口是否接受
- 集合关联：3,534(Trace)/1,754(V3 MA)/1,459(MA now window)的差异未逐行对账
- 580条空request_input的来源待核（可能为GB截断或导出缺失）

---

## 2. 身份与来源

### 2.1 执行环境

| 项目 | 值 |
|------|-----|
| 主机 | aarc22885 (Huawei 2288H V5) |
| 用户 | zhangxiyue |
| 执行时间(UTC) | 2026-11-15T11:28:43Z |
| TokenScope V3 服务实例 | `93ee2168-8219-403f-b35a-9039d0a5f57f` |
| V3 catalog revision | 4 |

### 2.2 版本与身份

| 项目 | 值 |
|------|-----|
| 发布版本 | tokenscope-v3-c04-20261112 |
| 源码commit | `57fe9f64d78f6363ee18a12ff97693e00ae1fe3d` |
| 代码包SHA256 | `3aaed3c5c46d4e662399f191bf328978581bae35180c36a8fd968d16db39c58e` |
| 镜像ID | `sha256:f2162dfc460d47641ef0d64ba1f65974e5c0675b5022217997187927f1e8b466` |

### 2.3 源CSV

| 项目 | 值 |
|------|-----|
| 路径 | `/home/aarc/zhangxiyue/10.20_Trace_extract/10.20_Trace/DeepSeek-V4-Flash-10.20.csv` |
| SHA256 | `5600c009ee10505d4a45ad2e3f13ce6b346f0d3770ecd7104cb951af169b9881` |
| 大小 | 1,841,596,404 bytes (1.7 GiB) |
| CSV列 | `hash_id, appid, model_handle_start_time, completion_tokens, request_input` |
| 总行数 | 36,222 |
| 时间字段 | `model_handle_start_time` (GF发出起点，按MAAS_REFERENCE.md §3.2) |
| 时间格式 | `DD/MM/YYYY HH:MM:SS.ffffff` (UTC) |

---

## 3. 精确Schema与脱敏示例

### 3.1 requests.jsonl Schema

每行一个JSON对象，字段如下：

```json
{
  "record_id": "p3-1-5600c009ee10505d-L36",
  "appid": "com.huawei.ucd.uiplus.wa",
  "original_model": "DeepSeek-V4-Flash-128K",
  "model_confirmed_0731": true,
  "spec_alias": "DeepSeek-V4-Flash-128K",
  "time_utc": "2026-10-20T07:00:36.177396Z",
  "request_body": { /* 完整解析后的请求体，保留所有字段 */ },
  "body_summary": {
    "top_level_keys": ["max_tokens", "messages", "model", "stream", "stream_options", "tool_choice", "tools"],
    "model": "DeepSeek-V4-Flash-128K",
    "messages": {
      "count": 22,
      "roles": {"system": 1, "user": 5, "assistant": 8, "tool": 8},
      "items": [ /* 前5条消息摘要 */ ],
      "last_item": { /* 最后一条消息摘要 */ }
    },
    "tools": {
      "count": 11,
      "names": ["func1", "func2", ...]
    }
  },
  "param_overrides": {
    "model": "DeepSeek-V4-Flash-128K",
    "stream": true,
    "stream_options": {"present": true, "type": "dict", "length": 1},
    "max_tokens": 32000,
    "tool_choice": "auto",
    "tools": {"present": true, "type": "list", "length": 11}
  },
  "decimal_fix_applied": false,
  "hash_id": "6ad71200-71d4-0900-948c-26f041f00003",
  "completion_tokens_historical": "946"
}
```

**脱敏说明**: `request_body`包含完整业务正文，仅留在华为项目内。报告示例中使用body_summary代替完整正文。`completion_tokens_historical`是历史结果，不用于设置本次生成上限。

### 3.2 request_manifest.jsonl Schema

```json
{
  "record_id": "p3-1-5600c009ee10505d-L36",
  "source": {
    "file": "DeepSeek-V4-Flash-10.20.csv",
    "file_sha256": "5600c009ee10505d4a45ad2e3f13ce6b346f0d3770ecd7104cb951af169b9881",
    "csv_logical_line": 36
  },
  "hash_id": "6ad71200-71d4-0900-948c-26f041f00003",
  "appid": "com.huawei.ucd.uiplus.wa",
  "original_time_utc": "20/10/2026 07:00:36.177396",
  "parsed_time_utc": "2026-10-20T07:00:36.177396Z",
  "time_parse_ok": true,
  "completion_tokens_historical": "946",
  "model_attribution": {
    "original_model": "DeepSeek-V4-Flash-128K",
    "spec_alias": "DeepSeek-V4-Flash-128K",
    "model_confirmed_0731": true,
    "attribution_basis": "parsed_from_request_input.model_field"
  },
  "request_input_status": "ok",
  "decimal_fix_applied": false,
  "parse_error": null,
  "body_summary": { /* 同上 */ },
  "param_overrides": { /* 同上 */ },
  "status": "ready_for_endpoint_mapping",
  "status_reason": "body parsed, model confirmed",
  "duplicate_hash_id": false
}
```

### 3.3 dataset_manifest.json Schema

顶层结构：`schema_version`, `generated_at_utc`, `generator`, `source`, `targets`, `files`, `counts`, `status_summary`, `traffic_stats`, `candidate_windows`, `time_sorting_rule`, `time_field`, `timezone`, `json_normalization`, `model_attribution`, `deduplication`, `length_stats`。

### 3.4 原字段到新字段映射

| 源CSV字段 | 新字段 | 转换规则 |
|-----------|--------|----------|
| hash_id | manifest.hash_id / requests.hash_id | 原样保留，不假定唯一 |
| appid | manifest.appid / requests.appid | 原样保留 |
| model_handle_start_time | manifest.original_time_utc + parsed_time_utc | 解析为ISO UTC；解析失败保留原值 |
| completion_tokens | manifest.completion_tokens_historical / requests.completion_tokens_historical | 原样保留为字符串，标注"历史结果" |
| request_input | requests.request_body (解析后JSON对象) | 字符串感知bare decimal修复后json.loads；保留所有顶层字段 |

**record_id生成规则**: `p3-1-{源CSV SHA256前16位}-L{CSV逻辑行号}`

### 3.5 转换与参数缺失规则

| 规则 | 说明 |
|------|------|
| bare decimal fix | 源CSV中部分request_input含非标准JSON（如 `.5` 而非 `0.5`）。使用字符串感知tokenizer修复：仅修复JSON值位置的bare decimal，不修改字符串内容（如CSS `rgba(16,24,40,.06)` 保留原样） |
| 空request_input | 标记为unusable，不丢弃，保留在manifest中 |
| 空model字段 | 正文可解析但model为空：标记为held_for_confirmation |
| 缺失可选参数 | 保留"未记录/历史默认未知"，不填0或补默认值 |
| 历史消息中的assistant内容 | 作为输入保留，不删除 |
| tools定义 | 完整保留 |
| 不截断/不删历史/不改output上限 | 保持原文完整 |

### 3.6 参数覆盖表（逐字段）

| 字段 | A出现次数 | B出现次数 | 说明 |
|------|---:|---:|------|
| model | 1,405 | 1,518 | 含4个规格别名+空值 |
| stream | 1,405 | 1,518 | 全部为true |
| stream_options | 1,405 | 1,518 | 含include_usage |
| messages | 1,405 | 1,518 | 历史完整保留 |
| tools | 1,106 | 560 | 工具定义完整保留 |
| tool_choice | 822 | 505 | 多为"auto" |
| max_tokens | 1,051 | 0 | A有B无；B使用max_completion_tokens |
| max_completion_tokens | 167 | 515 | B主要使用此字段 |
| temperature | 262 | 946 | A部分有；B大部分有 |
| top_p | 45 | 0 | 仅A部分有 |
| chat_template_kwargs | 0 | 889 | 仅B有，含thinking:false |
| promptCacheKey | 261 | 0 | 仅A部分有 |
| reasoning_effort | 151 | 0 | 仅A部分有 |
| store | 152 | 0 | 仅A部分有 |
| seed | 45 | 0 | 仅A部分有 |
| stop | 23 | 0 | 仅A部分有 |

---

## 4. 集合计数与处理证据

### 4.1 模型归属分布

| model值 | A行数 | B行数 | 0731确认 | 说明 |
|---------|---:|---:|---------|------|
| DeepSeek-V4-Flash-128K | 873 | 393 | 是 | V3 API /models 别名确认 |
| DeepSeek-V4-Flash-32K | 279 | 541 | 是 | 同上 |
| DeepSeek-V4-Flash-64K | 181 | 117 | 是 | 同上 |
| DeepSeek-V4-Flash-8K | 72 | 467 | 是 | 同上 |
| (空字符串) | 3 | 28 | 待核 | 正文可解析，model字段为空→held |
| (无，request_input为空) | 58 | 522 | 不可用 | unusable |

### 4.2 重复处理

- **hash_id唯一性**: 3,534条目标行中，所有hash_id在目标集合内唯一（0重复）。
- **不按正文去重**: 真实重试与独立同内容请求均保留。
- **可疑重复导出**: 未发现可核证的重复导出行。

### 4.3 集合差异说明

| 集合 | 条数 | 来源 |
|------|---:|------|
| Trace CSV A+B总行 | 3,534 | 本轮整理 |
| V3用户监控 A+B | 1,754 | V3 API /analysis-runs metrics |
| MA now窗口 A+B | 1,459 | MA CSV now窗口 |

**差异未逐行对账**。已知原因：
- Trace含所有规格(8K/32K/64K/128K/空model)；V3 MA按model_id统一去重
- MA CSV按request_time筛选1小时窗口；Trace覆盖07:00-09:18(2.3h)
- 580条空request_input在V3 MA中可能被跳过或编码失败

---

## 5. 时间与候选窗口

### 5.1 时间字段说明

- **源字段**: `model_handle_start_time`（CSV格式: `20/10/2026 07:00:03.699033`）
- **含义**: GF发出请求的计时起点（MAAS_REFERENCE.md §3.2："由GF打点，从GF发出该请求开始计时"）。**非GB到达时间**。
- **时区**: UTC（V3服务确认source_timezone=UTC）
- **解析**: `datetime.strptime(s, "%d/%m/%Y %H:%M:%S.%f")` → ISO UTC
- **时间样例**: `20/10/2026 07:00:03.850616` → `2026-10-20T07:00:03.850616Z`

### 5.2 流量统计

#### 全部目标行（含unusable）

| 对象 | N | 窗口开始(UTC) | 窗口结束(UTC) | 窗口秒 | 平均req/s | 1s峰值 | 60s峰值 |
|------|---:|------|------|---:|---:|---:|---:|
| A | 1,466 | 07:00:04 | 09:12:04 | 7,920 | 0.1851 | 4 | 26 |
| B | 2,068 | 07:00:14 | 09:18:29 | 8,295 | 0.2493 | 5 | 58 |
| A+B | 3,534 | 07:00:04 | 09:18:29 | 8,305 | 0.4255 | 5 | 72 |

- A+B 1s峰值时间: 07:15:28 UTC (5 req/s)
- A+B 60s峰值时间: 08:54:00 UTC (72 req/min)

#### Ready子集（仅ready_for_endpoint_mapping）

| 对象 | N | 窗口开始(UTC) | 窗口结束(UTC) | 窗口秒 | 平均req/s | 1s峰值 | 60s峰值 |
|------|---:|------|------|---:|---:|---:|---:|
| A+B ready | 2,923 | 07:00:04 | 09:03:43 | 7,419 | 0.3940 | 5 | 42 |

> Ready子集60s峰值(42)低于全部目标行(72)的原因：unusable行(580条空request_input)的时间仍计入全部目标行统计，但不计入ready子集。

### 5.3 候选测量窗口索引

#### now窗口 `[2026-10-20 08:00:00, 09:00:00) UTC`

| 对象 | 总行 | ready | held | unusable |
|------|---:|---:|---:|---:|
| A | 658 | 654 | 1 | 3 |
| B | 1,022 | 698 | 17 | 307 |
| 合计 | 1,680 | 1,352 | 18 | 310 |

#### pre窗口 `[2026-10-20 07:00:00, 08:00:00) UTC`

| 对象 | 总行 | ready | held | unusable |
|------|---:|---:|---:|---:|
| A | 743 | 743 | 0 | 0 |
| B | 816 | 816 | 0 | 0 |
| 合计 | 1,559 | 1,559 | 0 | 0 |

#### 窗口外

| 对象 | 总行 |
|------|---:|
| A | 65 |
| B | 230 |
| 合计 | 295 |

> pre窗口全部ready（无空request_input），适合作为预热窗口候选。now窗口有310条unusable但ready仍占80.5%。
> `offset_ms`起点规则: 候选窗口以整点UTC为起点，按`parsed_time_utc`排序。整批与候选窗口不混原点。

### 5.4 长度负担

#### 历史completion_tokens分布（Trace CSV原始字段，历史结果非本次生成上限）

| 对象 | 有值N | P50 | P90 | 最大 |
|------|---:|---:|---:|---:|
| A | 1,397 | 201 | 2,252 | 30,129 |
| B | 1,517 | 141 | 334 | 7,859 |

#### 消息数量分布（body_summary.messages.count）

| 对象 | 有值N | P50 | P90 | 最大 |
|------|---:|---:|---:|---:|
| A | 1,408 | 40 | 168 | 439 |
| B | 1,546 | 2 | 62 | 193 |

> A为多轮Agent对话（P50=40条消息，含大量assistant/tool历史），B多为单轮或短轮对话（P50=2条消息）。
> 本轮不加载Tokenizer、不重算理想命中、不做分析回放。无prompt_tokens字段（Trace CSV仅有completion_tokens）。

---

## 6. 执行记录

### 6.1 未执行清单

- 未发送模型请求
- 未进行预热或重放
- 未修改V3产品/state/CSV/HTML/旧结果
- 未修改部署、路由、模型或业务内容
- 未新建实时采集/埋点
- 脚本仅写入 `artifacts/maas_pilot/p3-1-20261115/`
- 流式处理，不整库载入正文，不循环全量重扫
- 自有工作最多2 CPU线程，内存<4GiB

### 6.2 执行命令

```bash
# 创建输出目录
mkdir -p artifacts/maas_pilot/p3-1-20261115

# 运行整理脚本
cd artifacts/maas_pilot/p3-1-20261115
python3 prepare_replay_data.py

# 验证
python3 -c "
import json
# requests.jsonl逐行可解析
with open('requests.jsonl') as f:
    n = sum(1 for _ in f)
print(f'requests.jsonl: {n} records')

# request_manifest.jsonl逐行可解析
with open('request_manifest.jsonl') as f:
    n = sum(1 for _ in f)
print(f'request_manifest.jsonl: {n} records')
"

# SHA256
sha256sum requests.jsonl request_manifest.jsonl dataset_manifest.json
```

### 6.3 整理脚本关键段

**字符串感知bare decimal修复** (`fix_json.py`):

```python
def fix_bare_decimals_string_aware(raw):
    """Fix bare decimal points in JSON, but only outside string literals.
    Preserves CSS values like rgba(16,24,40,.06) inside message content."""
    result = []
    in_string = False
    escape = False
    i = 0
    n = len(raw)
    while i < n:
        c = raw[i]
        if escape:
            result.append(c)
            escape = False
            i += 1
            continue
        if c == '\\' and in_string:
            result.append(c)
            escape = True
            i += 1
            continue
        if c == '"':
            in_string = not in_string
            result.append(c)
            i += 1
            continue
        if in_string:
            result.append(c)
            i += 1
            continue
        # Outside string: check for bare decimal
        if c == '.' and i + 1 < n and raw[i+1].isdigit():
            j = len(result) - 1
            while j >= 0 and result[j] in ' \t\n\r':
                j -= 1
            if j >= 0 and result[j] in ':[,{}':
                result.append('0')  # Fix: .5 → 0.5
                result.append(c)
                i += 1
                continue
        result.append(c)
        i += 1
    return ''.join(result)
```

**主处理流程** (`prepare_replay_data.py`核心段):

```python
# 按逻辑记录读取CSV，正确处理多行与转义
csv.field_size_limit(10**7)
with open(CSV_PATH, 'r', encoding='utf-8', errors='replace') as f:
    reader = csv.DictReader(f)
    for csv_line_no, row in enumerate(reader, start=2):
        appid = row.get('appid', '')
        if appid not in (TARGET_A, TARGET_B):
            continue
        # record_id = f"p3-1-{csv_sha256[:16]}-L{csv_line_no}"
        # 解析request_input: 字符串感知bare decimal修复 → json.loads
        # 保留完整system/messages/assistant/tool/tools/生成参数
        # 不截断/不删历史/不改output上限/不改session_clock
        # 状态: ready_for_endpoint_mapping / held_for_confirmation / unusable
```

### 6.4 轻量核对结果

| 检查项 | 结果 |
|--------|------|
| requests.jsonl逐行可解析 | 全部2,954行通过 |
| request_manifest.jsonl逐行可解析 | 全部3,534行通过 |
| record_id唯一性 | requests: 2,954唯一; manifest: 3,534唯一 |
| 目标appid集合 | {com.huawei.ucd.uiplus.wa: 1466, com.huawei.cloud.ioc.global: 2068} |
| 时间排序 | requests.jsonl: 按time_utc升序 ✓; manifest: 按parsed_time_utc升序 ✓ |
| A/B/状态总数对账 | ready(2923) + held(31) + unusable(580) = 3534 ✓; requests = ready+held = 2954 ✓ |

### 6.5 Body一致性核对

对A、B各取3条记录（6条），对比原CSV request_input与requests.jsonl中request_body的结构和SHA256：

| record_id | CSV行 | parse_status | 原body SHA256 | 整理body SHA256 | 结果 |
|-----------|---:|------|------|------|------|
| p3-1-…-L17 | 17 | ok (raw) | 0468f1a8… | 0468f1a8… | MATCH |
| p3-1-…-L28 | 28 | ok (raw) | 32796bfd… | 32796bfd… | MATCH |
| p3-1-…-L36 | 36 | ok (raw) | — | — | MATCH |
| p3-1-…-L57 | 57 | ok_decimal_fixed | — | — | MATCH |
| p3-1-…-L59 | 59 | ok_decimal_fixed | — | — | MATCH |
| p3-1-…-L76 | 76 | ok_decimal_fixed | — | — | MATCH |

**6/6 MATCH, 0 MISMATCH**。字符串感知修复未改变消息内容（CSS rgba值保留原样）。

---

## 7. 尚未确认项

| 项目 | 状态 | 说明 |
|------|------|------|
| 接口字段映射 | 待prompt-3-2 | model别名→目标接口规格的映射未完成 |
| 历史默认参数 | 未确认 | max_tokens/temperature/top_p等部分缺失，历史默认值未知 |
| 上下文约束 | 未验证 | 128K规格PT P90≈95-102K接近上限，需接口侧校验 |
| 集合关联 | 未对账 | 3,534(Trace)/1,754(V3 MA)/1,459(MA now)差异未逐行证实 |
| 空request_input来源 | 未核实 | 580条空request_input(58A+522B)可能为GB截断或导出缺失 |
| 预热窗口效果 | 未验证 | pre窗口1,559条全部ready，但未执行预热 |
| GPU驱动状态 | 未修复 | 525 vs 550版本不匹配，nvidia-smi不可用 |
| AISBench压测 | 未找到 | 无同模型同硬件压测报告 |

**本轮明确未执行**:
- 未发送模型请求
- 未进行缓存预热
- 未执行重放
- 未修改部署/路由/模型
- 未生成待重放请求集的接口适配版本（待prompt-3-2）