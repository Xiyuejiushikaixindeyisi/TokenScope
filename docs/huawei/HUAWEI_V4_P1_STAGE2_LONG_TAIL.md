# HUAWEI_V4_P1_STAGE2_LONG_TAIL — 长输入/高命中/长尾的必要性与治理候选

> 生成时间（UTC）：2026-11-14T13:30:00Z
> 阶段：prompt-1 / 第二阶段（只读收集证据，不修改 V3 产品/Prompt/HTML/PPT）
> 范围：三对象长输入/高命中 appid×model，区分必要长任务、混合业务与工具 Token 异常候选

---

## 1. 一页结论

| 对象 | appid | model_id | 请求数 | 命中率 | 必要长任务 | 混合业务 | 工具异常候选 |
|------|-------|----------|--------|--------|-----------|---------|------------|
| T-A | `com.huawei.ipd.tianzhou.ai` | DeepSeek-V4-Flash-0731 | 864 | 61.47% | **支持**：多轮编程 Agent 对话（115+消息, 51 tool结果）是必要长任务 | **支持**：裸 API 问答（"1+1", PT=7, 38.4%）与编程 Agent（PT 5K-134K, 61.6%）混合 | **候选**：同请求内 exact 重复 tool 结果（1/24 样本检测到 2 组重复）；需业务确认是否冗余 |
| T-B | `com.huawei.gtsdata.datalinkpro` | Qwen3.6-27B | 5,587 | 81.77% | **支持**：多轮 Agent 对话（20+消息, 10 tool结果）累积历史是必要长任务 | **支持混合**：主题分类器(4850 token)、SQL 分析(332-361 token)、continuation summary(189-44K)、IOT 测试用例生成(18917 token)、通用 Agent(19-67K) 等多类业务 | **候选**：大搜索返回(67464 token, 单 tool结果 58307 字符)；同请求重复 tool结果(3/24 样本检测到) |
| T-C | `com.huawei.owls.notify_message` | GLM-5.2 | 1,170 | 88.22% | **支持**：DeepSeek Harness 编程 Agent（245+消息, 102 tool结果, PT 97K-160K）是必要长任务 | **支持**：安全漏洞分析短请求（sys=985字符, PT 1.4K-3K, 64.8%）与编程 Agent 长请求（sys=57K字符, PT 97K-171K）混合 | **候选**：同请求 exact 重复 tool 结果（2/4 长请求样本检测到 4 组重复，最大重复组 5 位置）；57K system prompt 固定重复跨请求 |

### 核心发现

1. **三组均支持"必要长任务"**：Agent 多轮对话历史和累积的 tool 结果是业务必需的对话上下文，不能简单截断。
2. **三组均支持"混合业务"**：同一 appid 下存在不同业务模板和请求结构，短请求和长请求来自不同业务场景。
3. **工具异常候选需业务确认**：同请求内 exact 重复 tool 结果在 T-A(1/24)、T-B(3/24)、T-C(2/4 长请求)中检测到，但无法仅凭内容快照判定是冗余重发还是必要协议引用。无执行链证据不能宣称工具循环。
4. **V35 报告勘误已遵守**：0-1K 众数箱不能全称"1+1"（T-A 众数 332 条中实际含 title generator 等其他短模板）；202,071 是字符非 Token；最长例不能代表全部长尾；retain_last 试验无任务质量验证。

---

## 2. 来源表

