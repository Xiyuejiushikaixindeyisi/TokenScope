# TokenScope小版本产品优化方案设计

更新：2026-11-30。按用户 2026-11-30 明确指示，本线（V5 产品优化线）已由新 Antigravity 副本会话（`6a13aed6-044e-4e3a-b67a-e90eff546d28`）正式承接；原 Codex 下的旧 V5 产品优化会话（`01a21196-1e9b-7040-9dc2-b02d15ddd346`）与旧 KV 会话（`01a20bb8-e535-7770-885d-3464ee46da75`）均已废弃，其既有文档与成果保留作为历史／方案基线。本副本与主会话（Antigravity `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`，负责 [V5 KV 同事工作台线](../kv-cache/ENTRY.md)、[统一 HTML](../frontend-demo/README.md) 及全局登记）独立并行。

2026-11-30 已完成新 Antigravity 副本首次交接阅读（AGENTS → CURRENT → SESSIONS → docs/README → 本入口 → 开发方案 R1 → 本线记忆）与环境 `ANTIGRAVITY_CONVERSATION_ID` 自核；原 Codex 会话执行[启动prompt](START_PRODUCT_OPTIMIZATION_20261125.md)的接收记录保留为历史基线，后续方案与推进在本目录维护。

**最新状态（2026-11-30 用户批准通过本机验收并拍板「选项 A」：暂不做 B2b，先将 V4.1 + V5 产品优化精准合入 `main`）：按用户一次性授权完成 `B0 → B1 → B2a → B3 → B4 → F0 → A0` 本机全量实现与冷启动端到端验收（详见 [A0 本机冷启动联合验收报告](A0_LOCAL_ACCEPTANCE_20261130.md)），三份个人固定操作 prompt 已落盘（[用户监控](prompts/USER_MONITORING_PROMPT.md) · [MA 监控](prompts/MA_MONITORING_PROMPT.md) · [低命中异常分析](prompts/LOW_HIT_DIAGNOSIS_PROMPT.md)，均不进产品 UI）。用户已于 2026-11-30 正式决定采用「选项 A」：暂不做 B2b，优先将已验收的 V4.1 + V5 产品优化（不含 B2b，严格剔除未验收 KV 同事工作台代码）合入 `main`；V5 KV 同事工作台待华为机真实数据验证后再决定是否合入 `main`。待确认主会话静止及 Git 提交执行方后再执行精准提交与推送。** [全量回传核对](HUAWEI_FULL_RETURN_REVIEW_20261126.md)为最新运行依据；用户选择“优先保留全量准确计算，允许后台数小时，先减少重复工作”。当前唯一前端参考为[TokenScope V5整合HTML](../frontend-demo/index.html)，原稿见[归档](../../../../achieve/2026-11-26/v5-demo-consolidation/README.md)。[范围纠正](SCOPE_CORRECTION_R2_20261125.md)保持：MA分窗内部处理，三份prompt给用户本人独立使用，均不增加产品界面。

11-25后续明确：第三格“原始 JSON Token”主卡改为“请求平均输入长度”，保持六卡；“典型重算长度”已核实为既有能力，保留，不新增统计功能。这些最后修改已包含在用户确认的展示方案中。

**前端开发参考交付：** 11-26接收KV父session按用户授权完成的整合交接，统一使用[独立单文件HTML](../frontend-demo/index.html)和[源码定位说明](../frontend-demo/README.md)。统一稿已由用户明确审核通过，不重复申请同稿展示审批。已读取44项原型检查记录，本线未独立复跑；旧R1／R2及静态版已归档，旧路径仅留跳转，不再维护。统一稿由父session维护，本线继续负责优化开发方案，不并发改写HTML。

**资源结论与限制：** 最新报告中约20.58GB的Q38用户文件完成全量监控，最终有效63,415条、约3.5小时，报告未观察到OOM；大appid有效63,413条，理想命中约81.55%。内存峰值仍不能由单点RSS推出，磁盘与重复校验成本值得优先改进。大appid异常准备因JSON_NODE_LIMIT停止，需定位具体对象，不能当成监控OOM或直接调大全局上限。[前期资源分析](LARGE_APPID_RESOURCE_AND_ACCURACY_20261125.md)保留为历史依据；监控不以抽样替代全量理想命中率。

**当前阅读顺序：[A0 本机冷启动联合验收报告](A0_LOCAL_ACCEPTANCE_20261130.md) → [D1 协议冻结规范](D1_PROTOCOL_FREEZE_20261130.md) → [开发方案 R2](DEVELOPMENT_PLAN_R2_20261130.md) → [D0 技术审查报告](D0_TECHNICAL_REVIEW_20261130.md) → [全量回传核对](HUAWEI_FULL_RETURN_REVIEW_20261126.md)。** [开发方案 R1](DEVELOPMENT_PLAN_R1_20261126.md)、[首份评阅](HUAWEI_B08_PRODUCT_REVIEW_20261125.md)与[产品方案 R1](PRODUCT_PROPOSAL_R1_20261125.md)保留为历史讨论基线；此前MA“建议窗可调整确认”交互已撤销。

## 身份与阶段

