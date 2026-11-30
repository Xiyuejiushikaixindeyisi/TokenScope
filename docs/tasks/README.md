# 任务与session入口

2026-11-25最新交付：[华为prompt R2正式换版与新四包](delivery/V41_B08_PROMPT_R2_SYNC_20261125.md)：备份旧135G state，停旧服务/清旧容器；新state先DS41后Q38，全量监控及全部appid有界低命中，保留新版前端。WSL/桌面校验已完成，代码/镜像不变，现场未执行。
2026-11-24：[V5](product-v5/ENTRY.md)进入产品方案准备；[V4.1](v4/simulator-v41/ENTRY.md)按既有授权独立开发及本机E2E，不打包/华为验证；既有[V4汇报](product-v4/ENTRY.md)保持。V3已验收收口。本轮镜像线仅定向提交并推送V5文档记忆，其他session未提交工作保留。

| 状态/角色 | 当前任务 | 入口 |
| --- | --- | --- |
| V5最终HTML已审核／KV开发方案R1（11-26） | 用户要求的开发方案已交，模块／契约／策略／布局／资源／批次明确；华为探测pending、先分析后定期限，无产品编码 | [开发方案R1](product-v5/kv-cache/DEVELOPMENT_PLAN_R1_20261126.md) · [统一HTML](product-v5/frontend-demo/README.md) · [本线入口](product-v5/kv-cache/ENTRY.md) |
| V5产品优化开发方案（11-26） | 全量回传已核对，R1供技术审查；全量准确优先、减少重复工作，未冻结协议或编码 | [开发方案R1](product-v5/product-optimization/DEVELOPMENT_PLAN_R1_20261126.md) · [全量回传核对](product-v5/product-optimization/HUAWEI_FULL_RETURN_REVIEW_20261126.md) · [专属入口](product-v5/product-optimization/ENTRY.md) |
| 技术通过：V4.1仿真线 | 八模型本机E2E通过，用户验收待确认；不打包/华为验证，V5独立 | [当前入口](v4/simulator-v41/ENTRY.md) |
| 持续：镜像打包与审查 | 版本、交付审查、授权Git/打包 | [交付](delivery/ENTRY.md) |
| 持续：V4主会话汇报统筹与审核 | 汇报方案、两研究线审核／整合／提交 | [主启动prompt](product-v4/sessions/START_MAIN_20261115.md) |
| 已交接：V4现网流量研究 | 现网流量与用户三阶段优化HTML R2，新高优先级主入口 | [HTML](product-v4/traffic/PRODUCTION_TRAFFIC_AND_USER_OPTIMIZATION.html) · [副本1](product-v4/traffic/ENTRY.md) |
| 已交接：V4 MaaS架构与试点 | 架构HTML R1，新高优先级主入口；两小时试点已收口，无新实验任务 | [HTML](product-v4/maas/SCENARIO_ROUTING_MAAS_ARCHITECTURE.html) · [副本2](product-v4/maas/ENTRY.md) |
| 历史规划：V4模型开发启动 | 旧prompt归档；当前V4.1按其入口执行，不重复新建开发线 | [历史索引](v4/START_DEVELOPMENT.md) |
| 历史：华为盘点prompt | 原文保留；V4.1不需要华为验证，本轮无新增现场任务 | [历史索引](v4/START_HUAWEI_READONLY.md) |

实际ID及休眠登记见[SESSIONS](../../memory/SESSIONS.md)，新角色ID未知，不挪用旧ID。V3两线休眠：[产品](product-v3/ENTRY.md)、[开发](development-v3/ENTRY.md)。[V3用户通过](delivery/V3_USER_ACCEPTANCE_20261113.md)保留小样本/单方案等事实边界，不再将用户验收标待定。

## 历史维护入口（均不自动启动）

- V2：[用户监控](monitoring/v2-user/ENTRY.md)、[MA](monitoring/v2-ma/ENTRY.md)、[监控前端](viewer/monitoring-v2/ENTRY.md)、[低命中公共层](prefix-analysis/ENTRY.md)、[Token后端](length-analysis/ENTRY.md)、[异常前端](viewer/analysis/ENTRY.md)。
- [V2产品依据](analysis/ENTRY.md)、[HV2收口](delivery/HV2_ACCEPTANCE_CLOSE_20261105.md)、[发布身份](delivery/HV2_DELIVERY_20261103.md)、[V2归档](../../achieve/2026-11-10/v2-session-dormancy/README.md)。
- V1及历史总设计继续休眠；Agent/hybrid未启动。Token新探测器留后续候选，不属于当前两项V4核心。

[协作流程](../architecture/TASK_SESSION_WORKFLOW.md) · [V4人机/本机华为协作](v4/COLLABORATION.md)。
