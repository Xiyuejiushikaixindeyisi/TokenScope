# KV 同事工作台开发方案 R1

> **历史基线提示（2026-11-30）**：本文已由经用户审批修订的 **[KV 同事工作台开发方案 R2](DEVELOPMENT_PLAN_R2_20261130.md)** 替代（修正为完整 2 小时数据口径、新增上手引导与术语悬浮解释、新增按 APPID 热点前缀链下钻、重构驻留策略三模式、预留 V6 L1/L2/L3 架构并收录 C2C 论文定位）。本 R1 原文保留用于追溯。

2026-11-26（Asia/Shanghai） · 产品设计负责人：`01a20bb8-e535-7770-885d-3464ee46da75`

**状态：开发方案草案已产出，供独立技术审查；未开始产品编码。** 用户已批准[TokenScope V5最终HTML](../frontend-demo/index.html)，本轮明确要求产出开发方案。展示基线SHA256：`1f8294e342842f3971a742657114f3f48a121aec78255692a31b1f7f40aedf09`。本文不重新申请已批准展示，也不把样例曲线或TTL当作实测参数。

依据：[实现研究R1](IMPLEMENTATION_RESEARCH_R1_20261126.md)、[驻留研究](RETENTION_STRATEGY_RESEARCH_20261126.md)、[源码来源审计](PUBLIC_SOURCE_AUDIT_20261126.json)、[华为数据探测pending](HUAWEI_KV_PROBE_PENDING_20261126.md)。本文的拟议模块、字段、API和算法版本均为**设计**，当前代码事实另列。

## 1. 目标、范围与交付顺序

工作台让同事用MA数据回答三个问题：哪些输入前缀反复使用；同样的KV净容量下哪种替换规则保留更多命中；哪些热点值得优先保留、保护多久。主指标只研究输入前缀token命中，不加入TTFT／TPOT、路由、会话亲和、跨实例复用、分层读取或TP／DP／EP／PP配置优化。

| 部分 | 本方案明确的首批范围 | 后续扩展与依赖 |
| --- | --- | --- |
| 数据分析 | 同规格摘要、代表UUID、明显离群UUID、完整有效序列、热点与原文、复用间隔CDF、观测活跃跨度CDF | 模板语义识别、更多稳定性视图不作为首批前置 |
| 驱逐 | 同一逻辑缓存模型下LRU／FIFO／LFU；相同GB容量、精度、数据集；冷起点无限容量参照 | LiteHit加速、其他策略在基线正确后评估 |
| 驻留 | 共用策略／参数／结果接口；实现与测试TTL机制所需的语义设计 | 非TTL策略和默认期限不在本轮冻结；先数据分析，再结合华为数据选定 |
| 展示 | 已通过的数据／驱逐两页接入真实结果；驻留页沿同一HTML演进 | 新策略控件及未覆盖状态只做必要差异DEMO，审查增量 |

推荐顺序：**数据契约与资产核查 → 数据分析后端及第一页 → 基础驱逐与容量页 → 华为探测和驻留选型 → 驻留页 → 联合验收**。华为probe目前pending；公开研究、数据分析和基础驱逐不等待其完成。

实例选择保留用户决定：每个本次研究的同规格组随机一个代表UUID；只追加明显流量离群UUID，无明显异常不追加。选定UUID内不随机删请求。所有仿真均从空缓存开始，完整计量，不使用预热文件或丢弃前半段。

## 2. 已有能力、复用边界与模块分工

### 2.1 当前代码事实

| 已核事实 | 可复用部分 | 不能直接复用的部分 |
| --- | --- | --- |
| [MA成品封存](../../../../src/tokenscope/monitoring/ma/pipeline.py)：CSV、records库、token分片、summary、manifest | 已完成来源、摘要、原文引用、已编码token与冻结runtime | 旧`ideal_hit`来自pre／now实验，不能作为新冷起点结果 |
| [MA导入](../../../../src/tokenscope/monitoring/ma/ingest.py)：独立字段有效性、逻辑记录号／物理行、两时间戳 | 字段验证和来源追溯方法 | 旧Submit强制两个不同文件及连续两小时；不能用于新单窗任务 |
| [FullBlockStrategy](../../../../src/tokenscope/monitoring/simulation.py)：前缀链、先查后写、末token／MTP规则 | 前缀身份和可命中token规则 | PrefixLedger无限容量、无热度／时间／替换元数据 |
| [TokenShard](../../../../src/tokenscope/encoding/shards.py)、[EncodingBatchService](../../../../src/tokenscope/encoding/batch.py) | 统一编码及摘要核验，避免重复tokenize | 单条token读取仍可展开整请求；现有批大小不构成严格内存上界 |
| [MA服务与存储](../../../../src/tokenscope/monitoring/ma/service.py) | 幂等回执、完成目录、只读快照、catalog revision模式 | 新契约应独立，不能向冻结MA schema塞KV字段 |
| [Dispatcher](../../../../src/tokenscope/monitoring/dispatcher.py) | 注册处理器及共享worker锁 | 当前仅任务间轮转，不能自动打断长任务或限制内存 |
| [前端TaskTracker](../../../../apps/viewer/src/state/v2-task.ts) | 任务与已展示结果分离、过时返回隔离 | 原型内的合成状态与曲线不得作为产品数据逻辑 |

### 2.2 拟议结构

新增`src/tokenscope/kv_workbench/`，内部按职责划分；命名可由技术审查调整，职责边界应保持。

