# Session角色与任务登记

2026-11-13用户已确认V3验收通过，要求两条V3会话休眠并准备V4入口/任务/prompt。休眠是项目职责登记，不等于删除/应用归档，不自动发消息或唤醒；新角色待启动不代表实际会话已创建。

## 当前与待启动角色

| 角色 | 实际ID与核验 | 状态与任务 | 入口/记忆 |
| --- | --- | --- | --- |
| V5 KV 同事工作台线（主会话／本session） | c30e5efd-91b6-4f58-a1eb-8d4c88ec056e；2026-11-30 本人 Antigravity `ANTIGRAVITY_CONVERSATION_ID` 实测一致（应用标题“TokenScope V5 KV 同事工作台线（主会话）”） | 已将 `V4.1 + V5 产品优化` 合入 `origin/main`（`18c39a2`）；按用户 11-30 最新授权已追加完成 **B2b 冷/热正文分离与测试**（52/52 回归通过）及全量 V5 浏览器全站验证（0 错），并持久冷启动 `http://127.0.0.1:18002/` 供用户本机人工验收；打包范围确定为“V4.1 + V5 产品优化 + B2b + KV 同事工作台（全量 V5）”，待用户验收通过后再创建新打包 session | [专属入口](../docs/tasks/product-v5/kv-cache/ENTRY.md) · [B0与KV-S0](../docs/tasks/product-v5/kv-cache/B0_TECHNICAL_REVIEW_AND_KV_S0_FREEZE_20261130.md) · [V5最终整合稿](../docs/tasks/product-v5/frontend-demo/README.md) · [专属记忆](tasks/product-v5-kv-cache.md) |
| V5 产品优化线（Antigravity 副本） | 6a13aed6-044e-4e3a-b67a-e90eff546d28；2026-11-30 副本本人环境 `ANTIGRAVITY_CONVERSATION_ID` 实测自核一致（应用标题“TokenScope V5 产品优化线（副本）”） | 已完成 `D0 → D1 → B0 → B1 → B2a → B3 → B4 → F0 → A0` 本机开发与冷启动 HTTP 验收（含三份独立个人操作 prompt），并于 2026-11-30 获用户正式批准通过本机验收；按「选项 A」暂不做 B2b，本次将 **V4.1 + V5 产品优化（不含 B2b）** 精准合入并推送 `main`，副本闭环待命 | [专属入口](../docs/tasks/product-v5/product-optimization/ENTRY.md) · [A0验收报告](../docs/tasks/product-v5/product-optimization/A0_LOCAL_ACCEPTANCE_20261130.md) · [开发方案R2](../docs/tasks/product-v5/product-optimization/DEVELOPMENT_PLAN_R2_20261130.md) · [本人记忆](tasks/product-v5-optimization.md) |
| V4.1仿真架构讨论（按授权增量开发） | 01a1f7b1-dedb-7791-aa6d-e37ecbd505d4；Windows SESSION/THREAD实测一致 | B07已完成：新state八模型MTPfalse，Q38 B896用户核日志确认；385项回归及10项复验通过。用户授权主动交接镜像线B08独立E2E/打包/华为prompt；资源识别/导入不改。本线未启停/打包/远端/Git；V5独立。旧18002候选由镜像线E2E前核停 | [最终报告](../docs/tasks/v4/simulator-v41/V41_LOCAL_ACCEPTANCE_AND_V5_HANDOFF_20261124.md) · [入口](../docs/tasks/v4/simulator-v41/ENTRY.md) · [记忆](tasks/simulator-v41.md) |
| 镜像打包与审查 | 01a1800e-80b4-7400-a78b-a84f5b6e888d；11-25本人Windows SESSION/THREAD实测一致 | B08包体不变；11-25按用户决定修订R2现场prompt并同步WSL/桌面20文件SHA。备份旧135G state、停旧服务/清旧容器，新四包先DS41后Q38，全量监控和全部appid有界低命中，保留新版前端。未现场执行/改产品/main提交或push；本地backup清单已更新，V5独立。 | [交付](../docs/tasks/delivery/ENTRY.md) · [记忆](tasks/delivery.md) |
| V4主会话：汇报统筹、审核与提交（应用“整理TokenScope V4汇报方案”） | 01a1d3e3-0c34-7320-bf6f-14438c120aed；本人Windows SESSION/THREAD 11-23再次核实 | 11-20PPT已通过；11-23用户认可方案，两份七页重点／断句／配时Markdown已交桌面。优化后15分钟内，原稿只标注，均不含演示；P7沿用户原口径。无产品、服务、commit/push | [主ENTRY](../docs/tasks/product-v4/ENTRY.md) · [讲稿对照](../docs/tasks/product-v4/promotion/speech-20261123/README.md) · [记忆](tasks/product-v4.md) |
| V4领导汇报方案（应用“TokenScope V4领导汇报方案”） | 01a1f721-4f1d-7361-ab3a-a3e2734e750b；11-20 create_thread返回，hostId=local；wait_threads首轮进度已读到本人THREAD／SESSION自核一致 | 已接收启动prompt并开始准备讨论稿；当前仅讨论故事、逐页核心话、布局、证据与顺序；先方案，后续HTML审批后才转PPT，不继承旧制作／提交授权 | [ENTRY](../docs/tasks/product-v4/report-planning/ENTRY.md) · [启动prompt](../docs/tasks/product-v4/sessions/START_REPORT_PLANNING_20261120.md) |
| V4副本1：现网流量研究（应用“TokenScope V4现网流量研究”） | 01a1de7c-8ea4-7cb2-b8e6-114aeba29a60；11-16本人ENTRY／HANDOFF记录环境复核；主会话据共享文件同步 | 独立HTML R2及HANDOFF完成、主会话已接收；五个长低并列，短低员工助手／合同，长尾天舟重点；日期与具体改法收益仍按证据讨论 | [HTML](../docs/tasks/product-v4/traffic/PRODUCTION_TRAFFIC_AND_USER_OPTIMIZATION.html) · [交接](../docs/tasks/product-v4/traffic/HANDOFF.md) · [记忆](tasks/product-v4-traffic.md) |
| V4副本2：MaaS架构与试点（应用“TokenScope V4 MaaS架构与试点”） | 01a1de7c-a6fd-7043-baa7-987f03d5af3c；11-16本人ENTRY／HANDOFF记录环境复核；主会话据共享文件同步 | 独立架构HTML R1及HANDOFF完成、主会话已接收；P3-5结果已纳入，实验按用户决定收口，不再追加实验；未来架构实现／Tokenization继续pending | [HTML](../docs/tasks/product-v4/maas/SCENARIO_ROUTING_MAAS_ARCHITECTURE.html) · [交接](../docs/tasks/product-v4/maas/HANDOFF.md) · [记忆](tasks/product-v4-maas.md) |
| V4模型演进与开发（拟定角色） | 未知，待用户启动后本人登记 | 待启动；首轮只读资产复用核查/技术方案，获准后实现测试，不提前改页面 | [启动](../docs/tasks/v4/START_DEVELOPMENT.md) · [复用表](../docs/tasks/v4/MODEL_REUSE_MATRIX.md) · [记忆](tasks/development-v4.md) |
| 华为现场agent | 未知，现场本人登记 | 现场身份与本地角色分开；prompt-1三阶段及MaaS prompt-2回传均已在项目内，后者初审存在口径待核；本机未发送或远端执行 | [本轮探索入口](../docs/tasks/product-v4/ENTRY.md) · [独立模型资产盘点](../docs/tasks/v4/START_HUAWEI_READONLY.md) |