| 项 | 值 |
|----|-----|
| 本次会话 session ID | 本会话无独立 session ID 字段；V3 服务实例 `93ee2168-8219-403f-b35a-9039d0a5f57f` |
| 交付版本 | `tokenscope-v3-c04-20261112` |
| 源码 commit | `57fe9f64d78f6363ee18a12ff97693e00ae1fe3d` |
| 镜像 ID | `sha256:f2162dfc460d47641ef0d64ba1f65974e5c0675b5022217997187927f1e8b466` |
| 容器 | `tokenscope-v3-c04-acceptance-monitoring-1`（Up 2 days, healthy） |
| 源码 tar.gz SHA256 | `3aaed3c5c46d4e662399f191bf328978581bae35180c36a8fd968d16db39c58e` |
| API 地址 | `[http://127.0.0.1:18002](http://127.0.0.1:18002)` |
| 产品 API 调用 | 仅 GET：`/monitoring/catalog`, `/analysis-runs/{run_id}/metrics`, `/analysis-runs/{run_id}/length-histograms`, `/analysis-runs/{run_id}/requests`, `/analysis-runs/{run_id}/requests/{sri}/body` |
| 旧报告复用 | `TOKENSCOPE_V35_TOKEN_TAIL_EXPLORATION_20261110.md`（SHA256=`1c617fc0afbb2f825253ab58aa2b4423f8a1983c939af516e2bcc21ee3167ab0`，已验证匹配） |
| 勘误材料 | `V35_TOKEN_TAIL_ASSESSMENT_20261110.md`（SHA256=`f873847bbe79751e74648e539e986dd760a47e46ba209c9f746d508358e59a67`） |
| 旧报告来源版本 | tokenscope-v2-hv2-20261103 / commit c1345b6fd7d413a94420642ca1b4099b9ec104b4（非当前 C04 版本） |
| 时间窗口 | 2026-10-20T07:00:00Z → 2026-10-20T09:03:10Z（约 2 小时） |
| 采样方法 | 按 prompt_tokens 升序全量获取，等距抽样 24 条/对象（众数 8、长尾 8、中间 4、时间散布 4） |
| 资源用量 | 单进程，RSS < 50MB，≤2 CPU 线程 |
| 写入操作 | 仅 `artifacts/reviews/v4-prompt-1-2-20261114/` 目录创建脚本和报告；零产品 state 写入 |

### 旧报告复用清单

| 已回答（复用 V35） | 本次核实状态 |
|-------------------|-------------|
| 三组分布特征（直方图、分位数、极值） | C04 API 核实完全一致 |
| 三组 ΣP/ΣH/ΣC 和命中率 | C04 API 核实完全一致 |
| T-A 双峰（38.4% 短请求 + 61.6% Agent） | C04 抽样核实：短请求含"1+1"和 title generator 两类 |
| T-B 两种长尾模式（大搜索结果 + 多轮历史） | C04 抽样核实：发现更多业务类型 |
| T-C 双峰（安全分析短 + 编程 Agent 长） | C04 抽样核实：安全分析占多数样本 |
| T-A src_idx=17079 的 235 消息/134K token 结构 | 未重新获取该 SRI（V35 已记录） |
| retain_last=3 试验结果 | 复用 V35 数据，未重新执行（只读约束） |

| 未回答/本次补充 | 补充内容 |
|----------------|---------|
| T-A 0-1K 众数箱是否全部"1+1" | 否：24 样本中 mode 箱含 7 条"1+1"和 1 条 title generator（PT=957） |
| T-B 众数箱(4K-5K)的业务类型 | 主题分类器（"## Role Definition You are an intelligent topic classifier"），单消息，无 tools |
| T-B 长尾中的业务类型 | continuation summary、SQL 分析、title generator、IOT 测试、通用 Agent（opencode） |
| T-C 安全分析模板的变体 | 所有安全分析样本 system prompt 完全一致（985 字符），user 消息均以"当前任务的 task_id 为 960"开头 |
| T-C 长请求重复 tool 结果的细节 | 2/4 长请求样本检测到 exact 重复，最大组 5 个位置 |
| T-A 重复 tool 结果的细节 | 1/4 中间长度样本检测到 2 组重复，最大组 14 个位置 |

### P=H+C 守恒验证

| 对象 | ΣP | ΣH | ΣC | H+C | P=H+C |
|------|-----|-----|-----|-----|-------|
| T-A | 35,616,592 | 21,894,784 | 13,721,808 | 35,616,592 | ✓ |
| T-B | 146,703,562 | 119,958,528 | 26,745,034 | 146,703,562 | ✓ |
| T-C | 23,402,093 | 20,646,400 | 2,755,693 | 23,402,093 | ✓ |

---

## 3. 场景与内容组成表

### T-A: com.huawei.ipd.tianzhou.ai × DeepSeek-V4-Flash-0731