| 模块 | 责任 |
| --- | --- |
| `contracts.py`、`identity.py` | 严格DTO、schema／算法版本、不可变来源和任务身份 |
| `sources.py`、`selection.py` | MA结果／单文件适配，全UUID轻量摘要、选择计划 |
| `facts.py`、`statistics.py`、`hotspots.py` | 前缀访问事实、精确统计、CDF、热点及原文证据 |
| `replay.py`、`policies/` | 统一查找／发布顺序、容量与可驱逐规则；可替换评分／驻留策略 |
| `layouts.py` | 独立KV布局身份、精度适用范围与GB转换 |
| `storage.py`、`pipeline.py`、`service.py` | 控制库、工作单元、封存／恢复、只读投影 |
| `api/kv_workbench.py` | 独立API路由，沿用服务实例guard和错误封装 |
| `apps/viewer/.../kv/` | 数据／驱逐／驻留页面和KV schema客户端；沿用AppShell |

```mermaid
flowchart LR
  A[已完成MA的now数据 或 单份MA文件] --> B[摘要与实例选择计划]
  B --> C[复用编码或仅编码选中UUID]
  C --> D[封存前缀访问事实]
  D --> E[热点 原文 CDF]
  D --> F[容量与策略回放]
  L[已核模型布局与精度] --> F
  E --> G[不可变结果与只读API]
  F --> G
  G --> H[已批准HTML对应的产品页面]
```

统一编码仍由现有编码／监控能力维护。若提取公共前缀函数，必须对旧用户和MA结果做逐请求等价验证；不重新实现一套Chat Template或token计量。第一批优先新增适配器，避免为复用而重构旧管线。

## 3. 输入、有效集与实例选择契约

### 3.1 两种来源，共用一个分析契约

| 来源类型 | 绑定内容 | 处理方式 |
| --- | --- | --- |
| `ma_run_now` | 服务实例ID、已完成MA run ID、manifest SHA、now成员窗口、冻结runtime | 只读now记录与已验证token分片；不读pre建立缓存、不修改原run |
| `ma_file` | 已登记单份文件ref／SHA、模型与规格绑定、时间窗、编码配置快照 | 一次轻量导入全部UUID摘要，仅为选中UUID编码；不调用旧MA双文件Submit |

单文件是必要输入能力，不能为技术分析要求再上传预热文件。初期可由既有输入登记能力和CLI／API接入；若现有产品操作无法引用单文件，B0补最小数据选择操作的差异DEMO，不改原MA流程、不增加MA分窗／固定prompt按钮。

使用用户给出的十字段。旧CSV允许省略`model_standard_name`，此时只允许由来源run的明确binding补齐，记录`model_name_origin=binding`；新单文件也必须有确定绑定，列若存在必须一致。规格混杂不能默默合并。`hash_id`是来源请求标识，**不是KV块列表，也不是自动去重键**。

当前MA唯一记录身份是`(role, source_record_index)`。新记录身份为`(source_digest, source_role, source_record_index)`；重复hash保留并统计，不把重试或不同记录删掉。摘要复用与重跑幂等依赖来源身份，不靠请求hash猜测。

### 3.2 双时间轴与有效集合

- 成员窗口：`request_time ∈ [start,end)`；UTC纳秒保存，展示时转换时区。
- 回放顺序：`(model_handle_start_time_ns, source_record_index)`；多文件扩展时再加入明确source ordinal，首版不合并多文件。
- `model_handle_start_time`落在成员窗口外仍保留；报告outside数量和实际handle最小／最大时刻，不能二次过滤悄然更换集合。
- 原子回放从排序后第一个有效请求前的空状态开始。handle时刻表示本设计的访问事件时刻，不解释为真实KV发布或请求结束时刻。
- 已完成MA来源可选其now内子窗口；单文件超出所选窗口的行计入`outside_selection`，不参加结果。该行为属于新适配器，不改变旧MA越界整批拒绝的行为。

| 集合 | 定义／用途 |
| --- | --- |
| A | 已确定规格、UUID和成员时间的选中记录；用于覆盖和请求量 |
| P | A中现场prompt_tokens有效；用于现场输入量与平均值 |
| R | P中cached_tokens有效且不大于prompt_tokens；用于现场观测命中 |
| E | A中来源／handle时间／请求体有效，编码成功且token摘要通过；用于全部KV事实和仿真 |
| Q | E∩R；只用于并列展示相同记录上的现场与本地统计，仍分别保留两个输入分母 |

E不依赖旧`ideal_hit`非空。旧run即使有预热顺序冲突，其有效token分片也可成为新来源。现场三个token字段异常不自动剔除可编码输入；输出token有效集合独立计数。

请求体沿既有OpenAI请求验证和编码；不在KV适配器扩展JSON容错。若监控优化后续提供已批准的缺前导零修复，则记录其版本和原文／修复后摘要；本线不另写宽松解析器。

所有策略使用完全相同E和顺序；坏行、失败编码和超资源记录不能悄然从个别策略中消失。若存在编码缺口，结果说明只覆盖有效序列，不能宣称完整现场状态。

### 3.3 同规格摘要与选择计划

摘要用整个成员窗口秒数作分母，输出req/s、输入token/s、输出token/s、平均输入Token及各字段覆盖数。输出token/s表示窗口输出量，不是TPOT或引擎生成速度。

