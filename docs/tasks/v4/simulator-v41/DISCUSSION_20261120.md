# V4.1 单块近似：首轮独立判断

2026-11-20；讨论稿，非参数批准或实施计划。角色、实际ID、阶段及边界见[ENTRY](ENTRY.md)。

## 1. 当前判断

**建议 V4.1 继续采用每模型一个可配置 B 的整块链式近似。**其价值在于用可追溯、可校准的输入粒度，改善给定假设下的理想命中、未复用输入Token量和异常修改对比。完整缓存组/SSM/KV状态恢复模拟不作为本版前置。

这次能先改善参数和解释的一致性；尚无实际部署对照，不能声称已证明数值更接近现场。B不应被定义成模型永久常数，也不统一等于引擎管理页或最细hash单位。细粒度恢复可能使单块近似低估，状态缺失、发布延迟或驱逐可能使其高估，不能统一称为保守下界。

三个旧型号不删除；历史结果保留原身份并按原链式契约解释。新旧结果的差异可能来自B、MTP/末尾规则、编码、模型身份或样本边界，不能全归因于模型进步或用户修改。

## 2. 本轮证据与核查范围

已按顺序阅读 AGENTS、CURRENT、SESSIONS、docs/README 及前轮讨论全文，包含第二轮范围澄清。当前工作树 HEAD 为 `40e5301f1721c9c2a7e3aa642d8395edf8d43c26`；指定源码、锁文件、模型入口、S0无工作树差异。其他会话已有文档修改保留。本轮不以HEAD代表现场交付包身份。

核心材料为只读兄弟项目 `/home/zhangxiyue/AI_Infra/43_八个主流模型_PrefixCache匹配粒度与BlockSize.md`，SHA256：`a56bf591a9fcbd226de740af15fe5bfa3b6660be3e24b219e1cba574e33c0785`。已读取全篇；其来源是固定源码、配置和条件推导，不是部门现场实测。

| 当前工作树事实 | 定向依据 |
| --- | --- |
| ModelId仅GLM-5.2、Qwen3.6-27B、DeepSeek-V4-Flash-0731；默认B为128/1536/32，单位simulation_input_tokens | `src/tokenscope/domain.py:9,98` |
| `effective_block_size=block_size*cp_world_size`；CP默认1，MTP默认true | `domain.py:24,47` |
| 所有可执行缓存模式进入FullBlockStrategy；Qwen/DeepSeek hybrid仍拒绝执行 | `domain.py:83`；`monitoring/simulation.py:101` |
| 链式hash以模型、资产、appid/作用域、有效B为namespace；完整前缀逐块连续命中，查完再发布本请求完整块 | `monitoring/simulation.py:60–87` |
| 磁盘ledger无容量/驱逐模型；顺序逻辑事件不表示实际异步完成和状态发布时间 | `monitoring/simulation.py:34,137` |
| 普通回放按appid/time/source index；MA按实例独立ledger，pre后now，再按handle时间/index，调用同一make_strategy | `monitoring/ma/replay.py:113–126` |
| 异常分析旧路径和V3窗口前后都复用统一策略和统一编码，不需另造收益算法 | `analysis_common/evaluation.py:64–86`；`evaluation_v3.py:126,194,218`；`encoding.py` |
| P90反算是给定chunk/wait假设的独立参考计算，不是引擎性能模拟，也非总命中率验收阈值 | `user_monitoring/estimator.py` |
| S0本来明确Qwen/V4普通链式近似，设置变更不改变历史快照 | `docs/tasks/monitoring/batches/B005.1/S0_CONTRACT.md` |

独立追溯了材料中的少量一手来源：

