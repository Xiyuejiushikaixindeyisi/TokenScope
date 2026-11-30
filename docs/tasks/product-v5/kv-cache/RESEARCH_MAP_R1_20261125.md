# KV cache复用：研究地图与首轮证据 R1

> 同日最新修订：V5本线仅第一梯队KV cache命中仿真，排除TTFT／性能时延模型及第二梯队路由／亲和／跨实例／分层读取。当前读[首轮源码调研](TIER1_SIMULATION_RESEARCH_20261125.md)及[排序R2](RESEARCH_PRIORITY_R2_20261125.md)，研究之后才进入产品设计／DEMO和开发方案。本页较宽范围与优先级表述保留为历史，资料台账仍可追溯。

日期：2026-11-25。负责人：01a20bb8-e535-7770-885d-3464ee46da75。当前为产品研究与讨论，未选定技术栈、实现仿真器或验证现场效果。配套：[诊断与仿真讨论稿](DIAGNOSIS_AND_SIMULATION_R1_20261125.md)。

## 1. 本轮用户决定

- TokenScope同时服务两类对象：用户侧改进JSON请求内容与组织方式；同事侧改进推理基础设施的KV cache复用。
- 场景先按Agentic Infra（长上下文、多轮、工具等待等）与Chatbot／信息提取（短输入、低命中等）讨论。这些是代表性画像，不是互斥的业务分类或自动归因条件。
- L1＝HBM，L2＝DRAM，L3＝SSD。层级的共享范围、容量、连接关系和读写路径尚未确定。
- 本阶段优先提高真实命中率，性能收益后续验证。时延、搬运和容量代价仍应记录，不将命中改善直接换算为加速。
- TP／DP／EP／PP部署优化V5暂不实现；用户已有κ^safe建模可只读参考。

## 2. 按重要性、难度和关联性组织研究

以下是研究顺序与依赖，不是已批准的开发排期。难度指形成可靠产品判断所需的证据和模型复杂度。

| 顺序 | 问题 | 重要性／难度 | 关联与依赖 | 应形成的产品结论 |
| --- | --- | --- | --- | --- |
| A | 三类命中率的可比性及真实命中观测 | 最高／中 | 所有诊断共同前提；复用现有编码与指标资产 | 什么情况下允许比较，什么情况下只能提示信息不足 |
| B | 路由造成的复用分散 | 高／中高 | A；请求到实例映射、共享域、历史；与缓存容量相互作用 | 当前路由相对候选路由损失了多少可复用前缀 |
| C | 热点驻留、准入与驱逐 | 高／中高 | A；复用间隔、一次性流量、会话／工具生命周期 | 哪些前缀值得留、留多久、应放在哪层 |
| D | HBM／DRAM／SSD容量与分配 | 高／高 | C与容量—命中曲线；状态大小、活动KV占用、搬运 | 在约束下达到目标命中需要多大容量，哪层扩容有增量价值 |
| E | KV量化与压缩 | 中高／高 | D；模型、引擎、内核、精度及质量证据 | 是否通过减少每块字节数缓解容量压力；不能从“无热点”直接推出 |
| F | 命中相近后的部署优化 | 后续／高 | 用户κ^safe模型及真实性能校准 | V5仅记录转交条件和已有参考，不实施并行部署优化 |

```mermaid
flowchart LR
    A[可比请求与命中口径] --> B[路由与共享域]
    A --> C[复用间隔与生命周期]
    C --> D[驻留 准入 驱逐]
    B --> E[HBM DRAM SSD容量曲线]
    D --> E
    E --> Q[量化与压缩候选]
    B --> R[同事建议与仿真对照]
    D --> R
    E --> R
    Q --> R
    R --> V[后续真实命中验证]
    V --> P[后续性能验证]
```

建议B与C并行研究，用同一套口径与回放假设比较；D消费其结果。不能先决定固定L1:L2:L3比例，再寻找支持它的材料。

## 3. 引擎、平台与MaaS首轮地图

本表区分官方描述、开源接口和真实可部署能力。访问main／develop／latest文档不代表现场版本已具备该能力。用户提到的Motor本轮按MindIE-Motor定位；InferX暂按阿里云PAI InferX研究，其他同名项目不混入。