`cohort_identity`至少含服务规格名、模型／编码／计量配置身份；有部署配置身份则加入。缺部署证据时标`reported_spec_only`，不把同名模型当已验证相同硬件规格。禁止用首次至末次请求跨度判断实例在线时长；低流量可能是业务真实现象。

选择器输出不可变`scope_plan`：候选列表、排除原因、流量摘要、随机种子、代表UUID、离群UUID与触发证据。代表选择采用版本化的确定性抽签，例如按`SHA256(seed + canonical_uuid)`最小值，避免各语言PRNG差异；同计划重开页面不重新抽样。

离群检测采用可版本化的保守规则，**不使用Top-K强制补足**：建议B0评审“同组至少5个有效实例、逐指标robust z-score大于3.5且至少2倍实际差异”的初始规则，其中`z=0.67449×abs(x−median)/MAD`。同时要求超过逐指标绝对差异下限，避免微小绝对量被比例放大。MAD为0时使用单独版本化的“倍数＋绝对差异”兜底，不直接除0；median为0时仅按已核定的绝对差异规则处理。若兜底阈值未核定、指标分母为0、组规模过小或字段覆盖不足，则返回`insufficient_evidence`，不硬造异常。具体阈值需以已有MA摘要核定后冻结为`selection_policy_version`，不能从模拟收益反向挑UUID。

`outlier_status`区分`none`、`found`、`insufficient_evidence`。没有明显异常就只分析代表UUID；证据不足也不自动追加，但不能显示成“已证明无异常”。单文件来源的编码成功率在选中前可能未知；选中后E为空时返回明确空结果，不静默重抽或扩大范围。该阈值校准是B0定向审查项，不是扩大华为任务的前提。

## 4. 不可变身份、存储与来源保留

建议结果根目录为`<state_root>/kv-workbench/`；所有路径均位于项目配置的state内，实际创建属于后续开发。

```text
control.sqlite3
plans/<plan_id>/             # 全UUID摘要、选择配置、计划manifest
analyses/<analysis_id>/      # 选中UUID的事实、数据页结果及manifest
comparisons/<comparison_id>/ # 有限容量结果、策略参数及manifest
work/<job_id>.partial/       # 可恢复工作状态，不进已完成目录
```

一个analysis可包含代表及额外离群UUID，各自独立`scope_id`和缓存域；不能串接不同UUID状态。每个comparison绑定一个scope。目录展示只读completed成果。

| 身份 | 必须进入摘要的内容 |
| --- | --- |
| source identity | 来源类型、服务实例／run或file ID、manifest／文件SHA、成员窗口和成员选择规则 |
| encoding identity | 冻结ModelSettings、profile、tokenizer／template资产及encoder版本；不得套当前DEFAULT_SETTINGS解释旧run |
| facts identity | source＋scope选择＋前缀链／排序／统计算法版本＋有效记录序列摘要 |
| comparison identity | facts＋策略完整参数＋布局身份＋精度＋容量点＋TTL／保护规则＋回放版本 |
| display identity | schema version、analysis／comparison ID、source／facts摘要、服务实例ID、结果manifest SHA |

**持久化建议：**SQLite保存可查询元数据与块统计；请求token／块ID序列采用有摘要的定长二进制分片；大CDF事件用磁盘排序／归并生成精确分布。避免每个访问在Python中长期保留对象或为每块复制整份JSON。

事实最小结构：

| 结构 | 主要字段 |
| --- | --- |
| `requests` | seq、record_ref、UUID、appid、hash_id、request_ns、handle_ns、local_input_tokens、现场字段及有效标志、token_slice、block_slice |
| `blocks` | block_id、完整前缀digest、parent_id、depth、first／last_handle_ns、request_access_count、ideal_credited_tokens、示例request_ref |
| `request_blocks` | 请求完整块有序ID分片；尾token长度单存，分母不丢 |
| `quality` | 原始／窗口外／A/P/R/E/Q计数、各原因计数、重复hash、输入长度差异 |
| `hotspots` | 端点／互斥增量块范围、全前缀长度、复用次数、贡献、appid组成、时间桶及内容引用 |
| `projections` | 数据页、分布点、策略结果点、能力／缺失原因及导出清单 |

来源依赖必须显式保留。首版复用MA token shard时记录read-only依赖，不复制全量旧run；热点原始JSON和渲染片段可为已发布热点留有界证据副本。依赖丢失时，已有封存统计仍可读，进一步比较或未封存原文返回`SOURCE_UNAVAILABLE`；不自动重编码成另一份结果。后续如有删除功能，需检查依赖，不能顺带删除共享来源。

## 5. 数据分析计算口径

### 5.1 前缀身份与访问事实

沿用现有SHA链的模型、编码资产、scope和有效块大小身份；MA scope仍是规格＋UUID，跨该实例appid计算。appid用于解释热点分布，不偷偷改变缓存隔离规则。现场租户隔离尚未核实，应在能力说明中保留这一假设。

设请求本地输入长度为L，冻结有效块大小为B：完整块数`floor(L/B)`。逐请求记录全部完整输入块的一次访问；一个请求不得因get／write事件重复计两次。尾token进入输入分母，不生成伪造完整块。

从空状态生成无限容量参照；其可命中上限和MTP扣减沿第6节。对最终被记作理想命中的每个块记B个`ideal_credited_tokens`，全块贡献之和须等于无限容量参照的命中token。**重复访问次数×B只表示重复量，不能直接冒充扣除尾块／MTP后的可命中贡献。**

