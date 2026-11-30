# V5 KV cache：展示审批后的实现难度与开源复用研究 R1

2026-11-26（Asia/Shanghai）。负责人 session：`01a20bb8-e535-7770-885d-3464ee46da75`。

**用户已明确“前端DEMO审核通过”。** [最终整合HTML](../frontend-demo/index.html)是后续实现的展示基线；本轮进入实现可行性和业界方案研究，尚未启动产品编码。用户同时明确：驻留不能只看TTL，应先完成数据分析，再结合业界机制与华为真实数据确定驻留参数。华为探测目前pending，不妨碍公开资料研究。

配套：[热点驻留专题](RETENTION_STRATEGY_RESEARCH_20261126.md) · [华为探测待办](HUAWEI_KV_PROBE_PENDING_20261126.md) · [源码读取身份](PUBLIC_SOURCE_AUDIT_20261126.json)。11-25研究仍作背景，本文件覆盖其中“等待展示讨论”的阶段安排。

## 1. 本轮结论

**三页均有可参考实现，主要难点是把MA请求重建为口径一致的前缀访问序列，并有界地处理大规模块状态。画曲线和实现基本LRU并不是主要风险。**

建议后续实现顺序为：**数据分析 → 基础驱逐与GB容量曲线 → 热点保护候选 → 真实数据支持的TTL／保护时长选择**。这是依赖顺序；公开驻留机制研究现在即可开展，不需要等现场，也不要求先实现所有数据分析增强项。

| 工作项 | 实现难度判断 | 首选依据 | 关键依赖／不确定性 |
| --- | --- | --- | --- |
| 同规格UUID摘要、固定随机种子选一个代表实例 | 低—中 | 现有MA数据与聚合能力 | 同模型名未必同规格；需已有配置身份。只追加明显流量离群UUID，无异常不追加 |
| 完整窗口前缀序列、身份与计量一致 | 中—高，优先解决 | TokenScope现有编码／分片／前缀链；Tair trace契约 | 时间顺序、坏行、模型／模板／MTP、缓存命名空间、尾块分母 |
| 生命周期观察、复用间隔CDF、热点榜及原文 | 中 | Tair分析器与论文方法 | 唯一块状态数量、窗口截断、父子前缀去重、原文定位与身份核验 |
| 热点稳定性、模板候选识别 | 中 | Tair TemplatePrefixTracker | 分窗频次和模板树；分支多不等于热度高，通用开头不应重复计贡献 |
| FIFO／LRU／LFU逐容量对照 | 中 | KVCache.AI Lab、SGLang | 固定可驱逐候选、写入顺序与tie-break；超容量长请求仍保留分母 |
| GB与精度绑定真实模型布局 | 标准GQA中；MLA／混合布局高 | 现有模型资产、Lab计算器 | 净KV与部署实际开销不同；不能把DEMO示例布局用于所有模型 |
| 无TTL／固定或滑动TTL的机制回放 | 中 | Tair TTL及LiteHit | 到期等号、读写续期与容量兜底；参数可扫描，生产默认值尚未确定 |
| 分段热点保护／S3-FIFO | 中—高 | AIBrix KV缓存实现 | ghost不算KV命中；队列配额、热度衰减、前缀依赖与冷内容准入 |
| 热点优先级＋保护期限 | 中—高 | TensorRT-LLM | 如何认定热点、保护上限、降级规则及期限起点；不能永久占住容量 |
| 按负载拟合复用概率、动态保留 | 高，后置候选 | 《KVCache Cache in the Wild》 | MA缺少论文中的类型／parent／turn标签；拟合和验证需要独立时段 |
| LRU一次回放投影多容量 | 中—高，后续效率候选 | Tair LiteHit | 特定完整块／等大小／逆序更新契约，须与直接回放逐请求核对 |

难度是静态审查后的工程判断，不是工期或性能承诺。本轮未安装、构建或运行这些工具，也未测出其在华为数据上的内存与耗时。

## 2. 开源如何用：选择模块和对照，不直接拼三个系统

### 2.1 KVCache.AI Lab：驱逐与容量实验的参照

固定源码：`kvcache-ai/kvcache-blog@85ad63fd97899a183fda37288441bcc45f69c9c5`；Python子包0.1.3，声明Python≥3.10、Apache-2.0。TokenScope当前Python3.11满足语言版本范围，但这不是已验证的兼容性。[包定义](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/pyproject.toml)

可参考前缀树回放、逐容量实验和模型字节计算；不能直接把网页输出接入TokenScope：