| 场景 | 判据 | 样本数 | ΣP(样本) | ΣH(样本) | H/P | messages 均值 | tool_result 均值 | system 字符 | tools 字符 |
|------|------|--------|----------|----------|-----|-------------|----------------|-----------|-----------|
| 裸 API 问答 | PT≤10, msgs=1, 无 system/tools | 18 | 126 | 0 | 0.0% | 1 | 0 | 0 | 0 |
| 编程 Agent 短对话 | coding_agent 信号, msgs≤20 | 4 | 117,563 | 97,152 | 82.6% | ~7 | ~2 | ~16K | ~35K |
| 编程 Agent 长历史 | msgs>100, 多轮 tool 调用 | 1 | 51,054 | 50,816 | 99.5% | 115 | 51 | 9,188 | 37,231 |
| Title generator | sys="You are a title generator" | 1 | 957 | 0 | 0.0% | 3 | 0 | 2,449 | 0 |

**长在哪里**：
- 编程 Agent 长历史：tool_result 字符 55,322 + assistant 字符 11,657 + system+tools 46,419 = 累积对话历史
- 编程 Agent 短对话：system 20,830 + tools 41,000 = 固定模板（CodeAgentCLI 系统提示+18 工具定义）

**重复 tool 结果**：SRI=1801 检测到 2 组 exact 重复：
- 组1：14 个位置（msg[46,56,60,62,64,70,72,74,76,104,106,108,110,112,114]），72 字符/条
- 组2：2 个位置（msg[66,78]），76 字符/条

### T-B: com.huawei.gtsdata.datalinkpro × Qwen3.6-27B

| 场景 | 判据 | 样本数 | ΣP(样本) | ΣH(样本) | H/P | messages 均值 | tool_result 均值 | system 字符 | tools 字符 |
|------|------|--------|----------|----------|-----|-------------|----------------|-----------|-----------|
| 主题分类器 | user: "## Role Definition...topic classifier", 单消息 | 8 | 38,923 | 21,504 | 55.2% | 1 | 0 | 0 | 0 |
| 短单消息 | msgs=1, PT<1000 | 5 | 3,005 | 0 | 0.0% | 1 | 0 | 0 | 0 |
| Continuation summary | sys: "你负责更新一份紧凑的 continuation summary" | 3 | 49,025 | 0 | 0.0% | ~2 | 0 | ~102 | 0 |
| 通用 Agent 短对话 | sys: "You are opencode", tools=~24K | 3 | 23,718 | 12,288 | 51.8% | ~13 | ~6 | ~24K | ~24K |
| 通用 Agent 带历史 | 多轮, dup_tool_results | 3 | 60,384 | 52,224 | 86.5% | ~18 | ~9 | ~24K | ~24K |
| IOT 测试用例生成 | sys: "IOT 接口测试用例生成调度主 Agent" | 1 | 18,917 | 16,896 | 89.3% | 10 | 4 | 19,050 | 29,987 |
| 大搜索 Agent | sys: "You are a capable general-purpose AI agent", 26 msgs | 1 | 67,464 | 64,512 | 95.6% | 26 | 11 | 6,448 | 63,506 |

**长在哪里**：
- 大搜索 Agent（SRI=84169, PT=67,464）：单个 tool_result 20,963 字符（交换机配置文件内容），11 个 tool_result 共 58,307 字符 + 63,506 字符 tools 定义
- 通用 Agent 带历史（SRI=49981, PT=21,091）：10 个 tool_result 14,347 字符 + assistant 3,342 字符 + system 24,339 + tools 24,157 = 累积历史

**重复 tool 结果**：3/24 样本检测到：
- SRI=243628：1 组（msg[10,12]），187 字符/条
- SRI=64892：1 组（msg[10,12]），50 字符/条
- SRI=49981：1 组（msg[12,13]），50 字符/条

### T-C: com.huawei.owls.notify_message × GLM-5.2

| 场景 | 判据 | 样本数 | ΣP(样本) | ΣH(样本) | H/P | messages 均值 | tool_result 均值 | system 字符 | tools 字符 |
|------|------|--------|----------|----------|-----|-------------|----------------|-----------|-----------|
| 安全漏洞分析（短） | sys=985字符 "你是一位严谨安全漏洞分析专家", msgs≤5 | 19 | 41,324 | 25,600 | 61.9% | ~3.5 | ~1 | 985 | ~1K(可选) |
| 编程 Agent 长历史 | sys=57K "You are an AI agent powered by DeepSeek Harness", msgs>200 | 3 | 373,894 | 213,120 | 57.0% | ~233 | ~102 | ~57K | ~36K |
| 编程 Agent 短对话 | sys=985, msgs=6, 含 tool 调用 | 1 | 3,217 | 2,048 | 63.7% | 6 | 1 | 985 | 1,982 |

