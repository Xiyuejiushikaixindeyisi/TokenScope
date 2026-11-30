# V4副本2：MaaS架构研究与先行试点

2026-11-15用户授权的独立研究副线。实际fork ID `01a1de7c-a6fd-7043-baa7-987f03d5af3c`，应用标题“TokenScope V4 MaaS架构与试点”。本人环境`CODEX_SESSION_ID`与`CODEX_THREAD_ID`均为上述ID，与共享登记一致；11-16本轮自核一致。**用户最新明确由本线制作“场景路由—MaaS架构”独立HTML；R1已形成，待主会话审核、整合两线HTML并正式提交。** 风格按四象限HTML保持简洁、直观、有证据，用户明确无需沿用华为风。实验收口，不再安排实验或把补齐严格对照／故障取证作为汇报门槛。现有V3 HTML、流量线HTML、PPT与产品页面不改。按[启动prompt](../sessions/START_MAAS_20261115.md)接收任务；[协作／所有权](../SESSION_COLLABORATION_20261115.md) · [本人记忆](../../../../memory/tasks/product-v4-maas.md)。

**首选交付：[场景路由与MaaS架构演进HTML](SCENARIO_ROUTING_MAAS_ARCHITECTURE.html) · [HANDOFF](HANDOFF.md)。** [Markdown内容底稿](SCENARIO_ROUTING_LEADERSHIP_BRIEF_20261116.md)保持可追溯。业务差异→现网约束→Token/s参照与两小时实测→InferX／DeepSeek／Mooncake对照→方向与节点；关键数字与故障直接呈现，算式和三张内嵌SVG按需展开。主文与图件单文件离线可读，原证据链接依赖项目目录、外部出处需联网。

**本地文档验证：[记录](validation/html-r1/validation.json) · [脚本](validation/check_html_r1.cjs)。** 1440／1024／768／390宽度无页面横向溢出，锚点不被导航遮挡；页签／键盘、证据展开、打印全内容、内嵌图件、项目链接已核对；同目录截图为视觉核对材料。末段85服务错误与正面结果同节呈现，不称相似压力下TTFT已量化改善或KV／XPYD已通过。独立研究HTML的制作授权不等于未来网关设计或产品页面实施批准；共享入口由主会话按HANDOFF更新。

阶段A实验收口：DeepSeek-V4-Flash-0731的`com.huawei.ucd.uiplus.wa`、`com.huawei.cloud.ioc.global`已完成P3-5单轮重放并回传。用户不再开展新实验或执行prompt，保留实测结果、问题和解释边界供汇报；旧重跑／补分析建议不作为当前推进任务。

当前重点：主会话审核本次材料能否纳入V4，与流量线三阶段业务治理衔接。未来架构粗评、物理资源池与实现仍按用户后续讨论推进；Tokenization／编码复用pending。本次没有向其他会话发送消息。

**汇报口径新增：** P2§2.7–2.9各非空UUID的PT/CT总量按固定3,600秒折算，历史DeepSeek单MA输入约0.62–2.60K（32K）、5.44–5.61K（64K）、4.36–11.23K（128K）Token/s；输出约29–128、84–85、46–138 Token/s。P3-5成功集合输入／7,200秒约13.31K Token/s，输出含收尾约109 Token/s，实际命中79.18%、TTFT P50/P90 3.092/5.390秒。这是历史观测量级参照，非等算力／等压力或TTFT改善百分比。四象限短低组占请求82.89%，但不等于chat bot占比；样本含分类、提取与Agent步骤。推荐论点为“服务需求不同，需要让场景和关键步骤参与缓存与调度策略”，不宣称chat与agent混放必然两者变差。详细计算及材料组织见[最新记忆](../../../../memory/tasks/product-v4-maas.md)。

主资料：[三架构研究](../INFERX_DEEPSEEK_MOONCAKE_ARCHITECTURE_COMPARISON_20261114.md)、[P2核对与试点输入](../HUAWEI_P2_REVIEW_AND_PILOT_INPUTS_20261115.md)、[现网流量研究](../PRODUCTION_TRAFFIC_STUDY_20261114.md)、[完整证据路由](../V4_REVIEW_PACKAGE_20261115.md)。两份正文高优先级、P2为次高优先级先行试点，层级与执行顺序分开。

**最新回传：[P3-5两小时重放](../../../huawei/HUAWEI_V4_P3_5_TWO_HOUR_REPLAY_RESULTS.md)**。2,911全发、2,814完成、12上下文拒绝、85服务错误；成功集合命中79.18%，客户端TTFT P50/P90为3.092/5.390秒。正常请求未缓存输入U与TTFT关联较强，证明缓存可复用但尚未证明比原MaaS更快。末5分钟派发104条有85服务失败，不能从成功子集排除KV或并发问题。报告把所有终态算作完成速率、将XPYD问题答成A/B业务比较；详细核对见[本线记忆](../../../../memory/tasks/product-v4-maas.md)，主稿保留影响结论的边界。原报告不改，不采纳为新实验／长请求并发闸指令。

