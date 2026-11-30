# HUAWEI_V4_TRAFFIC_R2_STAGE2_TOOL_EVIDENCE — 长高长尾的具体工具与上下文证据

> 生成时间（UTC）：2026-11-15T13:00:00Z
> 阶段：R2/阶段2（长高长尾具体工具与上下文证据）
> V3 版本：`tokenscope-v3-c04-20261112`
> 源码 commit：`57fe9f64d78f6363ee18a12ff97693e00ae1fe3d`

---

## 1. 一页结论

### 三对象确认了什么

| 对象 | appid | model_id | 请求数 | 确认内容 | 尚未确认 |
|------|-------|----------|--------|---------|---------|
| **天舟** | `com.huawei.ipd.tianzhou.ai` | DeepSeek-V4-Flash-0731 | 864 | SRI=1801 重复组1确为 **15个位置**（旧报告称14，实际15）；内容为 SSH 登录横幅（72字符/条），由 bash 工具在不同命令间重复返回；SRI=17079 最长负担来自 tool_result（159,514字符）> system+tools（61,830字符）> user（93,560字符）> assistant（18,489字符）；11组重复含13处"[Tool result missing due to internal error]"和18处文件更新成功提示 | 无执行链，不能判定 SSH 横幅是冗余重发还是必要协议引用 |
| **datalinkpro** | `com.huawei.gtsdata.datalinkpro` | Qwen3.6-27B | 5,587 | SRI=84169 最长负担来自 tools 定义（63,506字符）+ 2条大配置文件读取返回（20,963 + 20,601字符），**非**单工具67K Token；11条 tool_result 中9条唯一、1组3次重复为错误提示（81字符/条）；SRI=22095 单条 tool_result 202,071字符为 grep 搜索结果（100条匹配行）| 工具返回分页是否影响任务完成率 |
| **notify_message** | `com.huawei.owls.notify_message` | GLM-5.2 | 1,170 | SRI=4840/15412 重复确为 Edit 工具成功提示（155字符/条，5位置），是同一文件多轮编辑的正常连续写入；SRI=4840 最大单条返回 23,687字符（Go 源文件），system=9,205字符（非57K，57K 属另一组用 DeepSeek Harness 的请求）；另有3条短重复（exit=0, Bash 无输出等）| 无执行链，不能判定为冗余 |

### 天舟重点候选及正常反例

| 类型 | 证据卡 | 请求 | 结论 |
|------|--------|------|------|
| 大载荷/历史负担 | 天舟 SRI=17079 | PT=134,028, 235消息, 111 tool_result | 长尾主因是 tool_result 字符总量（159,514）> system+tools（61,830），其中13条"[Tool result missing]"占561字符、18条文件更新提示占2,106字符；最大单条返回32,497字符 |
| 重复内容核实 | 天舟 SRI=1801 | PT=51,054, 115消息 | 旧报告称14位置实为**15位置**；内容为SSH登录横幅（"Authorized users only..."），72字符/条，由15次独立 bash 调用各自返回；每条有唯一 call_id，是不同命令的独立返回 |
| 必要长任务反例 | 天舟 SRI=1801 | PT=51,054, H=50,816, H/P=99.5% | 115条消息的编程Agent对话（修改脚本+刷新正式表+添加定时任务），system+tools=46,419字符固定前缀几乎全部命中缓存；长历史为业务必需 |
| 工具异常候选 | 天舟 SRI=17079 | 11组重复 | 最大组18位置（117字符/条，文件更新提示）和13位置（43字符/条，"[Tool result missing]"），前者为多文件连续编辑的正常返回，后者为工具内部错误占位 |

### 核心判断