| 必须适配之处 | 静态核查依据与影响 |
| --- | --- |
| 无预热 | Python策略在计量开始前要求缓存已满；`warmup_fraction=0`时首请求即触发underfilled，结果组装又在该点停止。**只把参数设为0不足以满足TokenScope无预热要求**。这是源码路径推导，未执行复现 |
| 完整曲线 | 容量大于唯一块数及未填满的点会被省略；TokenScope应保留所选容量点及冷起点结果 |
| 分母 | trace只提供完整块时，解析所得块token和可能小于输入总量；应独立保留完整输入token分母 |
| 策略集合 | 自带FIFO／LRU／optimal，没有DEMO中的LFU；optimal使用未来访问，仅能是离线参照 |
| 计量规则 | LRU叶节点驱逐与FIFO普通块队列有不同候选资格；须区分完整策略语义，不把差异全归因于评分 |
| 单位／范围 | 源码容量扫描是GiB；TokenScope已确定十进制GB。吞吐换算不纳入V5 |

直接依据：[策略](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/src/kvcache_sim/policies.py)、[扫描／结果](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/src/kvcache_sim/simulator.py)、[trace](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/src/kvcache_sim/trace.py)。

**复用建议：**先作为语义核对和算法参考。若后续决定直接复用，固定源码并提交可审查的适配补丁，同时核对Python和C++后端；不通过修改TokenScope指标来迁就外部默认值。

### 2.2 Tair Optimizer：最完整的数据分析与容量方法参考

使用用户指定快照：`alibaba/tair-kvcache@d68fa5a6c52be3b03b5133e6c2703667bb2992b4`。仓库LICENSE为Apache-2.0；本轮只读，未导入为项目依赖。

| 已读模块 | 可借鉴部分 | 适配成本与边界 |
| --- | --- | --- |
| BlockLifecycleTracker＋lifecycle_analysis.py | 一块多次驻留记录、访问次数、末次访问、仍存活标记及统计 | 跟踪的是其回放产生的驻留事件。MA请求日志不能据此声称知道真实HBM创建／驱逐时间 |
| TemplatePrefixTracker | 从前缀树分支／访问／深度筛模板候选，匹配最深候选并汇总 | 读取路径中保存每请求keys，不能假定内存恒定。模板候选不是语义分类器；需额外建立块→请求原文映射 |
| LiteHit | 请求前快照判命中、逆序提交、复用距离、容量投影 | 限定full-attention契约；可研究提速，先有易审计的逐容量参照 |
| TTL策略 | 到期清理、可配置读续期、空间不足LRU兜底 | 普通TTL路径和LiteHit到期边界不完全相同；没有兜底时不能声称严格有限容量 |
| analysis/script | 热点／树、生命周期和容量结果组织 | 复用分析思路与输出字段；已通过HTML继续由TokenScope渲染 |

代码：[生命周期跟踪](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/analysis/tracker/block_lifecycle_tracker.cc)、[统计](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/analysis/script/analysis/lifecycle_analysis.py)、[模板前缀](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/analysis/tracker/template_prefix_tracker.cc)、[LiteHit](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/liteHit/README.md)、[TTL](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/eviction_policy/ttl.cc)。

**复用判断：**算法与统计方法价值高，整套服务接入成本更高。其Bazel C++构建、配置／索引／管理器依赖与当前Python离线分析结构不同；不用为三页结果引入在线订阅、RPC或分层存储。独立CLI可留为后续交叉核验候选，不在研究阶段冻结为运行依赖。[构建定义](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/BUILD)

### 2.3 论文：数据分析方法与高级策略依据

