# V5第一梯队：KV cache命中仿真优先级与源码调研

> 同日后续：用户已认可本文排序，并授权持续研究至足以讨论产品展示。后续研究已收口，当前先读[研究结论](TIER1_RESEARCH_CONCLUSIONS_20261125.md)与[业界展示对照](INDUSTRY_PRESENTATION_OPTIONS_20261125.md)。下一步先与用户讨论展示，尚未制作DEMO；本文保留首轮证据与推导。

日期：2026-11-25（Asia/Shanghai）。负责人：`01a20bb8-e535-7770-885d-3464ee46da75`。阶段：公开资料与源码研究；没有安装、运行外部仿真器，没有处理现场数据或修改产品。范围依据用户本轮最新决定，排序同步于[研究排序R2](RESEARCH_PRIORITY_R2_20261125.md)。

## 1. 本轮确定的范围

**V5本线只研究第一梯队的KV cache命中仿真实现，以提高KV cache hit为目标；不纳入TTFT或其他性能时延建模。**

- 六项全部在范围内：有限容量驱逐、热点KV cache、驻留策略、生命周期、驱逐策略×容量×命中率、驻留策略／时间×容量×命中率。
- 路由、会话亲和、跨实例复用、分层读取属于第二梯队，排除于本次V5范围；TP／DP／EP／PP优化也不纳入。量化及多模型扩展不在本轮自动追加。
- HBM／DRAM／SSD的现场层级名称保持。当前从单个逻辑缓存域研究容量与命中，不模拟三层读写、传输带宽或介质时延。
- 时间戳只用于复用间隔、TTL到期、保护期限和生命周期事件。它是缓存策略输入，不是TTFT预测。
- 当前产出为研究结论，随后讨论同事侧产品与前端DEMO，最后才形成开发方案。已有仿真器源码的研究已启动，TokenScope仿真功能开发尚未启动。

真实命中改善是最终目标；本阶段输出的是给定假设下的**模拟命中率与策略差异**，不会把它标成现场已经取得的改善。

## 2. 第一梯队内的优先级

难度是本线形成可靠仿真结论的相对难度。排序综合直接价值、增加变量的数量、前后依赖；不是六个版本的发布计划。

| 顺序／专题 | 相对难度 | 为什么先后这样排 | 首先研究的机制 | 需要回答的问题 |
| --- | --- | --- | --- | --- |
| 1／T1 有限容量驱逐 | 低 | 固定容量、同一请求序列，先建立可比较基线 | FIFO、LRU；连续前缀、块身份、可驱逐条件 | 相同容量下，替换规则怎样改变可复用前缀？ |
| 2／T2 驱逐策略×容量×命中 | 低—中 | 在T1上只增加容量变量，直接支撑容量建议 | 多容量回放；LRU复用距离／容量曲线 | 换策略和加容量分别能保留多少命中？边际收益何时变小？ |
| 3／T3 热点识别 | 中 | 给后续驻留选择提供过去可见的信号 | 频次、近期性、复用间隔、复用距离、窗口间稳定性 | 复用集中在哪些前缀？一次性流量是否挤占反复使用的内容？ |
| 4／T6 生命周期 | 中 | 在引入驻留时长前，先说明时钟从哪里起算、事件何时发生 | 写入／可复用、访问、闲置、到期、驱逐、重新写入；记录窗口截断 | 哪些内容仍有复用机会？“到期”与“实际清理”何时发生？ |
| 5／T4 驻留策略 | 中 | 利用T3的热点信号与T6的事件定义，研究如何分配有限空间 | 频率类对照、热点优先级、固定／滑动TTL、保护期限；准入作为候选 | 保谁、何时降级或淘汰？新增热点收益是否被其他前缀损失抵消？ |
| 6／T5 驻留策略／时间×容量×命中 | 中，组合最多 | 合并前述变量，最后做参数敏感性判断 | 容量与TTL／保护时长联合扫描 | 多留一段时间、多给一份容量，各增加多少命中？ |

T编号沿用R2，便于追溯；本轮将T6生命周期的专题阅读前移至T4／T5之前。基本“在用／可驱逐”状态随T1一起解释，其余生命周期在第4步补齐。六项始终同属第一梯队。