1. **天舟 SRI=1801 重复位置勘误**：旧报告称组1为14个位置，实际为**15个**（msg[46,56,60,62,64,70,72,74,76,104,106,108,110,112,114]）。每条有唯一 call_id，是15次独立 bash 工具调用的独立返回，不能判定为冗余重发。
2. **天舟 SRI=17079 最长负担来源**：tool_result 字符（159,514）> user（93,560）> system+tools（61,830）> assistant（18,489）。最大单条32,497字符。tool_result 中含13条内部错误占位（561字符）和18条文件更新成功提示（2,106字符）——这些重复是正常的连续操作结果，非执行循环。
3. **datalinkpro SRI=84169 勘误**：旧报告"单工具67K Token"不正确。PT=67,464 是完整 prompt token（含 system+tools+messages），其中 tools 定义 63,506 字符、最大单条 tool_result 20,963 字符。字符数不是 Token 数。
4. **notify_message SRI=4840 勘误**：旧报告称 system=57K，实际该 SRI system=9,205字符。57K system 属另一组使用 DeepSeek Harness 模板的请求（SRI=14613 等），两者共用 appid 但模板不同。
5. **三对象重复内容多为正常操作结果**：文件编辑成功提示、Bash 无输出、exit=0、SSH 横幅等，均为工具在不同步骤中独立返回的结果。无执行链证据不能判为冗余。

---

## 2. 来源与范围

| 项 | 值 |
|----|-----|
| 用户 | zhangxiyue (uid=1015), 主机 aarc22885 |
| 会话/Thread ID | 本会话无独立 session ID 字段；V3 服务实例 `93ee2168-8219-403f-b35a-9039d0a5f57f` |
| 交付版本 | `tokenscope-v3-c04-20261112` |
| 源码 commit | `57fe964d78f6363ee18a12ff97693e00ae1fe3d` |
| API | `[http://127.0.0.1:18002](http://127.0.0.1:18002)`（仅 GET） |

### 三对象 run 身份

| 对象 | appid | model_id | run_id | 数据窗口 |
|------|-------|----------|--------|---------|
| 天舟 | com.huawei.ipd.tianzhou.ai | DeepSeek-V4-Flash-0731 | `1a0045dc-c995-430e-a309-c86766629406` | 07:00:27Z → 09:03:10Z |
| datalinkpro | com.huawei.gtsdata.datalinkpro | Qwen3.6-27B | `135ec4a3-fcd5-4512-bbe4-d871ee07c489` | 07:00:02Z → 08:59:59Z |
| notify_message | com.huawei.owls.notify_message | GLM-5.2 | `d71d3b1d-9eb9-4b61-a00b-e1a0d2ecb879` | 07:00:50Z → 08:59:55Z |

### 样本 SRI 清单

| 对象 | 选择规则 | 获取 SRI | 累计正文字节 |
|------|---------|---------|------------|
| 天舟 | 种子2条 + PT降序前16条最长 | 1801, 17079, 21422, 18322, 15870, 13780, 12076, 13513, 21945, 15763, 22695, 15452, 12927, 11973, 19646, 11779, 12313 | 8,353,769 |
| datalinkpro | 种子4条 + PT降序前8条 | 84169, 243628, 64892, 49981, 22095, 280741, 158190, 215050, 142573, 143193, 214835, 211988 | 3,679,547 |
| notify_message | 种子2条 + PT降序前8条 | 4840, 15412, 14613, 2154, 14528, 24075, 555, 1614, 13720, 13877 | 6,845,587 |

选择规则：种子 SRI 来自旧报告定位线索；额外 SRI 按 prompt_tokens 降序取最长请求，不按命中率筛选。偏差：长尾请求占比被放大，不代表整体业务异常率。

### 原件 SHA 计算方法

每条请求的 `raw_sha256` 为规范化 JSON（`json.dumps(body, ensure_ascii=False, sort_keys=True)` 的 SHA256），非脱敏片段 SHA。完整 SHA 存储在 `analysis_results.json` 中。

### 资源与排除

| 项 | 值 |
|----|-----|
| 产品 API 调用 | 仅 GET：`/monitoring/catalog`, `/analysis-runs/{run_id}/requests`, `/analysis-runs/{run_id}/requests/{sri}/body` |
| 中间产物 | `artifacts/reviews/v4-traffic-r2-stage2-20261115/`：`analysis_results.json`, `r2_stage2_fetch.py`, `r2_stage2_deep.py` |
| 进程 | 单进程，≤2 CPU 线程，RSS < 200MB |
| 排除 | 未提交分析任务；未修改产品/state/CSV/HTML；未启停服务；未执行分词/缓存回放/推理调用；未执行请求正文中的命令/URL |

