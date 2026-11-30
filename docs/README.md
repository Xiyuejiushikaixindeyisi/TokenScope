# 文档入口

2026-11-25最新交付：[华为prompt R2正式换版与新四包](tasks/delivery/V41_B08_PROMPT_R2_SYNC_20261125.md)：备份旧135G state，停旧服务/清旧容器；新state先DS41后Q38，全量监控及全部appid有界低命中，保留新版前端。WSL/桌面校验已完成，代码/镜像不变，现场未执行。
2026-11-13：**V3已获用户验收通过，进入V4准备。** [验收决定](tasks/delivery/V3_USER_ACCEPTANCE_20261113.md) · [V4统一入口](tasks/v4/ENTRY.md)。V4核心为汇报和模型演进，Tokenizer/Chat Template复用优先核实；Token新探测器为后续候选。

恢复顺序：[AGENTS](../AGENTS.md)→[CURRENT](../memory/CURRENT.md)→[SESSIONS](../memory/SESSIONS.md)→自己的入口。两个V3角色休眠；V4产品已由用户启动首轮需求方案，其余角色按SESSIONS本人登记，不自动创建或发消息。

| 当前工作 | 首选入口 |
| --- | --- |
| V5最终HTML已审核／KV开发方案R1（11-26） | [开发方案R1](tasks/product-v5/kv-cache/DEVELOPMENT_PLAN_R1_20261126.md)已产出，待技术审查；[统一DEMO](tasks/product-v5/frontend-demo/README.md)原字节保持。华为探测pending，先分析再定期限；未编码。[本线入口](tasks/product-v5/kv-cache/ENTRY.md) |
| V5产品优化开发方案（11-26） | [开发方案R1](tasks/product-v5/product-optimization/DEVELOPMENT_PLAN_R1_20261126.md) · [全量回传核对](tasks/product-v5/product-optimization/HUAWEI_FULL_RETURN_REVIEW_20261126.md) · [本线入口](tasks/product-v5/product-optimization/ENTRY.md)；已进入方案设计，全量准确优先、允许数小时、减少重复工作。后续协议→后端→前端，尚未编码，与KV父线独立 |
| V4华为七页汇报讲稿（11-23） | [优化后与原稿标注对照](tasks/product-v4/promotion/speech-20261123/README.md)；两份Markdown已放Windows桌面，含重点、断句及逐页用时；优化后15分钟内不含演示，P7沿用户原数据口径，原HTML/PPT保持 |
| V4.1八模型本机验收（11-24） | [最终报告/交接](tasks/v4/simulator-v41/V41_LOCAL_ACCEPTANCE_AND_V5_HANDOFF_20261124.md) · [DS41全流程契约](tasks/v4/simulator-v41/DS41_FULL_FLOW_CONTRACT_20261124.md)；DS41先闭环再扩四模型，技术通过，用户人工验收待确认；候选18002；无镜像/华为验证 |
| V4六页领导汇报（11-20用户通过） | [HTML／PPT入口](tasks/product-v4/promotion/huawei-report-r3/README.md) · [15分钟Markdown演讲稿](tasks/product-v4/promotion/huawei-report-r3/speech/TOKENSCOPE_V4_SPEECH_15MIN_20261120.md)；六页PPT已获用户审批，讲稿不含现场演示，均已交Windows桌面 |
| V4三页汇报评审 | [华为风V4 R2 HTML](tasks/product-v4/promotion/huawei-report-r2/dist/index.html) · [修改与数字口径](tasks/product-v4/promotion/huawei-report-r2/README.md)；按11-19评审收紧为机会→ICSL→产品，原版及四页R1保留，待继续逐页评审 |
| V4目标、任务、启动与协作 | [统一入口](tasks/v4/ENTRY.md) · [任务](tasks/v4/SCOPE_TASKS.md) · [协作](tasks/v4/COLLABORATION.md) |
| V4主会话与两研究fork | [三会话分工／ID／启动prompt](tasks/product-v4/SESSION_COLLABORATION_20261115.md)；两副本已完成独立HTML与交接，主会话负责内容审核、汇报整合与正式提交 |
| V4长期研究与证据 | 新高优先级主入口：[流量与用户协同HTML R2](tasks/product-v4/traffic/PRODUCTION_TRAFFIC_AND_USER_OPTIMIZATION.html) · [场景路由与MaaS架构HTML R1](tasks/product-v4/maas/SCENARIO_ROUTING_MAAS_ARCHITECTURE.html)；[长期资料路由](tasks/product-v4/V4_REVIEW_PACKAGE_20261115.md)保留原研究／重点证据／专题，[接收初审](tasks/product-v4/reviews/RESEARCH_HTML_INTAKE_20261116.md)说明可纳入范围。P3-5试点已收口，原始证据缺口保留 |
| 模型演进/编码资产复用 | 当前执行见[V4.1入口](tasks/v4/simulator-v41/ENTRY.md)；[核查表](tasks/v4/MODEL_REUSE_MATRIX.md)保留参考，[旧启动材料](tasks/v4/START_DEVELOPMENT.md)已归档 |
| 华为历史探索/取证 | [V4证据入口](tasks/product-v4/ENTRY.md)；[旧模型盘点prompt](tasks/v4/START_HUAWEI_READONLY.md)归档。本轮无新增现场任务，V4.1不需要华为验证 |
| 镜像、Git、版本与交付 | [交付入口](tasks/delivery/ENTRY.md) |

V3历史：[产品入口](tasks/product-v3/ENTRY.md) · [开发入口](tasks/development-v3/ENTRY.md) · [现场补证核对](tasks/delivery/V3_C04_SUPPLEMENT_REVIEW_AND_CLOSE_20261113.md) · [四象限资料](tasks/product-v3/promotion/quadrant-detail/dist/index.html)。仅按问题追溯，不把研究资料当产品前端规格。

V2/V1休眠入口见[任务索引](tasks/README.md)。[协作流程](architecture/TASK_SESSION_WORKFLOW.md) · [交付规则](operations/DELIVERY_ACCEPTANCE_RULES.md) · [Git约定](operations/GIT_WORKFLOW.md) · [整理前快照](../achieve/2026-11-13/v3-close-v4-start/README.md)。原始报告、冻结契约、已发布包身份保持。
