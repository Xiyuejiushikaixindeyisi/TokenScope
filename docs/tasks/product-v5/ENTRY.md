# TokenScope V5 产品设计入口

**2026-11-30 最新更新（选项 A 拍板）：** 产品优化线副本（`6a13aed6-044e-4e3a-b67a-e90eff546d28`）已完成 `D0 → D1 → B0 → B1 → B2a → B3 → B4 → F0 → A0` 并于 2026-11-30 通过用户本机验收（详 [A0 验收报告](product-optimization/A0_LOCAL_ACCEPTANCE_20261130.md)）；按用户「选项 A」暂不做 B2b，先将 **V4.1 + V5 产品优化（不含 B2b）** 精准合入并推送 `origin/main`，副本闭环待命。KV 同事工作台线（主会话 `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`）已完成 B1–B4 独立后端模块与单测，继续本机冷启动 E2E 验收；KV 同事工作台代码暂不合入 `main`，待本机冷启动 E2E 及华为机真实数据验证报告回传后再决定是否合入 `main`。

## 当前session分工（2026-11-30用户最新决定）

用户明确原 Codex 下的两条旧 V5 会话（KV 线 `01a20bb8-e535-7770-885d-3464ee46da75`、产品优化线 `01a21196-1e9b-7040-9dc2-b02d15ddd346`）均已废弃；现由 Antigravity 主会话与副本独立并行承接：

| 角色 | 实际身份与状态 | 任务与入口 |
| --- | --- | --- |
| V5 KV 同事工作台线（主会话） | `c30e5efd-91b6-4f58-a1eb-8d4c88ec056e`；2026-11-30 本人 Antigravity `ANTIGRAVITY_CONVERSATION_ID` 实测一致 | B0/KV-S0 已冻结，B1–B4 独立后端模块与 18 项单测/集成测试全过；继续本机冷启动 E2E 验收，待本机及华为机真实数据验证后再决定是否合入 `main`；[专属入口](kv-cache/ENTRY.md) · [记忆](../../../memory/tasks/product-v5-kv-cache.md) |
| V5 产品优化线（Antigravity 副本） | `6a13aed6-044e-4e3a-b67a-e90eff546d28`；2026-11-30 副本本人环境 `ANTIGRAVITY_CONVERSATION_ID` 实测自核一致 | 已完成 `D0 → D1 → B0 → B1 → B2a → B3 → B4 → F0 → A0` 并通过用户 2026-11-30 本机验收；按「选项 A」暂不做 B2b，本次将 V4.1 + V5 产品优化合入 `main`，副本闭环待命；[专属入口](product-optimization/ENTRY.md) · [A0验收报告](product-optimization/A0_LOCAL_ACCEPTANCE_20261130.md) · [记忆](../../../memory/tasks/product-v5-optimization.md) |

> 历史来源（已于 2026-11-30 按用户指示废弃）：旧 Codex KV 主会话 `01a20bb8-e535-7770-885d-3464ee46da75`、旧 Codex 产品优化副本 `01a21196-1e9b-7040-9dc2-b02d15ddd346`。

本页作为两线总入口。后续材料各自在专属目录维护，身份统一登记于[SESSIONS](../../../memory/SESSIONS.md)；以下为共同范围与历史背景。

2026-11-24用户已启动V5产品设计。本人Windows `CODEX_SESSION_ID`与`CODEX_THREAD_ID`一致：`01a20bb8-e535-7770-885d-3464ee46da75`，11-26本人再次核验。原1–5与第6项产品方案两线独立；最新用户授权本session统一维护HTML DEMO。当前为产品调研、展示设计及文档，未启动正式产品实现、打包或现场验证。

## 当前范围

**产品优化当前首选阅读：** [全量回传核对](product-optimization/HUAWEI_FULL_RETURN_REVIEW_20261126.md) → [开发方案R1](product-optimization/DEVELOPMENT_PLAN_R1_20261126.md) → [展示与阶段](product-optimization/DISPLAY_APPROVAL_AND_NEXT_STAGE_20261125.md)。用户已启动开发方案设计，选择保留全量准确计算、允许后台数小时、先减少重复工作。原1–5合并规划；MA分窗内部处理，三份prompt个人使用，诊断有界取样不代替监控全量H/P。JSON限已见temperature `.1`／top_p `.8`同类缺前导零；[两线地图](SCOPE_REVISION_20261125.md)保留共同背景。