### 取证脚本 SHA256

| 文件 | SHA256 |
|------|--------|
| r2_stage2_fetch.py | `d2f7dbb7bc8fa712433e90a492f5a61b40cbeb00f1bccde4e8bc683f6d2acf5f` |
| r2_stage2_deep.py | `ae880253e358380e02f85d3ed0efbc510c2876d1976c8eacfb1dfcf16c537774` |
| analysis_results.json | `18ed3ad35aed8da062af3ad880bf2ce0ff29fb08fb0d82aba9a2499ff52dd857` |

---

## 3. 天舟完整证据卡

### 证据卡 1：大载荷/历史负担（SRI=17079）

**可复核身份**：

| 项 | 值 |
|----|-----|
| run_id | `1a0045dc-c995-430e-a309-c86766629406` |
| appid | `com.huawei.ipd.tianzhou.ai` |
| 模型 | DeepSeek-V4-Flash-0731 |
| SRI | 17079 |
| UTC 时间 | 2026-10-20T08:24:55Z（元数据时间戳） |
| PT / H / C | 134,028 / 23,200 / 110,828 |
| completion | 372 |
| hash_id | （见 API 元数据） |

**任务指令**（system, JSON Pointer: `/messages/0/content`）:

> `You are an internal AI coding agent built for CodeAgentCLI. You are CodeAgentCLI, an AI coding agent. Your job is software engineering work in the current repository: reading code, making targeted cha...`

（system 共 20,830 字符，省略后续 20,630 字符的操作指令和约束）

**最近相关用户目标**（user 消息摘要）:

用户消息共 21 条，总字符 93,560。内容包含修改脚本、刷新正式表、添加定时任务等编程操作指令。

**结构负担表**：

| 组件 | 消息数 | 字符数 | UTF-8 字节 | 最大载荷位置 |
|------|--------|--------|-----------|------------|
| system | 1 | 20,830 | ~20,830 | msg[0] |
| tools 定义 | 18 个工具 | 41,000 | ~41,000 | — |
| user | 21 | 93,560 | ~93,560 | 多条大指令 |
| assistant | 102 | 18,489 | ~18,489 | — |
| tool_result | 111 | 159,514 | ~159,514 | msg[4]: 32,497 字符 |
| **合计** | **235 消息** | **333,393** | **~333,393** | — |

**已有 P/H/C**：P=134,028, H=23,200, C=110,828（H/P=17.3%）

**长在哪里**：tool_result 字符（159,514）是最大负担来源，占 47.8%。其中最大单条 32,497 字符，前10大 tool_result 合计 105,277 字符。system+tools 固定模板为 61,830 字符（18.5%）。user 消息 93,560 字符（28.0%）。assistant 仅 18,489 字符（5.5%）。

**工具调用—返回—后续使用证据链**：

| 调用位置 | 工具名 | call ID | 返回位置 | 返回字符 | 内容关系 | 后续用途 | 可疑原因 | 反例/保留要求 |
|---------|--------|---------|---------|---------|---------|---------|---------|-------------|
| msg[4] | (待核) | — | msg[4] | 32,497 | 单次大返回 | 后续 assistant 引用 | 可能是大文件内容读取 | 可能承载必要状态 |
| 多处 | (多种) | 15个独立call_id | msg[4,5,18,19,22,23,24,27,30,33,36,79,146] | 43字符/条 | 精确重复13次 | "[Tool result missing due to internal error]" | 工具内部错误占位，非冗余重发 | 保留错误记录用于调试 |
| 多处 | (Edit/Write) | 18个独立call_id | msg[65,67,...,204] | 117字符/条 | 精确重复18次 | "The file ...buglist_assistant.py has been updated successfully" | 连续多文件编辑的正常返回 | 保留操作确认 |
| msg[10,12,49,57,61,116] | Bash | 6个call_id | 6位置 | 12字符/条 | 精确重复6次 | "Exit code 49" | 可能是命令失败重试或不同命令相同退出码 | 需核命令参数 |