| 对象与本轮来源 | 已核内容 | 对TokenScope的启发／待核 |
| --- | --- | --- |
| [vLLM APC](https://docs.vllm.ai/en/stable/features/automatic_prefix_caching/) | 前缀复用减少重复prefill；不据此推导decode加速 | 引擎版本、缓存块、模型状态与统计计数是共同口径的一部分 |
| [vLLM-Ascend AscendStore](https://github.com/vllm-project/vllm-ascend/blob/main/docs/source/user_guide/feature_guide/kv_cache_pool_ascend_store.md) | 官方main指南包含Mooncake／Memcache／Yuanrong池化后端、跨实例复用与后端限制；文档还要求某些布局更新更换缓存命名空间 | 适配要逐模型、布局、硬件和后端核验。华为V100现场不能套用Ascend支持结论；PD传输与跨请求复用需分开记 |
| [llm-d路由](https://llm-d.ai/docs/architecture/kv-management/prefix-cache-aware-routing) | 提供前缀感知路由；精确模式依赖token化与KV事件等条件 | 记录路由器“认为有缓存”与引擎“真正成功复用”的差异；比较亲和与负载 |
| [MindIE-Motor Yuanrong后端](https://mindie-motor.readthedocs.io/zh-cn/latest/user_guide/features/inference_scheduling/kv_cache_store/yuanrong/) | 池化缓存可优先本地访问，缓存事件供kv-conductor计算亲和度 | 研究节点亲和、共享池、缓存事件的联动；不是把Motor视为单纯推理内核插件 |
| [openJiuwen／JiuwenSwarm配置](https://github.com/openJiuwen-ai/jiuwenswarm/blob/develop/docs/en/Configuration.md) | 算力亲和通过agent_hint配合session生命周期，暂停卸载、恢复预取、结束释放；需要支持该能力的模型服务 | 重点研究Agent可提供的生命周期信号。不能假定标准请求或所有云模型已支持，也不因此扩大本项目JSON兼容范围 |
| [NVIDIA Dynamo Agentic文章](https://developer.nvidia.com/blog/full-stack-optimizations-for-agentic-inference-with-nvidia-dynamo/)（2026-04-17） | 介绍缓存路由、Agent提示、按区域优先级／时长保留及临时上下文释放 | 工具等待、分支结束、摘要重置应成为候选策略输入；各引擎具体能力另核 |
| [LMCache多进程观测](https://docs.lmcache.ai/mp/observability.html) | lookup命中统计有自身范围，排除vLLM GPU层，按连续前缀计量 | 外部存储lookup命中不能代替端到端真实复用；其L0/L1/L2名称需映射到本项目HBM/DRAM/SSD |
| [PAI InferX官方介绍](https://www.alibabacloud.com/help/en/pai/inferx-overview)（2026-09-09） | 描述会话亲和、前缀匹配、缓存复用与负载均衡，以及独立缓存服务 | 研究“选择哪实例”和“缓存放哪”的联合产品能力；本轮没有验证其内部算法或可复用开源实现 |
| [DeepSeek DeepInfer官方Q&A](https://github.com/deepseek-ai/DeepInfer/blob/main/doc/inference_deployment_qa.md)（工具返回修改日2026-11-03） | 说明块KV采用独立3FS存储，部分状态另存；缓存与负载均衡代码尚未完全开源。其Agent与Chatbot保留策略不同 | 一个请求可能需要多类状态共同恢复。共享存储可改变路由问题，但不消除读取、排队及一致性问题；不能把开源引擎等同完整MaaS |
| [火山ServingKit](https://docs.volcengine.com/docs/vke/servingkit-overview?lang=zh)（页面2026-10-19） | 官方概述将分布式缓存与网关、编排、观测结合，EIC提供KV缓存服务 | 进入缓存架构比较；本轮未核其内部驱逐算法或开源程度 |
| [腾讯HAI](https://cloud.tencent.com/document/product/1721/101025)（2026-09-01） | 官方产品说明包括分级共享KVCache及显存下沉，并要求实际支持范围与效果实测确认 | 作为MaaS产品能力证据，不能由此宣称具体模型、策略或收益已验证 |

DeepSeek提供了很贴合本课题的反例：其Q&A描述Chatbot有少量高价值长尾复用，因此保留时间可能比Agent更长。这支持“按复用间隔和热度分布决定策略”，不支持把其容量、天数或硬件配比移植到本项目。该文也区分可持久化块KV与模型状态，提示仅用统一bytes/token可能不足。

## 4. 仿真器与分析方法：先比较能力边界

### 4.1 kvcache-blog：重点只读核查

定位到[kvcache-ai/kvcache-blog](https://github.com/kvcache-ai/kvcache-blog)，本轮main身份为85ad63fd97899a183fda37288441bcc45f69c9c5。已读取[CLI说明](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/README.md)并定向查看[配套C++核心](https://github.com/kvcache-ai/kvcache-blog/blob/85ad63fd97899a183fda37288441bcc45f69c9c5/packages/kvcache-simulator/src/kvcache_sim/resources/kv-cache-lab-native-sim.cc)，没有安装、运行或复现实验。

- 使用请求前缀块身份、输入长度及块大小，扫容量和FIFO／LRU／optimal策略，统计连续命中前缀。
- 按文件顺序回放，timestamp不参与时间模型；默认后半请求计量，未在该测量窗前填满的容量点会被省略。两项都不能直接照搬TokenScope窗口语义。
- 输出长度不进入命中分母；生成内容只有随后出现在输入块序列时才影响复用。它不能凭此还原正在生成的KV占用与可见时刻。
- 源码optimal利用未来请求信息，只作离线参考；本轮未证明其在所有约束下是全局最优，不能推荐成在线策略。
- speedup是简化prefill上界，未计decode、传输或排队。容量曲线有借鉴价值，不能替代三层带时间仿真或现场性能证据。

### 4.2 其他优先候选

| 对象 | 本轮核查深度 | 可借鉴 | 不能直接当成什么 |
| --- | --- | --- | --- |
| [llm-d-inference-sim KV模块](https://github.com/llm-d/llm-d-inference-sim/blob/main/docs/kv-cache.md) | 官方模块文档，未运行 | 无GPU模拟缓存块、活动块保护、生命周期事件与路由对接 | 真实GPU性能模拟。token计时路径是参数模型；固定TTFT模式不会随命中改变；dtype字段本身不改变模拟行为 |
| [KVSET论文](https://arxiv.org/abs/2609.27746v1)（2026-09-23） | 摘要与方法概述，源码位置及实现尚未核 | 用LRU栈距离估计多容量命中曲线，研究如何高效求目标工作集 | 已选依赖或已证明适用于多层、共享、混合状态的工具 |
| [Preble论文](https://arxiv.org/abs/2407.00023) | 摘要／引言与方法动机 | 前缀共享与负载均衡共同考虑，支撑路由对照组设计 | 本现场路由收益证明；实现与仿真代码待专项深读 |
| [Mooncake论文](https://arxiv.org/abs/2407.00079) | 摘要与架构动机 | 以KV为中心的存算组织、过载条件、共享存储与调度 | 三层配比的普适答案；论文仿真与真实实验需要分开引用 |

### 4.3 两个需要深入的技术分支

- [KIVI](https://arxiv.org/abs/2402.02750v2)，ICML 2024：研究低比特KV量化，本轮仅核摘要与发布身份。它支持把量化作为容量／精度权衡课题，不证明“没有稳定热点时量化最好”，更不证明本项目八模型或Ascend可直接使用。
- [FlatCake v2](https://arxiv.org/abs/2610.38355v2)，2026-11-18修订：论文摘要提出DRAM与SSD平行放置，避免部分逐级迁移问题，值得对照固定三级串行路径。检索仍可能返回v1的旧数字；本轮以v2为准，不引用其收益作为TokenScope目标。尚未做全文、代码与复现评审。

## 5. PR、Issue、论坛：具体跟踪种子

状态于2026-11-25通过GitHub对象核验。open、closed、merged分开表达；closed的RFC不能自行推断已经发布。

| 来源 | 核验状态 | 值得研究的问题 |
| --- | --- | --- |
| [vLLM #65967](https://github.com/vllm-project/vllm/issues/65967) lookup-and-pin RFC | 11-05建立，11-25仍open | 路由缓存索引滞后、命中块在传输前被驱逐、部分前缀搬运；提案不是现成能力 |
| [vLLM #38474](https://github.com/vllm-project/vllm/issues/38474) Mooncake Store RFC | 03-29建立，10-29closed | 共享池与PD传输的区别、Ascend实现向上游演进；需继续核落地PR和release |
| [vLLM-Ascend #22953](https://github.com/vllm-project/vllm-ascend/pull/22953) KV池A/B命中测试 | 11-23建立，11-25open、未merge；head 83f8ebaa22a38647e78ee56ce5dba91e53d703f2 | 池化功能应验证实际命中路径，后端／模型测试矩阵不能省略 |
| [llm-d-inference-sim #923](https://github.com/llm-d/llm-d-inference-sim/pull/923) usage修正 | 11-17merged | 同一模拟缓存的命中可能在不同API usage中报告不同；计数正确性必须独立核验 |
| [JiuwenSwarm #11576](https://github.com/openJiuwen-ai/jiuwenswarm/pull/11576) 亲和配置入口 | 11-16merged | 用户声明服务支持能力与后端实际支持是两件事；生命周期协议是研究接口，不是所有请求默认具备 |
| [NVIDIA官方论坛讨论](https://forums.developer.nvidia.com/t/introducing-new-kv-cache-reuse-optimizations-in-nvidia-tensorrt-llm/320354) | 帖子及2025-07-17参与者问题已读 | 社区提出Agent常用内容保留的动机；意见不能代替效果证明 |
| [vLLM论坛：usage与hit](https://discuss.vllm.ai/t/gpu-kv-cache-usage-prefix-cache-hit-rate/1366) | 2025-08原始提问／日志已读 | 用户确实容易混淆显存占用与命中率。论坛自动机器人回复不作为实现权威来源 |

推文检索本轮未取得能支撑关键技术判断的可核原帖，未用转载或聚合摘要填充证据。后续专题继续查作者／项目官方推文，并回溯论文、PR或官方技术文档。这里是关注渠道清单，没有创建定时任务或自动化。

## 6. 后续研究产物与完成标准

下一轮优先形成两个专题：①同口径下路由对照；②热点／生命周期与容量曲线。每项记录问题、源版本、实现位置、模型／硬件条件、观测输入、策略假设、失败案例及尚缺证据。

先完成kvcache-blog与llm-d仿真语义对照，再决定复用算法、独立扩展还是只作为参考。不能因存在开源仓库就决定引入依赖。容量与量化建议必须包含“若无重复前缀，扩大容量也不会创造复用”的反例；路由建议必须包含索引滞后、实例过热或隔离域不允许共享的反例。

本轮只读本地源码、用户参考页与公开资料，产出研究文档。没有改变产品、前端、运行配置、V4.1交付或兄弟项目。