### 5.2 两种CDF

| 指标 | 定义 | 分母与边界 |
| --- | --- | --- |
| 复用间隔 | 同一完整前缀块相邻两次不同请求访问的handle时间差 | 仅已观察到的重复访问事件；总数为Σmax(access_count−1,0)。单次块另列，不放入零间隔 |
| 观测活跃跨度 | 每个唯一块`last_seen−first_seen` | 全部唯一块U，单次块为0；明确是窗口内观察，不是物理寿命 |
| 分位数 | 对上述确切分布计算p50／p90／p95等 | 零事件时null，不返回0；时间计算保留整数纳秒 |

相同handle时间的合法连续记录产生零间隔，应保留；对数坐标须单列零值，不为能画图而改成任意正数。窗口首末截断作为说明和计数保留，不以“最后出现”判定缓存死亡，也不在首版无依据拟合存活概率。

后端保存精确分布及整数分子／分母；页面最多取有限展示点，并标`display_downsampled`。点位来自精确CDF，图表抽点不等于请求抽样；完整数值可分页／流式导出。若将来采用近似分位数，必须另有算法版本和误差说明，不能悄然替换。

### 5.3 热点与原文

首版热点采用前缀树结构，合并“单子链且访问请求数相同”的连续段，减少同一模板每一块都占一行。行长度显示完整前缀长度；贡献按互斥增量块计算，父子前缀不得重复加总。全部互斥段的贡献和等于全块贡献，页面Top列表只占其中一部分。按复用请求次数或长度排序，稳定tie-break使用前缀digest。

每行保留`request_access_count`、`reuse_count=access_count−1`、`ideal_credited_tokens`、appid组成和handle时间桶趋势；不把无块级现场事件的`cached_tokens`分摊给热点。没有复用时榜单为空并说明，不能用“最常出现一次”的块冒充热点。

详情并列展示：原始request_input、来源记录／CSV行、渲染后前缀片段、完整前缀token长度。`encode_detailed`仅在worker按需预生成内容证据，复核token摘要；其offset对应rendered prompt，**不是原始JSON字符区间**。GET不能触发重新tokenize。模板名称从内容节选或结构生成，不自动断言它属于agent／chatbot／工具调用。

趋势按handle时间分桶，并返回实际轴范围。热点稳定性可先在研究导出中计算分窗Top集合重叠和贡献变化；不增设前端图表为首批必需项。

### 5.4 命中和展示中的空值

`H_sim = Σsim_hit_tokens(E) / Σlocal_input_tokens(E)`；无限容量与每个有限容量点保持相同E。现场`H_real = Σcached_tokens(R) / Σprompt_tokens(R)`。Q集合另存paired值及两个输入总量，不能以“paired”就认定分母一致。

现场可能继承窗口前缓存，而本仿真冷起点；现场和仿真百分比并列展示，不直接相减作策略收益。策略收益只在同facts／同容量／同精度条件下比较：`Δpp=100×(H_candidate−H_baseline)`。分母为0、布局未知、未计算和任务失败分别返回null及原因，不填0、不伪装成空折线。

## 6. 基础驱逐回放：R1拟议的统一语义

这一节是TokenScope的**逻辑前缀缓存模型**，用于公平比较；不是声称精确复刻vLLM／SGLang的并发调度和KV释放。技术审查后冻结`prefix_leaf_atomic_v1`或其修订版本。

### 6.1 一次请求的顺序

1. 按稳定顺序取请求，先处理本时刻已到期内容（无TTL基线跳过）。同一请求的命中查询使用写入前快照。
2. 连续查找，从第一个缺失块停止。允许参与命中查询的块数为`floor(max(L−1,0)/B)`，保留现有末token限制。
3. 若前缀匹配h块，计量命中为`max(h−int(mtp),0)×B`。输入分母仍为L。
4. 按从头到尾顺序尝试保留全部完整输入块；缓存空间不足时只从当前请求路径外的可驱逐叶块选择victim。已命中及本次已接纳路径在本次写入期间受保护。
5. 如果连当前路径都超过容量，保留已能容纳的头部、停止接纳更深块；请求仍完整计量，记录未接纳块数，不跳过请求。
6. 对请求中的已保留完整块更新策略元数据；LRU按尾到头touch，使同次请求的头部较新；释放本次临时保护，再处理下一请求。这里的保护不模拟现场活动引用或执行时间。

缓存集合必须前缀闭合，根不计费；每个非根块占一个经布局确认的charge。所有三种基础策略共用候选资格、查找、接纳、容量和计量规则，只改变victim排序。

| 策略ID | 排序与更新 | 解释 |
| --- | --- | --- |
| `lru_leaf_v1` | 可选叶中最旧touch优先；同值用稳定ID | 标签LRU，详情说明叶约束与请求内逆序touch |
| `fifo_leaf_v1` | 可选叶中最早接纳时间优先；读取不刷新创建顺序 | 与Lab普通块FIFO候选集合不同，不能直接比较绝对数值 |
| `lfu_leaf_v1` | 驻留期访问计数最小优先，同频次LRU；重新接纳从1开始 | 每请求最多加1；不使用全窗口未来频次、不假称带衰减LFU |

任何时刻保留charge不超过预算。容量0允许作为内部测试点；容量大于唯一块总需求仍输出结果，不能因未填满删除曲线。无限容量参照使用相同输入／模型规则，无TTL。