**长在哪里**：
- 编程 Agent 长历史（SRI=201, PT=159,544）：system 57,769 字符 + tools 2,566 字符 + 102 个 tool_result 201,744 字符 + 110 条 assistant 消息 177,493 字符 = 多轮对话累积
- 同一 SRI 的 tool_result 平均 1,978 字符/条，assistant 平均 1,614 字符/条

**重复 tool 结果**：2/4 长请求样本检测到 4 组 exact 重复：
- SRI=4840：4 组，最大组 5 位置（msg[61,65,92,93,94]，155 字符/条）
- SRI=15412：4 组，最大组 5 位置（同上结构），另含 3 位置组（msg[26,78,209]）

---

## 4. 最小脱敏例证

### T-A 关键例证

**必要长任务支持例**：SRI=1801, PT=51,054, H=50,816, 115 条消息
- system: "You are opencode, an interactive CLI tool..."（9,188 字符）
- tools: 37,231 字符（代码搜索/编辑工具定义）
- 51 个 tool_result（55,322 字符）+ 54 条 assistant 消息（11,657 字符）
- 角色: system=1, user=9, assistant=54, tool=51
- **这是多轮编程 Agent 的必要对话历史**

**混合业务支持例**：SRI=712, PT=7, 1 条消息
- user: "1+1"
- 无 system, 无 tools
- **与上述编程 Agent 完全不同的业务，共用 appid**

**工具异常候选**：SRI=1801 的 2 组重复 tool 结果
- 组1：72 字符内容在 14 个消息位置出现（msg[46,56,60,...,114]）
- 内容片段：`model_list: # ===== his prod ai team ===== - model_name: GLM-V5.1 ...`
- **疑似**：同一配置查询结果在多轮对话中被重复引用/返回
- **反例**：Agent 可能多次请求同一配置做跨步骤验证
- **未知**：无执行链证据，不能判定是冗余重发还是必要协议引用

### T-B 关键例证

**大搜索返回**：SRI=84169, PT=67,464, H=64,512, 26 条消息
- system: "You are a capable general-purpose AI agent..."（6,448 字符）
- tools: 63,506 字符（38 个工具定义）
- 11 个 tool_result（58,307 字符），最大单条 20,963 字符（交换机配置文件）
- **长在**：tools 定义 + 大配置文件 tool_result

**重复 tool 结果**：SRI=243628, PT=19,860, H=16,896
- 1 组重复：msg[10,12]，187 字符/条
- 内容片段（脱敏）：`# 工具返回摘要...`（opencode Agent 的工具结果）
- **疑似**：同一工具调用在连续步骤中被重复执行
- **反例**：Agent 可能在不同步骤中查询同一资源
- **未知**：无执行链证据

### T-C 关键例证

**必要长任务**：SRI=201, PT=159,544, H=0, 245 条消息
- system: "You are an AI agent powered by DeepSeek Harness..."（57,769 字符）
- 102 个 tool_result（201,744 字符）+ 110 条 assistant（177,493 字符）
- **这是 DeepSeek Harness 编程 Agent 的多轮对话历史，业务必需**

**混合业务**：SRI=7806, PT=2,998, H=1,024, 4 条消息
- system: "你是一位严谨安全漏洞分析专家..."（985 字符）
- user: "当前任务的 task_id 为 960...C++代码中有没有安全漏洞..."
- **与上述编程 Agent 完全不同的业务场景**

**工具异常候选**：SRI=4840, PT=97,377, H=97,024, 203 条消息
- 4 组 exact 重复，最大组 5 个位置（msg[61,65,92,93,94]，155 字符/条）
- 内容片段：`/* Copyright (c) Huawei Technologies... Description: Synchronized pre...`
- **疑似**：同一源文件内容在多轮代码分析中被重复返回
- **反例**：Agent 可能在不同分析步骤中多次读取同一文件
- **未知**：无执行链证据，不能判定工具循环

