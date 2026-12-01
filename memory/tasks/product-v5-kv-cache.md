# KV cache技术调研与仿真设计记忆

**2026-11-30 会话切换与交接**：用户明确原 Codex 下的两条旧 V5 会话（本线前任 `01a20bb8-e535-7770-885d-3464ee46da75` 与旧产品优化副本 `01a21196-1e9b-7040-9dc2-b02d15ddd346`）均已废弃。本线现由 Antigravity 主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`（环境 `ANTIGRAVITY_CONVERSATION_ID` 实测一致，应用标题“TokenScope V5 KV 同事工作台线（主会话）”）承接，负责 **V5 KV 同事工作台线** 与统一 HTML 维护；同时按用户明确指示调用 Antigravity `ConversationService/CreateConversation` 在同项目下创建新副本 `6a13aed6-044e-4e3a-b67a-e90eff546d28`（应用标题“TokenScope V5 产品优化线（副本）”），负责 **V5 产品优化线**，已触发首轮交接自核（副本自行更新其专属 ENTRY／记忆，不并发写共享全局登记）。既有 R1 方案、已批准统一 HTML 及下述 11-25/11-26 历史记录原样保留作为基线。

2026-11-25用户确定两线独立并行，本session转为原第6项负责人。

- 当前实际ID：`c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`（2026-11-30 本人 Antigravity 环境实测一致）；历史已废弃前任 ID：`01a20bb8-e535-7770-885d-3464ee46da75`。
- 入口：[KV cache主线](../../docs/tasks/product-v5/kv-cache/ENTRY.md)。
- 任务：外网技术调研、面向同事的技术推荐设计、仿真方案设计及后续按授权推进 V5 KV 同事工作台审查与优化。优先明确场景、证据与机制，再讨论基线／策略／输入／指标和验证边界。
- 状态（2026-12-01 V5.1-B 完成并合流推送）：按用户 12-01 三项决定及 [V5.1 升级方案](../../docs/tasks/product-v5/V51_HUAWEI_AUDIT_AND_UPGRADE_PLAN_20261201.md) / [双线交接](../../docs/tasks/delivery/HANDOFF_V51_DEVELOPMENT_20261201.md) 完成第二顺位全部 **V5.1-B** 任务：① 从固定 HF revision 补齐 `GLM-5.2`、`Qwen3.6-27B`、`DeepSeek-V4.1-Flash`、`DeepSeek-V4-Flash-0731` 4 份 `config.json`（SHA256 100% 校验），在 `env/encoding-assets.lock.json` 新增独立顶层 `kv_layout_configs` 保留 V5 `asset_identity` 不变（保障 1.7 GB `encoding-cache` 零重编码复用），解锁 8/8 `KvLayoutSpec` 与 `model-layouts-1.0.0.json`（DS41 精确拆分跨层共享压缩 KV+Indexer `1,600 elems/tok` 与可选每块 SWA `2,621,440 B` FP8）；② `sources.py` 移除带 `request_input` 的 SQLite `ORDER BY` 改轻量列 Python 排序（零 `/tmp` 临时表）；③ `replay.py` 升级至 $O(R \cdot L \cdot \log C)$ + $O(1)$ `cur_high`（实测 $R=20,000, L=100, C=100,000$ 仅 `0.62s < 5s`，与朴素基准 100% 比特一致）、新增 `evicted_blocks`/`evictions_per_request`/`saturated_at_capacity` 饱和短路、修正 `split_h1_to_h2_online` H1 预热与 `replay_appid_priority` root-to-leaf 晋升；④ 容量体系升级 `32 GB – 2 TB` + 自定义 GB + $C_{\text{hot}}/C_{\text{full}}$，且对 V5（`be1951b`）sealed state（含 DS41 `unavailable` 布局与历史 `0.5–8 GB` 结果）100% 只读兼容自动升级；⑤ `selection.py:101` 修复除零并改为非离群 Medoid 选点；⑥ 接续 `6a13aed6` 第一顺位（`ad2d613`）完成全量前后端回归并推送 `origin/main`，回传打包线 `95d583b5`。
- 前序 V5 收口（2026-11-30）：全量 V5 经本机验收推送 `c290ee9`/`be1951b` 并由打包线 `95d583b5` 完成首轮华为真实数据交付。
- 当前产品优化副本ID为 `6a13aed6-044e-4e3a-b67a-e90eff546d28`（2026-11-30 创建，待副本自核；历史已废弃副本 ID：`01a21196-1e9b-7040-9dc2-b02d15ddd346`）。
- 11-25本轮按用户要求完成[副本启动prompt](../../docs/tasks/product-v5/product-optimization/START_PRODUCT_OPTIMIZATION_20261125.md)并链接入口／记忆；只做交接准备，身份与两线范围保持，无实际fork或任务发送。
- 本线维护`docs/tasks/product-v5/kv-cache/`、`docs/tasks/product-v5/frontend-demo/`与本记忆；1–5及抽样／MA分窗／固定prompt方案仍由副本负责。共同历史见[总记忆](product-v5.md)。
- 目前没有新KV仿真实现或效果验证；不接管V4.1仿真／交付，不改产品、前端、服务，不做现场试验或Git发布。下一步按入口推进专题研究和仿真设计问题定义。

## 11-25后续：KV场景研究R1

- 用户明确本线调研vLLM／vLLM-Ascend、llm-d、openJiuwen、Motor、主流MaaS及仿真器，关注论文、PR／Issue、博客／论坛／推文。Motor按MindIE-Motor定位；InferX暂按阿里云PAI InferX，其他同名项目不混入。
- 最新确认：L1＝HBM、L2＝DRAM、L3＝SSD；优先提高真实命中率，性能后续验证。层级共享拓扑和容量尚未确定。TP／DP／EP／PP优化V5暂不实现。
- 产出：[研究地图与证据R1](../../docs/tasks/product-v5/kv-cache/RESEARCH_MAP_R1_20261125.md)、[诊断与仿真讨论稿R1](../../docs/tasks/product-v5/kv-cache/DIAGNOSIS_AND_SIMULATION_R1_20261125.md)。方案未冻结。
- 本地静态核查：用户理想按appid分组；MA理想按实例分组，二者无必然大小顺序。已有paired统计仍有现场／本地分母差异。路由差距须同集合、窗口、命名空间与策略对照，不能直接用两页百分比相减归因。
- kvcache-blog已核main 85ad63fd97899a183fda37288441bcc45f69c9c5、CLI文档及C++相关逻辑：容量／前缀／策略可借鉴，忽略timestamp；后半请求计量、未填满容量点省略；optimal含未来信息。未安装／运行。llm-d仿真文档、PR及供应商官方资料已核，论文多为摘要／方法入口，不能声称完整复现。
- 推文没有取得足以支撑技术结论的可核原帖，已如实记缺口。PR状态／论文版本在研究文档登记；社区观点不当成实现或现场收益。
- 用户κ^safe目录仅只读定位index.html及相关标注，未审计完整模型／参数；不改兄弟项目。
- 下一轮优先路由对照、热点／生命周期与容量曲线；真实cached_tokens层级范围、同源请求配对、DRAM／SSD共享方式和session／turn／事件可用性待核。不将信息缺口变成V4.1追加验收条件。

## 11-25再修订及澄清：六项同属第一梯队，研究先行

- 用户纠正推进顺序：先按难度排研究任务，利用业界已有经验；之后考虑同事侧产品设计和前端DEMO，最后开发方案。R2覆盖上节R1的“路由优先”和先做联合诊断的安排。
- 用户澄清六项全部属于第一梯队：有限容量驱逐、热点、驻留、生命周期、驱逐策略×容量×命中、驻留策略／时间×容量×命中。T1—T6仅保留为梯队内部建议顺序，不能解释成六个梯队或仅前两项优先。
- 路由、会话亲和、跨实例复用、分层读取明确属于难度更高的第二梯队。已将生命周期从分层管理中拆出；第一梯队机制研究不附带第二梯队系统协同实现。
- T1／T2仍可作为第一梯队起步专题，随后覆盖其余四项。第一梯队结论收敛即可讨论产品设计与DEMO，无需等待第二梯队完成。
- 现场口径缺口不阻止公开机制研究。量化及多模型适配梯队暂未确定；TP／DP／EP／PP优化V5暂不实现。
- 已更新ENTRY，R1研究和诊断稿加后续修订标记；未制作DEMO、设计实现接口、安装运行仿真或修改产品。下一步交T1／T2研究结论，之后再收敛展示需求。

## 11-25最新：V5仅第一梯队命中仿真，首轮源码调研已完成

- 用户明确排除TTFT，避免提高TokenScope复杂度。时间戳只用于TTL、复用间隔、驻留期限和生命周期，不模拟执行／传输时延。此前“性能后续验证”不能解释成V5仍需记录或预测性能。
- 六项内部排序：T1有限容量驱逐→T2容量命中关系→T3热点→T6生命周期→T4驻留→T5时间容量联合关系。T6专题前移以先定义时间／状态；基本在用块保护仍随T1。六项同一梯队，不代表六个版本。
- kvcache-blog固定85ad63f：核Python策略／解析／执行计划／结果组装。LRU／optimal为叶节点驱逐，FIFO规则不同；默认后半计量且省略未填满及更大容量；分母按hash对应token累计，完整块hash输入可能漏尾token；不采用其加速换算。
- 新增tair-kvcache固定d68fa5a：读Optimizer文档、TTL／生命周期／LiteHit源码。TTL＋LRU容量兜底、是否读续期、观察窗口存活截断均可借鉴；LiteHit按前缀和逆序LRU生成多容量投影。不同入口的到期边界有差异，未运行对照。
- 新增PrefixSim固定160d5f8：核算法入口、设计计量和serve源码。会计断点后驻留块、跳过超容量请求，不能直接作为TokenScope连续前缀命中率；可作热点策略检索入口，未逐一审计libCacheSim算法。
- NVIDIA驻留duration为优先级有效期，期满恢复普通优先级，不等于硬TTL。vLLM #68536／PR #68538和ARC #40268于11-25仍open，PR未合并，不标已发布能力。
- 产出：[第一梯队仿真调研](../../docs/tasks/product-v5/kv-cache/TIER1_SIMULATION_RESEARCH_20261125.md)。只做文档与静态核查，未安装／运行／开发／制作DEMO；未改产品或副本任务，未给V4.1增加条件。下一步深化T1／T2的LRU语义及容量方法，再进入热点与生命周期研究。

## 11-25用户认可顺序后的持续研究：已达到展示讨论条件

- 用户要求继续调研至信息足够后停止；产品设计与前端DEMO必须先给业界方案，并与用户讨论展示。本轮已完成六项研究收口，不再按上节“下一步继续研究”无限扩展。
- 新核vLLM eabbade／SGLang 173f27f：引用释放顺序、叶节点候选与块／节点粒度影响LRU语义；SGLang LFU／SLRU／priority已有代码，但计数和保护配额不能只按算法名称推定。
- 新核AIBrix ae040c2的S3-FIFO：小队列／主队列／ghost、有限热度计数；ghost返回miss，没有KV数据。其框架使用CPU缓存，不按L1名称映射成现场HBM。libCacheSim 4b66d97的2Q／S3-FIFO及分析模块已读关键路径；2Q原论文算法部分已读，完整2Q与“第二次命中就晋级”不同。
- KVSET论文方法／评估／目标口径及公开代码7aaa225已核。逐page边读边更新不同于Tair请求快照＋逆序提交；全请求覆盖分位数不能替代总体token命中。论文现场数值不迁移到TokenScope。
- 生命周期已区分活跃跨度、复用间隔、策略驻留和闲置驻留；窗口末仍存活是截断观察。统一滑动TTL在特定纯LRU模型下不应预设比无TTL提高hit；选择性保护与准入另行比较，推论条件在研究结论中说明。
- vLLM保留优先级PR #38514及RFC #37003核查仍open；Ascend已合并#17480是token检查点retention_interval传参，不是秒级TTL。论坛RunLLM自动回复不作为能力／根因证据。
- 业界展示已核KVCache.AI页面／HTML／图表JS、Tair容量／热点／生命周期绘图、libCacheSim负载图、KVSET表格、S3-FIFO作者逐步演示。只读资料与源码，未安装运行或浏览器交互复验。
- 交付：[研究结论](../../docs/tasks/product-v5/kv-cache/TIER1_RESEARCH_CONCLUSIONS_20261125.md)、[业界展示方案](../../docs/tasks/product-v5/kv-cache/INDUSTRY_PRESENTATION_OPTIONS_20261125.md)。建议容量策略比较主线、热点生命周期解释、教学按需，但未由用户确认。停止在展示讨论入口，未制作DEMO、选依赖、写开发方案或改产品；V4.1与副本保持独立。

## 11-25最新：MA同事工作台三页，分析优先、不预热

- 用户提出用MA十字段做技术推荐，随机选实例；只在同规格流量有明显离群时追加异常UUID，没有明显异常就不追加，不强制Top-K。建议每个待研究同规格组一个，先复用／轻量聚合全UUID摘要，再对选中实例完整窗口序列深入分析，不逐请求随机抽样。
- 用户明确技术分析不需要预热。当前建议空缓存起点、全窗口计量；无额外预热文件或丢弃前半段。现场hit可能包括窗口前缓存，与冷起点仿真分开；不改V4.1既有MA逻辑，不转成副本依赖。
- 用户重视数据分析，提出独立数据／驱逐／驻留三页，覆盖此前“容量比较为主”建议。热点与原文、观测活跃跨度、复用间隔CDF在第一页；第二页x容量／y hit／策略图例；第三页建议先固定驱逐规则，以TTL时长为图例，复杂驻留策略后续。
- 已核原MA画像的同规格多数相近及单例；证据只有单小时，不能声称已验证TTFT／TPOT一致。现有hash_id不是KV块列表；request_input＋已有编码可构建前缀并关联内容，但物理创建／驱逐与输出占用事件缺失，不伪装成真实生命周期。
- 新增读《KVCache Cache in the Wild》v1第3.4／3.5节、图12／19方法文本，复核KVCache.AI与Tair固定版本。产出[三页讨论稿](../../docs/tasks/product-v5/kv-cache/MA_WORKBENCH_SCOPE_AND_PAGES_20261125.md)，更新入口及共享本人状态。未运行分析、制作DEMO、开发、改服务或Git。

## 11-25最新：用户授权自行确定信息层级，直接制作DEMO

- 用户认为已提供足够信息，要求设计师自行总结每页信息及业界参考；用户负责看DEMO决定增删图表／数据。不再以纯文字讨论或再次确认作为制作前置。
- 已交三页DEMO R1：数据分析（热点原文、JSON节选、趋势、复用／活跃跨度CDF）；驱逐（LRU／FIFO／LFU候选容量曲线）；驻留（固定LRU＋滑动TTL曲线）。业界参考折叠在各页末尾。
- 默认无异常UUID追加；无预热／空起点／全窗口；容量用KV token预算。全部数字／曲线／内容为人工示意，不是现场或算法验证。
- Node语法／比率检查与Chrome实际渲染、热点／容量／TTL联动检查通过。附带离线检查器连空片段都报空错误，已如实记录，未把它计为通过。入口、预览、证据见[DEMO README](../../docs/tasks/product-v5/kv-cache/demo-r1/README.md)。
- 未改正式前后端、运行实际MA分析、启停TokenScope服务、发布Git或干预副本／V4.1。接下来按用户对DEMO反馈修改展示；开发方案尚未启动。

## 11-25再修订：拒绝内嵌R1，按已验收前端重做独立HTML

- 用户明确“应该做成HTML”，并指出R1整体布局／视觉／交互都偏离预期；指定http://127.0.0.1:18766/作为已验收参考。先实际访问再修改，不能只根据旧CSS或聊天历史推定。
- 已查看基准用户监控和运行／请求弹窗。MA入口被该评审页拦截，详情当时读取失败，只按实际看到的公共布局与模式复用，不声称验证了成功MA页面或请求数据。
- [R2](../../docs/tasks/product-v5/kv-cache/demo-r2/README.md)复用实际加载的CSS并固化本线副本；208px深色导航、原顶栏／筛选／状态／指标卡、两CDF、热点明细表＋原文弹窗，大图策略页。单文件index.html内嵌全部资源，无宿主依赖、无外部运行库。
- 离线Chrome三页／热点／图例／容量／TTL／数值表／悬浮／导出检查通过，无脚本错误／网络请求，390px无横向溢出。只增加独立DEMO与证据，无产品修改。
- 本轮仅本线静态预览http://127.0.0.1:65345/，exec session 11356，供用户评审；open_in_codex返回queued，不能声称用户已经看到。file协议不受该浏览器面板支持，独立HTML仍可本地浏览器双击打开。未改或停止18766及产品服务，未接管副本。

## 11-26：完整V5单文件、GB／精度与旧稿归档

- 本人SESSION／THREAD实测仍为01a20bb8-e535-7770-885d-3464ee46da75。用户明确把完整V5 HTML整合交给本线，并要求完成后通知优化副本、更新记忆、归档旧DEMO，之后开发只参考最终版。
- 使用用户提供的优化`static-html/index.html`为底稿，保留已确认主体DOM／样式／16组样例和1–5交互，加入KV三页，合并导航，无iframe或外部运行依赖。最终文件约1.87MB；旧评审切换栏移除，长低提示样例保留于侧栏。原MA／异常入口延续输入稿的说明，未假装补齐其完整页面；L4/L5正式页沿用V4.1。
- 容量统一GB（10⁹字节），四精度作为共享超参数，切精度不改变所选GB。使用标明的GQA示例32层×8KV头×128维、64Token块；FP16每Token131072B，FP8/INT8为65536B，INT4为32768B。32GB分别244096／488256／488256／976512Token。MLA/混合/索引器/MTP需单独核模型配置；净载荷不冒充单卡或整机总显存，无量化质量/性能结论。
- 定向复核KVCache.AI Lab固定版本，Lab本身用GiB，计算器区分GB／GiB和模型布局；依据与边界见最终目录`CAPACITY_AND_PRECISION_20261126.md`。示意曲线只展示容量关系，不是仿真结果。
- 44项Chrome检查通过，单文件仅一次加载、0脚本错误，原优化流程／GB四精度／TTL／热点／五页导航／390px无文档横溢出；已看桌面与窄屏截图。检查限静态原型，不替代产品验收。
- 两线R1/R2共82文件、10,677,255字节，逐文件SHA一致后归档到`achieve/2026-11-26/v5-demo-consolidation`；manifest保留路径与摘要。旧目录只留跳转，不再维护。最终builder从归档原稿复现，不依赖旧活动路径。
- 已按用户授权向优化副本发送完整交接；明确其全量回传依赖和阶段不变，其自身ENTRY／记忆由其维护。共享CURRENT／SESSIONS本人行／V5总入口已统一。
- 仅停止本人旧静态预览11356并在相同65345端口启动最终稿，当前exec session60348；HTTP200，open_in_codex返回queued。保留供用户看稿。未停止18766进程，旧HTML入口按归档决定改为转最终稿；未改正式产品/仿真/数据/镜像或Git发布。

## 11-26后续：最终DEMO审核通过，转实现可行性与热点驻留研究

- 用户明确“前端DEMO审核通过”，要求开始实现难度、开源实现及业界研究。已在最终README／本线及总ENTRY／CURRENT／本人SESSIONS登记；HTML原字节SHA仍为1f8294e342842f3971a742657114f3f48a121aec78255692a31b1f7f40aedf09，不重复申请原展示审批。
- 用户明确驻留不止TTL：先完成KV数据分析，结合主流MaaS机制与华为真实热点／生命周期再选择期限。新增[实现研究R1](../../docs/tasks/product-v5/kv-cache/IMPLEMENTATION_RESEARCH_R1_20261126.md)、[驻留专题](../../docs/tasks/product-v5/kv-cache/RETENTION_STRATEGY_RESEARCH_20261126.md)、[华为pending任务](../../docs/tasks/product-v5/kv-cache/HUAWEI_KV_PROBE_PENDING_20261126.md)。probe高重要性，但未执行／发送；不阻塞公开研究和无TTL基线。
- 重新静态核查用户指定Tair d68fa5a、Lab85ad63f；新增深入模板前缀tracker和构建依赖审查。建议复用统计方法与算法模块，不直接把C++服务／RPC／在线订阅引入TokenScope。实际安装／构建／仿真均未开展。
- 新确认Lab Python路径仅设warmup_fraction=0会在首请求触发underfilled，结果组装省略容量点；需适配冷起点逻辑，不能称开箱即用。自带无LFU；完整输入分母、GB/GiB、叶节点候选与尾块计量也需统一。
- 只读本地MA replay与simulation：可复用编码、TokenShard、前缀身份和模型计量，旧MA有pre/now预热；新KV分析应独立完整单窗而不改旧结果。PrefixLedger尚无有限容量、频次和生命周期元数据。复杂度应按块访问A／唯一块U评估，不只看请求数。
- 驻留研究顺序：基础无TTL对照→S3-FIFO／分段热点保护→优先级＋期限→数据支持的TTL扫描；负载相关概率策略后置。研究池不等于首版全实现；未来信息只作离线解释，不倒灌在线热点决策。
- 主流来源核对：百炼显式5分钟读续期／隐式无固定期限；火山待下线Context API续期与Responses固定到期不同；DeepSeek best effort数小时至数天非固定TTL；Anthropic5分钟／1小时从读写请求起点计时；NVIDIA期限到期降回普通优先级，博客与当前文档的起点／刷新描述存在差别，复刻目标版本前待核更新路径。服务TTL不等于HBM物理驻留。
- vLLM TTL PR68538、优先级PR38514于11-26 API复核均open未合并，RFC64150／ARC40268仍open。腾讯官方底层热点机制本轮证据不足；InferX调度前缀索引LRU不当KV载荷淘汰证据。
- [源码身份审计](../../docs/tasks/product-v5/kv-cache/PUBLIC_SOURCE_AUDIT_20261126.json)记录15个固定源码文件SHA、4个GitHub状态、官方链接及本地只读文件身份。未引入第三方代码依赖，env锁文件未改；未改产品、DEMO、服务、V4.1／副本文件，未Git发布或跨会话发送新任务。

## 11-26下一步判断：具备进入开发方案设计的条件

- 用户询问下一步应设计开发方案、调整HTML还是继续调研。本轮核对审批与研究报告后建议：以开发方案R1为主，针对未决语义补充定向研究，暂不调整已通过HTML；此处记录设计师建议，不将用户询问登记成正式编码或现场启动授权。
- 方案先具体化数据分析和基础驱逐：输入／模型／时间／缓存域契约，前缀事实与热点原文定位，CDF口径，LRU／FIFO／LFU与容量比较，真实模型GB／精度映射，存储／内存预算、结果接口、验证及开发批次。
- 驻留现在可设计策略扩展方式、共用容量／结果契约；S3-FIFO与优先级保护的适配、具体候选和默认时间继续研究，最终期限依赖华为数据分析。现场pending只阻止现场参数定标，不阻止基础方案。
- 原数据／驱逐页无需重做。驻留页待候选收敛后，只补策略选择、保护期限及说明等必要增量，再审该增量；不以DEMO当前只有TTL限制后端结构，也不提前承诺全部算法。

## 11-26开发方案R1已产出

- 用户明确要求成稿，已写[开发方案R1](../../docs/tasks/product-v5/kv-cache/DEVELOPMENT_PLAN_R1_20261126.md)，包括来源／前缀事实／指标／基础策略／GB布局／驻留扩展／作业与API／前端／资源／验证／批次。它是可供独立技术审查的设计草案，未登记成正式产品编码授权。
- 本轮定向核查含两项临时只读专项：MA来源和数据契约；模型容量与页面接入。均未改文件或登记父session身份，未创建用户侧新chat、唤醒责任会话或改其任务。27个本地代码／配置／HTML文件摘要记录于[设计证据](../../docs/tasks/product-v5/kv-cache/DEVELOPMENT_PLAN_R1_EVIDENCE_20261126.json)。
- 关键新事实：旧MA不按hash_id去重；request_time定窗口成员、handle_ns定回放顺序；旧ideal_hit可能因预热冲突为空但token仍可复用。新任务用now或单份MA文件，绝不要求第二份预热输入，不改旧MA Submit。
- 冻结来源settings优先于当前默认；ModelSettings兼容载荷MTP默认true，新state明确false。八模型full_block／chained命中能力不代表通用GQA布局；GLM5.3为MLA/DSA类配置，Qwen3.8等含混合状态。数据分析与GB能力解耦，布局缺失明确unavailable，不套示例公式。
- 拟议prefix_leaf_atomic_v1统一LRU／FIFO／LFU的候选资格和读写顺序；超容量请求保留全分母，热点贡献逐理想命中块计量而非次数乘长度。需要B0审查后冻结，不声称精确复刻现场引擎。
- 作业复用现有Dispatcher但另设计检查点工作单元，指出当前只有整任务轮转；资源限制、巨型单条请求、精确CDF磁盘处理和只读GET都进入验收。未承诺尚未实测的内存或耗时。
- 批次B0技术审查／KV-S0→B1来源事实→B2数据页→B3驱逐容量→P1华为pending→B4驻留→B5联合验收；P1不阻塞B1—B3。原数据／驱逐布局保持，新增任务操作／缺失状态和驻留控件只审必要增量。
- 更新本线／总入口及CURRENT／本人SESSIONS，未改副本文件、产品代码、HTML、服务、state、交付或Git。