### 6.2 可手工核算的验收例

字母表示链式前缀块身份，`R→X`与`R→Y`共享R，B=4，MTP=false，每次输入L=9（两个完整块＋1个尾token）。

| 输入／容量 | 应有结果 |
| --- | --- |
| 连续两次`R→X`，容量2块 | 命中token分别0、8；总命中8／输入18 |
| 同上，容量1块 | 命中0、4；总命中4／输入18；两请求均计量 |
| `RX, RY, RX, RZ, RX`，容量3块 | LRU／LFU命中块数0、1、2、1、2；FIFO为0、1、2、1、1。分母均45 token |
| 两次相同L=8请求，容量足够 | 第二次仅1块可计命中（末token规则）；MTP=true再扣1块为0 |

这些是拟议规则的手工期望，不是已经运行的测试结果。实现时应把中间缓存内容、victim及计数纳入golden fixture，独立小型参照解释器逐请求校验。

## 7. GB、精度与模型能力矩阵

### 7.1 独立布局身份

新增`KvLayoutSpec`，与编码资产身份分开维护：`model_revision`、`config_sha256`、`layout_kind`、组件列表、block几何、charge范围、精度适用组件、公式版本、来源证据、支持状态和原因。不能把config.json塞回旧编码锁导致所有历史编码身份改变。

支持状态：`verified_payload`（指定净载荷公式已核验）、`conditional_estimate`（列明假设）、`unavailable`。这三者均不代表部署收益或引擎精度支持已验证。没有布局仍可完成数据分析；GB曲线明确不可用原因，不能套用DEMO GQA，也不悄悄退回Tokens冒充配置建议。

- `1 GB = 10^9 bytes`；API用十进制字符串保存GB，换算过程用整数／Decimal，不用二进制float决定块数。
- 同样GB预算切换FP16／FP8／INT8／INT4，仅改变该布局声明可量化的组件；FP32状态／索引等按各自dtype计费。
- 标准GQA净KV公式为每token `2×layers×kv_heads×head_dim×bytes_per_element`；MLA不机械乘K/V两份，混合状态不机械按token线性复制。
- INT4按实际声明的打包／分配单元取整后计算bytes。`capacity_blocks=floor(budget_bytes/charge_bytes_per_logical_block)`只适用于已确认等charge的逻辑块；不能将不适用的混合布局强行塞入此公式。
- `charge_scope=single_logical_instance_reusable_payload`，不等于单卡显存、模型权重＋运行内存、全部在途输出KV或HBM／DRAM／SSD副本之和。部署精确容量仍需现场配置证据。

同一逻辑B下切精度是容量情景分析。若真实引擎会随dtype改变管理块几何，必须另建布局／计量情景，不声称只是缩放现有曲线。MTP命中扣块与draft／附加状态的字节占用分开记录；`include_draft_components`及其来源必须显式，不能因mtp=true就推定占用已覆盖。新设置不能改写旧run。

### 7.2 当前八模型核查结果

下表B是当前源码新state默认CP=1值，**实际任务必须读来源冻结settings**；当前新默认MTP=false，但兼容旧载荷的ModelSettings省略值仍可为true。[domain.py](../../../../src/tokenscope/domain.py)

| 模型 | 默认B | 已有命中语义 | 本轮容量布局证据／待办 |
| --- | ---: | --- | --- |
| GLM-5.2 | 128 | full_block_rule | 本地模型目录未发现config.json；补布局来源，不能推断GQA |
| Qwen3.6-27B | 1536 | chained_approximation | 本地配置未齐；核全注意力／状态组件及逻辑块映射 |
| DeepSeek-V4-Flash-0731 | 4096 | chained_approximation | 历史B32保留；另核布局，不按名称套MLA公式 |
| DeepSeek-V4.1-Flash | 128 | chained_approximation | 原始输入跨度与压缩／索引布局需分别核，不能额外盲乘压缩系数 |
| GLM-5.3 | 128 | full_block_rule | config存在kv_lora_rank、rope及indexer信息；full_block不等于GQA |
| GLM-5.3-Flash | 640 | chained_approximation | config有稀疏注意力＋linear层；独立核状态占用 |
| Qwen3.8-27B | 896 | chained_approximation | config为full＋linear层、FP32 state；四精度不能整体等比例缩放 |
| Qwen3.8-Flash-Next | 896 | chained_approximation | 混合层及indexer压缩项，部署名称／配置证据仍需保留限定 |

新增四模型本地config可供后续核验，路径及SHA见[本轮设计证据](DEVELOPMENT_PLAN_R1_EVIDENCE_20261126.json)。现有encoding-assets锁未提供统一的KV布局运行契约。B0需列出首批目标模型与每个精度支持状态；B3至少完成目标模型的一套已核净载荷映射，不能以示例GQA通过作为真实模型容量验收。其他模型保持明确能力状态，不隐去、不假装全支持。

沿用来源`capability`：增强hybrid模式仍不可执行，不因新工作台绕过限制。`prefix_cache_enabled=false`时可展示输入复用模式，但计量参照沿NoCacheStrategy为0；如需研究“假设启用缓存”，须另设明确的情景身份，不默认覆盖来源配置。

## 8. 驻留扩展设计与待定项