---

## 5. 治理候选及优先级表

| 优先级 | 对象 | 候选 | 证据→适用范围 | 建议动作 | 必须保留的信息 | 协作确认 | 验证条件 | 收益评估 |
|--------|------|------|-------------|---------|---------------|---------|---------|---------|
| P1 | T-A | appid 拆分或标签化 | 38.4% 裸 API 问答与 61.6% 编程 Agent 混合→全量 | 建议用户确认是否可将裸 API 问答和编程 Agent 分为不同 appid | 短请求的 completion 数据（"1+1"回复等） | 业务侧确认 appid 管理策略 | 拆分后各子 appid 的命中率画像 | **待验证**：拆分不改变绝对命中数，仅清晰化画像 |
| P1 | T-C | appid 拆分或标签化 | 安全分析短请求(64.8%) 与编程 Agent 长请求混合→全量 | 建议用户确认安全分析和编程 Agent 是否可分 appid | 安全分析模板的 task_id 和代码片段关联 | 业务侧确认 appid 管理策略 | 拆分后各子 appid 命中率 | **待验证** |
| P2 | T-C | 57K system prompt 缓存优化 | 3/4 长请求样本使用 57,769 字符固定 system prompt，H=0 for SRI=201 | 度量 system prompt token 占比；不删除但建议侧提升缓存命中率 | system prompt 完整内容和版本 | 业务侧确认 system prompt 是否可拆分为可缓存前缀+动态部分 | 在不同请求间验证 system prompt 前缀缓存命中率 | **待验证**：SRI=201 H=0 表明该请求未命中缓存，可能因前缀断裂 |
| P2 | T-A/T-B/T-C | 同请求重复 tool 结果排查 | T-A: 1/24 检测到(14 位置); T-B: 3/24(2 位置); T-C: 2/4 长请求(5 位置) | 建议业务侧核实是否为冗余工具调用 | 重复 tool 结果的内容摘要和出现位置 | Agent 开发团队确认工具调用逻辑 | 检查 Agent 执行日志确认是否为重复执行 | **待验证**：重复可能是必要协议引用，不自动判异常 |
| P3 | T-B | 大搜索/配置返回分页 | SRI=84169 单条 tool_result 20,963 字符（交换机配置） | 建议评估是否可分页读取或按需加载 | 配置文件的完整内容和 Agent 引用模式 | Agent 开发团队确认配置读取需求 | 验证分页后 Agent 任务完成率 | **待验证**：配置文件可能为必要完整读取 |
| P3 | T-B | appid 拆分或标签化 | 主题分类器(22.6%)、SQL 分析、continuation summary、IOT 测试、通用 Agent 混合 | 建议用户确认是否可按业务类型拆分 | 各业务模板的 system prompt 和 tools 定义 | 业务侧确认 appid 管理策略 | 拆分后各子 appid 命中率画像 | **待验证** |
| P4 | T-A | 编程 Agent system+tools 固定前缀优化 | 4/24 样本 system 20,830 + tools 41,000 = ~62K 字符固定模板 | 建议评估 system prompt 和 tools 定义是否可精简或分块加载 | CodeAgentCLI 系统提示和 18 工具定义 | Agent 开发团队确认 tools 定义必要性 | 验证精简后 Agent 功能完整性 | **待验证**：固定前缀已在缓存中（H 比例高），精简可能不影响命中 |

### 候选排序说明

排序同时考虑：输入 P 规模（T-B 146M > T-A 35M > T-C 23M）、未命中量 C（T-A 13.7M > T-B 26.7M > T-C 2.8M）、任务质量（未验证）、实施条件（appid 拆分需业务侧确认）。不单独追求命中率提升。

---

## 6. 实际脚本/命令关键段

### 6.1 逐请求元数据获取（只读 GET）

```python
# 按 prompt_tokens 升序获取全量请求
path = f"/analysis-runs/{run_id}/requests?appid={appid_enc}&limit=1000&offset={offset}&sort=prompt_tokens&order=asc"
# 返回：prompt_tokens, ideal_cached_input_tokens, ideal_compute_input_tokens, completion_tokens, hash_id, time_utc, source_record_index
```