历史审阅：[首轮结果与Debug建议](PILOT_RESULTS.md)，对应[华为P3-3早停回传](../../../huawei/HUAWEI_V4_P3_3_BLACKBOX_REPLAY_RESULTS.md)。原[prompt-3-3](HUAWEI_PROMPT_3_3_BLACKBOX_REPLAY_20261115.md)保留为历史执行依据，不构成自动重跑授权。本副本未连接接口、未执行重放。[方案与讨论记录](PILOT_DESIGN.md)保留前序过程，旧门槛不作执行依据。黑盒前提保持，不重新要求后台配置可读。

前序回传：[P3-4客户端修复与诊断](../../../huawei/HUAWEI_V4_P3_4_CLIENT_REPAIR_AND_DIAGNOSIS.md)；[prompt-3-4](HUAWEI_PROMPT_3_4_CLIENT_REPAIR_AND_DIAGNOSIS_20261116.md)保留。报告25项验收通过及2次诊断，错误正文可采集，L100预算超限有直接证据；v2原c2存在漏查成功终态的问题。P3-5报告现场已修复并自检126/126后接续运行，c2只计数告警、不停发。32,000建议已撤回，不按输入长度丢长请求。详[设计状态](PILOT_DESIGN.md)及[本人记忆](../../../../memory/tasks/product-v4-maas.md)。

**已执行依据：[prompt-3-5：无预热两小时全程测量](HUAWEI_PROMPT_3_5_TWO_HOUR_REPLAY_20261116.md)**。用户已认可[完整方案](PILOT_DESIGN.md)，现场报告一轮已执行并回传；不构成自动再跑授权。必要背景、修复自检、原输入和输出适配、超时／停止／错误证据、指标与高压分析要求保持原文，便于审阅执行偏差。

P3-5覆盖旧预热与早停规则：上下文超限、普通400、429、5xx、网络／请求超时只记继续；不影响实验的BUG继续。仅明确鉴权、公共模型／路由错误、采集或写盘损坏等实质致命问题停新发并保留现场。c2统计正确但停发禁用；旧在途64、迟到>5秒或缺缓存字段次数不得自动中止。连接15秒／首生成180秒／读空闲120秒／单请求30分钟保持。故障严肃取证并区分客户端／网络／URL网关／后端／未知，受限输出不外推原长输出业务。

P3-3前序观测：预热前354.8秒发154、完成134、400为20（全A），measurement=0；成功集合接口Token加权命中57.18%，TTFT P50 3.733秒。原版发现错误正文丢弃、c2漏计成功、首生成deadline不完整等问题；修复进展以最新P3-4判断为准。试点仍有价值，不据当前结果判KV容量不足、已优于原MaaS或先扩容／放宽阈值。详情和证据限制见结果审阅。

已收回传：[P3-1数据准备](../../../huawei/HUAWEI_V4_P3_1_REPLAY_DATA_PREPARATION.md)与[P3-2接口探查外网自包含版](../../../huawei/HUAWEI_V4_P3_2_ENDPOINT_METRICS_PROBE_OFFLINE.md)。P3-1报告ready 2,923、held 31、正文缺失580；P3-2报告三次在线短请求成功，带include_usage的两次在finish之后返回统计，cached均0，TTFT／TPOT单位与定义未核。原[prompt-3-1](HUAWEI_PROMPT_3_1_REPLAY_DATA_PREPARATION_20261115.md)／[prompt-3-2](HUAWEI_PROMPT_3_2_ENDPOINT_METRICS_PROBE_20261115.md)保留，不自动重跑。

用户最新已定：合流按1倍历史GF时间节奏连续重放2026-10-20 UTC 07–09点，2,911条全部测量，每条至多一次，不设预热或清缓存。两小时覆盖A1,397/1,401、B1,514/1,838，共2,911/3,239；保留逐小时覆盖与缺口，结论限定可恢复子集。没有同口径历史真实TTFT／cached基线时先报告集中实测，不用理想命中冒充历史实测。

原prompt-3-3仅是历史执行依据，其中预热和失败阈值停发等已被最新用户决定覆盖，不能原样重跑。P3-5保持单请求超时、2小时发送＋最多30分钟收尾和无自动重试；本机已读新回传和内嵌分析源码，没有现场逐请求原文件，未独立重算分布或执行报告代码。

本线负责本目录、三架构／P2核对正文与本人记忆。`PILOT_RESULTS.md`保留P3-3早停审阅；P3-5已完成现场单轮执行，当前讨论结果，不将运行完成写成容量或架构收益验收通过。后续架构粗评稿与HANDOFF按实际进展交主会话。本机未修改客户端或执行修复验收／接口调用，不执行产品改造或Git提交；共享登记由主会话维护。