策略接口分四个动作：`admit`（是否接纳）、`touch`（更新热度／期限）、`victim`（容量不足淘汰谁）、`expire_or_demote`（到期失效或降级）。这些是拟议职责，不要求引入复杂插件框架；用版本化策略配置和明确数据结构即可。

| 类型 | 本轮可确定的规则 | 仍需收敛的部分 |
| --- | --- | --- |
| 无期限 | 第6节三种基础策略 | 无 |
| 滑动硬TTL＋LRU | 到达`last_access+TTL`即无效，边界使用`>=`；访问刷新；容量仍由LRU兜底 | 扫描期限和默认值待数据；DEMO30／120／600秒仅样例 |
| 固定起点TTL | 自本次接纳起算，读不续期；另一个策略ID | 是否进入首批驻留实现待比较，不混进滑动TTL标签 |
| 优先级＋保护期 | 到期降回普通优先级，仍可能留存；容量紧张可淘汰 | 热点评分、保护配额、时间起点／续期和前缀处理 |
| S3-FIFO类分段保护 | ghost只存身份不算hit；短期试用和热度降级可研究 | 选用原算法还是前缀约束变体、队列比例和准确名称 |

统一前缀闭合要求下，硬TTL父块失效会使其后代无法作为可用连续前缀；实现应清理／无效化相关后代并记录原因，不能把后代残留计hit。滑动TTL在该原子访问模型下父块最近访问不早于子块，需用不变量测试验证；未来选择性保护不能假设仍有该性质。

R1不冻结非TTL驻留胜出策略。后续只挑一个主要非TTL候选与无TTL／TTL基线比较，不一次实现所有算法。策略选择不得读取当前时刻以后的访问；全窗口热点榜只用于解释。使用历史段选参数、后续独立段验证，两个回放各自冷起点，不变相增加预热。

驻留结果接口沿比较点结构，附`retention_kind`、`ttl_ns`或`priority_duration_ns`、刷新／失效／降级规则、保护预算。所有参数进入比较身份；尚未计算的组合显示未计算，切参不能自动启动任务。

## 9. API、作业、结果与前端连接

### 9.1 拟议API

以下为相对既有API根路径的新命名空间，具体路由在B0形成KV-S0后冻结；不修改旧MA契约。

| 动作 | 路由 | 语义 |
| --- | --- | --- |
| 提交摘要／选择计划 | `POST /kv-workbench/scope-plans` | 明确source、窗口、模型身份、seed和选择器版本；异步计算摘要，不编码全UUID |
| 读取计划 | `GET /kv-workbench/scope-plans/{id}` | 回执或已封存选择计划 |
| 提交数据分析 | `POST /kv-workbench/analyses` | 绑定plan ID／摘要、submission_key；只处理计划内UUID |
| 查回执／目录 | `GET /kv-workbench/analyses/{id}`、`GET /kv-workbench/catalog` | 状态与进度；目录仅completed，分页带revision |
| 数据页 | `GET /kv-workbench/analyses/{id}/instances/{uuid}/data` | KPI、CDF展示点、热点首页、质量与能力状态 |
| 热点／详情／数值 | 同scope下`/hotspots`、`/hotspots/{id}`、`/distributions/{kind}` | 分页且只读；详情使用预生成证据 |
| 提交比较 | `POST /kv-workbench/comparisons` | facts ID、scope、布局、精度、容量、策略及驻留参数 |
| 比较回执／结果 | `GET /kv-workbench/comparisons/{id}`、`/{id}/results` | 不可变策略点及参照；可只读筛选已计算组合 |
| 导出 | scope或comparison下`/export` | 流式读取封存数据与来源manifest，不在浏览器拼接全量数据 |

任务提交返回202，包含`reused`和原任务身份；同submission_key不同绑定409。同key失败／中断保持原回执，显式retry使用新key。可复用已完成facts／comparison，但禁止以“当前默认结果”指针代替确定的输入身份。

DTO沿既有严格字段、实例guard和UInt十进制字符串惯例：计数／token／字节／纳秒用字符串，rate为有限number或null；错误封装包含code与可读原因。客户端不以JavaScript Number保存64位纳秒或任意大计数。

### 9.2 比较点最小契约

`point`必须含：`scope_id`、`facts_digest`、`policy_id/version`、`layout_identity`、`precision`、`capacity_gb`、`capacity_bytes`、`charged_block_capacity`、`input_tokens`、`hit_tokens`、`hit_rate`、`request_count`、`status/reason`、`retention_parameters`。参照必须带同一facts和计量版本，不能只返回一个百分比。

同一comparison内重复映射到相同逻辑容量的GB点可共用计算，但返回每个请求的GB标签。固定facts／策略／逻辑块容量相同的FP8和INT8净载荷情景可复用计算；不暗示量化误差或引擎执行效果相同。

### 9.3 作业与发布

状态沿`queued → running → completed / failed / interrupted`；空有效集可completed但`availability=no_eligible_requests`。每个结果先写partial，关闭数据库并处理WAL，生成SHA manifest、fsync、原子rename，再事务发布catalog。崩溃后的“已rename未登记”按manifest恢复；损坏／未封存结果不展示。

新增Processor注册现有Dispatcher，沿共享worker.lock。KV任务应拆成**可检查点的工作单元**：摘要扫描、编码批、事实批、统计阶段、单策略容量点。单点仍很长时按请求批保存完整缓存状态／累计计数／游标，达到量子边界后释放worker锁，下一次调度继续；不能仅在容量点间轮转就承诺公平。