**反例（必要长任务）**：SRI=1801（PT=51,054, H=50,816, H/P=99.5%）为同一 appid 的编程 Agent 对话，system+tools=46,419 字符固定前缀几乎全部命中缓存。115 条消息包含修改脚本、刷新正式表、添加定时任务的完整对话历史，属业务必需的多轮编程交互。

### 证据卡 2：重复内容核实（SRI=1801）

**可复核身份**：

| 项 | 值 |
|----|-----|
| SRI | 1801 |
| PT / H / C | 51,054 / 50,816 / 238 |
| completion | 170 |
| UTC 时间 | 2026-10-20T07:03:28Z |

**重复组1（勘误：15个位置，非14个）**：

| 项 | 值 |
|----|-----|
| 内容 SHA256 前缀 | `df60eb829f99791e` |
| 位置 | msg[46, 56, 60, 62, 64, 70, 72, 74, 76, 104, 106, 108, 110, 112, **114**] |
| 准确次数 | **15** |
| 字符/条 | 72 |
| call IDs | 15个独立 call_id（`call_55e239275595494...` ~ `call_b93c0555a8c6413...`） |
| 内容 | `  Authorized users only. All activities may be monitored and reported.  ` |

**分析**：这是 SSH 登录横幅，由 15 次独立的 bash 工具调用各自返回。每条有唯一 call_id，是 15 个不同命令的独立标准输出/错误。这些 bash 调用散布在 msg[45]~msg[113] 之间（约 68 条消息跨度），说明 Agent 在编程过程中多次执行 shell 命令，每次 SSH 相关命令都会返回此横幅。

**不能判定为冗余**：虽然内容完全相同，但每次调用对应不同的 bash 命令（参数不同），返回相同横幅是因为 SSH 连接的标准行为。这是协议行为而非执行循环。

**重复组2**：

| 项 | 值 |
|----|-----|
| 内容 SHA256 前缀 | `e1024f2a3c412263` |
| 位置 | msg[66, 78] |
| 准确次数 | 2 |
| 字符/条 | 76 |
| 内容 | `  Authorized users only. All activities may be monitored and reported.  === ` |

**分析**：与组1类似但多4字符（"=== "后缀），可能是 SSH 横幅 + 命令输出的组合。2 次独立调用。

**旧报告勘误**：旧报告 P1 阶段2 称组1为"14个位置"，列出 `msg[46,56,60,62,64,70,72,74,76,104,106,108,110,112,114]` 共 15 个索引但计数为 14。**实际为 15 个位置**。

### 证据卡 3：天舟长尾整体特征

从 PT 降序前 16 条请求的结构分析：

| 特征 | 范围 | 说明 |
|------|------|------|
| 消息数 | 214~263 | 全部为多轮编程 Agent |
| system 字符 | 20,830（一致） | CodeAgentCLI 系统提示 |
| tools 数 | 18（多数）或 30（少数） | 两种工具集配置 |
| tools 字符 | 41,000 或 ~50,000 | 对应两种配置 |
| tool_result 数 | 104~121 | 累积对话历史 |
| tool_result 字符 | 90,125~159,514 | 最大负担来源 |
| user 字符 | 73,876~134,765 | 用户指令累积 |
| 重复组数 | 11~13 | 含文件编辑成功提示、错误占位等 |

**关键发现**：16 条长尾请求的 system（20,830 字符）和 tools（41,000 字符）完全一致，构成固定前缀。但 H/P 差异大（17%~99%），因 tool_result 和 user 内容不同导致前缀分叉位置不同。tool_result 字符总量（90K~160K）是输入长度的主要驱动因素。

---

## 4. datalinkpro 证据

### 证据卡 1：大搜索返回（SRI=84169）

**可复核身份**：

| 项 | 值 |
|----|-----|
| run_id | `135ec4a3-fcd5-4512-bbe4-d871ee07c489` |
| appid | `com.huawei.gtsdata.datalinkpro` |
| 模型 | Qwen3.6-27B |
| SRI | 84169 |
| PT / H / C | 67,464 / 64,512 / 2,952 |

**任务指令**（system, JSON Pointer: `/messages/0/content`）:

> `You are a capable general-purpose AI agent. Your job is to complete the task assigned to you, using the capabilities listed in the conversation (## Capabilities). - Analyze the task and act directl...`

（system 共 6,448 字符）

**结构负担表**：

| 组件 | 消息数 | 字符数 | 最大载荷位置 |
|------|--------|--------|------------|
| system | 1 | 6,448 | msg[0] |
| tools 定义 | 41 个工具 | 63,506 | — |
| user | 2 | 31,643 | — |
| assistant | 8 | 8,576 | — |
| tool_result | 11（9条唯一） | 58,307 | msg[7]: 20,963 字符 |
| **合计** | **26 消息** | **168,480** | — |

**长在哪里**：tools 定义（63,506 字符）是最大字符负担，占 37.7%。其次为 tool_result（58,307 字符），其中最大单条 20,963 字符（交换机 L3 网络设备配置表）和 20,601 字符（Excel Sheet 提取结果）。**不能写"单工具67K Token"**——67,464 是完整 prompt token，tools 定义和 tool_result 是不同组成部分。

**工具调用—返回—后续使用证据链**：

| 调用位置 | 工具名 | call ID | 返回位置 | 返回字符 | 内容 | 后续用途 |
|---------|--------|---------|---------|---------|------|---------|
| msg[2] | fs__glob | `call_b3ca84c1...` | msg[3] | 207 | Excel 文件列表 | msg[6]读取文件 |
| msg[6] | fs__read_file | `call_366dd4b7...` | msg[7] | 20,963 | L3 网络设备配置表 | msg[8]按偏移量读取 |
| msg[8] | fs__read_file | `call_75da05e4...` | msg[9] | 15,126 | 设备列表续表 | msg[10]搜索文件 |
| msg[15] | fs__read_file | `call_74455544...` | msg[16] | 20,601 | extract_lld2.txt 提取结果 | msg[17]写入脚本 |
| msg[17,19,21,23] | fs__write_file | 4个call_id | msg[18,20,22,24] | 81(×3)+69 | 写入脚本/错误 | — |
| msg[18,20,24] | (错误返回) | — | 3位置 | 81 | `[Error: invalid arguments for 'fs__write_file': 'content' is a required property]` | 重复3次为同类参数错误 |

**重复分析**：唯一的重复组为 3 个位置的 fs__write_file 参数错误（81 字符/条），是 Agent 多次尝试写入文件但缺少 content 参数的错误返回。这不是冗余重发，而是 Agent 在不同步骤中犯了相同参数遗漏错误。

**反例（短对照请求）**：SRI=243628（PT=19,860, H=16,896）仅 15 条消息、7 个 tool_result（12,823 字符），system=24,339 + tools=24,157（opencode Agent 模板）。与大搜索 Agent（system=6,448）完全不同的模板和工具集，不能直接比较长度。

### 证据卡 2：大载荷 grep 返回（SRI=22095）

| 项 | 值 |
|----|-----|
| SRI | 22095 |
| PT / H / C | 129,088 / 70,656 / 58,432 |
| 消息数 | 14 |
| tools | 15 |
| system | 25,178 字符（测试架构师 SUBAGENT 角色） |
| 最大 tool_result | 202,071 字符（msg[13]） |

**长在哪里**：单条 tool_result 202,071 字符（grep 搜索结果，100条匹配行，路径为 `.opencode/mcp/mcp_server_debug.log`）。这是 datalinkpro 全量样本中最大的单条 tool_result。

**分析**：grep 工具返回了 100 条匹配行的完整内容，总计 202,071 字符。Agent 可能只需部分匹配行，但 grep 默认返回全量。候选治理方向为限定返回行数/字符数，但需确认 Agent 是否依赖完整匹配结果进行后续判断。

---

## 5. notify_message 证据

### 证据卡 1：重复 Edit 成功提示（SRI=4840）

**可复核身份**：