- [DeepSeek V4.1固定缓存定义](https://raw.githubusercontent.com/vllm-project/vllm-ascend/c09d3e20b9c45c80b34ae3781440d90904a44023/vllm_ascend/models/deepseek_v41/cache_config.py)：逻辑B直接作为block，存储记录数取B/压缩比。
- [DeepSeek V4固定attention定义](https://raw.githubusercontent.com/vllm-project/vllm-ascend/8bc18b3d4f59f5eea6d0f2f5d9be57e9bbc29966/vllm_ascend/models/layer/attention/layer.py)：所述压缩组逻辑block取storage block乘压缩比。
- [vLLM固定cache定义](https://raw.githubusercontent.com/vllm-project/vllm/d1ad1088bc63d5320689b06ba36fc5ae0564361f/vllm/config/cache.py)：prefix_match_unit只规定匹配边界，不规定状态保存频率。
- [固定新版混合对齐路径](https://raw.githubusercontent.com/vllm-project/vllm/d1ad1088bc63d5320689b06ba36fc5ae0564361f/vllm/platforms/interface.py)：普通页对齐以完整state页与attention每Token页字节比较，并有checkpoint、backend和packed分支。
- [Qwen3.8官方部署文档](https://docs.vllm.ai/projects/ascend/en/v0.30.0/tutorials/models/Qwen3.8-27B.html)：给出独立细粒度匹配参数16的用法；不能据此确认部门启用。

独立复算了材料给定字节数的Qwen 896/512、Flash Next 1664/896/512、GLM Flash 1152/640/384；这是算术核对，不是独立重建全部模型形状，也不是运行引擎验证。未全量阅读兄弟项目或上游源码。

## 3. B与统计口径

建议定义：**B是本次仿真在最终输入Token序列上的有效整块复用粒度，单位为原始输入Tokens。**“原始”指未按压缩记录折算；序列仍包含实际Chat Template和特殊Token，不是原始JSON字符数或仅用户文本。

设请求最终输入量为P，K为历史已发布前缀可连续匹配的完整块数。采用现有末尾规则时：

```text
M = min(K, floor(max(P - 1, 0) / B))
H = B * max(M - r, 0)
C = P - H
总体理想命中率 = ΣH / ΣP；ΣP=0时不可用
```

当前旧策略r=int(mtp)，B=配置block_size×cp_world_size。这里将末尾限制和MTP退块拆开，是解释源码，不是新增两套计量。

H是该近似中的可复用输入量；C可沿用现有“理想重算/计算Token”指标，但精确解释是P−H，未计入逐层replay、draft、state重建和copy。因此不能把C解释成真实引擎全部执行的Token操作数或FLOPs。DeepSeek V4.1的bounded replay也不能通过给B再乘2代替。

可支持：相同身份、相同样本/顺序/预热/namespace和规则下的前后比较、B敏感性、机会定位。不可据此证明：实际联合恢复成功、并发/驱逐下真实命中、TTFT/吞吐提升或跨模型算力收益。

## 4. 八模型默认值与覆写建议

全部数值仍是讨论候选。新版条件算例共用前提：指定版本/布局、PCP=DCP=1、无MTP/扩展状态；普通KV与conv为BF16、递推state为FP32，初始请求块128，其他对齐分支未改变结果。非Flash GLM及DeepSeek另按各自源码路径解释。

| 型号 | 本轮建议 | 适用性与待核点 |
| --- | --- | --- |
| GLM 5.2 | 保留128 | 普通CP=1路径可作为条件基线；不改变旧结果 |
| GLM 5.3 | 接受128作为条件候选 | 与材料普通路径一致；并非所有backend/CP配置的通值 |
| GLM 5.3 Flash | 接受640作为条件候选 | TP8、BF16 KV、FP32 state、无MTP；TP4/16算例1152/384，量化或状态布局变化也会改变数值 |
| DeepSeek V4 Flash | 旧32保留为历史近似；新口径优先讨论4096条件候选 | 当前代码32确实按原始输入Token计量；材料中的存储记录数32经相应组跨度换算得4096。两者不能同义。先核部署映射并做小样本敏感性，未经决定不替换默认 |
| DeepSeek V4.1 Flash | 接受128作为条件候选 | 逻辑跨度已是原始Token，不再乘压缩比；replay不在C中，须标明 |
| Qwen 3.6 27B | 保留1536作为旧布局条件默认 | Ascend-23、指定dtype、TP1/2/4；若实际换新版布局，也应重新校准，不按旧型号永久锁死1536 |
| Qwen 3.8 27B | 接受896作为管理块近似候选 | 指定新版布局TP1/2/4；TP8为512。部门转述128可能是匹配单位，896不保证最接近现场，优先检查细粒度恢复 |
| Qwen Flash Next | 暂按896讨论，身份待核 | 材料指Qwen3.8-Flash-Next，TP4；TP2/8为1664/512。PLE等状态的恢复未被单B表达，不能据页尺寸推定APC可用 |

建议每个模型保留一个默认B，支持一次分析的明确覆写；覆盖值、原因和来源随结果固定。无需先做TP/dtype自动求值器、复杂profile编辑器或新页面。默认的适用条件与现场实际条件分开记录，未知不能填成候选前提已经成立。

新五型号注册与编码资产准备是未来实施事项；本轮不把表格当作已支持八模型，也不修改旧锁/契约。

## 5. CP、MTP和末尾处理：建议先收紧解释

**CP：**B既然定义为最终有效粒度，便不应再无条件乘CP。最小讨论方案是在新条件基线中使用CP=1，将核实后的分片影响折入最终B；旧策略仍按原快照的block×CP解释。实际CP未知时写未知/未校准，不能由仿真CP=1推断现场CP=1。暂不实现通用PCP/DCP求解器；若无法用一个B解释部署，就保留限制。

**MTP：**材料中的896/640等是无MTP条件数值，不宜先用无MTP布局算B，再默认套用“额外退一块”声称已覆盖MTP。建议新条件基线不应用额外MTP退块，并明确这是无MTP假设；现场MTP未知或启用时标适用性未核。旧mtp=true退块可以保留为历史近似或敏感性对照，不能成为八型号通用真值。MTP也可能改变状态页和B，不能只调整H。

**末尾：**建议首版保留现有`floor((P−1)/B)`，作为明确的整块末尾近似，与MTP分开解释。它不是固定扣1个Token：P恰为kB且前缀全可复用时，会少命中整个最后块；P=kB+1时可命中kB。

例如B=896，冷请求完成后重复1792 Tokens，当前无MTP规则H=896、C=896；叠加旧MTP退块则H=0、C=1792。重复1793 Tokens则分别H=1792/896。这是由源码公式复算的算例，非本轮执行产品测试或现场推理。

最小实现可以先继续复用现有策略，在新条件基线明确传入B、CP=1和无额外MTP退块；是否改变规则本身留待讨论。只改参数要记参数修订；若改变CP/MTP/末尾语义，才必须给新算法身份并考虑旧策略重现，不能只偷偷改全局常量。

## 6. 编码资产与结果身份

当前锁文件仅三旧型号，已固定revision和文件摘要；本轮只读核验所列8个本地文件均存在且SHA256与锁一致，这不证明现场同一性或新型号兼容。`MODEL_REUSE_MATRIX.md`明确新型号资产未验证。新GLM Flash/Flash Next也没有因为本轮材料而自动获得编码兼容性。

最小核查按实际内容拆开：Tokenizer文件、special/added tokens、normalizer/pretokenizer及BOS/EOS；Template实际来源和内容、thinking/tools/generation prompt有效选项；运行适配器和库版本。当前DeepSeek走`deepseek_recipe 0.2.0 / DeepseekV4Encoding`，不是只复制一份Jinja，因此V4.1还要核recipe/协议适用性。

相同内容可共享同一不可变文件，模型来源revision和模型ID仍分开；Tokenizer相同但Template不同只共享前者。少量中文/英文、工具和适用thinking样例需比较渲染字节与完整Token IDs/摘要。有限样例相同不等于全模式等价。无需先引入通用模型插件框架。

当前资产identity包含完整模型spec，编码identity包含模型/资产/profile；不得为复用存储而去掉身份校验。旧模型结果不改名为新模型结果；每次新口径对照生成独立结果。

现有runtime已记录settings/profile、asset/encoder identity、asset revision、algorithm/code version。建议仅补足B来源/条件/证据级别、最终有效B与单位、CP/MTP/末尾处理解释，连同原始输入摘要、顺序、作用域和预热身份固化到现有结果体系。具体字段/契约升级未在本轮设计或修改。

兼容注意：`analysis_common/encoding.py`当前将来源algorithm_version与当前全局`ALGORITHM_VERSION`做相等校验。以后仅改全局版本常量会阻断旧来源继续分析；旧结果可读和旧算法可重算是两回事。若调整算法，应明确保留旧策略的分派或独立新口径回放，不能绕过该校验。

## 7. 最小验证与价值判定（提案，未执行）

**本地边界：**使用已编码、身份明确的短序列，覆盖新B=128/640/896及旧1536、V4条件4096。核心为共同前缀B−1/B/B+1，双方后缀首Token不同且非空；另外单测整段重复P=B、B+1、2B、2B+1，分清末尾与MTP。已有单位测试包含小B/32/128/1536、CP1/2、MTP开关和namespace；本轮只读测试，没有运行或新增测试。

**小样本对照：**优先选V4的32/4096单位问题及Qwen3.8的896/实际细粒度两个路径，每条选一个连续、可复现的小窗口（例如50–200请求，窗口不以收益挑选）。固定原始输入、请求顺序、预热和namespace，使用相同编码身份；只变B时固定MTP/末尾规则，调整规则时再做单变量对照。按各候选规则分别计算原始/异常修改后结果，不能旧规则算before、新规则算after。样本不足以验证的边界单列，不外推全量。

同时比较ΣP、ΣH、ΣC、ΣH/ΣP、`C_before−C_after`和命中率百分点。现有旧视图的`compute_tokens_delta`为after−before，记录符号以免把成本上升当收益。V3的positive/negative当前按命中率差标记，不代表绝对C必然同向，需同时审阅两项。

不同B的结果差值是敏感性，不是统计置信区间，也不自动构成真实上下界。只有实际部署对照误差减少、关键边界得到解释，才能说准确性提升；只有固定口径下修改后C下降，才能说仿真绝对重算量下降。收益排序如对合理B敏感，应先补证，不先升级成完整状态引擎。

**如用户安排现场，最小采集仅三组：**

1. 实际推理部署身份与关键参数：准确型号/revision、编码/Template身份、引擎commit或镜像digest、TP、PCP/DCP、KV/conv/state dtype、MTP、APC和本地/外部缓存模式。
2. 初始化后实际生效的管理block、匹配单位和可恢复边界语义；遇到歧义再展开相关缓存组，不要求首轮导出完整缓存系统。
3. 一组warm/probe边界请求：最终Token IDs摘要及共同前缀、固定实例、warm完成/发布证据、实际匹配/恢复边界、必要replay/重算范围与输出正确性；拿不到内部字段就明确“只完成参数核对”，不能用TTFT反推已经恢复。

这些证据必须来自部门实际推理部署或同配置验证实例。华为V100的TokenScope离线回放仅验证离线计算。当前不远端执行、不停服务、不重跑旧真实数据，不恢复已收口实验。若以后写取证prompt，最终只回传一份Markdown，关键配置、源码与原始证据嵌入正文，保护原数据/结果。

性能保持独立：不把命中百分点换算为时延/吞吐，新模型不继承旧chunk_seconds；P90反算未有新校准时仅能使用明确标注的用户假设或保持待配置。

## 8. 建议与待用户决定

最小方案建议为：保留统一单块链式算法和磁盘ledger；逐型号核编码身份；默认B加轻量来源/条件快照和覆写；明确新条件基线的CP/MTP/末尾规则；用边界及小样本验证，异常收益继续复用统一计算。完整状态模拟只有出现无法用参数/规则解释的具体误差时再评估。

首轮只提两个范围选择，均待用户回应，不视为实施批准：

1. 新五型号是否先以表中数值作为带适用条件的默认候选，允许覆写，再用证据校准？建议如此推进方案；无现场证据时仍标条件近似。
2. 旧DeepSeek V4的32→原始Token口径校准是否纳入V4.1？建议纳入讨论与小样本验证范围，4096暂作指定路径候选，不直接覆盖旧32或历史报告。

仍未确定：现场Flash Next准确型号；各部署TP/dtype/MTP/CP；Qwen细粒度恢复实际启用与状态可用性；新编码资产兼容性及V4.1 replay成本。本轮完成的是定向阅读、固定来源抽核、条件算术复核和现有8个资产文件摘要核对，未产生产品或现场测试结论。新增讨论/记忆的本地链接检查及工作树diff格式检查通过。