父任务running不等于当前占锁。工作单元另存claim／owner／游标和事务代次；恢复只检查未完成unit，不因父任务等待下个量子就标interrupted。首版只恢复到已提交边界，不重放已计量批次；显式用户重试另建执行尝试。此为新增实现工作，既有Dispatcher尚未提供这些能力。

### 9.4 前端映射

| 已批准元素 | 真实数据行为 |
| --- | --- |
| 模型／UUID／窗口 | 读取固定analysis计划和scope；切页不重新随机选UUID |
| 数据页卡片、两CDF、热点表 | 接入投影；每个百分比可查分子／分母；无数据／无复用分开 |
| 热点详情 | 原始JSON与rendered片段明确标识；显示来源和截断提示 |
| 容量／精度／TTL选择 | 只切已计算点；缺组合显示未计算，由明确任务提交产生新比较 |
| 打开结果 | 选择已有analysis／comparison；计算动作放既有任务操作模式中，不能把GET改成隐式计算 |
| 导出 | 后端封存结果流；不导出原型中的人工样例 |

沿TaskTracker的generation／AbortController避免快速切换返回串页，保留上一个完整结果并清楚标识任务状态。容量不支持、无热点、处理中、失败等原型未充分覆盖的状态，以及计算提交操作，B0／前端批次只补必要差异DEMO；数据／驱逐主体布局不重做。驻留新增策略控件在选型后再审增量。

## 10. 资源控制与分析效率

设A为完整块访问总量，U为唯一块数，K为容量点数，P为策略数。预算按A／U／K×P确定，而不是只看CSV行数。CPU完成逻辑分析，不分配实际KV张量，不要求GPU运行推理。

| 项目 | R1工程方案 |
| --- | --- |
| 全UUID成本 | 只做一次流式摘要，重编码限选中UUID；有同身份summary可复用 |
| 精确事实与CDF | SQLite／磁盘分片，临时排序落盘；热点原文存引用／有界证据，不逐块复制 |
| 基础回放 | 先逐点、单并发；持久化可恢复缓存状态，索引／堆避免LFU每次扫描全表 |
| 多容量效率 | 先用直接回放作为正确性参照；LiteHit仅在证明满足其契约后启用，不作为首批依赖 |
| 硬预算 | worker执行预算覆盖编码器、Python对象、数据库、子进程及临时磁盘；预算不足明确失败／暂停待重试，不自动抽请求 |
| 单条巨型请求 | 入队／执行前检查原文字节与token预算；现有read_slice会展开整条，需分块读取接口或受控子进程，不能仅靠batch_rows |
| 公平与恢复 | 工作单元在安全请求边界检查点；来源校验／排序也需进度与预算，不每次GET重扫大文件 |

**建议初始工程配置，需B0和压力测试校准：**每次一个KV计算worker；编码批沿256条／16MiB软上限；前缀事实批按65,536次访问或安全请求边界；调度量子目标10秒但不得在半个请求提交；每个comparison最多128个精度×策略×容量×期限请求组合，实际按等价逻辑容量去重计算并记录映射，超出应明确拆任务。数据接口默认100条、最多500条；CDF图最多256点，原文预览最多256KiB并标截断，完整导出走流。

总RSS／临时磁盘／单条输入上限必须来自显式runtime预算并随run记录，不能按“32GB机器”猜可占满32GB。设计评审给出候选预算后，压力测试填写实际峰值与安全余量；未测前不承诺吞吐或固定耗时。硬上限若靠受控子进程watchdog实现，应只管理本job子进程，超限保留完整失败原因和已提交检查点，不能杀共享服务或删来源。

单次较慢的tokenization可能超过调度量子，因此10秒是目标而非已证明的上界。与旧任务共存还受旧Processor整任务占锁影响；R1不修改旧调度语义来追求统一抢占。

## 11. 验证标准与验收证据

| 验证层 | 必须证明什么 |
| --- | --- |
| 来源与集合 | 同hash不同记录保留；source摘要变化拒绝复用；request成员轴与handle回放轴不混；预热冲突旧run的有效token可读取 |
| 编码与身份 | 相同冻结资产／settings结果相同；旧MTP／历史B不被当前默认覆盖；公共函数提取前后旧结果逐请求一致 |
| 数据分析 | 复用事件数Σ(n−1)；跨度分母U；单次／零间隔／空CDF；互斥贡献和等于无限容量命中量；原文和rendered不混 |
| 驱逐golden | 第6节例子、首miss、超容量长请求、前缀闭合、C=0／大容量、同容量同分母；逐请求对照独立参照 |
| 时间与驻留 | TTL恰好到期、同时间顺序、续期规则、到期降级仍可命中、ghost miss、热点评分不使用未来 |
| 布局 | 每模型公式和资产摘要；MLA／混合／FP32状态分开；INT4取整；同净载荷FP8/INT8等价；未知配置明确不可用 |
| 作业与发布 | 幂等／冲突、并发claim、单元检查点恢复不重计、seal损坏、rename后发布失败恢复、旧MA文件摘要不变 |
| 前端 | 真实后端三页；切换不串scope；GET不提交任务；缺结果不画假0；图与表数值一致；四入口与L4/L5回归 |
| 资源 | 同A不同U、单条长输入、长尾热点、K×P扩展的RSS／磁盘／耗时；预算失败无静默抽样；其他队列有机会调度 |