首轮策略数量保持克制：先LRU与FIFO，之后再比较LFU或2Q／分段类热点机制；ARC、W-TinyLFU、S3-FIFO等作为已有算法候选，不因开源库支持很多算法就全部进入产品范围。是否优于LRU需要同一流量、口径和容量下比较。

## 3. 第一轮调研发现

### 3.1 kvcache-blog：T1／T2的直接参照，但默认统计不能照搬

已读取固定快照`85ad63fd97899a183fda37288441bcc45f69c9c5`的Python策略、trace解析、执行计划与结果组装；此前也定位了C++后端。以下是代码核查结论，没有运行复现。

| 已核事实 | 对TokenScope研究的意义 |
| --- | --- |
| `plan.py`用“父节点＋当前块ID”建立前缀树；`policies.py`按请求开始时的缓存状态计算连续前缀命中，然后写入 | 可参考“先查后写”，防止请求命中自己刚生成的缓存 |
| FIFO使用块队列；LRU／`optimal`只从可选叶节点驱逐，并保护请求开始时已缓存的路径 | 名称相同不代表相同语义；策略差距也可能来自前缀约束和保护规则，需一起说明 |
| `optimal`依据预先计算的下一次请求访问选择 | 只能作为使用未来信息的离线参照，不能当作可在线部署的策略或未经证明的全局最优 |
| 默认前50%请求预热、后50%计量；计量开始前容量未填满时，结果组装会省略该容量及更大容量点 | 曲线缺点不等于命中率为0，也不能把这种截断直接作为TokenScope容量展示规则 |
| trace解析按每个`hash_id`累计对应token数；默认不使用timestamp | 可以研究容量回放，不能直接回答真实时间TTL；还需检查分母与原始输入长度是否一致 |

来源：[策略代码](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/src/kvcache_sim/policies.py)、[执行计划](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/src/kvcache_sim/plan.py)、[trace解析](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/src/kvcache_sim/trace.py)、[结果组装](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/src/kvcache_sim/simulator.py)。

一个静态推导的分母例子：输入150 token，block size为64，如果trace只给两个完整块的hash，默认解析累计128 token；剩余22 token没有对应hash，就不会进入其累计分母。TokenScope研究需保留完整输入分母，不能直接比较两个百分比。显式`block_tokens`也要核对其含义，不能把它当作原输入长度的自动保证。

该包会输出理想prefill加速换算，**V5不采用这一输出**。研究可借鉴其回放方法，不等于直接选它作为产品依赖。包内[LICENSE.md](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/LICENSE.md)为Apache-2.0，不能只凭仓库首页的许可证标签判断子包许可。

### 3.2 Alibaba tair-kvcache Optimizer：覆盖第一梯队较完整的新增参考

本轮发现并读取其Optimizer文档、TTL驱逐代码、生命周期跟踪代码和LiteHit核心代码。固定快照`d68fa5a6c52be3b03b5133e6c2703667bb2992b4`（提交时间2026-11-23 UTC）。这是目前已读材料中同时覆盖容量曲线、TTL、热点路径和生命周期的直接参考，不表示其整体架构已被TokenScope选用。[模块说明](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/README.md)

**容量曲线有两种可借鉴路线。**普通Optimizer逐容量回放，可比较LRU、RandomLRU、LeafAwareLRU、TTL；LiteHit则在同大小完整块、前缀身份与特定LRU更新规则下，记录复用距离，一次回放生成可投影到不同容量的命中信息。其代码先从请求开始快照计算连续前缀，再逆序提交请求中的块；首次出现或已到期的块截断当前请求的前缀。研究价值是降低多容量分析的重复工作，不是预测请求时延。[LiteHit方法与约束](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/liteHit/README.md)、[核心代码](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/liteHit/lite_hit.cc)

这种一次回放的容量投影有明确前提，不能推广为所有驱逐策略、并发引用保护或混合大小块都适用。LiteHit的代码阅读已完成首轮，尚未做与逐容量回放的独立对照验证。

