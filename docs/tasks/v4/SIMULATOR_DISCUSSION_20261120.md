# 八模型缓存仿真演进：首次讨论

2026-11-20。用户要求阅读兄弟项目指定材料并讨论TokenScope演进；本线仅只读研究和自身记忆，不接管V4产品/开发，不改产品或已批准页面，不启动现场/构建/提交/push。以下均为讨论建议，未形成实施批准。本人Windows CODEX_THREAD_ID/CODEX_SESSION_ID均核为01a1800e-80b4-7400-a78b-a84f5b6e888d。

## 证据

- 用户材料：/home/zhangxiyue/AI_Infra/43_八个主流模型_PrefixCache匹配粒度与BlockSize.md（只读）；SHA256：a56bf591a9fcbd226de740af15fe5bfa3b6660be3e24b219e1cba574e33c0785。材料明确没有部门运行容器及设备实测，数值是固定源码和条件推导。Qwen Flash Next在材料中映射Qwen3.8-Flash-Next，现场命名仍须核实。
- TokenScope当前HEAD：40e5301f1721c9c2a7e3aa642d8395edf8d43c26。读取domain.py、monitoring/simulation.py、monitoring/ma/replay.py及B005.1冻结S0；相关源码本轮无修改。现有其他session文档dirty保留。
- 独立抽核[固定vLLM cache定义](https://github.com/vllm-project/vllm/blob/d1ad1088bc63d5320689b06ba36fc5ae0564361f/vllm/config/cache.py)：prefix_match_unit可比管理块细，且不规定状态保存频率。
- 抽核[Qwen3.8官方部署说明](https://docs.vllm.ai/projects/ascend/en/v0.30.0/tutorials/models/Qwen3.8-27B.html)：有prefix-match-unit=16用法，同时说明额外元数据、CoW、prefill切分成本；不能据此认定部门启用。
- 抽核[V4缓存定义](https://raw.githubusercontent.com/vllm-project/vllm-ascend/8bc18b3d4f59f5eea6d0f2f5d9be57e9bbc29966/vllm_ascend/models/layer/attention/layer.py)：逻辑block为storage_block_size乘压缩比；[V4.1定义](https://raw.githubusercontent.com/vllm-project/vllm-ascend/c09d3e20b9c45c80b34ae3781440d90904a44023/vllm_ascend/models/deepseek_v41/cache_config.py)直接使用原始token block并除压缩比取存储记录数。其余八模型公式本轮据用户材料讨论，未全部独立源码复核。

## 当前能力事实与缺口

当前ModelId只有GLM5.2、Qwen3.6、DeepSeekV4三种。默认块128/1536/32，单位simulation_input_tokens；effective_block_size统一乘cp_world_size。所有可执行模式进入FullBlockStrategy，按链式hash整块计量，先查后发布，MTP统一退一块。ledger无容量限制；事件按顺序逻辑回放，不模拟真实异步完成/驱逐。Qwen/DeepSeek hybrid明确not_supported，不是已实现状态恢复。

这与旧S0的“普通链式近似”一致，不能把本轮发现当作所有历史结果作废；也不能将历史近似升级宣称为真实引擎收益。DeepSeek32的单位差异应优先核证；Qwen1536只属于指定旧版布局条件。统一CP倍数、统一MTP退块不应直接扩展到八模型。

## 建议的三层口径

1. 请求可复用前缀：固定真实编码、模型/模板身份、数据范围、时序和namespace，计算共同token序列的机会。它不是额外新页面，也不替换旧“理想命中率”语义。单纯序列前缀只对相同身份和前缀型复用作比较，不给局部状态复用作无条件上界。
2. 部署约束下可恢复复用：按部署profile核hash粒度、每组逻辑跨度、checkpoint发布/保留、必要state/tail、MTP及replay。无replay完整恢复时，取公共前缀以内所有必要组共同可恢复且满足对齐的最大边界。细hash不能制造不存在的checkpoint。CP只对相应分片组生效。
3. 省算及性能：区分匹配tokens、实际恢复、分组重算、copy/load/通信及排队成本；命中率不能直接充当耗时或吞吐收益。第一阶段先准确计量并解释差异，性能曲线经现场小样本校准后再提升预测精度。

保留现有编码分片和磁盘ledger，优先共享基础算法加有限可配置策略，不复制八套引擎或维护真实KV/SSM张量。profile绑定model/revision+tokenizer/template摘要+image/engine commit+最终各组布局/dtype+并行+状态/connector策略+证据等级。Tokenizer资产复用与缓存策略复用分开。

## 模型适配重点（来源材料的条件值，不是部门默认）

- GLM5.2/5.3：普通路径128可作条件基线，仍核indexer、CP和backend。
- Qwen3.6/3.8：旧1536与新管理页896/512、匹配128/16区分；先核版本/布局/字段，不仅按型号归因；恢复依赖GDN/conv等状态。
- DeepSeekV4：压缩记录数32在所述整块路径可对应4096原始tokens；先核现场配置及联合恢复，不能只改默认数值。
- DeepSeekV4.1：B=128可直接指原始token跨度；不能再乘2，bounded replay另记成本。
- GLM5.3 Flash、Qwen Flash Next：KDA/GDN与attention、indexer及PLE等必要状态协调，优先状态规则而非一个固定块数。

用于说明粒度影响的纯算例：公共前缀4000 tokens，双方有不同且非空后缀，忽略MTP/逐组回退/replay并假定整块状态齐备，G=4096时完整命中0，G=128时3968；这不是两模型的线上性能比较或实测结果。

## 最小下一步建议（待讨论，不执行）

先每个实际部署盘点身份和初始化完成后的布局，未知项保留未知；再选择一个主要风险路径（建议DeepSeekV4单位核对）和一个混合路径（Qwen3.8 checkpoint）做少量边界探针。测G-1/G/G+1，核最终token IDs共同前缀、producer完成/发布、联合恢复/重算及结果正确性，不只看TTFT。然后在真实小样本上对照并说明误差，再决定是否全量重算；旧state/报告不覆盖。

相同原始样本和相同部署profile用于异常修改前后对照；请求修改可能改变分母，需同时给绝对重算量变化，不能仅给命中率百分点。真实命中与理想差距应先拆出编码、粒度、恢复、发布时间等解释，再讨论路由/容量，不能将残差全归路由。

华为V100运行TokenScope的离线回放不等于验证部门NPU/vLLM-Ascend的缓存行为；现场profile与校准必须来自实际推理部署或有相同身份的测试实例。已收口的MaaS实验不因本建议恢复。模型演进时旧chunk_seconds不自动继承；P90 TTFT现有参数模型继续如实标为估算，新性能应按实际部署和负载取证。

本次仅形成讨论与记忆，未做产品测试、模型推理或性能验证。

## 同日第二轮：V4.1单一块大小方案的范围澄清

用户询问能否继续按型号配置一个块，提出DeepSeekV4.1=128、Qwen3.8/FlashNext=896、GLM5.3=128、GLM5.3Flash=640。这是方案讨论，不登记为最终参数批准或编码授权。

澄清上一轮“需要演进”的表达：完整部署/状态规则不是V4.1的必经实现。V4.1可以保留单块链式近似，将B明确为原始token单位的仿真有效复用粒度，适用于给定假设下的理想命中及方案对比；只有要求贴合不同部署的实际命中/重算时，才需要进一步建模恢复规则。用户侧可以保持每模型一个默认B及覆写，不必新增复杂配置页面或完整状态引擎。

材料支持的候选条件：DeepSeekV4.1的128为该路径逻辑跨度，replay成本未计；GLM5.3普通CP=1路径128；Qwen3.8的896对应指定新版普通布局、BF16 KV/conv、FP32 state、无MTP且TP1/2/4，TP8算例512；QwenFlashNext的896对应TP4，TP2/8算例1664/512；GLM5.3Flash的640对应TP8/BF16 KV/FP32 state/无MTP，TP4/16算例1152/384。它们不是已确认部门参数。管理块候选当仿真B属于粗粒度近似，状态缺失可高估、细粒度恢复可低估，不能统称保守下界。

轻量建议：保留单B算法，记录默认值的来源/配置前提/证据等级和算法版本到结果快照，前后方案用相同B比较；用少量现场边界请求核参数即可，不以完整状态模拟为开工前置。需单独核现有MTP默认true并统一退一块、CP统一倍数；表内无MTP/CP=1推导不能不加说明套用。上述仅技术建议，不修改源码/配置/契约/页面，不启动验证/构建/提交/push。