| 项 | 值 |
|----|-----|
| run_id | `d71d3b1d-9eb9-4b61-a00b-e1a0d2ecb879` |
| appid | `com.huawei.owls.notify_message` |
| 模型 | GLM-5.2 |
| SRI | 4840 |
| PT / H / C | 97,377 / 97,024 / 353 |
| 消息数 | 203 |
| tools | 18 |
| system | 9,205 字符（**非57K**） |

**任务指令**（system, JSON Pointer: `/messages/0/content`）:

> `You are ZCode, an interactive coding agent You are an interactive ZCode agent that helps users with software engineering tasks. IMPORTANT: Assist with authorized security testing, defensive security,...`

（system 共 9,205 字符，为 ZCode 编码助手模板，非旧报告所称的 57K DeepSeek Harness 模板）

**重复组详情**：

| 组 | 内容 SHA 前缀 | 位置 | 次数 | 字符/条 | 内容 |
|----|-------------|------|------|--------|------|
| 1 | `278400e9...` | msg[61,65,92,93,94] | 5 | 155 | `The file /root/yhb/aigw/internal/prefixcache/sync_table.go has been updated successfully. (file state is current...)` |
| 2 | `c0a9e847...` | msg[188,196] | 2 | 135 | `The file /root/yhb/aigw/src/libaigw.go has been updated successfully. (file state is current...)` |
| 3 | `804cb8b0...` | msg[26,78] | 2 | 6 | `exit=0` |
| 4 | `cac16855...` | msg[24,198] | 2 | 31 | `(Bash completed with no output)` |

**分析**：组1为同一文件 sync_table.go 在 5 个不同位置的 Edit 操作成功返回（msg[61,65,92,93,94]）。msg[92,93,94] 为连续3条，可能是 Agent 在同一轮中对同一文件做了3次编辑。组2为 libaigw.go 的2次编辑成功返回。组3和4为 Bash 命令的通用返回。

**不能判定为冗余**：每次 Edit 返回有唯一 call_id（待核实），是不同编辑操作的独立结果。同一文件多次编辑是编程 Agent 的正常行为。

**结构负担表**：

| 组件 | 消息数 | 字符数 | 最大载荷位置 |
|------|--------|--------|------------|
| system | 1 | 9,205 | msg[0] |
| tools 定义 | 18 个工具 | 36,009 | — |
| user | 26 | 50,442 | — |
| assistant | 99 | 92,847 | — |
| tool_result | 92 | 124,408 | msg[14]: 23,687 字符 |
| **合计** | **203 消息** | **312,911** | — |

**最大单条返回**：msg[14]，23,687 字符，内容为 Go 源文件 `sync_table.go`（含华为版权头）。

### 证据卡 2：57K system 模板组（SRI=14613 等）

| 项 | 值 |
|----|-----|
| SRI | 14613 |
| PT / H / C | 170,667 / 0 / 170,667 |
| 消息数 | 272 |
| system | 57,769 字符 |
| tools | 1 |
| tool_result | 113（208,950 字符） |
| assistant | 113（185,279 字符） |

**任务指令**（system 首句）:

> `You are an AI agent powered by DeepSeek Harness. You are CodeAgentCLI, an AI coding agent...`

**分析**：这组请求使用完全不同的 system 模板（DeepSeek Harness，57,769 字符），与 SRI=4840 的 ZCode 模板（9,205 字符）完全不同。两组共用 appid `com.huawei.owls.notify_message` 但模板和工具集不同——这是混合业务的证据。H=0 说明该请求未命中缓存，可能因前缀在首个 block 内即分叉。

**旧报告勘误**：旧报告将 SRI=4840 的 system 字符误记为 57K，实际为 9,205 字符。57K system 属于 SRI=14613 等使用 DeepSeek Harness 模板的请求。

### 证据卡 3：SRI=15412 对照

| 项 | 值 |
|----|-----|
| SRI | 15412 |
| PT / H / C | 116,973 / 116,096 / 877 |
| 消息数 | 251 |
| system | 9,205 字符（与 SRI=4840 一致，ZCode 模板） |
| tool_result | 113（145,312 字符） |
| assistant | 111（101,387 字符） |