**TTL代码提供可直接研究的有限容量语义。**`ttl.cc`维护到期事件堆，先清理已过期块；空间仍不足时，在`fallback_on_pressure=true`下按LRU继续驱逐。可选择读命中是否刷新TTL起点。关闭容量兜底会变成只按到期清理，不能将它与严格相同有限容量的策略无条件并列。读取文档还需注意：普通Optimizer的非TTL策略不执行TTL过期处理；LiteHit是另一条回放路径，不能混用两个入口的参数语义。[TTL实现](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/eviction_policy/ttl.cc)

源码还显示一个值得保留的边界差异：普通TTL策略只在事件到期时间小于当前时间时收割；LiteHit按到达截止时间即失效处理。两者若作对照，等于截止时间的请求必须单独说明，不能仅凭“都叫TTL”认定结果相同。

**生命周期可以单独研究，不需要完整推理性能仿真。**跟踪器记录每次写入生命周期的出生、驱逐、访问次数和最后访问时间。trace结束仍存活的记录会用结束时间计算观察长度，并保留`is_alive`；这种长度是观察下界，不是已经结束的实际生命周期。到期时间、事件触发的清理时间、观察窗口结束时间也应分开。[生命周期代码](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/analysis/tracker/block_lifecycle_tracker.cc)