算法等价要求比较整数hit／input和逐请求状态；相同确定性配置要求结果一致，不能以“百分比差不多”通过。比率浮点序列化可采用现有1e−12容差，显示舍入不影响整数守恒。

外部工具仅作同语义对照：先解释窗口、分母、候选资格、块计费、请求发布顺序的差别，再决定是否可比较。Lab默认路径不是冷起点oracle，Tair不同入口也不能仅按LRU／TTL同名认定等价。只执行已选模块的必要验证，不要求安装整套推理服务。

本机端到端验收遵守[任务流程](../../../architecture/TASK_SESSION_WORKFLOW.md)：候选源码、独立新state和全新浏览器环境，按归属核停本项目旧候选；文档阶段不操作服务。产品技术验收、用户展示／需求验收和华为真实数据探测分别留证据，不互相替代。

## 12. 开发批次、依赖与退出条件

| 批次 | 产出 | 退出条件 |
| --- | --- | --- |
| B0 技术审查与KV-S0 | 来源／有效集／身份／回放语义、布局矩阵、选择阈值和资源预算；必要操作状态差异DEMO | 独立审查无未解释的口径冲突；契约与golden期望冻结；布局未知项和首批目标模型明确 |
| B1 来源与数据事实 | 双来源适配、摘要选择、冻结编码复用、持久化前缀事实、质量报告 | 无预热单窗可独立运行；只编码选中UUID；同输入可复现；旧结果不变 |
| B2 数据分析与第一页 | 热点／原文／两CDF、封存API、真实前端 | 图表与整数事实一致、原文可追溯；资源边界和异常状态通过；可支撑现场画像 |
| B3 基础驱逐与GB页 | 三策略、真实目标模型布局、容量／精度结果、第二页 | golden／独立参照通过；同集合比较；目标布局验证且不借用示例GQA |
| P1 华为画像（pending） | 用户后续启动的真实MA数据探测 | 有热点／间隔／跨度和资源证据，或明确观察不足；不要求同时验证生产驻留策略 |
| B4 驻留选型与实现 | 选择一个主要非TTL候选、必要TTL对照、参数依据及第三页差异 | 先有数据依据再定默认期限；增量展示通过；策略／过期／降级测试通过 |
| B5 联合验收 | 新state实际后端、页面、恢复和旧能力兼容 | 固定版本证据、技术结果和用户接受；正式打包／部署另按用户授权 |

B3与P1准备可在B2后分别推进；P1当前pending，不能自动执行。若P1迟迟未启动，B1—B3仍可完成，驻留默认参数与现场推荐保持未定；不得用合成DEMO数字填空。监控优化1–5与V4.1交付均不新增本线前置条件。

职责沿项目约定：本session维护方案／展示与需求判断；后续开发角色独立技术审查并按授权实现；镜像线仅接已确定交付候选。本文不自动创建／唤醒开发会话，不发送现场任务，不构成打包授权。

## 13. 开源采用决定、风险与本轮完成记录

| 参考 | R1决定 | 未采用部分 |
| --- | --- | --- |
| [KVCache.AI Lab固定子包](https://github.com/kvcache-ai/kvcache-blog/tree/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator) | 算法／曲线与容量方法参照；现有研究已核默认预热、未填满截断等差异 | 不直接接网页输出，不沿用默认分母／GiB／加速换算；LFU另实现 |
| [Tair Optimizer固定快照](https://github.com/alibaba/tair-kvcache/tree/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer) | 数据结构／生命周期／模板分析参考，LiteHit留效率候选 | 首批不引入其RPC／订阅／分层服务和整套C++构建依赖 |
| [Wild论文v1](https://arxiv.org/html/2506.02634v1) | 复用间隔、活跃跨度和负载差异的研究方法 | 不套用论文期限，不在缺parent／turn标签时声称复现其负载概率策略 |
| [AIBrix S3-FIFO](https://github.com/vllm-project/aibrix/blob/ae040c23ccefe188f51acdff68c38c1c61fedaa8/python/aibrix_kvcache/aibrix_kvcache/l1/eviction_policy/s3fifo.py)、[NVIDIA retention接口](https://github.com/NVIDIA/TensorRT-LLM/blob/ed23bdee43561581ab0c2fb31574aba1bc4c3d05/cpp/include/tensorrt_llm/executor/executor.h) | 驻留候选机制与接口依据 | 不宣称目标引擎已部署或现场已提高hit |

首批建议在TokenScope现有Python／SQLite体系实现小而清楚的分析与回放内核，不先引入新的大型运行依赖。若实际复用第三方源码，再按项目规则固定到upstream、更新sources.lock、保留许可／补丁；本轮未导入第三方源码。

剩余重点不是继续泛搜算法，而是四项具体收敛：**目标模型KV布局、离群阈值校准、统一叶约束策略的独立验证、非TTL驻留候选的前缀适配**。这些在相应批次完成，不以“研究仍有问题”为由阻止整份方案进入技术审查。

本轮完成：定向阅读当前MA／编码／模型／任务／前端源码，形成可复用与新增模块边界、输入／指标／算法／API／资源／验收及批次方案。核查包括两项临时只读专项审查；未注册新的用户会话或改变其他session任务。文件链接与已批准HTML摘要检查见[文档核验](DEVELOPMENT_PLAN_R1_CHECK_20261126.json)。没有产品代码、仿真执行、现场探测、服务启停、镜像或Git发布操作。