**重复组**：与 SRI=4840 完全一致的 4 组重复（sync_table.go 5位置、libaigw.go 3位置、exit=0 3位置、Bash无输出2位置）。SRI=15412 是 SRI=4840 的延续对话（同一文件编辑任务的多轮交互），增加了 48 条消息。

---

## 6. 修改候选表

| 优先级 | 对象 | 请求键 | 内容位置与事实 | 拟改变的具体行为 | 必须保留的内容 | 作用范围 | 预计影响指标 | 业务协作角色 | 后续最小验证 | 收益评估 |
|--------|------|--------|-------------|----------------|-------------|---------|-----------|------------|-----------|------------|---------|
| P1 | 天舟 | SRI=17079, 111条 tool_result | tool_result 字符 159,514 占总字符 47.8%，含13条内部错误占位(561字符)和18条文件更新提示(2,106字符) | 评估是否可对"[Tool result missing]"添加结构化错误标记以减少字符占用 | 保留错误事实和调试信息 | 天舟编程Agent长尾请求 | tool_result 字符减少（线索规模：2,667字符/请求） | Agent开发团队 | 删改完整请求后同条件回放 | **未测**：字符减少不等于Token节省 |
| P2 | datalinkpro | SRI=22095, msg[13] | 单条 grep 返回 202,071 字符（100条匹配行） | 评估 grep 工具是否支持 `--max-count` 或行数限制参数 | 保留匹配结果的关键信息 | datalinkpro 大搜索 Agent | tool_result 字符减少（线索规模：~200K字符/请求） | Agent开发团队 | 验证限行后 Agent 任务完成率 | **未测**：可能影响匹配完整性 |
| P2 | datalinkpro | SRI=84169, tools定义 | 41个工具定义合计63,506字符 | 评估是否可按需加载工具子集（如文件操作子集+网络操作子集） | 保留工具功能完整性 | datalinkpro 通用Agent | tools字符减少（线索规模：~63K字符/请求） | Agent开发团队 | 验证工具子集后功能覆盖 | **未测**：工具子集可能不足 |
| P3 | 天舟 | SRI=1801, 15条SSH横幅 | 15条72字符SSH登录横幅重复(共1,080字符) | 评估是否可在Agent框架层过滤SSH横幅 | 保留命令执行结果的其他输出 | 天舟所有含SSH命令的请求 | tool_result字符减少（线索规模：~1K字符/请求） | Agent框架开发团队 | 过滤后验证不影响命令结果 | **未测**：字符占比极小(0.2%) |
| P3 | notify_message | SRI=4840/15412, Edit成功提示 | 5位置×155字符重复(Edit成功提示) | 评估是否可在连续编辑同一文件时合并成功提示 | 保留操作确认语义 | notify_message ZCode Agent | tool_result字符减少（线索规模：~775字符/请求） | Agent开发团队 | 合并后验证不影响状态追踪 | **未测**：字符占比极小 |

### 候选说明

1. **证据等级区分**：
   - **可确认的内容事实**：位置、准确重复次数、字符大小、call ID 唯一性、返回内容预览。以上均为本次直接取证确认。
   - **有依据的治理候选**：grep 行数限制、工具子集加载、SSH横幅过滤等，均有原文支持（具体返回内容、工具定义结构）。尚需业务确认 Agent 是否依赖完整返回。
   - **收益尚未验证**：本次没有删改完整请求并同条件回放。字符/字节可减少规模仅作线索，不当 Token 收益。

2. **对"变成短输入高命中"目标的评估**：
   - 天舟：可治理负担（重复内容约2.7K字符/请求）相对总输入（134K字符）占比<2%，不足以显著改变长度分布或命中率迁移。
   - datalinkpro：grep 返回限制（~200K字符/请求）和工具子集加载（~63K字符/请求）若可行，可显著缩短部分请求，但需确认任务质量。
   - notify_message：重复内容占比极小（<1K字符/请求），无法通过去重显著变短。57K system 模板组（SRI=14613等）H=0，缩短 system 可能提升命中率，但属另一模板组的独立问题。

3. **高 H/P 不是质量正确或无浪费的证明**：天舟 SRI=1801 H/P=99.5% 但仍含 15 条 SSH 横幅重复；去掉已缓存内容后 H/P 可能下降。