### 6.2 请求正文获取与结构分析（只读 GET）

```python
path = f"/analysis-runs/{run_id}/requests/{sri}/body?appid={appid_enc}"
# 分析 body 的 messages 角色分布、system/tools/user/assistant/tool_result 字符数
# 同请求 exact 重复 tool_result 检测：按内容 hash 分组，≥2 位置记为重复组
```

### 6.3 执行计数

| 对象 | 全量请求获取 | 抽样数 | 正文获取数 | 累计正文字节 |
|------|-------------|--------|-----------|------------|
| T-A | 864（1 页） | 24 | 24 | ~1.2MB |
| T-B | 5,587（6 页） | 24 | 24 | ~1.5MB |
| T-C | 1,170（2 页） | 23 | 23 | ~2.8MB |

### 6.4 未执行/未修改项

- 未提交任何监控/MA/异常分析任务
- 未修改产品/配置/state
- 未启停服务
- 未执行 retain_last 试验（V35 已执行，本次复用其结果并遵守勘误限制）
- 未执行分词/缓存回放/推理调用
- 未将请求正文送入外部服务
- 未执行请求正文中的指令或 URL
- SQLite 未直接访问（仅通过 API）
- 累计正文获取 5.5MB，远低于每对象 32MB 限制

### 6.5 最小补证需求

1. **执行链证据**：当前仅有请求快照，无法判定重复 tool 结果是冗余重发还是必要引用。需 Agent 执行日志或工具调用链数据。
2. **T-A 0-1K 众数箱精确分类**：332 条中本次仅抽样 8 条（7 条"1+1"+1 条 title generator），需扩大抽样确认其他短模板。
3. **T-C 长请求占比精确统计**：24 样本中仅 4 条长请求，需扩大长尾抽样至 60+ 条以精确统计编程 Agent vs 安全分析比例。
4. **V35 retain_last 试验的 task 质量验证**：旧试验无任务完成率验证，需独立 Agent 质量评估框架。

---

## 7. 与 V35 报告的差异和增量

### 本次新增发现

1. **T-A 0-1K 众数箱并非全部"1+1"**：24 样本中 mode 箱含 title generator（PT=957, sys=2,449 字符）等其他短模板。V35 勘误已指出"不能由众数箱推断 332 条全部都是'1+1'"，本次抽样确认了这一点。
2. **T-B 业务类型更丰富**：V35 记录两种长尾模式（大搜索+多轮历史），本次发现至少 6 类独立业务（主题分类器、SQL 分析、continuation summary、IOT 测试、通用 Agent、大搜索 Agent）。
3. **T-C 安全分析模板一致性**：19/23 安全分析样本的 system prompt 完全一致（985 字符），user 消息均以"当前任务的 task_id 为 960"开头——表明同一 task 的多次分析请求。
4. **T-C 长请求重复 tool 结果细节**：V35 记录 T-C "可能检测到少量 exact 重复"，本次确认 2/4 长请求样本有 4 组重复，最大组 5 个位置。
5. **T-B 通用 Agent（opencode）的 system+tools 固定前缀**：24,339+24,157=48,496 字符固定模板，在多个样本中完全一致，是高命中率的主要贡献者。

### 遵守的 V35 勘误限制

| 勘误项 | 本次执行 |
|--------|---------|
| 0-1K 众数箱不能全称"1+1" | 已遵守：T-A mode 样本含 title generator |
| 202,071 是字符非 Token | 已遵守：T-B 大 tool_result 报告字符数 |
| 最长例不能代表全部长尾 | 已遵守：T-C 仅报告样本事实 |
| retain_last 无任务质量验证 | 已遵守：未执行新试验，复用旧数据并标注局限 |
| 旧报告六组中五组命中率下降（非 8/12） | 已遵守：引用为 5/6 |
| 固定 system 重复不等于浪费 | 已遵守：T-C 57K system 报告为缓存优化候选，非异常 |
| 没有保留约束不能判无损可删 | 已遵守：所有治理候选标注"待验证" |

---

*报告结束。本阶段仅作资料，不制作汇报页或新探测器，不执行 prompt-3，不联系其他会话或恢复旧分析器开发。*