新角色首次读AGENTS→CURRENT→本页→docs/README→自己的ENTRY，从自己的环境核实ID，未知如实写未知，不沿用父会话/V3会话ID。11-15主会话按用户明确授权创建上面两个同目录fork；工具ID登记与副本本人环境自核分开。未发送跨会话消息，未唤醒旧线；两副本默认通过共享HANDOFF与用户转交协作，全局登记由主会话维护。

## V3会话（2，用户明确休眠）

| 应用实际chat标题 | 实际ID | 当前状态与历史入口 |
| --- | --- | --- |
| TokenScope V3 调研与产品设计 | 01a1a5d5-4baf-7a41-b5c6-14bd5f4f67c2 | **休眠**；[入口](../docs/tasks/product-v3/ENTRY.md) · [记忆](tasks/product-v3.md) |
| TokenScope V3代码修复与开发 | 01a1c449-6a9b-7a83-912a-5a9ff77c703d | **休眠**；[入口](../docs/tasks/development-v3/ENTRY.md) · [记忆](tasks/development-v3.md) |

2026-11-13应用列表确认上述标题/ID及本项目cwd。首次核查notLoaded，后续两会话分别执行了用户另行要求的V4上下文交接；这是本轮收尾，不是新V4身份或恢复产品开发。项目休眠依据用户指令，不从工具idle/active推断；本线未发送消息/唤醒。既有研究/开发事实保留，不转移实际身份给V4。