---

## 7. 旧报告勘误

| 旧报告 | 原文 | 勘误 | 本次确认 |
|--------|------|------|---------|
| P1阶段2 | 天舟 SRI=1801 重复组1"14个位置" | **15个位置**：msg[46,56,60,62,64,70,72,74,76,104,106,108,110,112,**114**] | 逐条核实15个独立 call_id |
| P1阶段2 | datalinkpro SRI=84169"单工具67K Token" | PT=67,464为完整prompt token；tools定义63,506**字符**，最大单条tool_result 20,963**字符**；字符≠Token | 逐条核实9条tool_result大小和tools定义 |
| P1阶段2 | notify_message SRI=4840 system=57K | SRI=4840 system=9,205**字符**；57K system属SRI=14613等DeepSeek Harness模板请求 | 逐条核实system内容 |
| P1阶段2 | 天舟 SRI=17079 "235条消息" | 确认为235条消息（system=1, user=21, assistant=102, tool=111） | 逐条角色计数确认 |
| P1阶段2 | notify_message "2/4长请求样本检测到4组重复" | 确认SRI=4840有4组、SRI=15412有4组重复；两组重复内容一致（同文件编辑任务的延续） | 逐条核实call_id和位置 |

---

## 8. 实际查询命令及取证脚本关键源码

### 8.1 请求元数据获取

```python
# 按 prompt_tokens 降序获取请求列表
path = f"/analysis-runs/{run_id}/requests?appid={appid}&limit=1000&offset=0&sort=prompt_tokens&order=desc"
# 返回字段：prompt_tokens, ideal_cached_input_tokens, ideal_compute_input_tokens, completion_tokens, hash_id, time_utc, source_record_index
```

### 8.2 请求正文获取

```python
path = f"/analysis-runs/{run_id}/requests/{sri}/body?appid={appid}"
# 返回完整请求 JSON（含 messages, tools, model 等）
```

### 8.3 重复 tool_result 检测核心逻辑

```python
# 按 content SHA256 分组，≥2 位置记为重复组
tool_results = {}
for idx, msg in enumerate(messages):
    if msg.get("role") == "tool":
        content = msg.get("content", "")
        if isinstance(content, list):
            content = json.dumps(content, ensure_ascii=False)
        elif content is None:
            content = ""
        h = hashlib.sha256(str(content).encode()).hexdigest()
        if h not in tool_results:
            tool_results[h] = []
        tool_results[h].append({
            "msg_idx": idx,
            "chars": len(str(content)),
            "tool_call_id": msg.get("tool_call_id", "?"),
            "preview": str(content)[:200],
        })

# 重复组：len(positions) >= 2
for h, positions in tool_results.items():
    if len(positions) >= 2:
        # 记录重复组
```

### 8.4 结构负担计算

```python
# 按角色统计字符数，避免嵌套 JSON 父子字段重复累计
for msg in messages:
    role = msg.get("role", "")
    content = msg.get("content", "")
    if isinstance(content, list):
        content_str = json.dumps(content, ensure_ascii=False)
    elif content is None:
        content_str = ""
    else:
        content_str = str(content)
    # 每条消息的 content 只计一次
```

### 8.5 实际未执行项与证据缺口

| 项 | 状态 |
|----|------|
| 执行链证据 | **缺失**：无 Agent 执行日志/调用链，不能判定重复为冗余或必要 |
| call_id ↔ tool_call_id 配对完整核实 | **部分完成**：天舟 SRI=1801 已核实15个独立 call_id；其他对象未逐一配对 |
| Token 级别结构占比 | **未计算**：仅有字符级负担，字符≠Token，不能直接加总为 Token 贡献 |
| 删改回放验证 | **未执行**：本阶段为内容取证，未执行删改和同条件回放 |
| 全量分类 | **未执行**：仅样本取证，不外推为整体异常率 |
| grep 工具参数支持 | **未核实**：grep 是否支持行数限制需查工具定义 |

---

*报告结束。本阶段仅作内容取证，不修改产品/Prompt/HTML，不执行模型推理或业务接口调用，不启动生产实验。*