- 角色：TokenScope V5「产品优化线」独立副本（Antigravity）。
- 当前实际ID：`6a13aed6-044e-4e3a-b67a-e90eff546d28`；2026-11-30 在本机环境通过 `ANTIGRAVITY_CONVERSATION_ID` 实测自核一致，确认与主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e` 及已废弃旧会话 `01a21196-1e9b-7040-9dc2-b02d15ddd346` 不同。
- 承接时间：2026-11-30（已完成首次交接自核、D0 技术审查、D1 协议冻结与 **B0 → B1 → B2a → B3 → B4 → F0 → A0** 本机全链路开发与冷启动技术验收；未改统一 HTML、未修改共享全局文件、未打包镜像、未推远端、未创建子副本或向其他会话发消息）。
- 主会话／协同线：Antigravity 主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`（负责 V5 KV 同事工作台线、`frontend-demo/` 及本轮全局登记），仅记录协同来源，不作为本副本身份。
- 历史来源（已废弃）：原 Codex 旧 V5 产品优化会话 `01a21196-1e9b-7040-9dc2-b02d15ddd346`（及其原父会话 Codex KV 线 `01a20bb8-e535-7770-885d-3464ee46da75`）均已按用户 2026-11-30 指示废弃；其既有文档、全量回传核对、展示确认记录及[开发方案R1](DEVELOPMENT_PLAN_R1_20261126.md)保留作为本线历史／方案基线。
- 状态：展示已确认；**D0 → D1 → B0 → B1 → B2a → B3 → B4 → F0 → A0 全部本机实现并通过用户本机验收（2026-11-30，选项 A）**（[A0 本机冷启动联合验收报告](A0_LOCAL_ACCEPTANCE_20261130.md)），三份个人固定 prompt 已落盘；按选项 A 暂不做 B2b，待确认主会话静止与提交执行方后，精准将 **V4.1 + V5 产品优化（不含 KV 工作台代码与 B2b）** 合入 `main`；KV 同事工作台待华为机真实数据验证后再议合入。现场验收仍由原责任线维护，本线未接管。
- 本线记忆：[product-v5-optimization.md](../../../../memory/tasks/product-v5-optimization.md)；统一身份：[SESSIONS](../../../../memory/SESSIONS.md)（共享全局登记由主会话维护）。

## 任务与优先级

1. **原1–5合为一个小版本优化范围**：已见temperature `.1`、top_p `.8`同类缺前导零纠正；平均输入长度与理想命中率；覆盖全部完成服务的搜索排行；按平均输入长度排序；长输入低命中推荐与确认提交。
2. **资源优化与新增候选**：全量准确性优先，评估共享编码、原文引用和重复校验；有界抽样用于诊断，MA单文件内部分窗与三份个人prompt列入建议范围，具体实现拆分供审。
3. **当前方案审查／后续推进**：核对JSON_NODE_LIMIT对象、来源完整性与存储兼容，按开发方案、协议、后端、前端顺序推进。既有JOB补证用于收敛具体问题，不增加现场验收关卡、不派发全量重跑。

本线不承担KV cache技术推荐或新仿真方案，也不接管V4.1开发／交付。

## 已明确边界

- JSON只针对既有OpenAI兼容请求中的缺前导零已知问题；本次新增top_p `.8`证据与temperature `.1`同类，不扩大协议或通用修复范围。
- 长低达标只显示推荐，由用户确认提交；排行每个appid×模型服务取当前默认已完成结果，显示各自窗口，历史可查。两项已确认决定不再重复询问。
- 11-25最新答复：MA分窗是内部数据处理，不展示给产品用户，替代此前建议窗交互答复；三份固定prompt是给用户本人使用的独立材料，不添加产品按钮、弹窗或下载入口。
- 阈值沿平均输入>10k且理想命中<50%讨论；具体指标词典随方案收敛。
- 最新全量回传已满足进入方案设计的等待条件。其质量阶段计数、收益文本等残留核对项不阻塞方案，也不成为V4.1新增验收条件；不自行修改现场prompt或重跑数据。
- 当前展示方案已确认，保留四入口／L4L5，不重复申请同稿展示审批。当前仅开发方案设计，Token异常新功能继续休眠；本轮无正式产品编码、部署、打包或Git发布任务。

## 启动阅读与文件分工

1. AGENTS→CURRENT→SESSIONS→docs/README→本入口；本人核实ID后更新本线登记和记忆。
2. [11-25范围修订](../SCOPE_REVISION_20261125.md)第1–5节及[首轮讨论](../DISCUSSION_20261124.md)中已确认事项。11-24宽泛JSON候选和旧交付限制已过期。
3. [交付入口](../../delivery/ENTRY.md)仅用于定位V4.1最新回传和状态；不接管其执行。

本副本独立维护本目录（`docs/tasks/product-v5/product-optimization/`）内产品方案与本线记忆（`memory/tasks/product-v5-optimization.md`）；原prototypes目录仅作跳转，不恢复维护。主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e` 维护 `kv-cache/`、`frontend-demo/` 及全局共享登记，后续展示在统一稿迭代；本线不并发改写该稿或擅改共享全局文件。共享研究和历史记录按来源引用，不因历史承接或展示整合接管其他任务。