第6项独立做KV cache专题，结合外网资料与用户后续技术材料；不依赖小版本完成才研究，也不让专题阻塞小版本。[11-24地图](PRODUCT_MAP_20261124.md)保留为历史建议，[21项来源调研](RESEARCH_20261124.md)保留资料价值，宽泛JSON候选已被新范围覆盖。本线职责是产品设计师，不推进逐项执行审批。

[11-24用户方向](USER_DIRECTION_20261124.md)与[历史启动prompt](START_PRODUCT_20261124.md)用于追溯；当前以11-25范围修订为准。[本人记忆](../../../memory/tasks/product-v5.md)；[session登记](../../../memory/SESSIONS.md)。

[首轮讨论稿](DISCUSSION_20261124.md)：产品定位、六项需求和静态源码观察。已确认“达标推荐、确认提交”和“每组当前默认完成结果、各自窗口、历史可查”继续有效；JSON范围按11-25收紧，指标细则随小版本方案收敛，推理技术资料待用户提供。

V5六项方向：非法JSON容错；平均输入长度＋理想命中率；跨全部已完成模型服务的搜索排行；平均输入长度排序；长输入低命中的分析触发；面向同事的推理优化建议。Token异常分析长期休眠。用户会另行收集推理优化技术材料，当前不代填一套确定技术方案。

V4.1开发／B08本机交付已完成，[最新现场回传](../../huawei/HUAWEI_V41_B08_ACCEPTANCE_REPORT.md)已包含修复后全量结果。交付验收仍由[原责任线](../delivery/ENTRY.md)维护，旧阶段限制不覆盖新授权。产品优化线已据此进入开发方案设计，不增加V4.1验收关卡；不修改其batch、源码、契约、prompt、服务或state。

## 定向阅读

V4.1活动入口/batch和V4研究HANDOFF属于共享工作树的本机资料，本次不随V5提交；下列这些链接仅在相应工作区已有文件时有效。新clone缺少时向责任线取得交接，不以缺文件判定该线未开展工作，也不代为补造或提交。

1. AGENTS→CURRENT→SESSIONS→docs/README，再读本入口与USER_DIRECTION。
2. V4.1[入口](../v4/simulator-v41/ENTRY.md)与[执行记录](../v4/simulator-v41/V41_BATCH_EXECUTION.md)：仅了解模型/计量基线，实际闭环以该线最新证据为准。
3. 既有四象限：[展示材料](../product-v3/promotion/quadrant-detail/dist/index.html)；[流量研究交接](../product-v4/traffic/HANDOFF.md)、[MaaS研究交接](../product-v4/maas/HANDOFF.md)按问题追溯，研究假设不等于运行产品能力，旧试点不自动重启。
4. [V4资料索引](../product-v4/V4_REVIEW_PACKAGE_20261115.md)；[V3已批准展示参考](../development-v3/prototypes/repair-demo-r1/index.html)。保持四入口/L4L5，V5只讨论必要局部变化。
5. 如需核实现状，只读定位Ranking.tsx/UserMonitor.tsx/AppShell.tsx、user_monitoring/ranking.py/contracts.py、monitoring/statistics.py/rules.py及编码入口；不全量审读源码，不在页面访问时触发计算。

## 首轮交付

已交首轮讨论、外网调研及地图、两线范围和身份登记；11-26统一HTML已获用户审核通过，旧DEMO已归档。KV本线现研究实现难度、开源参考与热点驻留，副本承担小版本方案及全量回传分析。当前不实施正式产品页面；华为KV探测pending与V4.1既有交付分别登记。

旧启动材料归档见[整理记录](../../operations/V5_DOCUMENTATION_HANDOFF_20261124.md)。归档不是恢复任何旧现场任务。