另一个展示方面的研究发现：其容量曲线文档说明会从图中移除下降点，同时保留原CSV。TokenScope后续设计应保留原始点及异常说明，不能为获得平滑上升曲线而隐藏策略或样本变化。这里仅记录产品设计约束，尚未设计页面。[容量曲线说明](https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/README.md#pareto-capacity-hit-rate-curve-analysis)

### 3.3 PrefixSim／libCacheSim：算法候选多，默认命中语义不适合直接接入

已读取PrefixSim固定快照`160d5f81724dd9ec28b10d6abb64615e6adbb332`的README、设计中的计量／超容量处理部分和`Simulator::serve`。README列出LRU、FIFO、LFU、2Q、ARC、W-TinyLFU、S3-FIFO等候选，适合继续查找热点与抗一次性流量污染的算法实现。[算法入口](https://github.com/cacheMon/PrefixSim/blob/160d5f81724dd9ec28b10d6abb64615e6adbb332/README.md#eviction-policies)

但其默认计量存在两项关键差异：

1. **断点之后的块仍计命中。**请求为A→B→C→D→E，缓存中有A、B、D、E时，它计4个驻留块命中；连续前缀口径只计A、B两个块。源码逐块`probe`并累加，没有在首个miss后停止计量。这不是两个百分比的小误差，而是不同的复用能力假设。
2. **超过缓存容量的请求被跳过。**其请求服务模型要求请求的所有不同块同时驻留；超过容量时跳过请求，不更新缓存，也不进入比率分母。因此容量变小时，曲线可能比较的是不同请求集合。将容量定义为“可复用缓存预算”时，更不能沿用这一跳过规则。

来源：[计量定义](https://github.com/cacheMon/PrefixSim/blob/160d5f81724dd9ec28b10d6abb64615e6adbb332/doc/design.md#metrics)、[超容量定义](https://github.com/cacheMon/PrefixSim/blob/160d5f81724dd9ec28b10d6abb64615e6adbb332/doc/design.md#requests-larger-than-the-cache)、[源码](https://github.com/cacheMon/PrefixSim/blob/160d5f81724dd9ec28b10d6abb64615e6adbb332/src/simulator.cpp)。

研究判断：可借鉴算法、请求内保护和诊断方法；不能直接把默认`block_hit_ratio`当TokenScope理想／模拟命中率。其compute saving目标不纳入V5；设置uniform权重也不会自动修正断点命中和跳过请求的差异。尚未逐一审计其依赖库中的热点算法，不能宣称已完成全部策略验证。

### 3.4 NVIDIA与vLLM：驻留时长不等于TTL

NVIDIA TensorRT-LLM官方KV文档提供按token范围赋予优先级与有效时长的机制：有效期结束后回到默认优先级，**并不等于立即清除缓存**；高优先级也不等于无限容量保证。此机制适合研究“热点优先留一段时间”。本轮读取main文档并记录当时main为`ed23bdee43561581ab0c2fb31574aba1bc4c3d05`。[官方机制说明](https://github.com/NVIDIA/TensorRT-LLM/blob/main/docs/source/features/kvcache.md#retention-policy)

| 概念 | 时间结束时发生什么 | 在V5中的用途 |
| --- | --- | --- |
| 硬TTL／空闲到期 | 失效或进入清理，之后不再按原缓存命中 | 研究最大保留期限、固定TTL与滑动TTL |
| 优先级保护期限 | 回到普通优先级；空间足够时仍可能留存 | 研究热点在有限容量下得到多长时间的优先保护 |
| 活动引用保护 | 引用释放后才进入可驱逐集合 | 说明驱逐候选资格；不要求仿真GPU执行时延 |

vLLM社区也明确讨论两者差异。2026-11-25核查：GPU前缀TTL的[RFC #68536](https://github.com/vllm-project/vllm/issues/68536)与[PR #68538](https://github.com/vllm-project/vllm/pull/68538)均open，PR未合并；GPU ARC的[Issue #40268](https://github.com/vllm-project/vllm/issues/40268)也为open。它们是研究动机和实现讨论来源，不能登记成vLLM已发布支持。成熟的缓存机制、一个项目的提案、现场已经验证的收益要分开。

## 4. 本轮形成的最小仿真比较约定

这是研究对照条件，尚非冻结产品契约或开发接口。

1. **主指标：**同一计量集合内`Σ连续前缀可复用token / Σ输入token`，不平均每条请求的百分比；块命中数作诊断。沿TokenScope已核模型策略处理完整块、末token限制与MTP，不为迁就外部工具改变既有口径。
2. **容量含义：**首轮研究可复用缓存的有限逻辑预算，先用同大小块表达；换算字节时再核模型资产与每块字节数。它不自动等于整机HBM总量，也不表示已经扣除了现场并发活动KV。不得偷偷丢弃超预算长请求以改善曲线。
3. **公平比较：**请求集合、顺序、命名空间、块大小、预热区间、计量区间固定。容量或策略改变时，分母不能随之变化；若某种服务模型不可运行，应显式标记，不掩盖为更高命中。
4. **热点无未来信息：**全窗口统计可用于解释热点分布；在线驻留决策只能使用当时已见访问、已提供标签等信号。下一次访问时间只可用于明确标注的离线参照。
5. **生命周期不强求完整事件：**有请求顺序即可研究基本替换；有可靠时间戳才能给出秒级TTL／复用间隔。若缺少真实发布、引用或会话结束事件，先使用明确标注的原子请求回放假设，不虚构工具耗时或并发释放时间。
6. **时间对照：**固定起点TTL、滑动TTL、优先级保护时长分别命名；记录到期边界、读／写是否续期、容量不足时是否仍可淘汰。不能把“留得越久”预设为命中必然越高。
7. **结果解释：**同一容量换策略看命中百分点差；同一策略加容量看新增命中及边际变化。无容量限制的参照也必须标明是否保留TTL等约束，不能把不同上限混为一个“理想命中率”。

本地事实依据：[现有FullBlockStrategy](../../../../src/tokenscope/monitoring/simulation.py)先查后写、遇miss停止、限制末token并按模型MTP设置扣减；本轮只读，没有修改或复验当前产品。其他模型策略需按其已有契约分别核对，不在本轮擅自推广为相同规则。

## 5. 结论与后续研究顺序

**第一轮结论：有足够直接的开源实现支持先做命中仿真研究，不必先引入TTFT。**当前优先组合是：kvcache-blog帮助核对有限容量回放，tair-kvcache补充TTL／生命周期与容量投影，PrefixSim／libCacheSim提供热点算法检索入口，NVIDIA提供优先级驻留的真实接口语义。尚未选定产品依赖，也没有证明某一策略最适合现场流量。

下一轮仍沿T1／T2深入，先补齐“普通块LRU、叶节点LRU、逆序更新LRU”的适用条件与同口径差异，再研究热点的可用信号及生命周期时间定义。热点策略只挑少量有代表性的基线作深入比较；随后研究TTL／保护期限与容量的联合关系。

研究完成到足以说明机制、数据需要、适用场景和反例后，再讨论同事如何看结论、比较候选、理解不确定性，并制作独立DEMO。当前没有发起现场采集、测试、安装、编码、前端制作、跨session任务或Git发布；与产品优化副本、V4.1交付独立。