## V2与更早角色

| 角色 | 历史实际ID | 状态/入口 |
| --- | --- | --- |
| Token监控前端设计开发 | 01a18c49-d9b4-7a33-8c04-e5a72adfcc24 | 休眠 · [入口](../docs/tasks/viewer/monitoring-v2/ENTRY.md) |
| 异常分析前端设计与开发 | 01a19111-344a-75c1-84e0-14db8be08f4f | 休眠 · [入口](../docs/tasks/viewer/analysis/ENTRY.md) |
| 低命中率异常分析后端 | 01a18be2-7112-7aa2-919b-5137d1f1b1ad | 休眠 · [入口](../docs/tasks/prefix-analysis/ENTRY.md) |
| Token异常分析后端设计和开发 | 01a18fcd-0464-7cf1-b435-4f394bd33e66 | 休眠 · [入口](../docs/tasks/length-analysis/ENTRY.md) |
| V2用户监控后端 | 01a18bc7-cdb5-7830-a185-ad3aa6257b21 | 休眠 · [入口](../docs/tasks/monitoring/v2-user/ENTRY.md) |
| V2 MA监控后端 | 01a18ab2-2600-7ae1-8b0e-979dad9ec3be | 休眠 · [入口](../docs/tasks/monitoring/v2-ma/ENTRY.md) |
| 历史总设计 | 未知 | 休眠 · [入口](../docs/tasks/product/ENTRY.md) |
| V1监控后端 | 01a1682f-956d-7630-afe7-e123ba38dfc0 | 休眠 · [入口](../docs/tasks/monitoring/ENTRY.md) |
| V1监控前端 | 01a17811-4c9a-7513-befc-b35723aec96e | 休眠 · [入口](../docs/tasks/viewer/ENTRY.md) |
| hybrid/自进化Agent | 未启动 | [历史入口](../docs/tasks/evolution-agent/ENTRY.md) |

这些历史ID沿原登记保留，本轮未逐个重新核实或唤醒。Token新开发未纳入本次核心；V4不因名称规划自动恢复六条V2。

## 协作与维护

[本机/华为/用户协作](../docs/tasks/v4/COLLABORATION.md)：产品方案和DEMO先经用户确认，开发独立技术审查、公共身份/后端契约先行、前端随后；镜像只接固定候选作版本/交付。已授权阶段自行推进，不反复申请同一批准；未授权部署/产品改动不得因目录存在自动启动。

共享文件先读最新，按责任精确更新。此次用户授权统一登记休眠，可由整理者在两V3入口/记忆加状态说明，保留原历史；不把整理者写入当成接收方回执。[原字节快照](../achieve/2026-11-13/v3-close-v4-start/README.md)。