《[KVCache Cache in the Wild v1](https://arxiv.org/html/2506.02634v1)》用于参考复用间隔、生命周期观察、热点集中度与负载相关性。论文策略依赖近期历史拟合的复用概率，并考虑前缀位置；MA缺少其请求类型与parent-chat标签，不能声称可原样复现。论文数值不作为现场TTL或容量默认值。其公开[匿名trace仓库](https://github.com/alibaba-edu/qwen-bailian-usagetraces-anon)是数据参考，本轮未确认同版本策略引擎完整开源。

### 2.4 热点策略的补充实现

- [SGLang evict_policy.py](https://github.com/sgl-project/sglang/blob/173f27ff8fd6e95f6d9ed65a52eea170bdec77a4/python/sglang/srt/mem_cache/evict_policy.py)：LFU、priority及分段类规则可读性较高；需和RadixCache可驱逐叶／锁引用语义一起理解。用于补齐Lab没有的LFU，不引入整个推理引擎。
- [AIBrix S3-FIFO](https://github.com/vllm-project/aibrix/blob/ae040c23ccefe188f51acdff68c38c1c61fedaa8/python/aibrix_kvcache/aibrix_kvcache/l1/eviction_policy/s3fifo.py)：已有KV对象队列、热度衰减与ghost实现；适合下一步抗一次性流量的候选。其MemoryRegion／状态接口需剥离，且原模块为CPU缓存框架，不能把项目内L1直接称为现场HBM。
- [TensorRT-LLM接口](https://github.com/NVIDIA/TensorRT-LLM/blob/ed23bdee43561581ab0c2fb31574aba1bc4c3d05/cpp/include/tensorrt_llm/executor/executor.h)：参考范围优先级与保护期限；仿真只借鉴机制，现场是否支持另核。

## 3. TokenScope现有能力与真实新增工作

本轮只读当前工作区，未运行产品回归；不能把文件存在等同于新功能已验证。

| 本地事实 | 可复用 | 需要新增或独立设计 |
| --- | --- | --- |
| [MA replay.py](../../../../src/tokenscope/monitoring/ma/replay.py)用EncodingBatchService和TokenShardWriter，按UUID游标读取 | 已有编码身份、分片、原文证据与逐实例处理 | 新KV分析使用完整单窗口、空缓存；不直接复用旧pre／now预热流程，也不改旧MA结果含义 |
| [simulation.py](../../../../src/tokenscope/monitoring/simulation.py)使用模型／资产／scope／块大小组成前缀链，先查后写，遇miss停止，处理末token与MTP | 同一前缀身份、模型计量规则 | 当前PrefixLedger无限容量且只存key，没有有限替换、last_seen、热度或驻留元数据 |
| MA缓存域用model_standard_name＋UUID，并跨该UUID记录计算 | 与既有MA理想结果保持身份一致的依据 | appid分组用于解释热点贡献；不能擅自改变底层租户隔离假设。现场缓存隔离仍需核实 |

数据分析可分为两类结果：与策略无关的访问事实（first_seen、last_seen、reuse gap、频次、内容）；给定策略才有的模拟事实（驻留、淘汰、到期、容量命中）。**第一页不能从某个小容量模拟缓存的最终残留集合计算“全量热点”**，否则恰好遗漏被淘汰的潜在热点。

建议内部处理形态为“MA摘要选择 → 复用编码结果 → 持久化前缀访问事实 → 分析统计／策略回放 → 固定结果供页面读取”。这是可行性建议，尚非冻结接口；页面访问不触发分析。

## 4. 数据规模与验证工作量

设N为选中实例请求数，A为完整块访问总数，U为不同前缀块数，K为容量点数，P为策略数。工程复杂度应按A／U估算，不能只看CSV多少行。

- 复用间隔、频次、观测首末访问可单遍增量累计；保存全体间隔再排序会额外占O(A)空间。可研究磁盘明细或可标识误差的分布摘要，不能默默改成近似精确CDF。
- 朴素逐容量回放约需K×P次状态处理；朴素LFU全表选最小会很慢，应研究堆／桶与稳定tie-break。策略候选数量先少后多。
- LiteHit文档给出每请求O(m log U)、持久状态O(U)；优势来自共享LRU事实，不适用于任意策略。大U仍可能成为内存瓶颈。
- 热点原文只需存定位引用，按需读取并核对token边界；无需为每个块复制整份JSON。若原始记录已经不可定位，应报告内容不可用，不能把近似decode当原始JSON。
- 随机选一个UUID降低工作量，但不等于对整个规格得到统计保证；全UUID只做廉价摘要。随机删掉该UUID内部请求会扭曲热度、间隔和缓存状态，首版不采用。

后续技术验证必须覆盖：冷起点首请求、跨分支同文本块、缺中间前缀、尾块、末token／MTP、相同时间稳定顺序、超容量长请求、TTL恰好到期、ghost miss、保护到期但未驱逐、模型布局GB换算、不同策略分母不变。另需对一个代表窗口测峰值内存和耗时。本轮只列验证要求，未编写或执行仿真测试。

## 5. 与审批和现场待办的关系

1. 11-26最终HTML展示已通过；无需重复审批原布局。当前HTML中的TTL曲线是展示样例，不构成TTL-only技术方案冻结，也不是默认参数。
2. 当前授权为实现难度、开源和业界机制研究；正式开发、安装外部引擎、现场执行均未启动。
3. 华为任务单独pending：先得到数据分析结果，再选择驻留期限与热点策略。公开算法研究、输入契约研究、无TTL容量基线无需等待现场。
4. 监控优化副本和V4.1交付继续独立；不把本线新研究写入其验收条件。

本轮证据等级：固定源码静态读取＋官方文档／论文；无性能实测、收益复现或部署支持承诺。下一阶段研究重点收敛到**S3-FIFO类分段保护、优先级＋期限、负载相关复用概率**三种候选的适配与数据条件，不继续泛列算法名单。
